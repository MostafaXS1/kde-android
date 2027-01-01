package com.anything.kate;

import android.content.Context;
import android.os.Build;

import java.io.BufferedInputStream;
import java.io.BufferedReader;
import java.io.File;
import java.io.FileInputStream;
import java.io.FileOutputStream;
import java.io.IOException;
import java.io.InputStream;
import java.io.InputStreamReader;
import java.io.OutputStream;
import java.net.HttpURLConnection;
import java.net.URL;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.security.MessageDigest;
import java.util.ArrayList;
import java.util.Arrays;
import java.util.Collections;
import java.util.LinkedHashSet;
import java.util.List;
import java.util.Locale;
import java.util.Map;
import java.util.Set;

/**
 * Downloads and installs a self-contained proot Linux container inside Kate's app-private
 * storage, modeled on rscode's RSCodeProotInstaller. The proot executable, its loader,
 * libtalloc, libandroid-shmem, xz and liblzma are packaged as APK native libraries for
 * both arm64-v8a and x86_64; pinned proot-distro rootfs archives are verified against
 * SHA-256 digests before pure-Java tar extraction.
 */
final class KateProotInstaller {
    interface LineSink {
        void onLine(String line);
    }

    static final class Distro {
        final String id;
        final String name;
        final String badge;
        final String tagline;
        final String description;
        final String sizeLabel;
        final int accent;
        final String arm64Url;
        final long arm64Size;
        final String arm64Sha256;
        final String x64Url;
        final long x64Size;
        final String x64Sha256;

        Distro(String id, String name, String badge, String tagline, String description,
               String sizeLabel, int accent,
               String arm64Url, long arm64Size, String arm64Sha256,
               String x64Url, long x64Size, String x64Sha256) {
            this.id = id;
            this.name = name;
            this.badge = badge;
            this.tagline = tagline;
            this.description = description;
            this.sizeLabel = sizeLabel;
            this.accent = accent;
            this.arm64Url = arm64Url;
            this.arm64Size = arm64Size;
            this.arm64Sha256 = arm64Sha256;
            this.x64Url = x64Url;
            this.x64Size = x64Size;
            this.x64Sha256 = x64Sha256;
        }

        String urlForDevice() {
            return deviceIsArm64() ? arm64Url : x64Url;
        }

        long sizeForDevice() {
            return deviceIsArm64() ? arm64Size : x64Size;
        }

        String sha256ForDevice() {
            return deviceIsArm64() ? arm64Sha256 : x64Sha256;
        }
    }

    static final Distro[] DISTROS = {
        new Distro(
            "debian", "Debian Trixie", "D",
            "Stable • apt • 35 MB base",
            "Rock-solid and familiar. Great default for development tools, git, and LSP servers.",
            "~35 MB",
            0xFFA80030,
            "https://github.com/termux/proot-distro/releases/download/v4.29.0/debian-trixie-aarch64-pd-v4.29.0.tar.xz",
            35409704L,
            "3834a11cbc6496935760bdc20cca7e2c25724d0cd8f5e4926da8fd5ca1857918",
            "https://github.com/termux/proot-distro/releases/download/v4.29.0/debian-trixie-x86_64-pd-v4.29.0.tar.xz",
            36728936L,
            "4b8f33b80a10d734ff935e5934588572f860c0c38a68bf91db59af0580370716"
        ),
        new Distro(
            "ubuntu", "Ubuntu Questing", "U",
            "Popular • apt • 58 MB base",
            "Widely used Debian-based distribution with broad package availability.",
            "~58 MB",
            0xFFE95420,
            "https://github.com/termux/proot-distro/releases/download/v4.30.1/ubuntu-questing-aarch64-pd-v4.30.1.tar.xz",
            57831960L,
            "5ab35b90cd9a9f180656261ba400a135c4c01c2da4b74522118342f985c2d328",
            "https://github.com/termux/proot-distro/releases/download/v4.30.1/ubuntu-questing-x86_64-pd-v4.30.1.tar.xz",
            61007228L,
            "74f7c8492a2f3e720d5aa89de6572cbb90b14c4b21dee87ab33416b6fb1088c3"
        ),
        new Distro(
            "alpine", "Alpine Linux", "A",
            "Tiny & fast • apk • 3 MB base",
            "Minimal musl-based container that downloads quickly and stays light.",
            "~3 MB",
            0xFF0F6FA8,
            "https://github.com/termux/proot-distro/releases/download/v4.30.1/alpine-aarch64-pd-v4.30.1.tar.xz",
            3439136L,
            "bb23e51cd5b5ae56bf946a34992876902de1bb2ecc0f639d59c702c6371adc62",
            "https://github.com/termux/proot-distro/releases/download/v4.30.1/alpine-x86_64-pd-v4.30.1.tar.xz",
            3242432L,
            "0890920f83becc1c3529ca53fc71d7516a01d3de4139fbe936c8c60c6c32f8d1"
        ),
        new Distro(
            "fedora", "Fedora", "F",
            "Modern • dnf • 32 MB base",
            "Fresh RPM-based packages and recent toolchains for modern workflows.",
            "~32 MB",
            0xFF3C6EB4,
            "https://github.com/termux/proot-distro/releases/download/v4.27.0/fedora-aarch64-pd-v4.27.0.tar.xz",
            31725664L,
            "55409069cbe314cb8e42f9509a89eb865b81a2010be88aa1ead27db29dbf03ee",
            "https://github.com/termux/proot-distro/releases/download/v4.27.0/fedora-x86_64-pd-v4.27.0.tar.xz",
            34716188L,
            "84389fcbf6a1aea6ab52a1b3909bfd84293b58937afacd6150164757558ad2b3"
        ),
        new Distro(
            "arch", "Arch Linux", "A",
            "Rolling release • pacman • 164 MB base",
            "Cutting-edge rolling packages with the latest versions of compilers and tools.",
            "~164 MB",
            0xFF1793D1,
            "https://github.com/termux/proot-distro/releases/download/v4.34.2/archlinux-aarch64-pd-v4.34.2.tar.xz",
            163892644L,
            "dabc2382ddcb725969cf7b9e2f3b102ec862ea6e0294198a30c71e9a4b837f81",
            "https://github.com/termux/proot-distro/releases/download/v4.34.2/archlinux-x86_64-pd-v4.34.2.tar.xz",
            316531992L,
            "5829c102ff1789d0e026ede65685221433e0b5c18002e70471a52b752c761be2"
        )
    };

