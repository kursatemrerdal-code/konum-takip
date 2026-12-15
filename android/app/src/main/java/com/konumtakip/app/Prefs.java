package com.konumtakip.app;

import android.content.Context;
import android.content.SharedPreferences;

/** Paylaşım ayarları: servis, uygulama kapalıyken de bunları okur. */
final class Prefs {
    private Prefs() {}

    static SharedPreferences get(Context c) {
        return c.getSharedPreferences("konum", Context.MODE_PRIVATE);
    }

    static boolean isSharing(Context c) { return get(c).getBoolean("sharing", false); }

    static void setSharing(Context c, boolean on) { get(c).edit().putBoolean("sharing", on).apply(); }

    static String server(Context c) { return get(c).getString("server", ""); }
    static String group(Context c) { return get(c).getString("group", ""); }
    static String clientId(Context c) { return get(c).getString("clientId", ""); }
    static String name(Context c) { return get(c).getString("name", ""); }
    static String color(Context c) { return get(c).getString("color", "#3b82f6"); }

    static void save(Context c, String server, String group, String clientId, String name, String color) {
        get(c).edit()
            .putString("server", server)
            .putString("group", group)
            .putString("clientId", clientId)
            .putString("name", name)
            .putString("color", color)
            .apply();
    }

    static boolean configured(Context c) {
        return !server(c).isEmpty() && !group(c).isEmpty() && !clientId(c).isEmpty();
    }
}
