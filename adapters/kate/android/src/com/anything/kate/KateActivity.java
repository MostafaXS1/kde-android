package com.anything.kate;

import android.app.Activity;
import android.content.ContentResolver;
import android.content.Intent;
import android.content.SharedPreferences;
import android.content.res.AssetManager;
import android.content.res.Configuration;
import android.database.Cursor;
import android.net.Uri;
import android.os.Build;
import android.os.Bundle;
import android.os.Environment;
import android.os.Handler;
import android.os.Looper;
import android.provider.OpenableColumns;
import android.system.Os;
import android.util.Log;
import android.view.HapticFeedbackConstants;
import android.view.KeyEvent;
import android.view.View;
import android.view.WindowInsets;
import android.view.WindowInsetsController;
import android.view.WindowManager;
import android.widget.Toast;

import com.anything.common.StoragePermissionHelper;

import org.qtproject.qt.android.bindings.QtActivity;

import java.io.File;
import java.io.FileInputStream;
import java.io.FileOutputStream;
import java.io.IOException;
import java.io.InputStream;
import java.io.OutputStream;
import java.util.Locale;

/**
 * Qt6 Activity host for KDE Kate Android.
 * Configures writable POSIX XDG/HOME/TMPDIR env vars before native libraries load, extracts
 * Breeze Dark icons (.rcc) and KSyntaxHighlighting data/themes on first launch/upgrade,
 * handles ACTION_VIEW / ACTION_EDIT text/code intents (resolving content:// URIs to local
 * cache files), wires OnBackInvokedCallback -> JNI nativeHandleBack, and manages sticky
 * immersive mode + Termux/PRoot backend lifecycle state.
 */
public class KateActivity extends QtActivity {
    private static final String TAG = "KateAndroid";
    private static final String PREFS_ASSETS = "kate_assets";
    private static final String PREFS_SETTINGS = "kate_android_settings";
    private static final String KEY_ASSETS_VERSION = "extracted_version_v2";
    private static final String KEY_IMMERSIVE = "immersive_mode";
    private static final String KEY_LONG_PRESS_MS = "long_press_ms";

    public static final int DEFAULT_LONG_PRESS_MS = 500;
    public static final int MIN_LONG_PRESS_MS = 135;
    public static final int MAX_LONG_PRESS_MS = 4000;
    private static final String[] ASSET_ROOTS = {"icons", "share"};
    private static final String[] ALLOWED_EXTENSIONS = {
            ".txt", ".md", ".log", ".ini", ".conf", ".cfg", ".json", ".xml",
            ".yaml", ".yml", ".toml", ".js", ".ts", ".jsx", ".tsx", ".c", ".h",
            ".cpp", ".cc", ".hpp", ".py", ".sh", ".bash", ".zsh", ".java", ".kt",
            ".rs", ".go", ".rb", ".php", ".css", ".html", ".htm", ".sql", ".cmake",
            ".diff", ".patch", ".desktop", ".rc", ".pro"
    };
    private static final String[] ALLOWED_MIME_TYPES = {
            "application/json",
            "application/xml",
            "application/javascript",
            "application/x-shellscript",
            "application/x-python",
            "application/x-yaml",
            "application/toml",
            "application/x-desktop",
            "application/x-httpd-php",
            "application/x-perl",
            "application/x-ruby",
            "application/sql",
            "application/x-cmake",
            "application/x-makefile",
            "application/x-csrc",
            "application/x-chdr",
            "application/x-c++src",
            "application/x-c++hdr",
            "application/x-java-source",
            "application/x-rust",
            "application/x-go",
            "application/x-diff",
            "application/x-patch"
    };

    private static native boolean nativeHandleBack();
    private static native void openIntent(String uri);