    static final Object LOCK = new Object();
    static final StringBuilder LOG = new StringBuilder();

    static volatile boolean running;
    static volatile boolean succeeded;
    static volatile boolean failed;
    static volatile int progress;
    static volatile boolean indeterminate;
    static volatile String activeDistro = "";
    static volatile String phase = "";
    static volatile String error = null;
    static volatile long bytesRead = 0;
    static volatile long bytesTotal = 0;
    static volatile String lastLine = "";

    private static final int MAX_LOG_CHARS = 24000;
    private static final String EMERGE_PROOT_FEATURES =
        "-sandbox -usersandbox -ipc-sandbox -network-sandbox -pid-sandbox -mount-sandbox";
    private static final String READY_MARKER = ".kate-ready";
    private static final String READY_MARKER_VERSION = "kate-user-v1";

    private static final String SETUP_USER_SCRIPT =
        "set -e; " +
        "if ! id -u kate >/dev/null 2>&1; then " +
          "if ! grep -q ':1000:' /etc/group 2>/dev/null; then " +
            "if command -v groupadd >/dev/null 2>&1; then groupadd -g 1000 kate; else addgroup -g 1000 kate; fi; " +
          "fi; " +
          "if command -v useradd >/dev/null 2>&1; then " +
            "useradd -m -u 1000 -g 1000 -s /bin/bash kate 2>/dev/null || useradd -m -u 1000 -s /bin/bash kate; " +
          "else " +
            "adduser -D -u 1000 -s /bin/bash kate; " +
          "fi; " +
        "fi; " +
        "mkdir -p /home/kate; chown -R 1000:1000 /home/kate 2>/dev/null || true; " +
        "mkdir -p /etc/sudoers.d; " +
        "printf 'kate ALL=(ALL:ALL) NOPASSWD: ALL\\n' > /etc/sudoers.d/kate; " +
        "chmod 0440 /etc/sudoers.d/kate; chown root:root /etc/sudoers.d/kate 2>/dev/null || true; " +
        "if [ -f /etc/sudoers ]; then " +
          "grep -Eq '^[@#]includedir[[:space:]]+/etc/sudoers.d' /etc/sudoers || printf '\\n@includedir /etc/sudoers.d\\n' >> /etc/sudoers; " +
          "chmod 0440 /etc/sudoers; " +
        "fi; " +
        "SUDO_BIN=$(command -v sudo 2>/dev/null || true); " +
        "if [ -n \"$SUDO_BIN\" ]; then chown root:root \"$SUDO_BIN\" 2>/dev/null || true; chmod 4755 \"$SUDO_BIN\"; fi; " +
        "chown root:root /etc/sudo.conf 2>/dev/null || true; " +
        "passwd -d kate >/dev/null 2>&1 || true; " +
        "id kate";

    private KateProotInstaller() {}

    static boolean deviceIsArm64() {
        for (String abi : Build.SUPPORTED_ABIS) {
            if ("arm64-v8a".equals(abi)) return true;
        }
        return false;
    }

    static String deviceAbiLabel() {
        return deviceIsArm64() ? "arm64-v8a" : "x86_64";
    }

    static Distro distro(String id) {
        if (id == null) return null;
        for (Distro distro : DISTROS) {
            if (distro.id.equals(id)) return distro;
        }
        return null;
    }

