package com.anything.kate;

import android.app.Activity;
import android.content.ComponentName;
import android.content.Intent;
import android.content.pm.PackageManager;
import android.os.Build;
import android.os.Environment;

import org.json.JSONObject;

import java.io.File;
import java.io.FileInputStream;
import java.io.FileOutputStream;
import java.io.IOException;
import java.nio.charset.StandardCharsets;
import java.util.ArrayList;
import java.util.Arrays;
import java.util.Comparator;
import java.util.HashSet;
import java.util.List;
import java.util.Set;

/**
 * Forwards Kate's tool, LSP, git and shell requests to Termux through its official
 * RUN_COMMAND service, modeled on rscode's TermuxBroker.java.
 *
 * Two complementary paths are provided:
 *  - Native shim requests (filesDir/kate-termux-tmp/<token>): the bundled libkate_termux_exec.so
 *    binary writes run.sh + scratch metadata and tails shared-storage results, so any QProcess in
 *    Kate (git, LSP servers, formatters, build tools) behaves like a local child process.
 *  - Direct synchronous/background exec (execSync / launchShell): executes immediately via
 *    com.termux.RUN_COMMAND using shared storage scratch files under Documents/KateTermux.
 *
 * Termux shares /sdcard/Documents/KateTermux with Kate. A status file there lets the bridge
 * surface missing Termux / permissions / allow-external-apps clearly.
 */
final class TermuxBroker {

    static final class ALogger {
        private static int emit(char level, String tag, String msg, Throwable tr) {
            System.err.format("%c/%s: %s%n", level, tag == null ? "" : tag, msg);
            if (tr != null) tr.printStackTrace(System.err);
            return 0;
        }
        static int i(String tag, String msg) { return emit('I', tag, msg, null); }
        static int w(String tag, String msg) { return emit('W', tag, msg, null); }
        static int w(String tag, String msg, Throwable tr) { return emit('W', tag, msg, tr); }
        static int e(String tag, String msg, Throwable tr) { return emit('E', tag, msg, tr); }
    }

    private static final String TAG = "KateTermux";
    private static final String TERMUX_PACKAGE = "com.termux";
    private static final String TERMUX_SERVICE = "com.termux.app.RunCommandService";
    private static final String ACTION_RUN_COMMAND = "com.termux.RUN_COMMAND";
    private static final String TERMUX_BASH = "/data/data/com.termux/files/usr/bin/bash";
    private static final String RUN_COMMAND_PERMISSION = "com.termux.permission.RUN_COMMAND";

    static final String PREFS = "kate_termux";
    static final String REQUEST_DIR_NAME = "kate-termux-tmp";
    private static final String PREF_NEVER_ASK = "never_ask_to_install";
    private static final String PREF_ALLOW_EXTERNAL_OK = "allow_external_ok";
    private static final String TERMUX_SETUP_COMMAND = TermuxSetup.SETUP_COMMAND;
    private static final long PROBE_WAIT_MS = 6000L;

    private static final String EXTRA_COMMAND_PATH = "com.termux.RUN_COMMAND_PATH";
    private static final String EXTRA_ARGUMENTS = "com.termux.RUN_COMMAND_ARGUMENTS";
    private static final String EXTRA_WORKDIR = "com.termux.RUN_COMMAND_WORKDIR";
    private static final String EXTRA_BACKGROUND = "com.termux.RUN_COMMAND_BACKGROUND";
    private static final String EXTRA_SESSION_ACTION = "com.termux.RUN_COMMAND_SESSION_ACTION";
    private static final String EXTRA_COMMAND_LABEL = "com.termux.RUN_COMMAND_COMMAND_LABEL";

    private static final int REQ_TERMUX_PERMISSION = 0x5047;
    private static final int MAX_SCRIPT_BYTES = 512 * 1024;

