package com.konumtakip.app;

import android.Manifest;
import android.app.KeyguardManager;
import android.app.Notification;
import android.app.NotificationChannel;
import android.app.NotificationManager;
import android.app.PendingIntent;
import android.app.Service;
import android.content.BroadcastReceiver;
import android.content.Context;
import android.content.Intent;
import android.content.IntentFilter;
import android.content.pm.PackageManager;
import android.content.pm.ServiceInfo;
import android.media.AudioAttributes;
import android.media.RingtoneManager;
import android.net.ConnectivityManager;
import android.net.Network;
import android.os.VibrationEffect;
import android.os.Vibrator;
import android.location.Location;
import android.location.LocationListener;
import android.location.LocationManager;
import android.os.BatteryManager;
import android.os.Build;
import android.os.Handler;
import android.os.IBinder;
import android.os.Looper;
import android.os.PowerManager;
import android.os.SystemClock;
import android.util.Log;

import androidx.core.app.NotificationCompat;
import androidx.core.content.ContextCompat;

import com.google.android.gms.common.ConnectionResult;
import com.google.android.gms.common.GoogleApiAvailability;
import com.google.android.gms.location.FusedLocationProviderClient;
import com.google.android.gms.location.LocationCallback;
import com.google.android.gms.location.LocationRequest;
import com.google.android.gms.location.LocationResult;
import com.google.android.gms.location.LocationServices;
import com.google.android.gms.location.Priority;

import org.json.JSONObject;

import okhttp3.OkHttpClient;
import okhttp3.Request;
import okhttp3.Response;
import okhttp3.WebSocket;
import okhttp3.WebSocketListener;
import java.util.concurrent.TimeUnit;

import java.io.OutputStream;
import java.net.HttpURLConnection;
import java.net.URL;
import java.nio.charset.StandardCharsets;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;

/**
 * 7/24 çalışan konum servisi.
 * - Bildirim çubuğunda "Konum paylaşılıyor" bildirimiyle çalışır (Android'in kapatmaması için)
 * - Konumu, hızı, pili ve ekran durumunu (telefonda mı?) sunucuya gönderir
 * - Hareket yokken pil tasarrufu için daha seyrek konum alır
 */
public class LocationService extends Service {
    private static final String TAG = "KonumServis";
    static final String ACTION_STOP = "com.konumtakip.app.STOP";
    private static final String CHANNEL = "paylasim";
    private static final int NOTIF_ID = 7;

    private static final long FAST_MS = 3_000;        // hareket halindeyken
    private static final long SLOW_MS = 15_000;       // dururken
    private static final long STILL_AFTER_MS = 120_000;
    private static final long HEARTBEAT_MS = 60_000;  // hiç değişiklik yoksa bile dakikada bir "buradayım"
    private static final long MIN_SEND_GAP_MS = 1_500;

    static volatile boolean running = false;

    private FusedLocationProviderClient fused;
    private LocationCallback fusedCb;
    private LocationManager lm;
    private LocationListener lmListener;
    private boolean useFused;
    private boolean fastMode = true;
    private long lastMovingAt = 0;

    private Location last;
    private volatile long lastSentAt = 0;
    private String lastScreen = "";
    private final Handler handler = new Handler(Looper.getMainLooper());
    private final ExecutorService net = Executors.newSingleThreadExecutor();
    private BroadcastReceiver screenRx;

    // Bildirim bağlantısı (SOS, bölge, uyarılar)
    private static final String CH_ALERTS = "uyarilar", CH_SOS = "acil", CH_NUDGE = "durtme";
    private OkHttpClient http;
    private WebSocket ws;
    private boolean wsReconnectPending = false;
    private int wsRetry = 0;
    private int notifSeq = 100;
    private ConnectivityManager.NetworkCallback netCb;

    // ------------------------------------------------------------------
    static void start(Context c) {
        try {
            ContextCompat.startForegroundService(c, new Intent(c, LocationService.class));
        } catch (Exception e) {
            Log.w(TAG, "Servis başlatılamadı", e);
        }
    }