    static File prootRoot(Context context) {
        return new File(context.getFilesDir(), "proot");
    }

    static File distroDir(Context context, String id) {
        return new File(prootRoot(context), id);
    }

    static File rootfsDir(Context context, String id) {
        return new File(distroDir(context, id), "rootfs");
    }

    static boolean isInstalled(Context context, String id) {
        if (distro(id) == null) return false;
        File dir = distroDir(context, id);
        File rootfs = rootfsDir(context, id);
        File marker = new File(dir, READY_MARKER);
        if (!marker.isFile() || !rootfs.isDirectory() || !new File(rootfs, "usr").isDirectory()
                || !new File(rootfs, "bin").isDirectory() || !new File(rootfs, "home/kate").isDirectory()) {
            return false;
        }
        try {
            String text = new String(Files.readAllBytes(marker.toPath()), StandardCharsets.UTF_8);
            return text.startsWith(READY_MARKER_VERSION + "\n");
        } catch (IOException error) {
            return false;
        }
    }

    static void resetState(String id) {
        synchronized (LOCK) {
            LOG.setLength(0);
        }
        activeDistro = id == null ? "" : id;
        running = false;
        succeeded = false;
        failed = false;
        progress = 0;
        indeterminate = false;
        phase = "";
        error = null;
        bytesRead = 0;
        bytesTotal = 0;
        lastLine = "";
    }

    static void start(Context context, String spec) {
        final String id = parseDistroId(spec);
        final Set<String> options = parseInstallOptions(spec);
        final Distro distro = distro(id);
        if (distro == null) return;
        synchronized (LOCK) {
            if (running) return;
            resetState(id);
            running = true;
        }
        final Context app = context.getApplicationContext();
        Thread thread = new Thread(() -> install(app, distro, options), "kate-proot-setup");
        thread.setDaemon(true);
        thread.start();
    }

    static void verifyAsync(Context context, String id) {
        final Distro distro = distro(id);
        if (distro == null) return;
        synchronized (LOCK) {
            if (running) return;
            resetState(id);
            running = true;
        }
        final Context app = context.getApplicationContext();
        Thread thread = new Thread(() -> {
            try {
                File filesDir = app.getFilesDir();
                File nativeDir = new File(app.getApplicationInfo().nativeLibraryDir);
                File prootRoot = new File(filesDir, "proot");
                File libDir = new File(prootRoot, "lib");
                File tmpDir = new File(prootRoot, "tmp");
                File rootfs = new File(new File(prootRoot, distro.id), "rootfs");
                phase = "Verifying " + distro.name + "...";
                appendLog("$ id -un && sudo -n id -un && git --version");
                int rc = runProot(app, rootfs, libDir, tmpDir, nativeDir, true, "/bin/sh",
                    new String[]{"-c", buildVerifyCommand()}, KateProotInstaller::appendLog);
                if (rc == 0) {
                    progress = 100;
                    phase = "Verified";
                    appendLog("Verification succeeded.");
                    succeeded = true;
                } else {
                    error = "Verification failed (exit " + rc + ")";
                    phase = "Verify failed";
                    appendLog("ERROR: " + error);
                    failed = true;
                }
            } catch (Throwable caught) {
                error = String.valueOf(caught.getMessage());
                appendLog("ERROR: " + error);
                failed = true;
            } finally {
                running = false;
            }
        }, "kate-proot-verify");
        thread.setDaemon(true);
        thread.start();
    }

    static void delete(Context context, String id) {
        final Distro distro = distro(id);
        if (distro == null) return;
        Thread thread = new Thread(() -> {
            try {
                deleteTree(distroDir(context.getApplicationContext(), distro.id));
                appendLog("Deleted " + distro.name + " container.");
            } catch (Throwable error) {
                appendLog("ERROR deleting " + distro.id + ": " + error);
            }
        }, "kate-proot-delete");
        thread.setDaemon(true);
        thread.start();
    }

    private static String parseDistroId(String spec) {
        if (spec == null) return "";
        int q = spec.indexOf('?');
        return (q >= 0 ? spec.substring(0, q) : spec).trim();
    }

    private static Set<String> parseInstallOptions(String spec) {
        Set<String> opts = new LinkedHashSet<>();
        if (spec == null) return opts;
        int q = spec.indexOf("?opt=");
        if (q < 0) {
            opts.add("git");
            opts.add("tools");
            return opts;
        }
        String raw = spec.substring(q + 5);
        for (String item : raw.split(",")) {
            String trimmed = item.trim().toLowerCase(Locale.US);
            if (!trimmed.isEmpty()) opts.add(trimmed);
        }
        return opts;
    }