    private final Activity activity;
    private final File requestRoot;
    private final File publicRoot;
    private final Set<String> handled = new HashSet<>();
    private final TermuxSetup setup;
    private volatile String status = "error: Kate's Termux bridge is starting.";
    private volatile long lastWriteProbeMs = 0L;
    private volatile boolean running = true;
    private volatile boolean started = false;
    private volatile boolean permissionAsked = false;
    private volatile boolean storageAsked = false;
    private volatile boolean allowExternalOk = false;
    private volatile boolean allowExternalFailed = false;
    private final java.util.concurrent.atomic.AtomicBoolean checkingAllowExternal =
        new java.util.concurrent.atomic.AtomicBoolean(false);
    private volatile boolean storageDialogShowing = false;
    private volatile boolean storageDialogShown = false;
    private Thread thread;

    private static final class Pending {
        final Intent intent;
        final File scratch;
        final String label;
        final long startedAt;
        volatile boolean noticed;
        volatile boolean resent;

        Pending(Intent intent, File scratch, String label, long startedAt) {
            this.intent = intent;
            this.scratch = scratch;
            this.label = label;
            this.startedAt = startedAt;
        }
    }

    private static final long NOT_STARTED_NOTICE_MS = 4_000L;
    private static final long NOT_STARTED_GIVE_UP_MS = 40_000L;
    private static final long RESEND_LIMIT_MS = 35_000L;
    private final List<Pending> pending = new ArrayList<>();

    boolean termuxSelected() {
        return "termux".equals(KateLinuxBridge.getSelectedBackend(activity));
    }

    File publicRoot() {
        return publicRoot;
    }

    TermuxBroker(Activity activity) {
        this.activity = activity;
        this.setup = new TermuxSetup(activity, this);
        this.requestRoot = new File(activity.getFilesDir(), REQUEST_DIR_NAME);
        this.publicRoot = new File(Environment.getExternalStorageDirectory(), "Documents/KateTermux");
        this.allowExternalOk = activity.getSharedPreferences(PREFS, Activity.MODE_PRIVATE)
            .getBoolean(PREF_ALLOW_EXTERNAL_OK, false);
    }

    void start() {
        if (thread != null) return;
        requestRoot.mkdirs();
        publicRoot.mkdirs();
        sweep();
        started = true;
        if (termuxSelected()) {
            requestPermission();
            refreshStatus(true);
            writeStatus();
        } else {
            status = computeStatus();
            writeStatus();
        }
        thread = new Thread(this::run, "kate-termux-broker");
        thread.setDaemon(true);
        thread.start();
    }

    void onBackendChanged() {
        if (termuxSelected()) {
            requestRoot.mkdirs();
            publicRoot.mkdirs();
            requestPermission();
            refreshStatus(false);
            writeStatus();
        } else {
            status = computeStatus();
            writeStatus();
        }
    }

    void onActivityResumed() {
        if (!started) return;
        if (allowExternalFailed) {
            allowExternalFailed = false;
        }
        if (!hasAllFilesAccess()) storageDialogShown = false;
        setup.onResume();
        if (termuxSelected()) {
            Thread refresh = new Thread(() -> refreshStatus(true), "kate-termux-resume");
            refresh.setDaemon(true);
            refresh.start();
        }
        resendNotStarted();
    }

    private void resendNotStarted() {
        Thread resend = new Thread(() -> {
            List<Pending> candidates;
            synchronized (pending) {
                candidates = new ArrayList<>(pending);
            }
            for (Pending entry : candidates) {
                if (!entry.noticed || entry.resent) continue;
                if (!entry.scratch.isDirectory() || commandBegan(entry.scratch)
                        || new File(entry.scratch, "error").exists()
                        || System.currentTimeMillis() - entry.startedAt > RESEND_LIMIT_MS) {
                    continue;
                }
                entry.resent = true;
                if (sendServiceIntent(entry.intent, 5_000L) == null) {
                    ALogger.i(TAG, "Sent to Termux again: " + entry.label);
                }
            }
        }, "kate-termux-resend");
        resend.setDaemon(true);
        resend.start();
    }

    private static boolean commandBegan(File scratch) {
        return new File(scratch, "claim").exists() || new File(scratch, "started").exists();
    }