    static boolean hasLocationPermission(Context c) {
        return ContextCompat.checkSelfPermission(c, Manifest.permission.ACCESS_FINE_LOCATION) == PackageManager.PERMISSION_GRANTED
            || ContextCompat.checkSelfPermission(c, Manifest.permission.ACCESS_COARSE_LOCATION) == PackageManager.PERMISSION_GRANTED;
    }

    @Override
    public IBinder onBind(Intent intent) { return null; }

    @Override
    public void onCreate() {
        super.onCreate();
        createChannel();
        lm = (LocationManager) getSystemService(LOCATION_SERVICE);
        useFused = GoogleApiAvailability.getInstance().isGooglePlayServicesAvailable(this) == ConnectionResult.SUCCESS;
        if (useFused) {
            fused = LocationServices.getFusedLocationProviderClient(this);
            fusedCb = new LocationCallback() {
                @Override
                public void onLocationResult(LocationResult result) {
                    for (Location l : result.getLocations()) onLocation(l);
                }
            };
        }
        lmListener = new LocationListener() {
            @Override public void onLocationChanged(Location l) { onLocation(l); }
            @Override public void onProviderEnabled(String p) {}
            @Override public void onProviderDisabled(String p) {}
            @Override public void onStatusChanged(String p, int s, android.os.Bundle b) {}
        };
    }

    @Override
    public int onStartCommand(Intent intent, int flags, int startId) {
        if (intent != null && ACTION_STOP.equals(intent.getAction())) {
            Prefs.setSharing(this, false);
            stopSelfNow();
            return START_NOT_STICKY;
        }
        // startForegroundService ile başlatıldıysa 5 sn içinde bildirim göstermek zorunlu
        if (!goForeground()) return START_NOT_STICKY;

        if (!Prefs.isSharing(this) || !Prefs.configured(this) || !hasLocationPermission(this)) {
            stopSelfNow();
            return START_NOT_STICKY;
        }
        if (!running) {
            running = true;
            registerScreenReceiver();
            lastScreen = screenState();
            fastMode = true;
            lastMovingAt = System.currentTimeMillis();
            startLocation();
            handler.post(heartbeat);
            http = new OkHttpClient.Builder().pingInterval(40, TimeUnit.SECONDS).retryOnConnectionFailure(true).build();
            connectWs();
            watchNetwork();
        }
        sendNow();
        return START_STICKY; // sistem kapatırsa yeniden başlat
    }

    private boolean goForeground() {
        try {
            Notification n = buildNotification();
            if (Build.VERSION.SDK_INT >= 29) {
                startForeground(NOTIF_ID, n, ServiceInfo.FOREGROUND_SERVICE_TYPE_LOCATION);
            } else {
                startForeground(NOTIF_ID, n);
            }
            return true;
        } catch (Exception e) {
            Log.w(TAG, "Ön plana alınamadı (izin eksik olabilir)", e);
            stopSelf();
            return false;
        }
    }

    private void stopSelfNow() {
        if (Build.VERSION.SDK_INT >= 24) stopForeground(STOP_FOREGROUND_REMOVE);
        else stopForeground(true);
        stopSelf();
    }

    @Override
    public void onDestroy() {
        running = false;
        handler.removeCallbacksAndMessages(null);
        stopLocation();
        if (screenRx != null) {
            try { unregisterReceiver(screenRx); } catch (Exception ignored) {}
            screenRx = null;
        }
        closeWs();
        if (netCb != null) {
            try { ((ConnectivityManager) getSystemService(CONNECTIVITY_SERVICE)).unregisterNetworkCallback(netCb); } catch (Exception ignored) {}
            netCb = null;
        }
        if (!Prefs.isSharing(this) && Prefs.configured(this)) {
            // Paylaşım durduruldu: konumu gruptan sil
            final String url = Prefs.server(this) + "/api/stop";
            final JSONObject body = baseJson();
            net.execute(() -> post(url, body));
        }
        net.shutdown();
        super.onDestroy();
    }