    private static String buildInstallCommand(Distro distro, Set<String> opts) {
        List<String> pkgs = new ArrayList<>();
        if ("debian".equals(distro.id) || "ubuntu".equals(distro.id)) {
            Collections.addAll(pkgs, "curl", "ca-certificates", "git", "sudo", "passwd", "less", "ripgrep", "xz-utils");
            if (opts.contains("python")) Collections.addAll(pkgs, "python3", "python3-pip", "python3-venv");
            if (opts.contains("node")) Collections.addAll(pkgs, "nodejs", "npm");
            return "set -e; export DEBIAN_FRONTEND=noninteractive; apt-get update -qq; apt-get install -y -qq --no-install-recommends "
                + String.join(" ", pkgs) + "; apt-get clean; rm -rf /var/lib/apt/lists/*";
        }
        if ("fedora".equals(distro.id)) {
            Collections.addAll(pkgs, "curl", "ca-certificates", "git", "sudo", "shadow-utils", "less", "ripgrep", "xz");
            if (opts.contains("python")) Collections.addAll(pkgs, "python3", "python3-pip");
            if (opts.contains("node")) Collections.addAll(pkgs, "nodejs", "npm");
            return "set -e; dnf -y --setopt=install_weak_deps=False install "
                + String.join(" ", pkgs) + "; dnf clean all";
        }
        if ("alpine".equals(distro.id)) {
            Collections.addAll(pkgs, "curl", "ca-certificates", "git", "bash", "sudo", "shadow", "gcompat", "less", "ripgrep", "xz");
            if (opts.contains("python")) Collections.addAll(pkgs, "python3", "py3-pip");
            if (opts.contains("node")) Collections.addAll(pkgs, "nodejs", "npm");
            return "set -e; apk update; apk add --no-cache " + String.join(" ", pkgs);
        }
        if ("arch".equals(distro.id)) {
            Collections.addAll(pkgs, "curl", "ca-certificates", "git", "sudo", "shadow", "less", "ripgrep", "xz");
            if (opts.contains("python")) Collections.addAll(pkgs, "python", "python-pip");
            if (opts.contains("node")) Collections.addAll(pkgs, "nodejs", "npm");
            return "set -e; pacman-key --init; pacman-key --populate archlinux || true; pacman-key --populate archlinuxarm || true; pacman -Sy --noconfirm --needed "
                + String.join(" ", pkgs) + "; rm -rf /var/cache/pacman/pkg/*";
        }
        return "set -e; echo Unsupported distro";
    }

    private static String buildVerifyCommand() {
        return "set -e; test \"$(id -un)\" = kate; test \"$(sudo -n id -un)\" = root; git --version";
    }

    static void appendLog(String line) {
        if (line == null) return;
        synchronized (LOCK) {
            LOG.append(line).append('\n');
            if (LOG.length() > MAX_LOG_CHARS) {
                LOG.delete(0, LOG.length() - MAX_LOG_CHARS);
            }
        }
        lastLine = line;
    }

    static String logTail() {
        synchronized (LOCK) {
            return LOG.toString();
        }
    }

    static String formatBytes(long bytes) {
        if (bytes < 1024) return bytes + " B";
        if (bytes < 1024 * 1024) return String.format(Locale.US, "%.1f KB", bytes / 1024.0);
        return String.format(Locale.US, "%.1f MB", bytes / (1024.0 * 1024.0));
    }