    private void dropPending(Pending entry) {
        synchronized (pending) {
            pending.remove(entry);
        }
    }

    private void checkNotStarted() {
        List<Pending> snapshot;
        synchronized (pending) {
            if (pending.isEmpty()) return;
            snapshot = new ArrayList<>(pending);
        }
        long now = System.currentTimeMillis();
        boolean notice = false;
        for (Pending entry : snapshot) {
            if (commandBegan(entry.scratch) || !entry.scratch.isDirectory()) {
                dropPending(entry);
                continue;
            }
            long age = now - entry.startedAt;
            if (age >= NOT_STARTED_GIVE_UP_MS) {
                dropPending(entry);
                if (new File(entry.scratch, "claim").mkdir()) {
                    writeBrokerError(entry.scratch.getPath(),
                        "Termux did not start the command. Open Termux once and run termux-setup-storage, then try again.");
                }
            } else if (age >= NOT_STARTED_NOTICE_MS && !entry.noticed) {
                entry.noticed = true;
                notice = true;
            }
        }
        if (notice) {
            ALogger.w(TAG, "Termux has not started a command; asking user to open Termux");
            setup.showTermuxNotStarted();
        }
    }

    boolean isAllowExternalOk() {
        return allowExternalOk;
    }

    boolean isCheckingExternalApps() {
        return checkingAllowExternal.get();
    }

    void probeExternalApps(boolean force) {
        if (!started || allowExternalOk || checkingAllowExternal.get()) return;
        Thread starter = new Thread(() -> maybeProbeExternalApps(force), "kate-termux-probe-start");
        starter.setDaemon(true);
        starter.start();
    }

    boolean isNeverAsk() {
        return activity.getSharedPreferences(PREFS, Activity.MODE_PRIVATE)
            .getBoolean(PREF_NEVER_ASK, false);
    }

    void setNeverAsk() {
        activity.getSharedPreferences(PREFS, Activity.MODE_PRIVATE).edit()
            .putBoolean(PREF_NEVER_ASK, true).apply();
        ALogger.i(TAG, "Not asking about Termux again");
    }

    boolean hasAllFilesAccess() {
        if (Build.VERSION.SDK_INT >= 30) {
            return Environment.isExternalStorageManager();
        }
        return activity.checkSelfPermission(android.Manifest.permission.WRITE_EXTERNAL_STORAGE)
            == PackageManager.PERMISSION_GRANTED;
    }

    private synchronized void requestPermission() {
        List<String> wanted = new ArrayList<>();
        boolean askStorage = Build.VERSION.SDK_INT < 30 && !storageAsked
            && activity.checkSelfPermission(android.Manifest.permission.WRITE_EXTERNAL_STORAGE)
                != PackageManager.PERMISSION_GRANTED;
        if (askStorage) {
            wanted.add(android.Manifest.permission.WRITE_EXTERNAL_STORAGE);
            wanted.add(android.Manifest.permission.READ_EXTERNAL_STORAGE);
        }
        boolean askRunCommand = !permissionAsked
            && activity.checkSelfPermission(RUN_COMMAND_PERMISSION) != PackageManager.PERMISSION_GRANTED;
        if (askRunCommand) wanted.add(RUN_COMMAND_PERMISSION);
        if (wanted.isEmpty()) return;
        if (askStorage) storageAsked = true;
        if (askRunCommand) permissionAsked = true;
        String[] permissions = wanted.toArray(new String[0]);
        activity.runOnUiThread(() -> {
            try {
                if (askRunCommand) setup.noteRunCommandAsked();
                activity.requestPermissions(permissions, REQ_TERMUX_PERMISSION);
            } catch (Throwable error) {
                ALogger.w(TAG, "Could not ask for permissions", error);
            }
        });
    }

