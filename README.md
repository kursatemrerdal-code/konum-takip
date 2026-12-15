# 📍 Konum Takip

Aile ve arkadaşlar için 7/24 canlı konum paylaşım uygulaması (Android).

## Özellikler
- **7/24 arka planda çalışır:** Bildirim çubuğunda "Konum paylaşılıyor" bildirimiyle çalışan servis; telefon yeniden başlasa da kendiliğinden devam eder
- **📱 Telefonda:** Kişinin ekranı açık ve kilidi açıksa "Telefonda / Telefonla uğraşıyor (5 dk'dır)" görünür; ekran kapalı/kilitli durumu da görünür
- **🚗 Araçta · 54 km/s:** 23 km/s üstü hızda "Araçta" ve anlık hız; kırmızı ışıkta "bekliyor"; ayrıca 🚶 Yürüyor, 🏃 Hızlı, 🧍 Duruyor
- **Kaymasız konum:** Kötü okumaları ve sahte zıplamaları atan, titremeyi sabitleyen filtre
- Pil seviyesi, şarj durumu, hassasiyet (±m), çevrimdışı uyarısı, Google Haritalar ile yol tarifi
- Hareket yokken pil tasarrufu (daha seyrek konum)
- Konum izni ister; "Durdur" ile paylaşım anında kesilir ve konum gruptan silinir

## Parçalar
| Klasör | Ne |
|---|---|
| `server.js` | Sunucu: konumları grup üyelerine iletir (bir yerde 7/24 çalışmalı) |
| `public/` | Uygulamanın ekranı (harita, liste) |
| `android/` | Android uygulaması (arka plan servisi) |
| `KonumTakip.apk` | Telefona kurulacak uygulama |

## Sunucuyu çalıştırma
```bash
npm install
npm start
```
Test için: bilgisayarda çalıştırıp `cloudflared tunnel --url http://localhost:3000` ile HTTPS adres alın.
Kalıcı kullanım için: Render.com (Build: `npm install`, Start: `npm start`). Uygulama dakikada bir sunucuya bağlandığı için ücretsiz planda uyumaz.

## APK'yı yeniden derleme
Android SDK + Java 17+ gerekir:
```bash
./scripts/build-apk.sh
```
