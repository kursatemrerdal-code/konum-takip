#!/usr/bin/env bash
# Ekran dosyalarını (public/) Android uygulamasına kopyalar ve APK derler.
set -euo pipefail
cd "$(dirname "$0")/.."
WWW=android/app/src/main/assets/www
rm -rf "$WWW" && mkdir -p "$WWW/vendor/leaflet"
cp public/index.html public/app.js public/features.js public/gpsfilter.js public/style.css public/icon.svg "$WWW/"
cp -r node_modules/leaflet/dist/leaflet.js node_modules/leaflet/dist/leaflet.css node_modules/leaflet/dist/images "$WWW/vendor/leaflet/"
cd android
GRADLE=${GRADLE:-gradle}
$GRADLE assembleRelease --no-daemon -q
cp app/build/outputs/apk/release/app-release.apk ../KonumTakip.apk
echo "APK hazır: $(cd .. && pwd)/KonumTakip.apk"