    private void sweep() {
        File[] requests = requestRoot.listFiles();
        if (requests != null) {
            for (File request : requests) deleteRecursively(request);
        }
        File scratchRoot = new File(publicRoot, "scratch");
        File[] scratch = scratchRoot.listFiles();
        long cutoff = System.currentTimeMillis() - 24L * 60 * 60 * 1000;
        if (scratch != null) {
            for (File entry : scratch) {
                if (entry.getName().contains(".dead.") || entry.lastModified() < cutoff) {
                    deleteRecursively(entry);
                }
            }
        }
    }

    void stop() {
        running = false;
        if (thread != null) {
            thread.interrupt();
            thread = null;
        }
        setup.release();
    }

    String status() {
        return status;
    }

    private void run() {
        long lastStatusCheck = 0;
        long lastPendingCheck = 0;
        while (running) {
            try {
                long now = System.currentTimeMillis();
                if (now - lastPendingCheck > 500) {
                    lastPendingCheck = now;
                    checkNotStarted();
                }
                if (termuxSelected()) {
                    if (now - lastStatusCheck > 2000) {
                        refreshStatus(true);
                        lastStatusCheck = now;
                    }
                }
                File[] entries = requestRoot.listFiles();
                if (entries != null) {
                    pruneHandled(entries);
                    Arrays.sort(entries, Comparator.comparingLong(File::lastModified));
                    for (File entry : entries) {
                        if (!running) break;
                        if (!entry.isDirectory() || entry.getName().startsWith(".")) continue;
                        synchronized (handled) {
                            if (handled.contains(entry.getName())) continue;
                            handled.add(entry.getName());
                        }
                        handle(entry);
                    }
                }
                Thread.sleep(termuxSelected() ? 80 : 250);
            } catch (InterruptedException interrupted) {
                Thread.currentThread().interrupt();
                break;
            } catch (Throwable error) {
                ALogger.w(TAG, "Termux broker loop failed", error);
                try {
                    Thread.sleep(500);
                } catch (InterruptedException interrupted) {
                    Thread.currentThread().interrupt();
                    break;
                }
            }
        }
    }

    private void pruneHandled(File[] listed) {
        Set<String> present = new HashSet<>();
        for (File entry : listed) present.add(entry.getName());
        synchronized (handled) {
            handled.retainAll(present);
        }
    }

    private void handle(File request) {
        long now = System.currentTimeMillis();
        long requestStart = request.lastModified();
        if (requestStart <= 0L || requestStart > now) requestStart = now;
        String scriptContent = "";
        boolean tooLarge = false;
        try {
            File scriptFile = new File(request, "run.sh");
            if (scriptFile.exists()) {
                scriptContent = readScript(scriptFile);
            }
        } catch (IOException tooBig) {
            tooLarge = true;
        }
        String workdir = read(new File(request, "workdir"));
        String label = read(new File(request, "label"));
        String scratchPath = read(new File(request, "scratch"));
        deleteRecursively(request);
        if (tooLarge) {
            ALogger.w(TAG, "Ignoring oversized request: " + request.getName());
            if (!scratchPath.isEmpty()) {
                writeBrokerError(scratchPath, "The command is too long to hand to Termux.");
            }
            return;
        }
        if (scriptContent.isEmpty()) {
            ALogger.w(TAG, "Ignoring request without script: " + request.getName());
            return;
        }

        Intent intent = new Intent(ACTION_RUN_COMMAND);
        intent.setClassName(TERMUX_PACKAGE, TERMUX_SERVICE);
        intent.putExtra(EXTRA_COMMAND_PATH, TERMUX_BASH);
        intent.putExtra(EXTRA_ARGUMENTS, new String[]{"-c", scriptContent});
        if (!workdir.isEmpty()) {
            intent.putExtra(EXTRA_WORKDIR, workdir);
        }
        intent.putExtra(EXTRA_BACKGROUND, true);
        intent.putExtra(EXTRA_SESSION_ACTION, "0");
        intent.putExtra(EXTRA_COMMAND_LABEL, label.isEmpty() ? "Kate" : label);
        Throwable lastError = sendServiceIntent(intent, 30_000L);
        if (lastError == null) {
            ALogger.i(TAG, "Sent to Termux: " + (label.isEmpty() ? "command" : label));
            if (!scratchPath.isEmpty()) {
                synchronized (pending) {
                    pending.add(new Pending(intent, new File(scratchPath),
                        label.isEmpty() ? "command" : label, requestStart));
                }
            }
        } else {
            ALogger.e(TAG, "Could not start Termux RUN_COMMAND service", lastError);
            writeBrokerError(scratchPath, "Termux could not be started: " + lastError);
        }
    }