    // ------------------------------------------------------------------ Konum
    private void startLocation() {
        stopLocation();
        long interval = fastMode ? FAST_MS : SLOW_MS;
        try {
            if (useFused) {
                LocationRequest req = new LocationRequest.Builder(Priority.PRIORITY_HIGH_ACCURACY, interval)
                    .setMinUpdateIntervalMillis(fastMode ? 1_000 : 5_000)
                    .setWaitForAccurateLocation(false)
                    .build();
                fused.requestLocationUpdates(req, fusedCb, Looper.getMainLooper());
            } else {
                // Google Play Hizmetleri olmayan telefonlar (ör. yeni Huawei) için yedek
                if (lm.isProviderEnabled(LocationManager.GPS_PROVIDER)) {
                    lm.requestLocationUpdates(LocationManager.GPS_PROVIDER, interval, 0, lmListener, Looper.getMainLooper());
                }
                if (lm.isProviderEnabled(LocationManager.NETWORK_PROVIDER)) {
                    lm.requestLocationUpdates(LocationManager.NETWORK_PROVIDER, interval, 0, lmListener, Looper.getMainLooper());
                }
            }
        } catch (SecurityException e) {
            Log.w(TAG, "Konum izni yok", e);
        } catch (Exception e) {
            Log.w(TAG, "Konum başlatılamadı", e);
        }
    }

    private void stopLocation() {
        try { if (fused != null && fusedCb != null) fused.removeLocationUpdates(fusedCb); } catch (Exception ignored) {}
        try { if (lm != null) lm.removeUpdates(lmListener); } catch (Exception ignored) {}
    }

    private void onLocation(Location loc) {
        if (loc == null) return;
        // Yedek modda: yakın zamanda daha iyi GPS konumu varken kaba ağ konumunu kullanma
        if (!useFused && last != null && LocationManager.NETWORK_PROVIDER.equals(loc.getProvider())
            && LocationManager.GPS_PROVIDER.equals(last.getProvider())
            && loc.getTime() - last.getTime() < 20_000 && loc.getAccuracy() > last.getAccuracy()) {
            return;
        }
        long now = System.currentTimeMillis();
        boolean moving = loc.hasSpeed() ? loc.getSpeed() > 0.7f
            : (last != null && loc.distanceTo(last) > Math.max(15f, loc.getAccuracy()));
        last = loc;

        // Pil tasarrufu: 2 dk hareketsizse seyrek, hareket başlayınca sık konum al
        if (moving) lastMovingAt = now;
        if (fastMode && now - lastMovingAt > STILL_AFTER_MS) {
            fastMode = false;
            startLocation();
        } else if (!fastMode && moving) {
            fastMode = true;
            startLocation();
        }

        if (now - lastSentAt >= MIN_SEND_GAP_MS) sendNow();
    }

    // ------------------------------------------------------------------ Ekran (telefonda mı?)
    private void registerScreenReceiver() {
        screenRx = new BroadcastReceiver() {
            @Override
            public void onReceive(Context c, Intent i) {
                String s = screenState();
                if (!s.equals(lastScreen)) {
                    lastScreen = s;
                    sendNow();
                }
            }
        };
        IntentFilter f = new IntentFilter();
        f.addAction(Intent.ACTION_SCREEN_ON);
        f.addAction(Intent.ACTION_SCREEN_OFF);
        f.addAction(Intent.ACTION_USER_PRESENT);
        ContextCompat.registerReceiver(this, screenRx, f, ContextCompat.RECEIVER_NOT_EXPORTED);
    }

    /** in_use: ekran açık ve kilit açık (telefonla uğraşıyor) · locked: ekran açık ama kilitli · off: ekran kapalı */
    private String screenState() {
        PowerManager pm = (PowerManager) getSystemService(POWER_SERVICE);
        KeyguardManager km = (KeyguardManager) getSystemService(KEYGUARD_SERVICE);
        boolean on = pm != null && pm.isInteractive();
        boolean locked = km != null && km.isKeyguardLocked();
        if (!on) return "off";
        return locked ? "locked" : "in_use";
    }

