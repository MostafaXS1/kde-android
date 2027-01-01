package com.anything.kate;

import android.app.Notification;
import android.app.NotificationChannel;
import android.app.NotificationManager;
import android.app.PendingIntent;
import android.app.Service;
import android.content.Context;
import android.content.Intent;
import android.content.pm.ServiceInfo;
import android.os.Build;
import android.os.IBinder;

/**
 * Non-exported foreground service that receives PackageInstaller result PendingIntents for
 * TermuxSetup and can keep the process in foreground while Termux/PRoot setup runs.
 */
public final class KateRuntimeService extends Service {
    private static final String CHANNEL_ID = "kate_runtime";
    private static final int NOTIFICATION_ID = 0x4B415445; // "KATE"

    static void ensureStarted(Context context) {
        if (context == null) return;
        Context app = context.getApplicationContext();
        try {
            Intent intent = new Intent(app, KateRuntimeService.class);
            if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.O) {
                app.startForegroundService(intent);
            } else {
                app.startService(intent);
            }
        } catch (Throwable error) {
            System.err.println("W/KateRuntimeService: Could not start foreground service: " + error);
        }
    }

    static void stop(Context context) {
        if (context == null) return;
        Context app = context.getApplicationContext();
        try {
            app.stopService(new Intent(app, KateRuntimeService.class));
        } catch (Throwable error) {
            System.err.println("W/KateRuntimeService: Could not stop foreground service: " + error);
        }
    }

    @Override
    public int onStartCommand(Intent intent, int flags, int startId) {
        ensureNotificationChannel();
        Notification notification = buildNotification();
        try {
            if (Build.VERSION.SDK_INT >= 34) {
                startForeground(
                    NOTIFICATION_ID,
                    notification,
                    ServiceInfo.FOREGROUND_SERVICE_TYPE_SPECIAL_USE
                );
            } else {
                startForeground(NOTIFICATION_ID, notification);
            }
        } catch (Throwable error) {
            System.err.println("W/KateRuntimeService: startForeground failed: " + error);
            stopSelf();
        }
        // Only our own non-exported PendingIntent can deliver ACTION_INSTALL_RESULT here.
        if (intent != null && TermuxSetup.ACTION_INSTALL_RESULT.equals(intent.getAction())) {
            TermuxSetup.onInstallResult(intent);
        }
        return START_NOT_STICKY;
    }

    @Override
    public void onTaskRemoved(Intent rootIntent) {
        stopForegroundSafe();
        stopSelf();
        super.onTaskRemoved(rootIntent);
    }

    @Override
    public void onDestroy() {
        stopForegroundSafe();
        super.onDestroy();
    }

    @Override
    public IBinder onBind(Intent intent) {
        return null;
    }

    private void stopForegroundSafe() {
        try {
            if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.N) {
                stopForeground(STOP_FOREGROUND_REMOVE);
            } else {
                stopForeground(true);
            }
        } catch (Throwable ignored) {
        }
    }

    private void ensureNotificationChannel() {
        if (Build.VERSION.SDK_INT < Build.VERSION_CODES.O) return;
        NotificationManager manager = (NotificationManager) getSystemService(Context.NOTIFICATION_SERVICE);
        if (manager == null || manager.getNotificationChannel(CHANNEL_ID) != null) return;
        NotificationChannel channel = new NotificationChannel(
            CHANNEL_ID,
            "Kate Linux Runtime",
            NotificationManager.IMPORTANCE_LOW
        );
        channel.setDescription("Supports Termux APK setup and local Linux bridge sessions.");
        channel.setShowBadge(false);
        manager.createNotificationChannel(channel);
    }

    private Notification buildNotification() {
        Intent launchIntent = new Intent(this, KateActivity.class);
        launchIntent.addFlags(Intent.FLAG_ACTIVITY_SINGLE_TOP | Intent.FLAG_ACTIVITY_CLEAR_TOP);
        int pendingFlags = PendingIntent.FLAG_UPDATE_CURRENT | PendingIntent.FLAG_IMMUTABLE;
        PendingIntent contentIntent = PendingIntent.getActivity(this, 0, launchIntent, pendingFlags);

        int smallIcon = getResources().getIdentifier("ic_launcher_foreground", "drawable", getPackageName());
        if (smallIcon == 0) smallIcon = getApplicationInfo().icon;
        if (smallIcon == 0) smallIcon = android.R.drawable.stat_notify_sync;

        Notification.Builder builder = Build.VERSION.SDK_INT >= Build.VERSION_CODES.O
            ? new Notification.Builder(this, CHANNEL_ID)
            : new Notification.Builder(this);

        return builder
            .setContentTitle("Kate Linux runtime active")
            .setContentText("Completing Termux or PRoot setup")
            .setSmallIcon(smallIcon)
            .setOngoing(true)
            .setContentIntent(contentIntent)
            .build();
    }
}