    /**
     * Runs a one-shot shell command through Termux synchronously and returns stdout/stderr/exit.
     * Used by the Linux Setup dialog's Test/Git action and direct command runner.
     */
    JSONObject runCommandSync(String command, String workdir, int timeoutMs) throws Exception {
        JSONObject result = new JSONObject();
        try {
            if (command == null || command.trim().isEmpty()) {
                throw new IOException("Empty command.");
            }
            if (!publicRoot.isDirectory() && !publicRoot.mkdirs()) {
                throw new IOException("Cannot create shared folder " + publicRoot.getAbsolutePath()
                    + ". Grant All files access to Kate.");
            }
            File scratch = new File(new File(publicRoot, "scratch"),
                String.format(java.util.Locale.US, "sync-%d-%d", android.os.Process.myPid(), System.nanoTime()));
            if (!scratch.mkdirs()) {
                throw new IOException("Cannot create scratch directory " + scratch);
            }
            File script = new File(scratch, "command.sh");
            File outFile = new File(scratch, "stdout.txt");
            File errFile = new File(scratch, "stderr.txt");
            File exitFile = new File(scratch, "exit.txt");
            try (FileOutputStream fos = new FileOutputStream(script)) {
                fos.write(("set -o pipefail\n" + command + "\n").getBytes(StandardCharsets.UTF_8));
            }
            String bashCmd = "cd '" + escSingle(workdir == null || workdir.isEmpty() ? "/data/data/com.termux/files/home" : workdir)
                + "' 2>/dev/null || cd /data/data/com.termux/files/home; "
                + "bash '" + escSingle(script.getAbsolutePath()) + "' > '"
                + escSingle(outFile.getAbsolutePath()) + "' 2> '"
                + escSingle(errFile.getAbsolutePath()) + "'; printf '%s' \"$?\" > '"
                + escSingle(exitFile.getAbsolutePath()) + "'";
            Intent intent = new Intent(ACTION_RUN_COMMAND);
            intent.setClassName(TERMUX_PACKAGE, TERMUX_SERVICE);
            intent.putExtra(EXTRA_COMMAND_PATH, TERMUX_BASH);
            intent.putExtra(EXTRA_ARGUMENTS, new String[]{"-c", bashCmd});
            intent.putExtra(EXTRA_BACKGROUND, true);
            intent.putExtra(EXTRA_SESSION_ACTION, "0");
            intent.putExtra(EXTRA_COMMAND_LABEL, "Kate command");
            Throwable sendErr = sendServiceIntent(intent, 10_000L);
            if (sendErr != null) {
                throw new IOException("Cannot send RUN_COMMAND: " + sendErr.getMessage());
            }
            long deadline = System.currentTimeMillis() + Math.max(2_000, timeoutMs);
            while (System.currentTimeMillis() < deadline) {
                if (exitFile.isFile()) {
                    String exitStr = readFileText(exitFile).trim();
                    int code = -1;
                    try { code = Integer.parseInt(exitStr); } catch (Throwable ignored) {}
                    String stdout = readFileText(outFile);
                    String stderr = readFileText(errFile);
                    result.put("ok", code == 0);
                    result.put("exitCode", code);
                    result.put("stdout", stdout);
                    result.put("stderr", stderr);
                    deleteRecursively(scratch);
                    return result;
                }
                Thread.sleep(150);
            }
            String stderr = readFileText(errFile);
            deleteRecursively(scratch);
            result.put("ok", false);
            result.put("exitCode", -1);
            result.put("stdout", "");
            result.put("stderr", "Timed out waiting for Termux (open Termux once, allow-external-apps, and grant All files access)."
                + (stderr.isEmpty() ? "" : "\n" + stderr));
            return result;
        } catch (Throwable error) {
            result.put("ok", false);
            result.put("exitCode", -1);
            result.put("stdout", "");
            result.put("stderr", String.valueOf(error.getMessage()));
            return result;
        }
    }