    // ------------------------------------------------------------------ Gönderim
    private final Runnable heartbeat = new Runnable() {
        @Override
        public void run() {
            String s = screenState();
            if (!s.equals(lastScreen)) { lastScreen = s; sendNow(); }
            else if (System.currentTimeMillis() - lastSentAt >= HEARTBEAT_MS) sendNow();
            if (ws == null && !wsReconnectPending) connectWs();
            handler.postDelayed(this, 30_000);
        }
    };

    private JSONObject baseJson() {
        JSONObject o = new JSONObject();
        try {
            o.put("group", Prefs.group(this));
            o.put("clientId", Prefs.clientId(this));
            o.put("name", Prefs.name(this));
            o.put("color", Prefs.color(this));
        } catch (Exception ignored) {}
        return o;
    }

    private void sendNow() {
        if (!Prefs.configured(this)) return;
        lastSentAt = System.currentTimeMillis();
        JSONObject o = baseJson();
        try {
            o.put("screen", screenState());
            Intent b = registerReceiver(null, new IntentFilter(Intent.ACTION_BATTERY_CHANGED));
            if (b != null) {
                int level = b.getIntExtra(BatteryManager.EXTRA_LEVEL, -1);
                int scale = b.getIntExtra(BatteryManager.EXTRA_SCALE, 100);
                int status = b.getIntExtra(BatteryManager.EXTRA_STATUS, -1);
                if (level >= 0 && scale > 0) o.put("battery", level * 100 / scale);
                o.put("charging", status == BatteryManager.BATTERY_STATUS_CHARGING || status == BatteryManager.BATTERY_STATUS_FULL);
            }
            Location l = last;
            // 5 dakikadan eski konumu yeni gibi gönderme
            if (l != null && ageMs(l) < 5 * 60_000) {
                o.put("lat", l.getLatitude());
                o.put("lng", l.getLongitude());
                o.put("acc", l.hasAccuracy() ? l.getAccuracy() : JSONObject.NULL);
                o.put("speed", l.hasSpeed() ? l.getSpeed() : JSONObject.NULL);
                o.put("heading", l.hasBearing() && l.hasSpeed() && l.getSpeed() > 1 ? l.getBearing() : JSONObject.NULL);
            }
        } catch (Exception ignored) {}
        final String url = Prefs.server(this) + "/api/loc";
        net.execute(() -> {
            if (!post(url, o)) lastSentAt = 0; // başarısızsa bir sonraki konumda hemen tekrar dene
        });
    }

    private static long ageMs(Location l) {
        if (Build.VERSION.SDK_INT >= 17) {
            return (SystemClock.elapsedRealtimeNanos() - l.getElapsedRealtimeNanos()) / 1_000_000L;
        }
        return System.currentTimeMillis() - l.getTime();
    }

    private boolean post(String url, JSONObject body) {
        PowerManager pm = (PowerManager) getSystemService(POWER_SERVICE);
        PowerManager.WakeLock wl = pm.newWakeLock(PowerManager.PARTIAL_WAKE_LOCK, "KonumTakip:gonder");
        wl.acquire(20_000);
        HttpURLConnection c = null;
        try {
            c = (HttpURLConnection) new URL(url).openConnection();
            c.setConnectTimeout(10_000);
            c.setReadTimeout(10_000);
            c.setRequestMethod("POST");
            c.setDoOutput(true);
            c.setRequestProperty("Content-Type", "application/json; charset=utf-8");
            byte[] data = body.toString().getBytes(StandardCharsets.UTF_8);
            c.setFixedLengthStreamingMode(data.length);
            try (OutputStream os = c.getOutputStream()) { os.write(data); }
            int code = c.getResponseCode();
            return code >= 200 && code < 300;
        } catch (Exception e) {
            Log.w(TAG, "Gönderilemedi: " + e.getMessage());
            return false;
        } finally {
            if (c != null) c.disconnect();
            if (wl.isHeld()) wl.release();
        }
    }

