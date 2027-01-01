package com.anything.kate;

import android.app.Activity;
import android.content.Context;
import android.content.Intent;
import android.content.SharedPreferences;
import android.content.pm.PackageManager;
import android.os.Build;

import org.json.JSONArray;
import org.json.JSONObject;

import java.io.File;
import java.util.ArrayList;
import java.util.Arrays;
import java.util.Collections;
import java.util.List;

/**
 * Central JNI bridge between Kate's Qt C++ Linux Backend Setup dialog / command wrapper
 * and the Java Termux/PRoot backend implementations.
 */
final class KateLinuxBridge {
    private static final String PREFS = "kate_linux_backend";
    private static final String KEY_BACKEND = "selected_backend";
    private static final String KEY_CONFIGURED = "backend_configured";
    private static final String KEY_NEVER_ASK = "never_ask_first_run";
    private static final String KEY_FIRST_RUN_SHOWN = "first_run_shown";

    private static volatile Activity sActivity;
    private static volatile TermuxBroker sBroker;

    private KateLinuxBridge() {}

    static void ensureInit(Activity activity) {
        if (activity == null) return;
        sActivity = activity;
        if (sBroker == null) {
            synchronized (KateLinuxBridge.class) {
                if (sBroker == null) {
                    TermuxBroker broker = new TermuxBroker(activity);
                    sBroker = broker;
                    broker.start();
                }
            }
        }
    }

    static void onActivityResumed(Activity activity) {
        if (activity == null) return;
        sActivity = activity;
        ensureInit(activity);
        TermuxBroker broker = sBroker;
        if (broker != null) broker.onActivityResumed();
    }

    static void onActivityDestroyed(Activity activity) {
        TermuxBroker broker = sBroker;
        if (sActivity == activity) {
            sActivity = null;
        }
        if (broker != null) {
            broker.stop();
            if (sBroker == broker) {
                sBroker = null;
            }
        }
    }

    static void onRequestPermissionsResult(Activity activity, int requestCode, String[] permissions, int[] grantResults) {
        if (activity == null) return;
        sActivity = activity;
        ensureInit(activity);
        TermuxBroker broker = sBroker;
        if (broker != null) {
            broker.refreshStatus(false);
        }
    }

    static void onActivityResult(int requestCode, int resultCode, Intent data) {
        TermuxBroker broker = sBroker;
        if (broker != null) {
            broker.refreshStatus(false);
        }
    }

    static String getSelectedBackend(Context context) {
        if (context == null) return "none";
        SharedPreferences prefs = context.getApplicationContext()
            .getSharedPreferences(PREFS, Context.MODE_PRIVATE);
        String val = prefs.getString(KEY_BACKEND, "none");
        return val == null || val.isEmpty() ? "none" : val;
    }

    static boolean isConfigured(Context context) {
        if (context == null) return false;
        return context.getApplicationContext()
            .getSharedPreferences(PREFS, Context.MODE_PRIVATE)
            .getBoolean(KEY_CONFIGURED, false);
    }

    static boolean isNeverAsk(Context context) {
        if (context == null) return false;
        return context.getApplicationContext()
            .getSharedPreferences(PREFS, Context.MODE_PRIVATE)
            .getBoolean(KEY_NEVER_ASK, false);
    }

    static boolean shouldShowFirstRunSetup(Context context) {
        if (context == null) return false;
        SharedPreferences prefs = context.getApplicationContext()
            .getSharedPreferences(PREFS, Context.MODE_PRIVATE);
        return !prefs.getBoolean(KEY_CONFIGURED, false)
            && !prefs.getBoolean(KEY_NEVER_ASK, false)
            && !prefs.getBoolean(KEY_FIRST_RUN_SHOWN, false);
    }

    static void markFirstRunShown(Context context) {
        if (context == null) return;
        context.getApplicationContext()
            .getSharedPreferences(PREFS, Context.MODE_PRIVATE)
            .edit()
            .putBoolean(KEY_FIRST_RUN_SHOWN, true)
            .apply();
    }

    static void setSelectedBackend(Context context, String backend) {
        if (context == null) return;
        String normalized = backend == null || backend.isEmpty() ? "none" : backend.trim();
        context.getApplicationContext()
            .getSharedPreferences(PREFS, Context.MODE_PRIVATE)
            .edit()
            .putString(KEY_BACKEND, normalized)
            .putBoolean(KEY_CONFIGURED, true)
            .putBoolean(KEY_FIRST_RUN_SHOWN, true)
            .apply();
        TermuxBroker broker = sBroker;
        if (broker != null) broker.onBackendChanged();
    }