    /** Opens an interactive Termux bash session via RUN_COMMAND. */
    void launchShell() {
        Intent intent = new Intent(ACTION_RUN_COMMAND);
        intent.setClassName(TERMUX_PACKAGE, TERMUX_SERVICE);
        intent.putExtra(EXTRA_COMMAND_PATH, TERMUX_BASH);
        intent.putExtra(EXTRA_ARGUMENTS, new String[]{"-c", "exec bash -l"});
        intent.putExtra(EXTRA_WORKDIR, "/data/data/com.termux/files/home");
        intent.putExtra(EXTRA_BACKGROUND, false);
        intent.putExtra(EXTRA_SESSION_ACTION, "1");
        intent.putExtra(EXTRA_COMMAND_LABEL, "Kate Shell");
        final Throwable err = sendServiceIntent(intent, 4_000L);
        if (err != null) {
            KateActivity.openTermuxApp();
        }
    }

    private static String escSingle(String s) {
        return s == null ? "" : s.replace("'", "'\\''");
    }

    private void writeBrokerError(String scratchPath, String message) {
        if (scratchPath == null || scratchPath.isEmpty()) return;
        File scratch = new File(scratchPath);
        try (FileOutputStream out = new FileOutputStream(new File(scratch, "error"))) {
            out.write(message.getBytes(StandardCharsets.UTF_8));
        } catch (IOException ignored) {
        }
    }

    void refreshStatus() {
        refreshStatus(true);
    }

    void refreshStatus(boolean allowPrompt) {
        String next = computeStatus();
        if (!next.equals(status)) {
            status = next;
            ALogger.i(TAG, "Termux status: " + next);
            writeStatus();
            if (allowPrompt && next.startsWith("error: Kate needs 'All files access'")
                    && termuxSelected() && !setup.isInProgress()) {
                maybeShowStorageGuide();
            }
        }
        setup.onStateChanged();
        if (started && isUsable(status) && termuxSelected()) {
            maybeProbeExternalApps(false);
        }
    }

    private static boolean isUsable(String value) {
        return "ready".equals(value) || value.startsWith("warning:");
    }

    private String computeStatus() {
        PackageManager manager = activity.getPackageManager();
        boolean installed;
        try {
            manager.getPackageInfo(TERMUX_PACKAGE, 0);
            installed = true;
        } catch (PackageManager.NameNotFoundException missing) {
            installed = false;
        }
        if (!installed) {
            return "error: Termux is not installed. Open Linux Setup in Kate to install Termux v0.118.3, "
                + "or install it from F-Droid and open it once.";
        }
        if (activity.checkSelfPermission(RUN_COMMAND_PERMISSION) != PackageManager.PERMISSION_GRANTED) {
            return "error: Kate does not have Termux's RUN_COMMAND permission yet. Grant it when Android asks, or in Linux Setup.";
        }
        if (!hasAllFilesAccess()) {
            return "error: Kate needs 'All files access' to exchange command I/O with Termux in shared storage. "
                + "Grant it in Android Settings > Apps > Kate > All files access.";
        }
        if (!publicRoot.isDirectory() && !publicRoot.mkdirs()) {
            return "error: Kate cannot create " + publicRoot.getAbsolutePath()
                + ". Grant 'All files access' in Android Settings > Apps > Kate.";
        }
        long now = System.currentTimeMillis();
        if (!isUsable(status) || now - lastWriteProbeMs > 60_000L) {
            File probe = new File(publicRoot, ".write-test");
            try (FileOutputStream out = new FileOutputStream(probe)) {
                out.write(1);
                lastWriteProbeMs = now;
            } catch (IOException error) {
                return "error: Kate cannot write to " + publicRoot.getAbsolutePath() + ".";
            } finally {
                probe.delete();
            }
        }
        if (allowExternalFailed && !allowExternalOk) {
            return "warning: Termux did not answer Kate's check. Open Termux and run: " + TERMUX_SETUP_COMMAND;
        }
        return "ready";
    }

