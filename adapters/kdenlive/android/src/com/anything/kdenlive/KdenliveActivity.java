package com.anything.kdenlive;

import android.content.Intent;
import android.content.SharedPreferences;
import android.content.res.AssetManager;
import android.content.res.Configuration;
import android.database.Cursor;
import android.graphics.Rect;
import android.media.MediaCodecInfo;
import android.media.MediaCodecList;
import android.net.Uri;
import android.os.Build;
import android.os.Bundle;
import android.provider.OpenableColumns;
import android.system.Os;
import android.util.DisplayMetrics;
import android.util.Log;
import android.view.HapticFeedbackConstants;
import android.view.KeyEvent;
import android.view.View;
import android.view.WindowInsets;
import android.view.WindowInsetsController;
import android.view.WindowManager;
import android.widget.Toast;

import java.io.File;
import java.io.FileInputStream;
import java.io.FileOutputStream;
import java.io.IOException;
import java.io.InputStream;
import java.io.OutputStream;
import java.util.ArrayList;
import java.util.List;
import java.util.Locale;

import com.anything.common.StoragePermissionHelper;

import org.libsdl.app.SDLAudioManager;
import org.qtproject.qt.android.bindings.QtActivity;

/**
 * Qt6 Activity host for Kdenlive Android, modeled on Krita's official Android port.
 * Configures MLT/XDG/Fontconfig/MediaCodec env vars before native libraries load,
 * extracts bundled MLT profiles and Kdenlive assets once per version, and enables
 * sticky immersive mode for tablet/phone editing.
 */
public class KdenliveActivity extends QtActivity {
    private static final String TAG = "KdenliveAndroid";
    private static final String PREFS = "kdenlive_assets";
    private static final String PREFS_SETTINGS = "kdenlive_android_settings";
    private static final String KEY_ASSETS_VERSION = "extracted_version_v3";
    private static final String KEY_IMMERSIVE = "immersive_mode";
    private static final String KEY_LONG_PRESS_MS = "long_press_ms";
    public static final int DEFAULT_LONG_PRESS_MS = 500;
    public static final int MIN_LONG_PRESS_MS = 135;
    public static final int MAX_LONG_PRESS_MS = 4000;
    private static final String[] ASSET_ROOTS = {"mlt-7", "icons", "qml"};
    private static final String[] ALLOWED_EXTENSIONS = {
            ".kdenlive",
            ".mp4", ".m4v", ".mkv", ".mov", ".webm", ".avi", ".wmv", ".flv",
            ".mpg", ".mpeg", ".mpe", ".mpv", ".ts", ".mts", ".m2ts",
            ".3gp", ".3g2", ".ogv", ".vob", ".mxf", ".asf", ".rm", ".rmvb"
    };

    private static native boolean nativeHandleBack();

    private static volatile KdenliveActivity sInstance;
    private static volatile boolean sImmersiveMode = true;
    private static volatile int sLongPressMs = DEFAULT_LONG_PRESS_MS;
    private boolean mInApplyImmersive = false;
    private long mLastSyncImmersiveMs = 0L;
    private final Runnable mImmersiveReapplyTask = () -> {
        if (sImmersiveMode) {
            applyImmersiveMode();
        }
    };

