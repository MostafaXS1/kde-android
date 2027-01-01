package com.anything.common;

import android.Manifest;
import android.app.Activity;
import android.content.ActivityNotFoundException;
import android.content.Context;
import android.content.Intent;
import android.content.SharedPreferences;
import android.content.pm.PackageManager;
import android.net.Uri;
import android.os.Build;
import android.os.Environment;
import android.provider.Settings;
import android.util.Log;

import java.lang.ref.WeakReference;

/**
 * Shared Android storage permission helper for all KDE Android apps.
 *
 * Requests All Files Access (MANAGE_EXTERNAL_STORAGE) once on first launch so the Qt/KDE
 * desktop file dialogs can read and write real POSIX paths under /storage/emulated/0.
 * The first-launch prompt is guarded in SharedPreferences so users who decline are not
 * nagged again; the in-app Android Settings dialog can always re-open the system screen.
 */
public final class StoragePermissionHelper {
    private static final String TAG = "StoragePermissionHelper";
    private static final String PREFS_NAME = "anything_storage_permissions";
    private static final String KEY_ALL_FILES_PROMPTED = "all_files_access_prompted_v1";
    private static final int REQUEST_LEGACY_STORAGE = 1001;

    private static WeakReference<Activity> sActivity = new WeakReference<>(null);
    private static volatile boolean sPrompting = false;

    private StoragePermissionHelper() {
    }

    private static Activity currentActivity() {
        WeakReference<Activity> ref = sActivity;
        return ref != null ? ref.get() : null;
    }

    private static void rememberActivity(Activity activity) {
        if (activity != null) {
            sActivity = new WeakReference<>(activity);
        }
    }

    /** Call from Activity.onCreate (after super.onCreate) to remember the activity and prompt once. */
    public static void onActivityCreated(final Activity activity) {
        if (activity == null) {
            return;
        }
        rememberActivity(activity);
        maybeRequestStoragePermissions(activity);
    }

    /** Call from Activity.onResume so the Settings dialog can re-open the system screen. */
    public static void onActivityResumed(final Activity activity) {
        if (activity == null) {
            return;
        }
        rememberActivity(activity);
        maybeRequestStoragePermissions(activity);
    }

    /** Call from Activity.onDestroy to avoid holding a stale reference. */
    public static void onActivityDestroyed(final Activity activity) {
        WeakReference<Activity> ref = sActivity;
        if (activity != null && ref != null && ref.get() == activity) {
            sActivity = new WeakReference<>(null);
        }
    }

    public static boolean isAllFilesAccessGranted() {
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.R) {
            return Environment.isExternalStorageManager();
        }
        Activity activity = currentActivity();
        if (activity == null) {
            return false;
        }
        return hasLegacyStoragePermission(activity);
    }

    public static boolean isAllFilesAccessGranted(final Activity activity) {
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.R) {
            return Environment.isExternalStorageManager();
        }
        return activity != null && hasLegacyStoragePermission(activity);
    }

    /**
     * Triggers the one-time first-launch storage permission flow.
     * On API 30+ opens ACTION_MANAGE_APP_ALL_FILES_ACCESS_PERMISSION with a fallback to
     * ACTION_MANAGE_ALL_FILES_ACCESS_PERMISSION. On API 28-29 requests READ/WRITE_EXTERNAL_STORAGE.
     * Guarded in SharedPreferences so a declined user is prompted only once.
     */
    public static void maybeRequestStoragePermissions(final Activity activity) {
        if (activity == null || sPrompting) {
            return;
        }
        rememberActivity(activity);
        if (isAllFilesAccessGranted(activity)) {
            return;
        }
        final SharedPreferences prefs =
                activity.getApplicationContext().getSharedPreferences(PREFS_NAME, Context.MODE_PRIVATE);
        if (prefs.getBoolean(KEY_ALL_FILES_PROMPTED, false)) {
            return;
        }
        sPrompting = true;
        try {
            prefs.edit().putBoolean(KEY_ALL_FILES_PROMPTED, true).apply();
            if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.R) {
                launchAllFilesAccessSettings(activity);
            } else if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.M) {
                activity.requestPermissions(
                        new String[] {
                            Manifest.permission.READ_EXTERNAL_STORAGE,
                            Manifest.permission.WRITE_EXTERNAL_STORAGE
                        },
                        REQUEST_LEGACY_STORAGE);
            }
        } catch (Throwable t) {
            Log.w(TAG, "Unable to request storage permissions", t);
        } finally {
            sPrompting = false;
        }
    }

    /** Native JNI entry point: opens the system All Files Access screen for this app. */
    public static void openAllFilesAccessSettings() {
        final Activity activity = currentActivity();
        if (activity == null) {
            Log.w(TAG, "openAllFilesAccessSettings: no active activity");
            return;
        }
        activity.runOnUiThread(() -> openAllFilesAccessSettings(activity));
    }

    public static void openAllFilesAccessSettings(final Activity activity) {
        if (activity == null) {
            return;
        }
        rememberActivity(activity);
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.R) {
            launchAllFilesAccessSettings(activity);
        } else if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.M && !hasLegacyStoragePermission(activity)) {
            activity.requestPermissions(
                    new String[] {
                        Manifest.permission.READ_EXTERNAL_STORAGE,
                        Manifest.permission.WRITE_EXTERNAL_STORAGE
                    },
                    REQUEST_LEGACY_STORAGE);
        }
    }

    private static boolean hasLegacyStoragePermission(final Activity activity) {
        return activity.checkSelfPermission(Manifest.permission.READ_EXTERNAL_STORAGE)
                        == PackageManager.PERMISSION_GRANTED
                && activity.checkSelfPermission(Manifest.permission.WRITE_EXTERNAL_STORAGE)
                        == PackageManager.PERMISSION_GRANTED;
    }

    private static void launchAllFilesAccessSettings(final Activity activity) {
        if (Build.VERSION.SDK_INT < Build.VERSION_CODES.R) {
            return;
        }
        final Intent appSpecific = new Intent(Settings.ACTION_MANAGE_APP_ALL_FILES_ACCESS_PERMISSION);
        appSpecific.setData(Uri.parse("package:" + activity.getPackageName()));
        try {
            activity.startActivity(appSpecific);
            return;
        } catch (ActivityNotFoundException | SecurityException e) {
            Log.w(TAG, "App-specific All Files Access screen unavailable; trying global settings", e);
        } catch (Throwable t) {
            Log.w(TAG, "Failed to open app-specific All Files Access screen", t);
        }
        try {
            activity.startActivity(new Intent(Settings.ACTION_MANAGE_ALL_FILES_ACCESS_PERMISSION));
        } catch (Throwable t) {
            Log.w(TAG, "Failed to open All Files Access settings", t);
        }
    }
}