    private void maybeProbeExternalApps(boolean force) {
        if (!started || allowExternalOk || checkingAllowExternal.get()) return;
        if (allowExternalFailed && !force) return;
        if (activity.checkSelfPermission(RUN_COMMAND_PERMISSION) != PackageManager.PERMISSION_GRANTED) return;
        boolean installed;
        try {
            activity.getPackageManager().getPackageInfo(TERMUX_PACKAGE, 0);
            installed = true;
        } catch (PackageManager.NameNotFoundException missing) {
            installed = false;
        }
        if (!installed) return;
        if (!publicRoot.isDirectory() && !publicRoot.mkdirs()) return;
        if (activity.getSharedPreferences(PREFS, Activity.MODE_PRIVATE)
                .getBoolean(PREF_ALLOW_EXTERNAL_OK, false)) {
            allowExternalOk = true;
            allowExternalFailed = false;
            return;
        }
        if (!checkingAllowExternal.compareAndSet(false, true)) return;
        Thread probe = new Thread(() -> {
            boolean ok = false;
            File marker = new File(publicRoot,
                ".probe-" + android.os.Process.myPid() + "-" + System.nanoTime());
            try {
                String path = marker.getAbsolutePath().replace("'", "'\\''");
                Intent intent = new Intent(ACTION_RUN_COMMAND);
                intent.setClassName(TERMUX_PACKAGE, TERMUX_SERVICE);
                intent.putExtra(EXTRA_COMMAND_PATH, TERMUX_BASH);
                intent.putExtra(EXTRA_ARGUMENTS, new String[]{"-c", "echo ok > '" + path + "'"});
                intent.putExtra(EXTRA_BACKGROUND, true);
                intent.putExtra(EXTRA_SESSION_ACTION, "0");
                intent.putExtra(EXTRA_COMMAND_LABEL, "Kate setup check");
                if (sendServiceIntent(intent, 4000L) == null) {
                    long deadline = System.currentTimeMillis() + PROBE_WAIT_MS;
                    while (running && System.currentTimeMillis() < deadline) {
                        if (marker.isFile()) {
                            ok = true;
                            break;
                        }
                        try {
                            Thread.sleep(100);
                        } catch (InterruptedException interrupted) {
                            Thread.currentThread().interrupt();
                            break;
                        }
                    }
                }
            } catch (Throwable error) {
                ALogger.w(TAG, "allow-external-apps probe failed", error);
            } finally {
                marker.delete();
            }
            try {
                if (ok) {
                    allowExternalOk = true;
                    allowExternalFailed = false;
                    activity.getSharedPreferences(PREFS, Activity.MODE_PRIVATE).edit()
                        .putBoolean(PREF_ALLOW_EXTERNAL_OK, true).apply();
                    ALogger.i(TAG, "Termux allow-external-apps check passed");
                    refreshStatus(false);
                } else {
                    if (!allowExternalOk) allowExternalFailed = true;
                    ALogger.i(TAG, "Termux did not answer allow-external-apps check");
                    refreshStatus(false);
                }
                setup.onStateChanged();
            } finally {
                checkingAllowExternal.set(false);
            }
        }, "kate-termux-probe");
        probe.setDaemon(true);
        probe.start();
    }

    private Throwable sendServiceIntent(Intent intent, long waitMs) {
        long deadline = System.currentTimeMillis() + waitMs;
        for (;;) {
            try {
                ComponentName service;
                if (Build.VERSION.SDK_INT >= 26) {
                    service = activity.startForegroundService(intent);
                } else {
                    service = activity.startService(intent);
                }
                if (service == null) {
                    return new IOException("Termux's RUN_COMMAND service was not found.");
                }
                return null;
            } catch (IllegalStateException blocked) {
                if (System.currentTimeMillis() >= deadline) return blocked;
                try {
                    Thread.sleep(250);
                } catch (InterruptedException interrupted) {
                    Thread.currentThread().interrupt();
                    return blocked;
                }
            } catch (Throwable error) {
                ALogger.w(TAG, "Could not start Termux RUN_COMMAND service", error);
                return error;
            }
        }
    }