    @Override
    public void onCreate(Bundle savedInstanceState) {
        sInstance = this;
        loadAndroidSettings();
        try {
            extractAssetsIfNeeded();
            configureEnvironment();
            initSdlAudio();
            logMediaCodecCapabilities();
        } catch (Throwable t) {
            Log.e(TAG, "Pre-init failed", t);
        }

        Intent intent = getIntent();
        boolean rejectedIntent = false;
        if (intent != null && intent.getData() != null) {
            if (isSupportedKdenliveUri(intent.getData(), intent.getType())) {
                intent.putExtra("applicationArguments", intent.getData().toString());
            } else {
                rejectedIntent = true;
                final String message = "Unsupported file type for Kdenlive";
                Log.w(TAG, message + ": uri=" + intent.getData() + " mime=" + intent.getType());
            }
        }

        super.onCreate(savedInstanceState);
        if (rejectedIntent) {
            Toast.makeText(getApplicationContext(), "Unsupported file type for Kdenlive", Toast.LENGTH_SHORT).show();
        }
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.R) {
            getWindow().setDecorFitsSystemWindows(!sImmersiveMode);
            getWindow().getDecorView().setOnApplyWindowInsetsListener((v, insets) -> {
                if (sImmersiveMode && !mInApplyImmersive
                        && (insets.isVisible(WindowInsets.Type.statusBars())
                            || insets.isVisible(WindowInsets.Type.navigationBars())
                            || insets.isVisible(WindowInsets.Type.captionBar()))) {
                    // Cancel QtWindowInsetsController.showNormal() synchronously on the same frame so
                    // system bars never flash in for ~0.5s when menus, popups, or dialogs open.
                    long now = android.os.SystemClock.uptimeMillis();
                    if (now - mLastSyncImmersiveMs >= 25L) {
                        mLastSyncImmersiveMs = now;
                        applyImmersiveMode();
                    }
                    v.removeCallbacks(mImmersiveReapplyTask);
                    v.post(mImmersiveReapplyTask);
                }
                return v.onApplyWindowInsets(insets);
            });
        }
        applyImmersiveMode();
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.TIRAMISU) {
            getOnBackInvokedDispatcher().registerOnBackInvokedCallback(
                    android.window.OnBackInvokedDispatcher.PRIORITY_DEFAULT,
                    () -> {
                        boolean handled = false;
                        try {
                            handled = nativeHandleBack();
                        } catch (Throwable ignored) {
                        }
                        if (!handled) {
                            // Keep unsaved projects alive in background instead of destroying Activity.
                            moveTaskToBack(true);
                        }
                    });
        }
        // QtActivity resets window insets after surface creation; re-apply once settled if immersive.
        getWindow().getDecorView().postDelayed(() -> {
            if (sImmersiveMode) applyImmersiveMode();
        }, 800);
        getWindow().getDecorView().postDelayed(() -> {
            if (sImmersiveMode) applyImmersiveMode();
        }, 2500);
        StoragePermissionHelper.onActivityCreated(this);
    }

    @Override
    protected void onDestroy() {
        StoragePermissionHelper.onActivityDestroyed(this);
        if (sInstance == this) {
            sInstance = null;
        }
        super.onDestroy();
    }

    private void loadAndroidSettings() {
        SharedPreferences prefs = getSharedPreferences(PREFS_SETTINGS, MODE_PRIVATE);
        sImmersiveMode = prefs.getBoolean(KEY_IMMERSIVE, true);
        int stored = prefs.getInt(KEY_LONG_PRESS_MS, DEFAULT_LONG_PRESS_MS);
        sLongPressMs = clampLongPress(stored);
        // Also respect long_press_ms.txt written under HOME if present (matches Android-Anything suite).
        File lpFile = new File(getFilesDir(), "long_press_ms.txt");
        if (lpFile.isFile()) {
            try (InputStream in = new FileInputStream(lpFile)) {
                byte[] buf = new byte[32];
                int n = in.read(buf);
                if (n > 0) {
                    int fileVal = Integer.parseInt(new String(buf, 0, n, "UTF-8").trim());
                    sLongPressMs = clampLongPress(fileVal);
                }
            } catch (Throwable ignored) {
            }
        } else {
            writeLongPressFile(sLongPressMs);
        }
        Log.i(TAG, "Loaded Android settings: immersive=" + sImmersiveMode + " longPressMs=" + sLongPressMs);
    }

    private static int clampLongPress(int ms) {
        return Math.max(MIN_LONG_PRESS_MS, Math.min(MAX_LONG_PRESS_MS, ms));
    }

    private void writeLongPressFile(int ms) {
        File lpFile = new File(getFilesDir(), "long_press_ms.txt");
        try (FileOutputStream out = new FileOutputStream(lpFile)) {
            out.write(String.valueOf(ms).getBytes("UTF-8"));
        } catch (Throwable ignored) {
        }
    }

    public static boolean isImmersiveEnabled() {
        return sImmersiveMode;
    }

    public static void setImmersiveEnabled(final boolean enabled) {
        sImmersiveMode = enabled;
        final KdenliveActivity act = sInstance;
        if (act == null) {
            return;
        }
        act.getSharedPreferences(PREFS_SETTINGS, MODE_PRIVATE)
                .edit()
                .putBoolean(KEY_IMMERSIVE, enabled)
                .apply();
        act.runOnUiThread(() -> {
            Log.i(TAG, "Applying immersive mode=" + enabled);
            act.applyImmersiveMode();
        });
    }

    public static int getLongPressMs() {
        return sLongPressMs;
    }

    public static void setLongPressMs(int ms) {
        int clamped = clampLongPress(ms);
        sLongPressMs = clamped;
        final KdenliveActivity act = sInstance;
        if (act == null) {
            return;
        }
        act.getSharedPreferences(PREFS_SETTINGS, MODE_PRIVATE)
                .edit()
                .putInt(KEY_LONG_PRESS_MS, clamped)
                .apply();
        act.writeLongPressFile(clamped);
        Log.i(TAG, "Updated long-press right-click delay=" + clamped + "ms");
    }

    public static void reapplyImmersiveMode() {
        final KdenliveActivity act = sInstance;
        if (act == null || !sImmersiveMode) {
            return;
        }
        act.runOnUiThread(() -> {
            if (!sImmersiveMode) return;
            act.applyImmersiveMode();
            act.getWindow().getDecorView().postDelayed(() -> {
                if (sImmersiveMode) act.applyImmersiveMode();
            }, 80);
            act.getWindow().getDecorView().postDelayed(() -> {
                if (sImmersiveMode) act.applyImmersiveMode();
            }, 250);
        });
    }

    public static void performLongPressHaptic() {
        final KdenliveActivity act = sInstance;
        if (act == null) {
            return;
        }
        act.runOnUiThread(() -> {
            try {
                act.getWindow().getDecorView().performHapticFeedback(HapticFeedbackConstants.LONG_PRESS);
            } catch (Throwable ignored) {
            }
        });
    }

    @Override
    public boolean dispatchKeyEvent(KeyEvent event) {
        if (event != null) {
            int meta = event.getMetaState();
            int norm = meta;
            if ((meta & (KeyEvent.META_CTRL_LEFT_ON | KeyEvent.META_CTRL_RIGHT_ON)) != 0) {
                norm |= KeyEvent.META_CTRL_ON;
            }
            if ((meta & (KeyEvent.META_SHIFT_LEFT_ON | KeyEvent.META_SHIFT_RIGHT_ON)) != 0) {
                norm |= KeyEvent.META_SHIFT_ON;
            }
            if ((meta & (KeyEvent.META_ALT_LEFT_ON | KeyEvent.META_ALT_RIGHT_ON)) != 0) {
                norm |= KeyEvent.META_ALT_ON;
            }
            if (norm != meta) {
                event = new KeyEvent(
                        event.getDownTime(),
                        event.getEventTime(),
                        event.getAction(),
                        event.getKeyCode(),
                        event.getRepeatCount(),
                        norm,
                        event.getDeviceId(),
                        event.getScanCode(),
                        event.getFlags(),
                        event.getSource());
            }
        }
        return super.dispatchKeyEvent(event);
    }

    @Override
    public void onConfigurationChanged(Configuration newConfig) {
        super.onConfigurationChanged(newConfig);
        applyImmersiveMode();
        getWindow().getDecorView().postDelayed(this::applyImmersiveMode, 300);
    }

    @Override
    protected void onResume() {
        super.onResume();
        applyImmersiveMode();
        getWindow().getDecorView().postDelayed(this::applyImmersiveMode, 500);
        StoragePermissionHelper.onActivityResumed(this);
    }

    @Override
    public void onWindowFocusChanged(boolean hasFocus) {
        super.onWindowFocusChanged(hasFocus);
        if (hasFocus) {
            applyImmersiveMode();
            getWindow().getDecorView().postDelayed(this::applyImmersiveMode, 300);
        }
    }

    @Override
    protected void onNewIntent(Intent intent) {
        super.onNewIntent(intent);
        if (intent != null && intent.getData() != null) {
            Uri uri = intent.getData();
            if (!isSupportedKdenliveUri(uri, intent.getType())) {
                final String message = "Unsupported file type for Kdenlive";
                Log.w(TAG, message + ": uri=" + uri + " mime=" + intent.getType());
                Toast.makeText(getApplicationContext(), message, Toast.LENGTH_SHORT).show();
                return;
            }
            setIntent(intent);
            Log.i(TAG, "Received intent URI: " + uri);
        }
    }

    private static String stripUriPathQuery(String value) {
        if (value == null) return null;
        String lowered = value.toLowerCase(Locale.US);
        final int query = lowered.indexOf('?');
        if (query >= 0) lowered = lowered.substring(0, query);
        final int fragment = lowered.indexOf('#');
        if (fragment >= 0) lowered = lowered.substring(0, fragment);
        return lowered;
    }

    private static boolean hasAllowedKdenliveExtension(String value) {
        final String lowered = stripUriPathQuery(value);
        if (lowered == null) return false;
        for (String ext : ALLOWED_EXTENSIONS) {
            if (lowered.endsWith(ext)) return true;
        }
        return false;
    }

    private static boolean hasExplicitKdenliveExtension(String value) {
        final String lowered = stripUriPathQuery(value);
        if (lowered == null) return false;
        final int slash = lowered.lastIndexOf('/');
        final String name = slash >= 0 ? lowered.substring(slash + 1) : lowered;
        final int dot = name.lastIndexOf('.');
        return dot > 0 && dot < name.length() - 1;
    }

    private static boolean isAllowedKdenliveMime(String mimeType) {
        if (mimeType == null) return false;
        String normalized = mimeType.trim().toLowerCase(Locale.US);
        final int semi = normalized.indexOf(';');
        if (semi >= 0) normalized = normalized.substring(0, semi).trim();
        return normalized.startsWith("video/") || normalized.equals("application/x-kdenlive");
    }

    private String resolveDisplayName(Uri uri) {
        if (uri == null || !"content".equalsIgnoreCase(uri.getScheme())) return null;
        try (Cursor cursor = getContentResolver().query(
                uri, new String[]{OpenableColumns.DISPLAY_NAME}, null, null, null)) {
            if (cursor != null && cursor.moveToFirst()) {
                final int index = cursor.getColumnIndex(OpenableColumns.DISPLAY_NAME);
                if (index >= 0) return cursor.getString(index);
            }
        } catch (Throwable t) {
            Log.w(TAG, "Unable to query display name for " + uri, t);
        }
        return null;
    }

    private boolean isSupportedKdenliveUri(Uri uri, String mimeType) {
        if (uri == null) return false;
        final String path = uri.getPath();
        final String lastSegment = uri.getLastPathSegment();
        final String displayName = resolveDisplayName(uri);
        // If the URI/display name carries an explicit extension, that extension is authoritative.
        if (hasExplicitKdenliveExtension(displayName)) return hasAllowedKdenliveExtension(displayName);
        if (hasExplicitKdenliveExtension(lastSegment)) return hasAllowedKdenliveExtension(lastSegment);
        if (hasExplicitKdenliveExtension(path)) return hasAllowedKdenliveExtension(path);
        if (hasAllowedKdenliveExtension(displayName) || hasAllowedKdenliveExtension(lastSegment) || hasAllowedKdenliveExtension(path)) {
            return true;
        }
        return isAllowedKdenliveMime(mimeType);
    }

    private void configureEnvironment() throws Exception {
        File filesDir = getFilesDir();
        File cacheDir = getCacheDir();
        String nativeLibDir = getApplicationInfo().nativeLibraryDir;
        File mltData = new File(filesDir, "mlt-7");
        File mltProfiles = new File(mltData, "profiles");
        File mltPresets = new File(mltData, "presets");

        Os.setenv("HOME", filesDir.getAbsolutePath(), true);
        Os.setenv("TMPDIR", cacheDir.getAbsolutePath(), true);
        Os.setenv("XDG_DATA_HOME", new File(filesDir, "share").getAbsolutePath(), true);
        Os.setenv("XDG_CONFIG_HOME", new File(filesDir, "config").getAbsolutePath(), true);
        Os.setenv("XDG_CACHE_HOME", cacheDir.getAbsolutePath(), true);
        Os.setenv("XDG_DATA_DIRS", filesDir.getAbsolutePath(), true);

        // MLT locates plugins in nativeLibraryDir (renamed lib_mltplugin_*.so, Krita convention).
        Os.setenv("MLT_REPOSITORY", nativeLibDir, true);
        Os.setenv("MLT_DATA", mltData.getAbsolutePath(), true);
        Os.setenv("MLT_PROFILES_PATH", mltProfiles.getAbsolutePath(), true);
        Os.setenv("MLT_PRESETS_PATH", mltPresets.getAbsolutePath(), true);
        Os.setenv("MLT_REPOSITORY_DENY", "libmltqt", true);
        Os.setenv("FREI0R_PATH", nativeLibDir, true);
        // Put /system/lib64 before nativeLibDir so /system/lib64/libsqlite.so resolves BoringSSL libcrypto.so
        // instead of Craft's OpenSSL libcrypto.so when spawning libffmpeg.so/libffprobe.so/libffplay.so.
        Os.setenv("LD_LIBRARY_PATH", "/system/lib64:" + nativeLibDir, true);

        // Enable Android hardware video decoding by default via our patched MLT avformat producer.
        Os.setenv("MLT_AVFORMAT_HWACCEL", "mediacodec", false);
        Os.setenv("MLT_NO_VDPAU", "1", true);
        Os.setenv("SDL_AUDIODRIVER", "aaudio", false);
        Os.setenv("QT_QUICK_CONTROLS_STYLE", "Basic", true);
        Os.setenv("QT_ANDROID_DISABLE_ACCESSIBILITY", "1", true);
        // Fit Kdenlive's full desktop layout (including timeline tracks) onto phone aspect ratios
        // such as 20:9 (2400x1080 @ 400dpi, raw 960x432dp -> 1956x880dp logical).
        // Tablets with >= 720dp short edge keep native Qt scaling untouched.
        DisplayMetrics dm = getResources().getDisplayMetrics();
        int widthPx = dm.widthPixels;
        int heightPx = dm.heightPixels;
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.R) {
            Rect bounds = getWindowManager().getCurrentWindowMetrics().getBounds();
            if (bounds.width() > 0 && bounds.height() > 0) {
                widthPx = bounds.width();
                heightPx = bounds.height();
            }
        }
        int shortPx = Math.min(widthPx, heightPx);
        float density = dm.density > 0f ? dm.density : 1f;
        float logicalShort = shortPx / density;
        if (logicalShort < 720f && density > 1.0f) {
            float targetShortLogical = 880f;
            float factor = Math.max(1.0f, Math.min(density, shortPx / targetShortLogical));
            Os.setenv("QT_ENABLE_HIGHDPI_SCALING", "0", true);
            Os.setenv("QT_SCALE_FACTOR", String.format(Locale.US, "%.3f", factor), true);
            Os.setenv("QT_SCALE_FACTOR_ROUNDING_POLICY", "PassThrough", true);
            Os.setenv("QT_FONT_DPI", "96", true);
            Log.i(TAG, "Compact phone scaling: " + widthPx + "x" + heightPx
                    + " density=" + density + " (logicalShort=" + logicalShort
                    + ") -> QT_SCALE_FACTOR=" + factor
                    + " logical=" + Math.round(Math.max(widthPx, heightPx) / factor)
                    + "x" + Math.round(shortPx / factor));
        } else {
            Log.i(TAG, "Native scaling: " + widthPx + "x" + heightPx
                    + " density=" + density + " (logicalShort=" + logicalShort + ")");
        }
        // Apply KDE Plasma 6 Breeze Dark palette to QtQuick Controls (Splash screen / QML dialogs).
        File qqcConf = new File(filesDir, "qtquickcontrols2.conf");
        try (FileOutputStream out = new FileOutputStream(qqcConf)) {
            String conf = "[Controls]\nStyle=Basic\n\n[Universal]\nTheme=Dark\nAccent=#3daee9\n\n[Material]\nTheme=Dark\nAccent=#3daee9\nBackground=#202326\nForeground=#eff0f1\n";
            out.write(conf.getBytes("UTF-8"));
            Os.setenv("QT_QUICK_CONTROLS_CONF", qqcConf.getAbsolutePath(), true);
        } catch (IOException ignored) {
        }
        File qmlDir = new File(filesDir, "qml");
        if (qmlDir.isDirectory()) {
            Os.setenv("QML2_IMPORT_PATH", qmlDir.getAbsolutePath(), true);
            Os.setenv("QML_IMPORT_PATH", qmlDir.getAbsolutePath(), true);
        }

        // Ensure fontconfig points at extracted config when present.
        File fontsConf = new File(filesDir, "etc/fonts/fonts.conf");
        if (fontsConf.isFile()) {
            Os.setenv("FONTCONFIG_FILE", fontsConf.getAbsolutePath(), true);
        }
        Log.i(TAG, "Configured MLT_REPOSITORY=" + nativeLibDir + " MLT_DATA=" + mltData);
    }

    private void extractAssetsIfNeeded() {
        String versionTag = getPackageVersionTag();
        SharedPreferences prefs = getSharedPreferences(PREFS, MODE_PRIVATE);
        if (versionTag.equals(prefs.getString(KEY_ASSETS_VERSION, ""))
                && new File(getFilesDir(), "mlt-7/profiles").isDirectory()) {
            return;
        }
        AssetManager assets = getAssets();
        for (String root : ASSET_ROOTS) {
            try {
                copyAssetTree(assets, root, new File(getFilesDir(), root));
            } catch (IOException e) {
                Log.w(TAG, "Asset root missing or skipped: " + root + " (" + e.getMessage() + ")");
            }
        }
        // Extract assets/kdenlive/* directly into getFilesDir() so QStandardPaths::AppDataLocation
        // finds effects/, transitions/ (incl. dissolve.xml), export/profiles.xml, lumas/, layouts/, etc.
        try {
            copyAssetTree(assets, "kdenlive", getFilesDir());
        } catch (IOException e) {
            Log.w(TAG, "Asset root kdenlive missing or skipped (" + e.getMessage() + ")");
        }
        prefs.edit().putString(KEY_ASSETS_VERSION, versionTag).apply();
        Log.i(TAG, "Extracted Kdenlive/MLT assets (v2 AppDataLayout) for version " + versionTag);
    }

    private void copyAssetTree(AssetManager assets, String assetPath, File outFile) throws IOException {
        String[] children = assets.list(assetPath);
        if (children != null && children.length > 0) {
            if (!outFile.isDirectory() && !outFile.mkdirs()) {
                throw new IOException("Cannot create directory " + outFile);
            }
            for (String child : children) {
                copyAssetTree(assets, assetPath + "/" + child, new File(outFile, child));
            }
            return;
        }
        File parent = outFile.getParentFile();
        if (parent != null && !parent.isDirectory()) {
            parent.mkdirs();
        }
        try (InputStream in = assets.open(assetPath);
             OutputStream out = new FileOutputStream(outFile)) {
            byte[] buf = new byte[64 * 1024];
            int n;
            while ((n = in.read(buf)) != -1) {
                out.write(buf, 0, n);
            }
        }
    }

    private String getPackageVersionTag() {
        try {
            return getPackageManager().getPackageInfo(getPackageName(), 0).versionName + "_" +
                    getPackageManager().getPackageInfo(getPackageName(), 0).getLongVersionCode();
        } catch (Throwable ignored) {
            return "1";
        }
    }

    private void initSdlAudio() {
        try {
            System.loadLibrary("SDL2");
            SDLAudioManager.initialize();
            SDLAudioManager.setContext(this);
            SDLAudioManager.nativeSetupJNI();
            Log.i(TAG, "Initialized SDL2 SDLAudioManager (AAudio/OpenSL ES)");
        } catch (Throwable t) {
            Log.w(TAG, "SDL2 audio init skipped: " + t.getMessage());
        }
    }

    private void logMediaCodecCapabilities() {
        try {
            MediaCodecList list = new MediaCodecList(MediaCodecList.REGULAR_CODECS);
            List<String> hwDec = new ArrayList<>();
            List<String> hwEnc = new ArrayList<>();
            for (MediaCodecInfo info : list.getCodecInfos()) {
                boolean hw = Build.VERSION.SDK_INT >= 29
                        ? info.isHardwareAccelerated()
                        : !info.getName().startsWith("OMX.google.");
                if (!hw) continue;
                for (String mime : info.getSupportedTypes()) {
                    if (!mime.startsWith("video/")) continue;
                    if (info.isEncoder()) hwEnc.add(info.getName() + ":" + mime);
                    else hwDec.add(info.getName() + ":" + mime);
                }
            }
            Log.i(TAG, "Hardware video decoders=" + hwDec.size() + " encoders=" + hwEnc.size());
        } catch (Throwable t) {
            Log.w(TAG, "MediaCodec probe failed", t);
        }
    }

    @SuppressWarnings("deprecation")
    private void applyImmersiveMode() {
        if (mInApplyImmersive) {
            return;
        }
        mInApplyImmersive = true;
        try {
            if (sImmersiveMode) {
                getWindow().addFlags(WindowManager.LayoutParams.FLAG_FULLSCREEN);
                if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.P) {
                    WindowManager.LayoutParams lp = getWindow().getAttributes();
                    lp.layoutInDisplayCutoutMode = WindowManager.LayoutParams.LAYOUT_IN_DISPLAY_CUTOUT_MODE_SHORT_EDGES;
                    getWindow().setAttributes(lp);
                }
                if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.R) {
                    getWindow().setDecorFitsSystemWindows(false);
                    WindowInsetsController ctrl = getWindow().getInsetsController();
                    if (ctrl != null) {
                        ctrl.hide(WindowInsets.Type.systemBars());
                        ctrl.setSystemBarsBehavior(
                                WindowInsetsController.BEHAVIOR_SHOW_TRANSIENT_BARS_BY_SWIPE);
                    }
                } else {
                    getWindow().getDecorView().setSystemUiVisibility(
                            View.SYSTEM_UI_FLAG_IMMERSIVE_STICKY
                                    | View.SYSTEM_UI_FLAG_LAYOUT_STABLE
                                    | View.SYSTEM_UI_FLAG_LAYOUT_HIDE_NAVIGATION
                                    | View.SYSTEM_UI_FLAG_LAYOUT_FULLSCREEN
                                    | View.SYSTEM_UI_FLAG_HIDE_NAVIGATION
                                    | View.SYSTEM_UI_FLAG_FULLSCREEN);
                }
                // Keep QtRootLayout from shifting content insets during transient showNormal() calls.
                try {
                    Class<?> rootCls = Class.forName("org.qtproject.qt.android.QtRootLayout");
                    Object root = rootCls.getDeclaredMethod("findIn", android.app.Activity.class)
                            .invoke(null, this);
                    if (root != null) {
                        rootCls.getDeclaredMethod("setContentInsetEnabled", boolean.class)
                                .invoke(root, Boolean.FALSE);
                    }
                } catch (Throwable ignored) {
                }
            } else {
                getWindow().clearFlags(WindowManager.LayoutParams.FLAG_FULLSCREEN);
                if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.P) {
                    WindowManager.LayoutParams lp = getWindow().getAttributes();
                    lp.layoutInDisplayCutoutMode = WindowManager.LayoutParams.LAYOUT_IN_DISPLAY_CUTOUT_MODE_DEFAULT;
                    getWindow().setAttributes(lp);
                }
                if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.R) {
                    getWindow().setDecorFitsSystemWindows(true);
                    WindowInsetsController ctrl = getWindow().getInsetsController();
                    if (ctrl != null) {
                        ctrl.show(WindowInsets.Type.statusBars() | WindowInsets.Type.navigationBars());
                    }
                } else {
                    getWindow().getDecorView().setSystemUiVisibility(View.SYSTEM_UI_FLAG_VISIBLE);
                }
            }
        } catch (Throwable ignored) {
        } finally {
            mInApplyImmersive = false;
        }
    }
}
