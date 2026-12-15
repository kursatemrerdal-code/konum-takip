// GPS KAYMA FİLTRESİ (sunucu ve istemci ortak kullanır)
// Telefon GPS'i dururken bile birkaç metre "titrer", binaların arasında
// ya da kapalı alanda bazen yüzlerce metre "zıplar". Bu filtre:
//  1. Çok kötü hassasiyetli okumaları atar
//  2. Fiziksel olarak imkânsız zıplamaları atar
//  3. Kalman filtresi + hız tahmini ile okumaları birleştirir
//  4. Kişi duruyorsa noktayı sabitler (titreme olmaz)
(function (root) {
  const EARTH_R = 6371000;
  const toRad = (d) => (d * Math.PI) / 180;

  function distM(a, b) {
    const dLat = toRad(b.lat - a.lat), dLng = toRad(b.lng - a.lng);
    const h = Math.sin(dLat / 2) ** 2 + Math.cos(toRad(a.lat)) * Math.cos(toRad(b.lat)) * Math.sin(dLng / 2) ** 2;
    return 2 * EARTH_R * Math.asin(Math.sqrt(h));
  }

  function createGpsFilter() {
    return {
      MAX_ACC: 65,     // ±65 m'den kötü okumalar (daha iyisi varken) atılır
      MAX_SPEED: 70,   // m/s (~250 km/s) üstü zıplama imkânsız kabul edilir
      state: null,
      shown: null,
      rejects: 0,

      reset() { this.state = null; this.shown = null; this.rejects = 0; },

      // raw: { lat, lng, acc, speed, ts } -> { lat, lng, acc } ya da null (atıldı)
      process(raw) {
        const now = raw.ts;
        const acc = Math.max(raw.acc || 50, 3);
        const s = this.state;

        if (!s) {
          this.state = { lat: raw.lat, lng: raw.lng, var: acc * acc, ts: now, vx: 0, vy: 0 };
          this.shown = { lat: raw.lat, lng: raw.lng };
          return this.output();
        }

        const dt = Math.max((now - s.ts) / 1000, 0.5);
        const curAcc = Math.sqrt(s.var);

        // 1) Kötü hassasiyet
        if (acc > this.MAX_ACC && curAcc < acc && dt < 60) return this.reject();

        // 2) İmkânsız zıplama
        const d = distM(s, raw);
        const impliedSpeed = Math.max(0, d - acc - curAcc) / dt;
        if (impliedSpeed > this.MAX_SPEED && this.rejects < 5) return this.reject();
        if (this.rejects >= 5 && impliedSpeed > this.MAX_SPEED) {
          // Üst üste hep aynı yeri gösteriyorsa gerçekten oradayız (ör. tünelden çıkış)
          this.reset();
          return this.process(raw);
        }
        // Uzun süre veri gelmediyse (telefon kapalıydı vb.) baştan başla
        if (dt > 600) { this.reset(); return this.process(raw); }
        this.rejects = 0;

        // 3) Kalman + hız tahmini
        const mPerLat = 111320, mPerLng = 111320 * Math.cos(toRad(s.lat));
        if (raw.speed === 0) { s.vx *= 0.3; s.vy *= 0.3; }
        s.lat += (s.vy * dt) / mPerLat;
        s.lng += (s.vx * dt) / mPerLng;
        const q = raw.speed != null && raw.speed > 0 ? Math.max(raw.speed, 1) : 3;
        s.var += dt * q * q;
        const k = s.var / (s.var + acc * acc);
        const ry = (raw.lat - s.lat) * mPerLat, rx = (raw.lng - s.lng) * mPerLng;
        s.lat += (k * ry) / mPerLat;
        s.lng += (k * rx) / mPerLng;
        const beta = (k * k) / (2 - k);
        s.vx += (beta * rx) / dt;
        s.vy += (beta * ry) / dt;
        const v = Math.hypot(s.vx, s.vy);
        if (v > this.MAX_SPEED) { s.vx *= this.MAX_SPEED / v; s.vy *= this.MAX_SPEED / v; }
        s.var = (1 - k) * s.var;
        s.ts = now;

        // 4) Durma algılama
        const moving = raw.speed != null && raw.speed > 0.8;
        const jitterLimit = Math.max(4, Math.sqrt(s.var) * 0.8);
        if (moving || distM(this.shown, s) > jitterLimit) {
          this.shown = { lat: s.lat, lng: s.lng };
        }
        return this.output();
      },

      reject() { this.rejects++; return null; },
      output() {
        return { lat: this.shown.lat, lng: this.shown.lng, acc: Math.round(Math.sqrt(this.state.var)) };
      },
    };
  }

  const api = { createGpsFilter, distM };
  if (typeof module !== 'undefined' && module.exports) module.exports = api;
  else root.GpsLib = api;
})(typeof self !== 'undefined' ? self : this);