    static void setNeverAskFirstRun(Context context) {
        if (context == null) return;
        context.getApplicationContext()
            .getSharedPreferences(PREFS, Context.MODE_PRIVATE)
            .edit()
            .putBoolean(KEY_NEVER_ASK, true)
            .putBoolean(KEY_FIRST_RUN_SHOWN, true)
            .apply();
    }

    static boolean isBackendReady(Context context) {
        String backend = getSelectedBackend(context);
        if (backend.startsWith("proot:")) {
            String id = backend.substring("proot:".length());
            return KateProotInstaller.isInstalled(context, id);
        }
        if ("termux".equals(backend)) {
            TermuxBroker broker = sBroker;
            return broker != null && ("ready".equals(broker.status())
                || broker.status().startsWith("warning:"));
        }
        return false;
    }

    static boolean canProvideCommands(Context context) {
        if (context == null) return false;
        String backend = getSelectedBackend(context);
        if (backend.startsWith("proot:")) {
            String id = backend.substring("proot:".length());
            return KateProotInstaller.isInstalled(context, id);
        }
        if ("termux".equals(backend)) {
            try {
                if (context.checkSelfPermission("com.termux.permission.RUN_COMMAND")
                        != PackageManager.PERMISSION_GRANTED) {
                    return false;
                }
                context.getPackageManager().getPackageInfo("com.termux", 0);
                return sBroker != null && sBroker.hasAllFilesAccess();
            } catch (Throwable error) {
                return false;
            }
        }
        return false;
    }

    static void handleAction(String action) {
        if (action == null) return;
        Activity act = sActivity;
        Context ctx = act != null ? act : null;
        if (ctx == null) return;
        ensureInit(act);
        if (action.startsWith("termux")) {
            if ("termux:begin".equals(action)) {
                setSelectedBackend(ctx, "termux");
            }
            TermuxSetup.handleAction(action);
            return;
        }
        if (action.equals("backend:none")) {
            setSelectedBackend(ctx, "none");
            return;
        }
        if (action.equals("backend:termux")) {
            setSelectedBackend(ctx, "termux");
            TermuxSetup.handleAction("termux:begin");
            return;
        }
        if (action.startsWith("backend:proot:")) {
            String id = action.substring("backend:proot:".length()).trim();
            setSelectedBackend(ctx, "proot:" + id);
            return;
        }
        if (action.startsWith("proot:install:")) {
            String id = action.substring("proot:install:".length()).trim();
            if (KateProotInstaller.distro(id) != null) {
                setSelectedBackend(ctx, "proot:" + id);
                KateProotInstaller.start(ctx, id + "?opt=git,tools");
            }
            return;
        }
        if (action.startsWith("proot:reinstall:")) {
            String id = action.substring("proot:reinstall:".length()).trim();
            if (KateProotInstaller.distro(id) != null) {
                KateProotInstaller.delete(ctx, id);
                Thread delayed = new Thread(() -> {
                    try { Thread.sleep(400); } catch (InterruptedException ignored) {}
                    setSelectedBackend(ctx, "proot:" + id);
                    KateProotInstaller.start(ctx, id + "?opt=git,tools");
                }, "kate-proot-reinstall");
                delayed.setDaemon(true);
                delayed.start();
            }
            return;
        }
        if (action.startsWith("proot:delete:")) {
            String id = action.substring("proot:delete:".length()).trim();
            if (KateProotInstaller.distro(id) != null) {
                KateProotInstaller.delete(ctx, id);
                if (("proot:" + id).equals(getSelectedBackend(ctx))) {
                    setSelectedBackend(ctx, "none");
                }
            }
            return;
        }
        if (action.startsWith("proot:verify:")) {
            String id = action.substring("proot:verify:".length()).trim();
            if (KateProotInstaller.distro(id) != null && KateProotInstaller.isInstalled(ctx, id)) {
                KateProotInstaller.verifyAsync(ctx, id);
            }
            return;
        }
        if (action.equals("open:termux")) {
            KateActivity.openTermuxApp();
            return;
        }
        if (action.startsWith("open:url:")) {
            KateActivity.openExternalUrl(action.substring("open:url:".length()));
            return;
        }
        if (action.equals("never_ask")) {
            setNeverAskFirstRun(ctx);
            TermuxBroker broker = sBroker;
            if (broker != null) broker.setNeverAsk();
            return;
        }
        if (action.equals("mark_first_run_shown")) {
            markFirstRunShown(ctx);
            return;
        }
    }