    private static volatile KateActivity sInstance;
    private static volatile boolean sImmersiveMode = true;
    private static volatile int sLongPressMs = DEFAULT_LONG_PRESS_MS;
    private static volatile String sPendingUri = null;
    private static volatile int sUriRetryCount = 0;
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
            KateLinuxBridge.ensureInit(this);
        } catch (Throwable t) {
            Log.e(TAG, "Pre-init failed", t);
        }

        super.onCreate(savedInstanceState);
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.R) {
            getWindow().setDecorFitsSystemWindows(!sImmersiveMode);
            getWindow().getDecorView().setOnApplyWindowInsetsListener((v, insets) -> {
                if (sImmersiveMode && !mInApplyImmersive
                        && (insets.isVisible(WindowInsets.Type.statusBars())
                            || insets.isVisible(WindowInsets.Type.navigationBars())
                            || insets.isVisible(WindowInsets.Type.captionBar()))) {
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
                            moveTaskToBack(true);
                        }
                    });
        }
        getWindow().getDecorView().postDelayed(() -> {
            if (sImmersiveMode) applyImmersiveMode();
        }, 800);
        getWindow().getDecorView().postDelayed(() -> {
            if (sImmersiveMode) applyImmersiveMode();
        }, 2500);

        handleViewIntent(getIntent());
        StoragePermissionHelper.onActivityCreated(this);
    }

    @Override
    protected void onDestroy() {
        StoragePermissionHelper.onActivityDestroyed(this);
        KateLinuxBridge.onActivityDestroyed(this);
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
        final KateActivity act = sInstance;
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
        final KateActivity act = sInstance;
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
        final KateActivity act = sInstance;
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
        final KateActivity act = sInstance;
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

    public static String getDefaultWorkspaceDir() {
        try {
            File docs = Environment.getExternalStoragePublicDirectory(Environment.DIRECTORY_DOCUMENTS);
            if (docs != null && docs.isDirectory() && docs.canWrite()) {
                return docs.getAbsolutePath();
            }
            File fallback = new File("/storage/emulated/0/Documents");
            if (fallback.isDirectory() && fallback.canWrite()) {
                return fallback.getAbsolutePath();
            }
        } catch (Throwable ignored) {
        }
        KateActivity act = sInstance;
        if (act != null) {
            return act.getFilesDir().getAbsolutePath();
        }
        return "/sdcard/Documents";
    }

    public static void openExternalUrl(String url) {
        final KateActivity act = sInstance;
        if (act == null || url == null || url.isEmpty()) {
            return;
        }
        act.runOnUiThread(() -> {
            try {
                Intent intent = new Intent(Intent.ACTION_VIEW, Uri.parse(url));
                intent.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK);
                act.startActivity(intent);
            } catch (Throwable error) {
                Log.w(TAG, "Could not open URL: " + url, error);
            }
        });
    }

    public static void openTermuxApp() {
        final KateActivity act = sInstance;
        if (act == null) {
            return;
        }
        act.runOnUiThread(() -> {
            try {
                Intent launch = act.getPackageManager().getLaunchIntentForPackage("com.termux");
                if (launch != null) {
                    act.startActivity(launch);
                } else {
                    openExternalUrl("https://f-droid.org/packages/com.termux/");
                }
            } catch (Throwable error) {
                Log.w(TAG, "Could not open Termux", error);
            }
        });
    }

    @Override
    public void onRequestPermissionsResult(int requestCode, String[] permissions, int[] grantResults) {
        super.onRequestPermissionsResult(requestCode, permissions, grantResults);
        KateLinuxBridge.onRequestPermissionsResult(this, requestCode, permissions, grantResults);
    }

    @Override
    protected void onActivityResult(int requestCode, int resultCode, Intent data) {
        super.onActivityResult(requestCode, resultCode, data);
        KateLinuxBridge.onActivityResult(requestCode, resultCode, data);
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
        KateLinuxBridge.onActivityResumed(this);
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
        if (intent != null) {
            setIntent(intent);
            handleViewIntent(intent);
        }
    }

    private void handleViewIntent(Intent intent) {
        if (intent == null) return;
        String action = intent.getAction();
        if (!Intent.ACTION_VIEW.equals(action) && !Intent.ACTION_EDIT.equals(action)) {
            return;
        }
        Uri data = intent.getData();
        if (data == null) return;
        final String mimeType = intent.getType();
        if (!isSupportedKateUri(data, mimeType)) {
            final String message = "Unsupported file type for Kate";
            Log.w(TAG, message + ": uri=" + data + " mime=" + mimeType);
            Toast.makeText(getApplicationContext(), message, Toast.LENGTH_SHORT).show();
            return;
        }
        String resolved = resolveIntentUri(data, Intent.ACTION_EDIT.equals(action));
        if (resolved != null && !resolved.isEmpty()) {
            deliverUri(resolved);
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

    private static boolean hasAllowedKateExtension(String value) {
        final String lowered = stripUriPathQuery(value);
        if (lowered == null) return false;
        for (String ext : ALLOWED_EXTENSIONS) {
            if (lowered.endsWith(ext)) return true;
        }
        return false;
    }

    private static boolean hasExplicitKateExtension(String value) {
        final String lowered = stripUriPathQuery(value);
        if (lowered == null) return false;
        final int slash = lowered.lastIndexOf('/');
        final String name = slash >= 0 ? lowered.substring(slash + 1) : lowered;
        final int dot = name.lastIndexOf('.');
        return dot > 0 && dot < name.length() - 1;
    }

    private static boolean isAllowedKateMime(String mimeType) {
        if (mimeType == null) return false;
        String normalized = mimeType.trim().toLowerCase(Locale.US);
        final int semi = normalized.indexOf(';');
        if (semi >= 0) normalized = normalized.substring(0, semi).trim();
        if (normalized.startsWith("text/")) return true;
        for (String allowed : ALLOWED_MIME_TYPES) {
            if (normalized.equals(allowed)) return true;
        }
        return false;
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

    private boolean isSupportedKateUri(Uri uri, String mimeType) {
        if (uri == null) return false;
        final String path = uri.getPath();
        final String lastSegment = uri.getLastPathSegment();
        final String displayName = resolveDisplayName(uri);
        // If the URI/display name carries an explicit extension, that extension is authoritative.
        if (hasExplicitKateExtension(displayName)) return hasAllowedKateExtension(displayName);
        if (hasExplicitKateExtension(lastSegment)) return hasAllowedKateExtension(lastSegment);
        if (hasExplicitKateExtension(path)) return hasAllowedKateExtension(path);
        if (hasAllowedKateExtension(displayName) || hasAllowedKateExtension(lastSegment) || hasAllowedKateExtension(path)) {
            return true;
        }
        return isAllowedKateMime(mimeType);
    }

    private String resolveIntentUri(Uri data, boolean forEdit) {
        try {
            String scheme = data.getScheme();
            if ("file".equalsIgnoreCase(scheme)) {
                String path = data.getPath();
                if (path != null && !path.isEmpty()) {
                    return Uri.fromFile(new File(path)).toString();
                }
                return data.toString();
            }
            if ("content".equalsIgnoreCase(scheme)) {
                return importContentUri(data);
            }
        } catch (Throwable error) {
            Log.w(TAG, "Failed to resolve intent URI: " + data, error);
        }
        return data.toString();
    }

    private String importContentUri(Uri uri) throws IOException {
        String displayName = null;
        ContentResolver resolver = getContentResolver();
        try (Cursor cursor = resolver.query(uri, new String[]{OpenableColumns.DISPLAY_NAME}, null, null, null)) {
            if (cursor != null && cursor.moveToFirst()) {
                int idx = cursor.getColumnIndex(OpenableColumns.DISPLAY_NAME);
                if (idx >= 0) {
                    displayName = cursor.getString(idx);
                }
            }
        } catch (Throwable ignored) {
        }
        if (displayName == null || displayName.trim().isEmpty()) {
            displayName = "document.txt";
        }
        displayName = displayName.replace('/', '_').replace('\\', '_').replace('\0', '_').trim();
        if (displayName.isEmpty()) {
            displayName = "document.txt";
        }
        File importsDir = new File(getCacheDir(), "imports");
        if (!importsDir.isDirectory() && !importsDir.mkdirs()) {
            throw new IOException("Cannot create " + importsDir);
        }
        File dest = new File(importsDir, displayName);
        if (dest.exists()) {
            String stem = displayName;
            String ext = "";
            int dot = displayName.lastIndexOf('.');
            if (dot > 0) {
                stem = displayName.substring(0, dot);
                ext = displayName.substring(dot);
            }
            dest = new File(importsDir, stem + "-" + System.currentTimeMillis() + ext);
        }
        try (InputStream in = resolver.openInputStream(uri);
             OutputStream out = new FileOutputStream(dest)) {
            if (in == null) {
                throw new IOException("Cannot open content stream");
            }
            byte[] buf = new byte[64 * 1024];
            int n;
            while ((n = in.read(buf)) != -1) {
                out.write(buf, 0, n);
            }
        }
        Log.i(TAG, "Imported content URI to " + dest.getAbsolutePath());
        return Uri.fromFile(dest).toString();
    }

    private void deliverUri(final String uri) {
        sPendingUri = uri;
        try {
            openIntent(uri);
            sPendingUri = null;
            sUriRetryCount = 0;
        } catch (UnsatisfiedLinkError e) {
            if (sUriRetryCount < 40) {
                sUriRetryCount++;
                new Handler(Looper.getMainLooper()).postDelayed(() -> {
                    if (sPendingUri != null) {
                        deliverUri(sPendingUri);
                    }
                }, 250);
            } else {
                Log.w(TAG, "Could not deliver intent URI before timeout: " + uri);
            }
        } catch (Throwable t) {
            Log.w(TAG, "Failed to deliver intent URI", t);
        }
    }

    private void configureEnvironment() throws Exception {
        File filesDir = getFilesDir();
        File cacheDir = getCacheDir();
        String nativeLibDir = getApplicationInfo().nativeLibraryDir;
        File shareDir = new File(filesDir, "share");
        File configDir = new File(filesDir, "config");
        shareDir.mkdirs();
        configDir.mkdirs();
        new File(filesDir, "icons").mkdirs();
        new File(shareDir, "kate/sessions").mkdirs();

        Os.setenv("HOME", filesDir.getAbsolutePath(), true);
        Os.setenv("TMPDIR", cacheDir.getAbsolutePath(), true);
        Os.setenv("XDG_DATA_HOME", shareDir.getAbsolutePath(), true);
        Os.setenv("XDG_CONFIG_HOME", configDir.getAbsolutePath(), true);
        Os.setenv("XDG_CACHE_HOME", cacheDir.getAbsolutePath(), true);
        Os.setenv("XDG_DATA_DIRS", shareDir.getAbsolutePath(), true);
        Os.setenv("LD_LIBRARY_PATH", "/system/lib64:" + nativeLibDir, true);
        Os.setenv("QT_ANDROID_DISABLE_ACCESSIBILITY", "1", true);
        Log.i(TAG, "Configured Kate env HOME=" + filesDir + " nativeLibDir=" + nativeLibDir);
    }

    private void extractAssetsIfNeeded() {
        String versionTag = getPackageVersionTag();
        SharedPreferences prefs = getSharedPreferences(PREFS_ASSETS, MODE_PRIVATE);
        File rccFile = new File(getFilesDir(), "icons/breeze/breeze-icons-dark.rcc");
        if (versionTag.equals(prefs.getString(KEY_ASSETS_VERSION, "")) && rccFile.isFile()) {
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
        prefs.edit().putString(KEY_ASSETS_VERSION, versionTag).apply();
        Log.i(TAG, "Extracted Kate assets for version " + versionTag);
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
                try {
                    Class<?> rootCls = Class.forName("org.qtproject.qt.android.QtRootLayout");
                    Object root = rootCls.getDeclaredMethod("findIn", Activity.class)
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