    // ------------------------------------------------------------------ Bildirim
    private void createChannel() {
        if (Build.VERSION.SDK_INT >= 26) {
            NotificationChannel ch = new NotificationChannel(CHANNEL, "Konum paylaşımı", NotificationManager.IMPORTANCE_LOW);
            ch.setDescription("Konum paylaşılırken gösterilir");
            ch.setShowBadge(false);
            NotificationManager nm = (NotificationManager) getSystemService(NOTIFICATION_SERVICE);
            nm.createNotificationChannel(ch);

            NotificationChannel alerts = new NotificationChannel(CH_ALERTS, "Uyarılar (bölge, şarj, hız)", NotificationManager.IMPORTANCE_DEFAULT);
            alerts.enableVibration(true);
            nm.createNotificationChannel(alerts);

            NotificationChannel nudge = new NotificationChannel(CH_NUDGE, "Titreşimli bildirimler", NotificationManager.IMPORTANCE_HIGH);
            nudge.enableVibration(true);
            nudge.setVibrationPattern(new long[]{0, 300, 150, 300, 150, 300});
            nm.createNotificationChannel(nudge);

            NotificationChannel sos = new NotificationChannel(CH_SOS, "🆘 Acil durum", NotificationManager.IMPORTANCE_HIGH);
            sos.enableVibration(true);
            sos.setVibrationPattern(SOS_PATTERN);
            sos.enableLights(true);
            sos.setSound(RingtoneManager.getDefaultUri(RingtoneManager.TYPE_ALARM),
                new AudioAttributes.Builder().setUsage(AudioAttributes.USAGE_ALARM)
                    .setContentType(AudioAttributes.CONTENT_TYPE_SONIFICATION).build());
            nm.createNotificationChannel(sos);
        }
    }

    private static final long[] SOS_PATTERN = {0, 800, 300, 800, 300, 800, 300, 800, 300, 800};

    // ------------------------------------------------------------------ Bildirim bağlantısı
    private void connectWs() {
        if (ws != null || !Prefs.configured(this) || http == null) return;
        wsReconnectPending = false;
        String url = Prefs.server(this).replaceFirst("(?i)^http", "ws") + "/ws";
        try {
            ws = http.newWebSocket(new Request.Builder().url(url).build(), new WebSocketListener() {
                @Override
                public void onOpen(WebSocket socket, Response response) {
                    wsRetry = 0;
                    JSONObject j = baseJson();
                    try { j.put("type", "join"); j.put("role", "service"); } catch (Exception ignored) {}
                    socket.send(j.toString());
                }

                @Override
                public void onMessage(WebSocket socket, String text) {
                    try {
                        JSONObject msg = new JSONObject(text);
                        if ("notify".equals(msg.optString("type"))) {
                            JSONObject ev = msg.getJSONObject("event");
                            handler.post(() -> showEvent(ev));
                        }
                    } catch (Exception ignored) {}
                }

                @Override
                public void onClosed(WebSocket socket, int code, String reason) { onWsDown(socket); }

                @Override
                public void onFailure(WebSocket socket, Throwable t, Response response) { onWsDown(socket); }
            });
        } catch (Exception e) {
            ws = null;
            scheduleWsReconnect();
        }
    }

    private void onWsDown(WebSocket socket) {
        handler.post(() -> {
            if (ws == socket) ws = null;
            if (running) scheduleWsReconnect();
        });
    }

    private void scheduleWsReconnect() {
        if (wsReconnectPending || !running) return;
        wsReconnectPending = true;
        long delay = Math.min(60_000L, 2_000L << Math.min(wsRetry++, 5));
        handler.postDelayed(() -> { wsReconnectPending = false; if (running) connectWs(); }, delay);
    }

    private void closeWs() {
        if (ws != null) { try { ws.close(1000, "dur"); } catch (Exception ignored) {} ws = null; }
        if (http != null) { http.dispatcher().executorService().shutdown(); http = null; }
    }

    private void watchNetwork() {
        try {
            ConnectivityManager cm = (ConnectivityManager) getSystemService(CONNECTIVITY_SERVICE);
            netCb = new ConnectivityManager.NetworkCallback() {
                @Override
                public void onAvailable(Network network) {
                    // İnternet geri gelince hemen bağlan ve konumu gönder
                    handler.post(() -> {
                        wsRetry = 0;
                        if (ws == null) { wsReconnectPending = false; connectWs(); }
                        sendNow();
                    });
                }
            };
            cm.registerDefaultNetworkCallback(netCb);
        } catch (Exception ignored) {}
    }