    /**
     * Returns launch configuration JSON for running a command through the selected Linux backend.
     * Modes: "local" (no rewrite), "proot" (prepend bundled libproot.so), "termux" (use bundled
     * libkate_termux_exec.so shim that talks to TermuxBroker.java).
     */
    static String getCommandLaunchConfig(String cmdlineJson, String workdir) {
        try {
            Activity act = sActivity;
            if (act == null || cmdlineJson == null || cmdlineJson.isEmpty()) {
                return "{\"mode\":\"local\"}";
            }
            JSONArray parsed = new JSONArray(cmdlineJson);
            if (parsed.length() == 0) {
                return "{\"mode\":\"local\"}";
            }
            String[] cmdline = new String[parsed.length()];
            for (int i = 0; i < parsed.length(); i++) {
                cmdline[i] = parsed.optString(i, "");
            }
            Context ctx = act.getApplicationContext();
            String backend = getSelectedBackend(ctx);
            if (backend.startsWith("proot:")) {
                String id = backend.substring("proot:".length());
                if (!KateProotInstaller.isInstalled(ctx, id)) {
                    return "{\"mode\":\"local\"}";
                }
                File filesDir = ctx.getFilesDir();
                File prootRoot = new File(filesDir, "proot");
                File distroDir = new File(prootRoot, id);
                File rootfs = new File(distroDir, "rootfs");
                File libDir = new File(prootRoot, "lib");
                File tmpDir = new File(prootRoot, "tmp");
                File nativeDir = new File(ctx.getApplicationInfo().nativeLibraryDir);
                File prootBin = new File(nativeDir, "libproot.so");
                File loader = new File(nativeDir, "libproot_loader.so");
                if (!prootBin.isFile() || !loader.isFile()) {
                    return "{\"mode\":\"local\"}";
                }
                List<String> rest = new ArrayList<>();
                for (int i = 1; i < cmdline.length; i++) rest.add(cmdline[i]);
                String guestWorkdir = mapGuestWorkdir(workdir, filesDir);
                List<String> args = new ArrayList<>(KateProotInstaller.buildProotArgv(
                    ctx, rootfs, libDir, tmpDir, nativeDir, true, cmdline[0], rest));
                // Replace default --cwd=/home/kate with mapped workdir.
                for (int i = 0; i < args.size(); i++) {
                    if ("--cwd=/home/kate".equals(args.get(i))) {
                        args.set(i, "--cwd=" + guestWorkdir);
                        break;
                    }
                }
                JSONObject out = new JSONObject();
                out.put("mode", "proot");
                out.put("program", prootBin.getAbsolutePath());
                JSONArray arr = new JSONArray();
                for (String a : args) arr.put(a);
                out.put("args", arr);
                JSONObject env = new JSONObject();
                env.put("LD_LIBRARY_PATH", libDir.getAbsolutePath());
                env.put("PROOT_LOADER", loader.getAbsolutePath());
                env.put("PROOT_TMP_DIR", tmpDir.getAbsolutePath());
                env.put("PROOT_NO_SECCOMP", "1");
                out.put("env", env);
                return out.toString();
            }
            if ("termux".equals(backend)) {
                File nativeDir = new File(ctx.getApplicationInfo().nativeLibraryDir);
                File shim = new File(nativeDir, "libkate_termux_exec.so");
                if (!shim.isFile() || !canProvideCommands(ctx)) {
                    return "{\"mode\":\"local\"}";
                }
                JSONObject out = new JSONObject();
                out.put("mode", "termux");
                out.put("program", shim.getAbsolutePath());
                JSONArray arr = new JSONArray();
                for (String a : cmdline) arr.put(a == null ? "" : a);
                out.put("args", arr);
                JSONObject env = new JSONObject();
                env.put("KATE_FILES_DIR", ctx.getFilesDir().getAbsolutePath());
                env.put("KATE_PUBLIC_ROOT",
                    new File(android.os.Environment.getExternalStorageDirectory(), "Documents/KateTermux").getAbsolutePath());
                env.put("KATE_LABEL", "Kate");
                out.put("env", env);
                return out.toString();
            }
        } catch (Throwable error) {
            TermuxBroker.ALogger.w("KateLinuxBridge", "getCommandLaunchConfig failed", error);
        }
        return "{\"mode\":\"local\"}";
    }

    private static String mapGuestWorkdir(String workdir, File filesDir) {
        if (workdir == null || workdir.isEmpty()) return "/home/kate";
        String clean = workdir;
        while (clean.length() > 1 && clean.endsWith("/")) {
            clean = clean.substring(0, clean.length() - 1);
        }
        if (clean.startsWith("/storage/emulated/0") || clean.startsWith("/sdcard")
                || clean.startsWith(filesDir.getAbsolutePath())) {
            return clean;
        }
        return "/home/kate";
    }