    private void maybeShowStorageGuide() {
        if (storageDialogShowing || storageDialogShown) return;
        storageDialogShown = true;
        storageDialogShowing = true;
        activity.runOnUiThread(() -> {
            try {
                new android.app.AlertDialog.Builder(activity)
                    .setTitle("Allow file access for Linux tools")
                    .setMessage("Kate needs 'All files access' to exchange command input and output with Termux via shared storage.\n\n"
                        + "Tap Open Settings, enable All files access for Kate, then return here.")
                    .setPositiveButton("Open Settings", (dialog, which) -> openAllFilesSettings())
                    .setNegativeButton("Later", null)
                    .setOnDismissListener(dialog -> storageDialogShowing = false)
                    .show();
            } catch (Throwable error) {
                storageDialogShowing = false;
                storageDialogShown = false;
                ALogger.w(TAG, "Could not show All files access guide", error);
            }
        });
    }

    void openAllFilesSettings() {
        if (Build.VERSION.SDK_INT >= 30) {
            try {
                Intent intent = new Intent(android.provider.Settings.ACTION_MANAGE_APP_ALL_FILES_ACCESS_PERMISSION);
                intent.setData(android.net.Uri.parse("package:" + activity.getPackageName()));
                activity.startActivity(intent);
                return;
            } catch (Throwable error) {
                ALogger.w(TAG, "Could not open app All files access screen", error);
            }
            try {
                activity.startActivity(new Intent(android.provider.Settings.ACTION_MANAGE_ALL_FILES_ACCESS_PERMISSION));
                return;
            } catch (Throwable error) {
                ALogger.w(TAG, "Could not open All files access list", error);
            }
        }
        try {
            Intent intent = new Intent(android.provider.Settings.ACTION_APPLICATION_DETAILS_SETTINGS);
            intent.setData(android.net.Uri.parse("package:" + activity.getPackageName()));
            activity.startActivity(intent);
        } catch (Throwable error) {
            ALogger.w(TAG, "Could not open app settings", error);
        }
    }

    private void writeStatus() {
        File file = new File(publicRoot, "status");
        try (FileOutputStream out = new FileOutputStream(file)) {
            out.write(status.getBytes(StandardCharsets.UTF_8));
        } catch (IOException ignored) {
        }
    }

    private static String readScript(File file) throws IOException {
        if (file.length() > MAX_SCRIPT_BYTES) throw new IOException("script too large");
        byte[] data = java.nio.file.Files.readAllBytes(file.toPath());
        if (data.length > MAX_SCRIPT_BYTES) throw new IOException("script too large");
        return new String(data, StandardCharsets.UTF_8);
    }

    private static String readFileText(File file) {
        if (!file.isFile()) return "";
        try (FileInputStream in = new FileInputStream(file)) {
            byte[] data = new byte[(int) Math.min(file.length(), 256 * 1024)];
            int n = in.read(data);
            return n <= 0 ? "" : new String(data, 0, n, StandardCharsets.UTF_8);
        } catch (IOException error) {
            return "";
        }
    }

    private static String read(File file) {
        if (!file.isFile()) return "";
        try (FileInputStream input = new FileInputStream(file)) {
            byte[] data = new byte[(int) Math.min(file.length(), 8192)];
            int read = input.read(data);
            return read <= 0 ? "" : new String(data, 0, read, StandardCharsets.UTF_8).trim();
        } catch (IOException error) {
            return "";
        }
    }

    private static void deleteRecursively(File file) {
        File[] children = file.listFiles();
        if (children != null) {
            for (File child : children) deleteRecursively(child);
        }
        file.delete();
    }
}