    /** Sunucudan gelen olayı telefon bildirimi olarak göster */
    private void showEvent(JSONObject ev) {
        String kind = ev.optString("kind");
        String pref = "online".equals(kind) ? "offline" : kind;
        if (!"sos".equals(kind) && !"nudge".equals(kind) && !Prefs.get(this).getBoolean("notif_" + pref, true)) return;

        String channel = "sos".equals(kind) ? CH_SOS : "nudge".equals(kind) ? CH_NUDGE : CH_ALERTS;
        String title = ev.optString("title"), body = ev.optString("body");
        Intent open = new Intent(this, MainActivity.class)
            .addFlags(Intent.FLAG_ACTIVITY_SINGLE_TOP)
            .putExtra("focus", ev.optString("about", ""));
        int id = notifSeq++;
        PendingIntent pi = PendingIntent.getActivity(this, id, open, PendingIntent.FLAG_UPDATE_CURRENT | PendingIntent.FLAG_IMMUTABLE);
        NotificationCompat.Builder b = new NotificationCompat.Builder(this, channel)
            .setSmallIcon(R.drawable.ic_notif)
            .setContentTitle(title)
            .setContentText(body)
            .setStyle(new NotificationCompat.BigTextStyle().bigText(body))
            .setContentIntent(pi)
            .setAutoCancel(true)
            .setWhen(System.currentTimeMillis())
            .setShowWhen(true);
        if ("sos".equals(kind)) {
            b.setPriority(NotificationCompat.PRIORITY_MAX).setCategory(NotificationCompat.CATEGORY_ALARM)
                .setColor(0xFFDC2626).setVibrate(SOS_PATTERN);
        } else if ("nudge".equals(kind)) {
            b.setPriority(NotificationCompat.PRIORITY_HIGH).setCategory(NotificationCompat.CATEGORY_MESSAGE).setColor(0xFF7C3AED);
        } else {
            b.setPriority(NotificationCompat.PRIORITY_DEFAULT).setCategory(NotificationCompat.CATEGORY_STATUS);
        }
        try { androidx.core.app.NotificationManagerCompat.from(this).notify(id, b.build()); }
        catch (SecurityException e) { Log.w(TAG, "Bildirim izni yok"); }

        // Kanal titreşimi kapatılmış olsa bile SOS ve dürtmede titret
        if ("sos".equals(kind) || "nudge".equals(kind)) {
            try {
                Vibrator v = (Vibrator) getSystemService(VIBRATOR_SERVICE);
                long[] pattern = "sos".equals(kind) ? SOS_PATTERN : new long[]{0, 300, 150, 300, 150, 300};
                if (v != null) v.vibrate(VibrationEffect.createWaveform(pattern, -1));
            } catch (Exception ignored) {}
        }
    }

    private Notification buildNotification() {
        int flags = PendingIntent.FLAG_UPDATE_CURRENT | PendingIntent.FLAG_IMMUTABLE;
        PendingIntent open = PendingIntent.getActivity(this, 0,
            new Intent(this, MainActivity.class).addFlags(Intent.FLAG_ACTIVITY_SINGLE_TOP), flags);
        PendingIntent stop = PendingIntent.getService(this, 1,
            new Intent(this, LocationService.class).setAction(ACTION_STOP), flags);
        return new NotificationCompat.Builder(this, CHANNEL)
            .setSmallIcon(R.drawable.ic_notif)
            .setContentTitle("Konum paylaşılıyor")
            .setContentText("Grup: " + Prefs.group(this))
            .setContentIntent(open)
            .addAction(0, "Durdur", stop)
            .setOngoing(true)
            .setOnlyAlertOnce(true)
            .setPriority(NotificationCompat.PRIORITY_LOW)
            .setCategory(NotificationCompat.CATEGORY_SERVICE)
            .setForegroundServiceBehavior(NotificationCompat.FOREGROUND_SERVICE_IMMEDIATE)
            .build();
    }
}