    static String runTermuxCommandSync(String command, String workdir, int timeoutMs) {
        try {
            TermuxBroker broker = sBroker;
            if (broker == null) {
                JSONObject err = new JSONObject();
                err.put("ok", false);
                err.put("exitCode", -1);
                err.put("stdout", "");
                err.put("stderr", "Termux broker not initialized.");
                return err.toString();
            }
            return broker.runCommandSync(command, workdir, timeoutMs).toString();
        } catch (Throwable error) {
            return "{\"ok\":false,\"exitCode\":-1,\"stdout\":\"\",\"stderr\":\"" + error.toString() + "\"}";
        }
    }

    static void openTermuxShell() {
        TermuxBroker broker = sBroker;
        if (broker != null) {
            broker.launchShell();
        } else {
            KateActivity.openTermuxApp();
        }
    }

    static String statusJson() {
        try {
            Activity act = sActivity;
            Context ctx = act != null ? act.getApplicationContext() : null;
            JSONObject root = new JSONObject();
            String backend = ctx != null ? getSelectedBackend(ctx) : "none";
            root.put("backend", backend);
            root.put("configured", ctx != null && isConfigured(ctx));
            root.put("firstRun", ctx != null && shouldShowFirstRunSetup(ctx));
            root.put("neverAsk", ctx != null && isNeverAsk(ctx));
            root.put("ready", ctx != null && isBackendReady(ctx));
            root.put("canProvideCommands", ctx != null && canProvideCommands(ctx));
            root.put("abi", KateProotInstaller.deviceAbiLabel());
            root.put("defaultWorkspace", KateActivity.getDefaultWorkspaceDir());

            TermuxBroker broker = sBroker;
            JSONObject termuxBroker = new JSONObject();
            termuxBroker.put("status", broker != null ? broker.status() : "uninitialized");
            termuxBroker.put("allowExternalOk", broker != null && broker.isAllowExternalOk());
            termuxBroker.put("hasAllFilesAccess", broker != null && broker.hasAllFilesAccess());
            termuxBroker.put("publicRoot", broker != null ? broker.publicRoot().getAbsolutePath() : "");
            root.put("termuxBroker", termuxBroker);

            JSONObject termuxSnap = TermuxSetup.snapshot();
            if (termuxSnap == null) {
                termuxSnap = new JSONObject();
                termuxSnap.put("installed", false);
                termuxSnap.put("permission", false);
                termuxSnap.put("external", false);
                termuxSnap.put("allFiles", broker != null && broker.hasAllFilesAccess());
                termuxSnap.put("termuxStorage", false);
                termuxSnap.put("complete", false);
                termuxSnap.put("phase", "idle");
                termuxSnap.put("detail", "Open setup dialog to inspect Termux status.");
                termuxSnap.put("setupCommand", TermuxSetup.SETUP_COMMAND);
            }
            root.put("termux", termuxSnap);

            JSONObject proot = new JSONObject();
            proot.put("running", KateProotInstaller.running);
            proot.put("succeeded", KateProotInstaller.succeeded);
            proot.put("failed", KateProotInstaller.failed);
            proot.put("progress", KateProotInstaller.progress);
            proot.put("indeterminate", KateProotInstaller.indeterminate);
            proot.put("activeDistro", KateProotInstaller.activeDistro == null ? "" : KateProotInstaller.activeDistro);
            proot.put("phase", KateProotInstaller.phase == null ? "" : KateProotInstaller.phase);
            proot.put("error", KateProotInstaller.error == null ? "" : KateProotInstaller.error);
            proot.put("bytesRead", KateProotInstaller.bytesRead);
            proot.put("bytesTotal", KateProotInstaller.bytesTotal);
            String log = KateProotInstaller.logTail();
            if (log.length() > 6000) log = log.substring(log.length() - 6000);
            proot.put("log", log);

            JSONObject installedMap = new JSONObject();
            JSONArray distros = new JSONArray();
            if (ctx != null) {
                for (KateProotInstaller.Distro distro : KateProotInstaller.DISTROS) {
                    boolean installed = KateProotInstaller.isInstalled(ctx, distro.id);
                    installedMap.put(distro.id, installed);
                    JSONObject item = new JSONObject();
                    item.put("id", distro.id);
                    item.put("name", distro.name);
                    item.put("badge", distro.badge);
                    item.put("tagline", distro.tagline);
                    item.put("description", distro.description);
                    item.put("sizeLabel", distro.sizeLabel);
                    item.put("accent", distro.accent & 0xFFFFFF);
                    item.put("installed", installed);
                    item.put("url", distro.urlForDevice());
                    item.put("sha256", distro.sha256ForDevice());
                    item.put("sizeBytes", distro.sizeForDevice());
                    distros.put(item);
                }
            }
            proot.put("installed", installedMap);
            root.put("proot", proot);
            root.put("distros", distros);
            return root.toString();
        } catch (Throwable error) {
            return "{}";
        }
    }
}