    private static void install(Context context, Distro distro, Set<String> options) {
        try {
            File filesDir = context.getFilesDir();
            File nativeDir = new File(context.getApplicationInfo().nativeLibraryDir);
            File prootRoot = new File(filesDir, "proot");
            File libDir = new File(prootRoot, "lib");
            File tmpDir = new File(prootRoot, "tmp");
            File distroDir = new File(prootRoot, distro.id);
            File rootfs = new File(distroDir, "rootfs");
            File archive = new File(distroDir, "rootfs.tar.xz");
            File resolv = new File(prootRoot, "resolv.conf");
            File readyMarker = new File(distroDir, READY_MARKER);

            boolean baseReady = isInstalled(context, distro.id);
            final Set<String> effectiveOpts = new LinkedHashSet<>(options);
            if (baseReady) {
                appendLog("Existing " + distro.name + " container found.");
                progress = 100;
                phase = "Ready";
                succeeded = true;
                running = false;
                return;
            }

            indeterminate = false;
            progress = 2;
            phase = "Preparing proot runtime (" + deviceAbiLabel() + ")...";
            ensureDir(libDir);
            ensureDir(tmpDir);
            ensureDir(distroDir);
            requireFile(new File(nativeDir, "libproot.so"), "proot executable");
            requireFile(new File(nativeDir, "libproot_loader.so"), "proot loader");
            requireFile(new File(nativeDir, "libxz.so"), "xz executable");
            copyExecutableLib(nativeDir, "libproot_talloc.so", new File(libDir, "libtalloc.so.2"));
            copyExecutableLib(nativeDir, "libproot_shmem.so", new File(libDir, "libandroid-shmem.so"));
            copyExecutableLib(nativeDir, "libproot_lzma.so", new File(libDir, "liblzma.so.5"));
            if (!resolv.isFile()) {
                writeText(resolv, "nameserver 1.1.1.1\nnameserver 8.8.8.8\n");
            }
            appendLog("Runtime ready (" + libDir.getAbsolutePath() + ", abi=" + deviceAbiLabel() + ")");

            if (!baseReady) {
                progress = 5;
                phase = "Downloading " + distro.name + " base image...";
                String expectedSha = distro.sha256ForDevice();
                long expectedSize = distro.sizeForDevice();
                boolean haveArchive = archive.isFile() && archive.length() > 0
                        && expectedSha.equalsIgnoreCase(sha256File(archive));
                if (!haveArchive) {
                    deleteTree(archive);
                    download(distro, archive);
                } else {
                    appendLog("Using verified cached base image.");
                }
                bytesTotal = archive.length();
                bytesRead = bytesTotal;
                appendLog("Downloaded " + formatBytes(bytesTotal) + " (SHA-256 verified)");

                progress = 54;
                indeterminate = true;
                phase = "Extracting " + distro.name + " files...";
                appendLog("Extracting base image...");
                deleteTree(rootfs);
                ensureDir(rootfs);
                extractXz(context, distro, archive, rootfs, libDir, nativeDir, tmpDir);
                appendLog("Extracted base image (" + rootfs.getAbsolutePath() + ")");
                deleteTree(archive);
            }
            ensureDir(new File(rootfs, "proc"));
            ensureDir(new File(rootfs, "sys"));
            ensureDir(new File(rootfs, "tmp"));
            ensureDir(new File(rootfs, "root"));
            try {
                copyFile(resolv, new File(rootfs, "etc/resolv.conf"));
            } catch (IOException ignored) {
            }
            indeterminate = false;
            progress = 58;

            String installCommand = buildInstallCommand(distro, effectiveOpts);
            phase = "Installing container tools (git, curl, sudo)...";
            appendLog("Installing packages in " + distro.name + "...");
            final int[] lineCounter = {0};
            int rc = runProot(context, rootfs, libDir, tmpDir, nativeDir, "/bin/sh",
                new String[]{"-c", installCommand}, line -> {
                    appendLog(line);
                    int count = ++lineCounter[0];
                    if (count % 4 == 0) {
                        int next = Math.min(92, progress + 1);
                        if (next > progress) progress = next;
                    }
                    if (!line.trim().isEmpty()) phase = "Installing packages • " + trimForPhase(line);
                });
            if (rc != 0) {
                throw new IOException("Package installation failed (exit " + rc + "). " + lastMeaningfulLog());
            }
            appendLog("Selected packages installed.");
            ensurePackageWrappers(distroDir, rootfs);

            progress = 93;
            indeterminate = true;
            phase = "Configuring kate user...";
            appendLog("Configuring default user kate...");
            int setupUser = runProot(context, rootfs, libDir, tmpDir, nativeDir, "/bin/sh",
                new String[]{"-c", SETUP_USER_SCRIPT}, KateProotInstaller::appendLog);
            if (setupUser != 0) {
                throw new IOException("Could not configure kate user (exit " + setupUser + "). " + lastMeaningfulLog());
            }
            appendLog("Default user kate created with passwordless sudo.");

            progress = 95;
            phase = "Verifying environment...";
            List<String> versions = new ArrayList<>();
            int check = runProot(context, rootfs, libDir, tmpDir, nativeDir, true, "/bin/sh",
                new String[]{"-c", buildVerifyCommand()}, line -> {
                    appendLog(line);
                    if (!line.trim().isEmpty()) versions.add(line.trim());
                });
            if (check != 0) {
                throw new IOException("Environment check failed (exit " + check + "). " + lastMeaningfulLog());
            }
            writeText(readyMarker, READY_MARKER_VERSION + "\n" + distro.id + "\n"
                + System.currentTimeMillis() + "\nabi=" + deviceAbiLabel() + "\n");
            appendLog("Installed: " + (versions.isEmpty() ? "ok" : String.join(" | ", versions)));
            indeterminate = false;
            progress = 100;
            phase = "Ready";
            succeeded = true;
        } catch (Throwable caught) {
            String message = caught.getMessage();
            if (message == null || message.trim().isEmpty()) message = caught.getClass().getSimpleName();
            appendLog("ERROR: " + message);
            error = message;
            failed = true;
        } finally {
            indeterminate = false;
            running = false;
        }
    }

