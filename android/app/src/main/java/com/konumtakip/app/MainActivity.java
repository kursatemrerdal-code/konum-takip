package com.konumtakip.app;

import android.Manifest;
import android.annotation.SuppressLint;
import android.app.Activity;
import android.content.Intent;
import android.content.pm.PackageManager;
import android.graphics.Color;
import android.net.Uri;
import android.os.Build;
import android.os.Bundle;
import android.os.PowerManager;
import android.provider.Settings;
import android.webkit.JavascriptInterface;
import android.webkit.WebChromeClient;
import android.webkit.WebResourceRequest;
import android.webkit.WebResourceResponse;
import android.webkit.WebSettings;
import android.webkit.WebView;
import android.webkit.WebViewClient;
import android.widget.FrameLayout;

import androidx.core.app.ActivityCompat;
import androidx.core.app.NotificationManagerCompat;
import androidx.core.content.ContextCompat;
import androidx.core.graphics.Insets;
import androidx.core.view.ViewCompat;
import androidx.core.view.WindowInsetsCompat;
import androidx.webkit.WebViewAssetLoader;

import org.json.JSONObject;

/** Ana ekran: haritayı (assets/www) gösterir, izinleri ister, servisi başlatır/durdurur. */
public class MainActivity extends Activity {
    private static final String HOST = "appassets.androidplatform.net";
    private static final int REQ_LOC = 1, REQ_BG = 2, REQ_NOTIF = 3;

    private WebView web;
    private volatile String pendingFocus = null; // bildirimden açılınca gösterilecek kişi

    @SuppressLint({"SetJavaScriptEnabled", "AddJavascriptInterface"})
    @Override
    protected void onCreate(Bundle savedInstanceState) {
        super.onCreate(savedInstanceState);
        pendingFocus = getIntent().getStringExtra("focus");

        FrameLayout root = new FrameLayout(this);
        root.setBackgroundColor(Color.parseColor("#0F172A"));
        web = new WebView(this);
        root.addView(web, new FrameLayout.LayoutParams(-1, -1));
        setContentView(root);

        // Durum çubuğu / gezinme çubuğu / klavye altına içerik girmesin
        ViewCompat.setOnApplyWindowInsetsListener(root, (v, insets) -> {
            Insets b = insets.getInsets(WindowInsetsCompat.Type.systemBars() | WindowInsetsCompat.Type.ime()
                | WindowInsetsCompat.Type.displayCutout());
            v.setPadding(b.left, b.top, b.right, b.bottom);
            return WindowInsetsCompat.CONSUMED;
        });

        WebViewAssetLoader loader = new WebViewAssetLoader.Builder()
            .addPathHandler("/assets/", new WebViewAssetLoader.AssetsPathHandler(this))
            .build();

        WebSettings s = web.getSettings();
        s.setJavaScriptEnabled(true);
        s.setDomStorageEnabled(true);
        s.setMixedContentMode(WebSettings.MIXED_CONTENT_ALWAYS_ALLOW); // http sunucu ile test için
        s.setAllowFileAccess(false);

        web.setWebViewClient(new WebViewClient() {
            @Override
            public WebResourceResponse shouldInterceptRequest(WebView view, WebResourceRequest req) {
                return loader.shouldInterceptRequest(req.getUrl());
            }

            @Override
            public boolean shouldOverrideUrlLoading(WebView view, WebResourceRequest req) {
                Uri u = req.getUrl();
                if (HOST.equals(u.getHost())) return false;
                // Yol tarifi vb. bağlantılar Google Haritalar / tarayıcıda açılsın
                try { startActivity(new Intent(Intent.ACTION_VIEW, u)); } catch (Exception ignored) {}
                return true;
            }
        });
        web.setWebChromeClient(new WebChromeClient()); // alert/confirm pencereleri için
        web.addJavascriptInterface(new Bridge(), "Native");
        web.loadUrl("https://" + HOST + "/assets/www/index.html");
    }

