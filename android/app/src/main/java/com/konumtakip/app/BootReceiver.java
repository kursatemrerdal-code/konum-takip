package com.konumtakip.app;

import android.content.BroadcastReceiver;
import android.content.Context;
import android.content.Intent;

/** Telefon yeniden başlayınca / uygulama güncellenince paylaşımı kaldığı yerden sürdürür. */
public class BootReceiver extends BroadcastReceiver {
    @Override
    public void onReceive(Context context, Intent intent) {
        String a = intent != null ? intent.getAction() : null;
        boolean ok = Intent.ACTION_BOOT_COMPLETED.equals(a)
            || Intent.ACTION_MY_PACKAGE_REPLACED.equals(a)
            || "android.intent.action.QUICKBOOT_POWERON".equals(a);
        if (ok && Prefs.isSharing(context) && Prefs.configured(context)) {
            LocationService.start(context);
        }
    }
}
