package com.anything.common;

import android.app.Activity;
import android.content.Context;
import android.graphics.Insets;
import android.os.Build;
import android.util.Log;
import android.view.View;
import android.view.Window;
import android.view.WindowInsets;

import java.lang.ref.WeakReference;
import java.lang.reflect.Method;

/**
 * Shared edge-to-edge inset helper for all kde-android apps.
 *
 * On Android 15+ (API 35+, targetSdk 36) edge-to-edge is enforced and
 * Window.setDecorFitsSystemWindows(true) is ignored. Additionally, the shared Qt6 Activity
 * immersive implementation disables QtRootLayout content insets. When immersive mode is
 * switched off, content would therefore draw underneath the status/navigation bars.
 *
 * This helper keeps an OnApplyWindowInsetsListener on android.R.id.content that, whenever
 * immersive mode is disabled, pads the app content by system bars + display cutout (+ IME
 * bottom when visible) so the app is properly bordered inside the system bars; in immersive
 * mode it clears the padding so the app remains fullscreen edge-to-edge.
 */
public final class PlasmaInsetsHelper {
    private static final String TAG = "PlasmaInsetsHelper";
    private static volatile boolean sFallbackImmersive = true;
    private static volatile WeakReference<View> sBoundContent = new WeakReference<>(null);

    private PlasmaInsetsHelper() {
    }

    public static void install(Context context) {
        final Activity activity = asActivity(context);
        if (activity == null) {
            return;
        }
        activity.runOnUiThread(() -> {
            try {
                ensureInstalled(activity);
                applyNow(activity);
                scheduleReapply(activity, false);
                View content = activity.findViewById(android.R.id.content);
                if (content != null) {
                    content.requestApplyInsets();
                }
                Log.i(TAG, "Installed PlasmaInsetsHelper (immersive=" + isImmersive(activity)
                        + ", sdk=" + Build.VERSION.SDK_INT + ")");
            } catch (Throwable t) {
                Log.w(TAG, "install failed", t);
            }
        });
    }

    public static void setImmersive(Context context, boolean immersive) {
        sFallbackImmersive = immersive;
        final Activity activity = asActivity(context);
        if (activity == null) {
            return;
        }
        activity.runOnUiThread(() -> {
            try {
                ensureInstalled(activity);
                applyNow(activity);
                scheduleReapply(activity, true);
                View content = activity.findViewById(android.R.id.content);
                if (content != null) {
                    content.requestApplyInsets();
                }
                Log.d(TAG, "setImmersive(" + immersive + ")");
            } catch (Throwable t) {
                Log.w(TAG, "setImmersive failed", t);
            }
        });
    }

    public static void reapply(Context context) {
        final Activity activity = asActivity(context);
        if (activity == null) {
            return;
        }
        setImmersive(activity, isImmersive(activity));
    }

    private static Activity asActivity(Context context) {
        return context instanceof Activity ? (Activity) context : null;
    }

    private static void ensureInstalled(final Activity activity) {
        final View content = activity.findViewById(android.R.id.content);
        if (content == null) {
            return;
        }
        if (sBoundContent.get() != content) {
            sBoundContent = new WeakReference<>(content);
            content.setOnApplyWindowInsetsListener((v, insets) -> {
                applyInsetsToContent(v, insets, isImmersive(activity));
                return v.onApplyWindowInsets(insets);
            });
        }
        disableQtRootContentInset(activity);
    }

    private static void scheduleReapply(final Activity activity, boolean immersiveToggle) {
        final View decor = activity.getWindow() != null ? activity.getWindow().getDecorView() : null;
        if (decor == null) {
            return;
        }
        decor.post(() -> applyNow(activity));
        decor.postDelayed(() -> applyNow(activity), 80);
        if (immersiveToggle) {
            decor.postDelayed(() -> applyNow(activity), 250);
            decor.postDelayed(() -> applyNow(activity), 500);
        } else {
            decor.postDelayed(() -> applyNow(activity), 300);
        }
    }

    private static boolean isImmersive(Activity activity) {
        if (activity == null) {
            return sFallbackImmersive;
        }
        try {
            Method m = activity.getClass().getMethod("isImmersiveEnabled");
            Object r = m.invoke(null);
            if (r instanceof Boolean) {
                return (Boolean) r;
            }
        } catch (Throwable ignored) {
        }
        return sFallbackImmersive;
    }

    private static void disableQtRootContentInset(Activity activity) {
        try {
            Class<?> rootCls = Class.forName("org.qtproject.qt.android.QtRootLayout");
            Object root = rootCls.getDeclaredMethod("findIn", Activity.class).invoke(null, activity);
            if (root != null) {
                rootCls.getDeclaredMethod("setContentInsetEnabled", boolean.class)
                        .invoke(root, Boolean.FALSE);
            }
        } catch (Throwable ignored) {
        }
    }

    private static void applyNow(Activity activity) {
        try {
            View content = activity.findViewById(android.R.id.content);
            Window window = activity.getWindow();
            if (content == null || window == null) {
                return;
            }
            View decor = window.getDecorView();
            WindowInsets insets = decor != null ? decor.getRootWindowInsets() : null;
            if (insets != null) {
                applyInsetsToContent(content, insets, isImmersive(activity));
            }
        } catch (Throwable t) {
            Log.w(TAG, "applyNow failed", t);
        }
    }

    @SuppressWarnings("deprecation")
    private static void applyInsetsToContent(View content, WindowInsets insets, boolean immersive) {
        if (content == null) {
            return;
        }
        int left = 0;
        int top = 0;
        int right = 0;
        int bottom = 0;
        // Edge-to-edge is enforced on Android 15+ (API 35+); below that
        // setDecorFitsSystemWindows(true) handles non-immersive content inset in the framework.
        if (!immersive && Build.VERSION.SDK_INT >= Build.VERSION_CODES.VANILLA_ICE_CREAM && insets != null) {
            Insets bars = insets.getInsets(
                    WindowInsets.Type.systemBars() | WindowInsets.Type.displayCutout());
            int imeBottom = 0;
            if (insets.isVisible(WindowInsets.Type.ime())) {
                imeBottom = insets.getInsets(WindowInsets.Type.ime()).bottom;
            }
            left = bars.left;
            top = bars.top;
            right = bars.right;
            bottom = Math.max(bars.bottom, imeBottom);
        }
        if (content.getPaddingLeft() != left || content.getPaddingTop() != top
                || content.getPaddingRight() != right || content.getPaddingBottom() != bottom) {
            content.setPadding(left, top, right, bottom);
        }
    }
}
