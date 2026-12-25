package tw.hero3.remote;

import android.app.Notification;
import android.app.NotificationChannel;
import android.app.NotificationManager;
import android.app.PendingIntent;
import android.app.Service;
import android.content.Intent;
import android.content.pm.ServiceInfo;
import android.net.wifi.WifiManager;
import android.os.Build;
import android.os.Handler;
import android.os.IBinder;
import android.os.Looper;
import android.os.PowerManager;

import java.io.IOException;

/** Keeps the phone from falling asleep while files come in, and shows how far they are. */
public final class SaveService extends Service {
    private static final String CHANNEL = "save";
    private final Handler clock = new Handler(Looper.getMainLooper());
    private PowerManager.WakeLock awake;
    private WifiManager.WifiLock radio;
    private Core core;
    private int last;
    private String shown = "";

    @Override
    public IBinder onBind(Intent i) {
        return null;
    }

    @Override
    @SuppressWarnings("deprecation")
    public void onCreate() {
        super.onCreate();
        NotificationChannel c = new NotificationChannel(CHANNEL, "存到手機的進度", NotificationManager.IMPORTANCE_LOW);
        getSystemService(NotificationManager.class).createNotificationChannel(c);
        awake = getSystemService(PowerManager.class).newWakeLock(PowerManager.PARTIAL_WAKE_LOCK, "hero3:save");
        awake.acquire(4 * 3600 * 1000L);
        radio = getApplicationContext().getSystemService(WifiManager.class).createWifiLock(WifiManager.WIFI_MODE_FULL_HIGH_PERF, "hero3:save");
        radio.acquire();
    }

    @Override
    public int onStartCommand(Intent i, int flags, int id) {
        last = id;
        try {
            core = Core.of(this);
        } catch (IOException e) {
            stopSelf();
            return START_NOT_STICKY;
        }
        if (i != null && "stop".equals(i.getAction())) core.saver.stop();
        if (Build.VERSION.SDK_INT >= 29) startForeground(1, note(), ServiceInfo.FOREGROUND_SERVICE_TYPE_DATA_SYNC);
        else startForeground(1, note());
        clock.removeCallbacksAndMessages(null);
        clock.postDelayed(this::look, 700);
        return START_NOT_STICKY;
    }

    @SuppressWarnings("deprecation")
    private void look() {
        if (!core.saver.busy()) {
            stopForeground(true);
            stopSelf(last);
            return;
        }
        String now = core.saver.text();
        if (!now.equals(shown)) {
            shown = now;
            getSystemService(NotificationManager.class).notify(1, note());
        }
        clock.postDelayed(this::look, 1000);
    }

    private Notification note() {
        PendingIntent open = PendingIntent.getActivity(this, 0, new Intent(this, MainActivity.class), PendingIntent.FLAG_IMMUTABLE);
        PendingIntent stop = PendingIntent.getService(this, 1, new Intent(this, SaveService.class).setAction("stop"), PendingIntent.FLAG_IMMUTABLE);
        return new Notification.Builder(this, CHANNEL).setSmallIcon(R.drawable.mark).setContentTitle(core.saver.text()).setProgress(100, core.saver.percent(), false)
                .setOngoing(true).setOnlyAlertOnce(true).setContentIntent(open).addAction(new Notification.Action.Builder(null, "停止", stop).build()).build();
    }

    @Override
    public void onDestroy() {
        clock.removeCallbacksAndMessages(null);
        if (awake.isHeld()) awake.release();
        if (radio.isHeld()) radio.release();
        super.onDestroy();
    }
}