    private static void ensurePackageWrappers(File distroDir, File rootfs) {
        if (distroDir == null || rootfs == null || !rootfs.isDirectory()) return;
        File localBin = new File(rootfs, "usr/local/bin");
        try {
            ensureDir(localBin);
        } catch (IOException ignored) {
            return;
        }
        ensurePackageWrapper(localBin, rootfs, "apt", "/usr/bin/apt");
        ensurePackageWrapper(localBin, rootfs, "apt-get", "/usr/bin/apt-get");
        ensurePackageWrapper(localBin, rootfs, "dpkg", "/usr/bin/dpkg");
        ensurePackageWrapper(localBin, rootfs, "dnf", "/usr/bin/dnf");
        ensurePackageWrapper(localBin, rootfs, "dnf5", "/usr/bin/dnf5");
        ensurePackageWrapper(localBin, rootfs, "rpm", "/usr/bin/rpm");
        ensurePackageWrapper(localBin, rootfs, "pacman", "/usr/bin/pacman");
        ensurePackageWrapper(localBin, rootfs, "apk", "/sbin/apk");
        ensurePackageWrapper(localBin, rootfs, "apk", "/usr/bin/apk");
    }

    private static void ensurePackageWrapper(File localBin, File rootfs, String name, String guestBinary) {
        File real = new File(rootfs, guestBinary.replaceFirst("^/+", ""));
        if (!real.exists()) return;
        String script = "#!/bin/sh\n"
            + "# Kate PRoot package manager wrapper: use passwordless sudo when not root.\n"
            + "if [ \"$(id -u)\" -eq 0 ]; then\n"
            + "  exec " + guestBinary + " \"$@\"\n"
            + "fi\n"
            + "exec /usr/bin/sudo -n " + guestBinary + " \"$@\"\n";
        File wrapper = new File(localBin, name);
        try {
            writeText(wrapper, script);
            wrapper.setReadable(true, false);
            wrapper.setWritable(true, true);
            wrapper.setExecutable(true, false);
        } catch (Throwable ignored) {
        }
    }

    private static String trimForPhase(String line) {
        String clean = line.replace('\r', ' ').trim();
        if (clean.length() > 72) clean = clean.substring(0, 71) + "…";
        return clean;
    }

    private static String lastMeaningfulLog() {
        String[] lines = logTail().split("\\r?\\n");
        for (int i = lines.length - 1; i >= 0; i--) {
            String line = lines[i].trim();
            if (!line.isEmpty() && !line.startsWith("ERROR:")) {
                if (line.length() > 180) line = line.substring(line.length() - 180);
                return line;
            }
        }
        return "";
    }

    private static void download(Distro distro, File destination) throws Exception {
        bytesRead = 0;
        bytesTotal = distro.sizeForDevice();
        String urlStr = distro.urlForDevice();
        appendLog("GET " + urlStr);
        URL current = new URL(urlStr);
        HttpURLConnection connection = null;
        for (int redirect = 0; redirect <= 8; redirect++) {
            connection = (HttpURLConnection) current.openConnection();
            connection.setInstanceFollowRedirects(false);
            connection.setConnectTimeout(30_000);
            connection.setReadTimeout(90_000);
            connection.setUseCaches(false);
            connection.setRequestProperty("User-Agent", "Kate-Android/1.0");
            connection.setRequestProperty("Accept", "*/*");
            int status = connection.getResponseCode();
            if (status == 301 || status == 302 || status == 303 || status == 307 || status == 308) {
                String location = connection.getHeaderField("Location");
                connection.disconnect();
                if (location == null || location.isEmpty()) throw new IOException("Download redirect without a location");
                URL next = new URL(current, location);
                if (!"https".equalsIgnoreCase(next.getProtocol())) {
                    throw new IOException("Refusing insecure redirect to " + next);
                }
                if (redirect == 8) throw new IOException("Too many download redirects");
                current = next;
                continue;
            }
            if (status != 200) {
                connection.disconnect();
                throw new IOException("Download failed: HTTP " + status);
            }
            long length = connection.getContentLengthLong();
            if (length > 0) bytesTotal = length;
            MessageDigest digest = MessageDigest.getInstance("SHA-256");
            long total = 0;
            byte[] buffer = new byte[128 * 1024];
            long lastUi = 0;
            try (InputStream input = new BufferedInputStream(connection.getInputStream(), 256 * 1024);
                 OutputStream output = new FileOutputStream(destination)) {
                int read;
                while ((read = input.read(buffer)) > 0) {
                    output.write(buffer, 0, read);
                    digest.update(buffer, 0, read);
                    total += read;
                    bytesRead = total;
                    long now = System.currentTimeMillis();
                    if (now - lastUi > 120) {
                        lastUi = now;
                        long denominator = bytesTotal > 0 ? bytesTotal : distro.sizeForDevice();
                        int next = denominator > 0 ? 5 + (int) Math.min(28, (27.0 * total) / denominator) : 20;
                        if (next > progress) progress = next;
                        phase = "Downloading " + distro.name + " base image… " + formatBytes(total) + " / " + formatBytes(denominator);
                    }
                }
            } finally {
                connection.disconnect();
            }
            String actual = hex(digest.digest());
            if (!actual.equalsIgnoreCase(distro.sha256ForDevice())) {
                deleteTree(destination);
                throw new IOException("Downloaded image checksum did not match");
            }
            bytesRead = total;
            bytesTotal = total;
            progress = 35;
            return;
        }
        throw new IOException("Download failed");
    }