    @Override
    protected void onNewIntent(Intent intent) {
        super.onNewIntent(intent);
        String f = intent.getStringExtra("focus");
        if (f != null && !f.isEmpty() && web != null) {
            String safe = f.replaceAll("[^A-Za-z0-9-]", "");
            web.post(() -> web.evaluateJavascript("window.focusMember && window.focusMember('" + safe + "')", null));
        }
    }

    @Override
    protected void onResume() {
        super.onResume();
        // Paylaşım açık olmalıyken servis bir şekilde kapanmışsa yeniden başlat
        if (Prefs.isSharing(this) && Prefs.configured(this) && !LocationService.running
            && LocationService.hasLocationPermission(this)) {
            LocationService.start(this);
        }
        notifyState();
    }

    @Override
    public void onRequestPermissionsResult(int requestCode, String[] permissions, int[] grantResults) {
        super.onRequestPermissionsResult(requestCode, permissions, grantResults);
        notifyState();
    }

    @SuppressWarnings("deprecation")
    @Override
    public void onBackPressed() {
        moveTaskToBack(true); // uygulamayı kapatma, arka plana al
    }

    private void notifyState() {
        if (web != null) web.post(() -> web.evaluateJavascript("window.onNativeState && window.onNativeState()", null));
    }

    private boolean granted(String p) {
        return ContextCompat.checkSelfPermission(this, p) == PackageManager.PERMISSION_GRANTED;
    }

    /** Daha önce sorulup kalıcı reddedildiyse ayarlar sayfasını aç, değilse izin penceresi göster. */
    private void askOrSettings(String key, String[] perms, int code) {
        boolean asked = Prefs.get(this).getBoolean("asked_" + key, false);
        boolean rationale = ActivityCompat.shouldShowRequestPermissionRationale(this, perms[0]);
        if (asked && !rationale && !granted(perms[0])) {
            openAppSettings();
        } else {
            Prefs.get(this).edit().putBoolean("asked_" + key, true).apply();
            ActivityCompat.requestPermissions(this, perms, code);
        }
    }

    private void openAppSettings() {
        try {
            startActivity(new Intent(Settings.ACTION_APPLICATION_DETAILS_SETTINGS, Uri.parse("package:" + getPackageName())));
        } catch (Exception ignored) {}
    }

    /** Ekrandaki JavaScript'in çağırdığı yerel fonksiyonlar (window.Native) */
    private class Bridge {
        @JavascriptInterface
        public String getState() {
            JSONObject o = new JSONObject();
            try {
                boolean fine = granted(Manifest.permission.ACCESS_FINE_LOCATION);
                boolean bg = Build.VERSION.SDK_INT < 29 || granted(Manifest.permission.ACCESS_BACKGROUND_LOCATION);
                boolean notif = NotificationManagerCompat.from(MainActivity.this).areNotificationsEnabled()
                    && (Build.VERSION.SDK_INT < 33 || granted(Manifest.permission.POST_NOTIFICATIONS));
                PowerManager pm = (PowerManager) getSystemService(POWER_SERVICE);
                boolean battery = pm != null && pm.isIgnoringBatteryOptimizations(getPackageName());
                o.put("fine", fine);
                o.put("coarse", granted(Manifest.permission.ACCESS_COARSE_LOCATION));
                o.put("background", bg);
                o.put("notif", notif);
                o.put("battery", battery);
                o.put("sharing", Prefs.isSharing(MainActivity.this));
                o.put("running", LocationService.running);
                o.put("sdk", Build.VERSION.SDK_INT);
            } catch (Exception ignored) {}
            return o.toString();
        }

        @JavascriptInterface
        public void requestLocation() {
            runOnUiThread(() -> askOrSettings("loc",
                new String[]{Manifest.permission.ACCESS_FINE_LOCATION, Manifest.permission.ACCESS_COARSE_LOCATION}, REQ_LOC));
        }