    private static void extractXz(Context context, Distro distro, File archive, File rootfs,
                                  File libDir, File nativeDir, File tmpDir) throws Exception {
        File xz = new File(nativeDir, "libxz.so");
        ProcessBuilder builder = new ProcessBuilder(xz.getAbsolutePath(), "-dc", archive.getAbsolutePath());
        Map<String, String> env = builder.environment();
        env.put("LD_LIBRARY_PATH", libDir.getAbsolutePath() + pathSuffix(env.get("LD_LIBRARY_PATH")));
        builder.redirectErrorStream(false);
        Process process = builder.start();
        StringBuilder errors = new StringBuilder();
        Thread errorThread = new Thread(() -> {
            try (BufferedReader reader = new BufferedReader(new InputStreamReader(process.getErrorStream(), StandardCharsets.UTF_8))) {
                String line;
                while ((line = reader.readLine()) != null) {
                    if (errors.length() < 4000) errors.append(line).append('\n');
                }
            } catch (IOException ignored) {
            }
        }, "kate-xz-stderr");
        errorThread.setDaemon(true);
        errorThread.start();
        try {
            KateTarExtractor.extract(process.getInputStream(), rootfs, bytes -> bytesRead = bytes, true);
            int rc = process.waitFor();
            errorThread.join(1000);
            if (rc != 0) {
                String detail = errors.toString().trim();
                throw new IOException("Could not extract " + distro.name + " image (xz exit " + rc + ")" + (detail.isEmpty() ? "" : ": " + detail));
            }
        } catch (IOException | RuntimeException error) {
            process.destroyForcibly();
            throw error;
        }
    }

    private static int runProot(Context context, File rootfs, File libDir, File tmpDir, File nativeDir,
                                String command, String[] args, LineSink sink) throws Exception {
        return runProot(context, rootfs, libDir, tmpDir, nativeDir, false, command, args, sink);
    }

    private static int runProot(Context context, File rootfs, File libDir, File tmpDir, File nativeDir,
                                boolean asKate, String command, String[] args, LineSink sink) throws Exception {
        List<String> cmd = buildProotArgv(context, rootfs, libDir, tmpDir, nativeDir, asKate, command, args);
        ProcessBuilder builder = new ProcessBuilder(cmd);
        Map<String, String> env = builder.environment();
        env.put("LD_LIBRARY_PATH", libDir.getAbsolutePath() + pathSuffix(env.get("LD_LIBRARY_PATH")));
        env.put("PROOT_LOADER", new File(nativeDir, "libproot_loader.so").getAbsolutePath());
        env.put("PROOT_TMP_DIR", tmpDir.getAbsolutePath());
        env.put("PROOT_NO_SECCOMP", "1");
        builder.redirectErrorStream(true);
        Process process = builder.start();
        try (BufferedReader reader = new BufferedReader(new InputStreamReader(process.getInputStream(), StandardCharsets.UTF_8), 64 * 1024)) {
            String line;
            while ((line = reader.readLine()) != null) {
                if (sink != null) sink.onLine(line);
            }
        }
        return process.waitFor();
    }

    /**
     * Builds the complete proot argv for running a command inside an installed distro.
     * Used both internally by installation and by KateLinuxBridge to launch git/LSP/tools.
     */
    static List<String> buildProotArgv(Context context, File rootfs, File libDir, File tmpDir, File nativeDir,
                                       boolean asKate, String command, List<String> commandArgs) {
        File filesDir = context.getFilesDir();
        File prootRoot = new File(filesDir, "proot");
        File resolv = new File(prootRoot, "resolv.conf");
        List<String> cmd = new ArrayList<>();
        cmd.add(new File(nativeDir, "libproot.so").getAbsolutePath());
        cmd.add("-L");
        cmd.add("--kernel-release=6.2.1-PRoot-Distro");
        cmd.add("--link2symlink");
        cmd.add("--kill-on-exit");
        cmd.add("--sysvipc");
        cmd.add("--rootfs=" + rootfs.getAbsolutePath());
        cmd.add(asKate ? "--change-id=1000:1000" : "--root-id");
        cmd.add("--cwd=" + (asKate ? "/home/kate" : "/root"));
        cmd.add("--bind=/dev");
        cmd.add("--bind=/dev/urandom:/dev/random");
        cmd.add("--bind=/proc");
        cmd.add("--bind=/proc/self/fd:/dev/fd");
        cmd.add("--bind=/proc/self/fd/0:/dev/stdin");
        cmd.add("--bind=/proc/self/fd/1:/dev/stdout");
        cmd.add("--bind=/proc/self/fd/2:/dev/stderr");
        cmd.add("--bind=/sys");
        if (resolv.isFile()) cmd.add("--bind=" + resolv.getAbsolutePath() + ":/etc/resolv.conf");
        File storage = new File("/storage/emulated/0");
        if (storage.isDirectory()) {
            cmd.add("--bind=/storage/emulated/0:/storage/emulated/0");
            cmd.add("--bind=/storage/emulated/0:/sdcard");
        }
        cmd.add("--bind=" + filesDir.getAbsolutePath() + ":" + filesDir.getAbsolutePath());
        if (new File("/data/data/" + context.getPackageName()).isDirectory()) {
            String legacyPath = "/data/data/" + context.getPackageName();
            if (!legacyPath.equals(filesDir.getAbsolutePath())) {
                cmd.add("--bind=" + legacyPath + ":" + legacyPath);
            }
        }
        cmd.add("/usr/bin/env");
        cmd.add("-i");
        cmd.add("HOME=" + (asKate ? "/home/kate" : "/root"));
        cmd.add("USER=" + (asKate ? "kate" : "root"));
        cmd.add("LOGNAME=" + (asKate ? "kate" : "root"));
        cmd.add("SHELL=/bin/bash");
        cmd.add("LANG=C.UTF-8");
        cmd.add("TERM=xterm-256color");
        cmd.add("TMPDIR=/tmp");
        cmd.add("PATH=/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin");
        cmd.add("GIT_CONFIG_COUNT=2");
        cmd.add("GIT_CONFIG_KEY_0=safe.directory");
        cmd.add("GIT_CONFIG_VALUE_0=*");
        cmd.add("GIT_CONFIG_KEY_1=core.filemode");
        cmd.add("GIT_CONFIG_VALUE_1=false");
        cmd.add(command);
        if (commandArgs != null) cmd.addAll(commandArgs);
        return cmd;
    }

    private static List<String> buildProotArgv(Context context, File rootfs, File libDir, File tmpDir, File nativeDir,
                                               boolean asKate, String command, String[] args) {
        return buildProotArgv(context, rootfs, libDir, tmpDir, nativeDir, asKate, command,
            args == null ? Collections.<String>emptyList() : Arrays.asList(args));
    }

    static String pathSuffix(String existing) {
        return (existing == null || existing.isEmpty()) ? "" : ":" + existing;
    }

    private static void requireFile(File file, String label) throws IOException {
        if (!file.isFile()) {
            throw new IOException("Bundled " + label + " missing at " + file.getAbsolutePath());
        }
        file.setExecutable(true, false);
        file.setReadable(true, false);
    }

    private static void copyExecutableLib(File nativeDir, String srcName, File dest) throws IOException {
        File src = new File(nativeDir, srcName);
        requireFile(src, srcName);
        ensureDir(dest.getParentFile());
        if (dest.exists() || isSymlink(dest)) deleteTree(dest);
        try (InputStream in = new FileInputStream(src);
             OutputStream out = new FileOutputStream(dest)) {
            byte[] buf = new byte[64 * 1024];
            int n;
            while ((n = in.read(buf)) > 0) {
                out.write(buf, 0, n);
            }
        }
        dest.setReadable(true, false);
        dest.setExecutable(true, false);
    }

    private static void ensureDir(File dir) throws IOException {
        if (dir != null && !dir.isDirectory() && !dir.mkdirs()) {
            throw new IOException("Cannot create directory " + dir);
        }
    }

    private static void writeText(File file, String text) throws IOException {
        File parent = file.getParentFile();
        if (parent != null) ensureDir(parent);
        try (OutputStream out = new FileOutputStream(file)) {
            out.write(text.getBytes(StandardCharsets.UTF_8));
        }
    }

    private static void copyFile(File src, File dst) throws IOException {
        File parent = dst.getParentFile();
        if (parent != null) ensureDir(parent);
        try (InputStream in = new FileInputStream(src);
             OutputStream out = new FileOutputStream(dst)) {
            byte[] buf = new byte[8192];
            int n;
            while ((n = in.read(buf)) > 0) out.write(buf, 0, n);
        }
    }

    private static boolean isSymlink(File file) {
        try {
            return Files.isSymbolicLink(file.toPath());
        } catch (Throwable ignored) {
            return false;
        }
    }

    private static void deleteTree(File file) {
        if (file == null) return;
        if (isSymlink(file)) {
            try {
                Files.deleteIfExists(file.toPath());
            } catch (Throwable ignored) {
            }
            return;
        }
        File[] children = file.listFiles();
        if (children != null) {
            for (File child : children) deleteTree(child);
        }
        file.delete();
    }

    private static String sha256File(File file) throws Exception {
        MessageDigest digest = MessageDigest.getInstance("SHA-256");
        try (InputStream in = new FileInputStream(file)) {
            byte[] buf = new byte[128 * 1024];
            int n;
            while ((n = in.read(buf)) > 0) digest.update(buf, 0, n);
        }
        return hex(digest.digest());
    }

    private static String hex(byte[] bytes) {
        StringBuilder out = new StringBuilder(bytes.length * 2);
        for (byte b : bytes) out.append(String.format(Locale.US, "%02x", b));
        return out.toString();
    }
}