        @JavascriptInterface
        public void requestBackground() {
            runOnUiThread(() -> {
                if (Build.VERSION.SDK_INT < 29) { notifyState(); return; }
                if (!granted(Manifest.permission.ACCESS_FINE_LOCATION)) { requestLocation(); return; }
                askOrSettings("bg", new String[]{Manifest.permission.ACCESS_BACKGROUND_LOCATION}, REQ_BG);
            });
        }

        @JavascriptInterface
        public void requestNotifications() {
            runOnUiThread(() -> {
                if (Build.VERSION.SDK_INT >= 33 && !granted(Manifest.permission.POST_NOTIFICATIONS)) {
                    askOrSettings("notif", new String[]{Manifest.permission.POST_NOTIFICATIONS}, REQ_NOTIF);
                } else {
                    try {
                        startActivity(new Intent(Settings.ACTION_APP_NOTIFICATION_SETTINGS)
                            .putExtra(Settings.EXTRA_APP_PACKAGE, getPackageName()));
                    } catch (Exception e) { openAppSettings(); }
                }
            });
        }

        @SuppressLint("BatteryLife")
        @JavascriptInterface
        public void requestBattery() {
            runOnUiThread(() -> {
                try {
                    startActivity(new Intent(Settings.ACTION_REQUEST_IGNORE_BATTERY_OPTIMIZATIONS,
                        Uri.parse("package:" + getPackageName())));
                } catch (Exception e) {
                    try { startActivity(new Intent(Settings.ACTION_IGNORE_BATTERY_OPTIMIZATION_SETTINGS)); }
                    catch (Exception e2) { openAppSettings(); }
                }
            });
        }

        @JavascriptInterface
        public String consumeFocus() {
            String f = pendingFocus;
            pendingFocus = null;
            return f == null ? "" : f;
        }

        @JavascriptInterface
        public void setNotifPrefs(String json) {
            try {
                JSONObject o = new JSONObject(json);
                Prefs.get(MainActivity.this).edit()
                    .putBoolean("notif_zone", o.optBoolean("zone", true))
                    .putBoolean("notif_battery", o.optBoolean("battery", true))
                    .putBoolean("notif_offline", o.optBoolean("offline", true))
                    .putBoolean("notif_speed", o.optBoolean("speed", true))
                    .apply();
            } catch (Exception ignored) {}
        }

        @JavascriptInterface
        public void openSettings() { runOnUiThread(MainActivity.this::openAppSettings); }

        @JavascriptInterface
        public void startSharing(String json) {
            runOnUiThread(() -> {
                try {
                    JSONObject o = new JSONObject(json);
                    Prefs.save(MainActivity.this,
                        o.optString("server").replaceAll("/+$", ""), o.optString("group"),
                        o.optString("clientId"), o.optString("name"), o.optString("color", "#3b82f6"));
                } catch (Exception ignored) {}
                if (!LocationService.hasLocationPermission(MainActivity.this)) { requestLocation(); return; }
                Prefs.setSharing(MainActivity.this, true);
                LocationService.start(MainActivity.this);
                notifyState();
            });
        }

        @JavascriptInterface
        public void stopSharing() {
            runOnUiThread(() -> {
                Prefs.setSharing(MainActivity.this, false);
                // Servis çalışıyorsa onDestroy'da sunucuya "durdu" bildirir
                stopService(new Intent(MainActivity.this, LocationService.class));
                notifyState();
            });
        }

        @JavascriptInterface
        public void share(String text) {
            runOnUiThread(() -> {
                Intent i = new Intent(Intent.ACTION_SEND).setType("text/plain").putExtra(Intent.EXTRA_TEXT, text);
                try { startActivity(Intent.createChooser(i, "Davet et")); } catch (Exception ignored) {}
            });
        }
    }
}
