// Canlı Konum Takip - Sunucu
//  - Uygulama ekranı (harita) WebSocket ile bağlanır ve canlı güncellemeleri alır
//  - Telefondaki arka plan servisi konumu HTTP POST /api/loc ile gönderir ve
//    bildirimleri (bölge, SOS, uyarılar) almak için WebSocket ile bağlı kalır
//  - Bölgeler, ayarlar, rotalar ve son bildirimler data.json dosyasına kaydedilir
const express = require('express');
const http = require('http');
const fs = require('fs');
const path = require('path');
const crypto = require('crypto');
const { WebSocketServer } = require('ws');
const { createGpsFilter, distM } = require('./public/gpsfilter.js');

const PORT = process.env.PORT || 3000;
const DATA_FILE = process.env.DATA_FILE || path.join(__dirname, 'data.json');
const MEMBER_KEEP_MS = 24 * 60 * 60 * 1000;        // 24 saat ses yoksa listeden çıkar
const NATIVE_ONLINE_MS = +process.env.NATIVE_ONLINE_MS || 3 * 60 * 1000;
const OFFLINE_ALERT_MS = +process.env.OFFLINE_ALERT_MS || 15 * 60 * 1000;
const VEHICLE_SPEED = 6.5;                          // m/s (~23 km/s) üstü: araçta
const VEHICLE_HOLD_MS = 3 * 60 * 1000;
const ROUTE_KEEP_MS = 26 * 60 * 60 * 1000;
const ROUTE_MAX = 6000;
const SPEED_ALERT_COOLDOWN = 15 * 60 * 1000;
const MAX_ZONES = 30;
const MAX_EVENTS = 40;

const app = express();
app.use((req, res, next) => {
  res.set('Access-Control-Allow-Origin', '*');
  res.set('Access-Control-Allow-Methods', 'GET, POST, OPTIONS');
  res.set('Access-Control-Allow-Headers', 'Content-Type');
  if (req.method === 'OPTIONS') return res.sendStatus(204);
  next();
});
app.use(express.json({ limit: '8kb' }));
app.use(express.static(path.join(__dirname, 'public')));
app.use('/vendor/leaflet', express.static(path.join(__dirname, 'node_modules/leaflet/dist')));
app.get('/health', (_req, res) => res.json({ ok: true }));

const server = http.createServer(app);
const wss = new WebSocketServer({ server, path: '/ws', maxPayload: 8192 });

// groups: Map<code, { members: Map<id, member>, meta: { zones, speedLimit, rev }, events: [] }>
const groups = new Map();

const clean = (str, max) => String(str || '').replace(/[<>]/g, '').trim().slice(0, max);
const num = (v) => (v === null || v === undefined || v === '' ? null : Number.isFinite(+v) ? +v : null);
const kmh = (ms) => Math.round(ms * 3.6);

function getGroup(code) {
  if (!groups.has(code)) groups.set(code, { members: new Map(), meta: { zones: [], speedLimit: 120, rev: 0 }, events: [] });
  return groups.get(code);
}

function newMember(id) {
  return {
    id, name: 'İsimsiz', color: '#3b82f6', sockets: new Set(), services: new Set(),
    loc: null, sharing: false, native: false, lastSeen: Date.now(), lastPost: 0,
    mode: 'still', lastFastTs: 0, phone: null, filter: createGpsFilter(),
    route: [], zoneIn: {}, alerts: { battery: 0, offline: false, speedAt: 0 },
  };
}

function isOnline(m, now = Date.now()) {
  return m.sockets.size > 0 || m.services.size > 0 || (m.sharing && m.native && now - m.lastPost < NATIVE_ONLINE_MS);
}

function publicMember(m) {
  return {
    id: m.id, name: m.name, color: m.color, loc: m.loc, sharing: m.sharing,
    online: isOnline(m), lastSeen: m.lastSeen, native: m.native,
    mode: m.sharing ? m.mode : null,
    phone: m.sharing && m.native ? m.phone : null,
  };
}

// ----------------- Gönderim yardımcıları -----------------
function sendTo(ws, msg) { if (ws.readyState === 1) ws.send(typeof msg === 'string' ? msg : JSON.stringify(msg)); }

// Harita ekranlarına (UI) yayın
function broadcast(code, msg) {
  const g = groups.get(code);
  if (!g) return;
  const data = JSON.stringify(msg);
  for (const m of g.members.values()) for (const ws of m.sockets) sendTo(ws, data);
}
const announce = (code, m) => {
  m._wasOnline = isOnline(m);
  broadcast(code, { type: 'member', member: publicMember(m) });
};

// Bildirim: hedef üyelerin hem arka plan servisine (sistem bildirimi) hem ekranına (uygulama içi) gider
// kind: zone | battery | offline | online | speed | sos | nudge
function notify(code, { kind, title, body, about, to, except }) {
  const g = groups.get(code);
  if (!g) return;
  const ev = { id: crypto.randomUUID(), kind, title, body, about: about || null, ts: Date.now() };
  if (kind !== 'nudge') {
    g.events.unshift(ev);
    g.events.length = Math.min(g.events.length, MAX_EVENTS);
  }
  const data = JSON.stringify({ type: 'notify', event: ev });
  for (const m of g.members.values()) {
    if (to && m.id !== to) continue;
    if (except && m.id === except) continue;
    for (const ws of m.services) sendTo(ws, data);
    for (const ws of m.sockets) sendTo(ws, data);
  }
  dirty = true;
}

function getMember(code, clientId, name, color) {
  const g = getGroup(code);
  let m = g.members.get(clientId);
  if (!m) { m = newMember(clientId); g.members.set(clientId, m); }
  if (name) m.name = name;
  if (/^#[0-9a-f]{6}$/i.test(color || '')) m.color = color;
  return m;
}

// ----------------- Hareket, bölge, uyarılar -----------------
function updateMotion(m, newLoc, deviceSpeed, now) {
  let speed = deviceSpeed != null && deviceSpeed >= 0 ? deviceSpeed : null;
  if (speed === null && m.loc) {
    const dt = (now - m.loc.ts) / 1000;
    if (dt >= 2 && dt <= 120) speed = distM(m.loc, newLoc) / dt;
  }
  if (speed !== null && speed >= VEHICLE_SPEED) m.lastFastTs = now;
  if (now - m.lastFastTs < VEHICLE_HOLD_MS) m.mode = 'vehicle';
  else if (speed === null) m.mode = m.mode || 'still';
  else if (speed >= 2.8) m.mode = 'fast';
  else if (speed >= 0.6) m.mode = 'walk';
  else m.mode = 'still';
  return speed;
}

function addRoutePoint(m, loc) {
  const r = m.route;
  const last = r[r.length - 1];
  const now = loc.ts;
  if (!last || distM({ lat: last[0], lng: last[1] }, loc) >= 20 || (now - last[2] >= 5 * 60 * 1000 && distM({ lat: last[0], lng: last[1] }, loc) >= 5)) {
    r.push([Math.round(loc.lat * 1e6) / 1e6, Math.round(loc.lng * 1e6) / 1e6, now]);
    while (r.length && (r.length > ROUTE_MAX || now - r[0][2] > ROUTE_KEEP_MS)) r.shift();
    dirty = true;
  }
}

function checkZones(code, m) {
  const g = groups.get(code);
  if (!g || !m.loc) return;
  const acc = Math.min(m.loc.acc || 20, 100);
  for (const z of g.meta.zones) {
    const d = distM(m.loc, z);
    const prev = m.zoneIn[z.id];
    let inside = prev;
    if (d <= z.r) inside = true;
    else if (d > z.r + Math.max(25, acc)) inside = false; // sınırda gidip gelmesin
    if (inside === undefined) inside = false;
    if (prev === undefined) { m.zoneIn[z.id] = inside; continue; } // ilk konumda bildirim yok
    if (inside !== prev) {
      m.zoneIn[z.id] = inside;
      notify(code, {
        kind: 'zone', about: m.id, except: m.id,
        title: inside ? `${z.icon} ${m.name} ${z.name} bölgesine vardı` : `${z.icon} ${m.name} ${z.name} bölgesinden ayrıldı`,
        body: inside ? `${clock()} itibarıyla ${z.name} içinde` : `${clock()} itibarıyla ${z.name} dışında`,
      });
    }
  }
}

function checkAlerts(code, m) {
  const g = groups.get(code);
  const l = m.loc;
  if (!g || !l) return;
  // Pil
  if (l.battery != null && !l.charging) {
    if (l.battery <= 5 && m.alerts.battery > 5) {
      m.alerts.battery = 5;
      notify(code, { kind: 'battery', about: m.id, except: m.id, title: `🪫 ${m.name}: şarj %${l.battery}`, body: 'Telefonu kapanmak üzere' });
    } else if (l.battery <= 15 && m.alerts.battery > 15) {
      m.alerts.battery = 15;
      notify(code, { kind: 'battery', about: m.id, except: m.id, title: `🔋 ${m.name}: şarj azaldı (%${l.battery})`, body: 'Telefonunu şarj etmesi gerekebilir' });
    }
  }
  if (l.battery != null && (l.charging || l.battery >= 25)) m.alerts.battery = 100;
  // Hız
  const limit = g.meta.speedLimit;
  if (limit > 0 && l.speed != null && kmh(l.speed) > limit && Date.now() - m.alerts.speedAt > SPEED_ALERT_COOLDOWN) {
    m.alerts.speedAt = Date.now();
    notify(code, { kind: 'speed', about: m.id, except: m.id, title: `🚨 ${m.name} ${kmh(l.speed)} km/s hızla gidiyor`, body: `Hız sınırı: ${limit} km/s` });
  }
}

function applyLocation(code, m, d, { filter }) {
  const now = Date.now();
  const lat = num(d.lat), lng = num(d.lng);
  if (lat === null || lng === null || Math.abs(lat) > 90 || Math.abs(lng) > 180) return false;
  const acc = num(d.acc);
  let fix = { lat, lng, acc: acc !== null ? Math.round(acc) : null };
  if (filter) {
    fix = m.filter.process({ lat, lng, acc, speed: num(d.speed), ts: now });
    if (!fix) return false;
  }
  const speed = updateMotion(m, fix, num(d.speed), now);
  m.loc = {
    lat: fix.lat, lng: fix.lng, acc: fix.acc,
    speed: speed !== null ? Math.round(speed * 10) / 10 : null,
    heading: num(d.heading) !== null ? Math.round(num(d.heading)) : null,
    battery: num(d.battery) !== null ? Math.round(num(d.battery)) : m.loc?.battery ?? null,
    charging: typeof d.charging === 'boolean' ? d.charging : m.loc?.charging ?? null,
    ts: now,
  };
  m.sharing = true;
  m.lastSeen = now;
  addRoutePoint(m, m.loc);
  checkZones(code, m);
  checkAlerts(code, m);
  return true;
}

function applyScreen(m, screen) {
  if (!['in_use', 'locked', 'off'].includes(screen)) return;
  if (!m.phone || m.phone.state !== screen) m.phone = { state: screen, since: Date.now() };
}

function stopMember(code, m) {
  m.sharing = false; m.loc = null; m.phone = null; m.filter.reset();
  m.zoneIn = {}; m.alerts.offline = false;
  announce(code, m);
}

function clock() {
  return new Date().toLocaleTimeString('tr-TR', { hour: '2-digit', minute: '2-digit', timeZone: 'Europe/Istanbul' });
}

// ----------------- HTTP API (arka plan servisi) -----------------
function memberFromReq(d) {
  const code = clean(d.group, 32).toUpperCase();
  const clientId = clean(d.clientId, 64);
  if (code.length < 4 || !clientId) return {};
  return { code, clientId };
}

app.post('/api/loc', (req, res) => {
  const d = req.body || {};
  const { code, clientId } = memberFromReq(d);
  if (!code) return res.status(400).json({ ok: false });
  const m = getMember(code, clientId, clean(d.name, 24), d.color);
  const now = Date.now();
  if (m.alerts.offline) {
    m.alerts.offline = false;
    notify(code, { kind: 'online', about: m.id, except: m.id, title: `✅ ${m.name} tekrar çevrimiçi`, body: 'Konumu yeniden güncelleniyor' });
  }
  m.native = true;
  m.lastPost = now;
  m.lastSeen = now;
  m.sharing = true;
  applyScreen(m, d.screen);
  if (d.lat != null) applyLocation(code, m, d, { filter: true });
  if (m.loc) {
    if (num(d.battery) !== null) m.loc.battery = Math.round(num(d.battery));
    if (typeof d.charging === 'boolean') m.loc.charging = d.charging;
    checkAlerts(code, m);
  }
  announce(code, m);
  res.json({ ok: true });
});

app.post('/api/stop', (req, res) => {
  const { code, clientId } = memberFromReq(req.body || {});
  const m = code && groups.get(code)?.members.get(clientId);
  if (m) stopMember(code, m);
  res.json({ ok: true });
});

// Gün içi rota: ?group=&id=&since=
app.get('/api/route', (req, res) => {
  const code = clean(req.query.group, 32).toUpperCase();
  const m = groups.get(code)?.members.get(clean(req.query.id, 64));
  if (!m) return res.json({ points: [] });
  const since = num(req.query.since) ?? Date.now() - 24 * 3600 * 1000;
  res.json({ points: m.route.filter((p) => p[2] >= since) });
});

// ----------------- WebSocket (harita ekranı + arka plan servisi) -----------------
function sanitizeZone(z) {
  const lat = num(z.lat), lng = num(z.lng), r = num(z.r);
  const name = clean(z.name, 24);
  if (lat === null || lng === null || !name || Math.abs(lat) > 90 || Math.abs(lng) > 180) return null;
  return {
    id: clean(z.id, 40) || crypto.randomUUID(), name, icon: clean(z.icon, 4) || '📍',
    lat, lng, r: Math.max(30, Math.min(5000, Math.round(r || 150))),
  };
}

function sendMeta(code) {
  const g = groups.get(code);
  broadcast(code, { type: 'meta', meta: g.meta });
}

wss.on('connection', (ws) => {
  let me = null;
  let code = null;
  let role = 'ui';
  ws.isAlive = true;
  ws.on('pong', () => (ws.isAlive = true));

  ws.on('message', (raw) => {
    let msg;
    try { msg = JSON.parse(raw); } catch { return; }

    if (msg.type === 'join') {
      code = clean(msg.group, 32).toUpperCase();
      const name = clean(msg.name, 24);
      const clientId = clean(msg.clientId, 64) || crypto.randomUUID();
      if (code.length < 4 || (!name && msg.role !== 'service')) {
        return sendTo(ws, { type: 'error', message: 'Grup kodu en az 4 karakter, isim zorunlu.' });
      }
      role = msg.role === 'service' ? 'service' : 'ui';
      me = getMember(code, clientId, name, msg.color);
      (role === 'service' ? me.services : me.sockets).add(ws);
      me.lastSeen = Date.now();
      const g = groups.get(code);
      if (role === 'service') {
        sendTo(ws, { type: 'ready' });
      } else {
        sendTo(ws, { type: 'welcome', id: me.id, members: [...g.members.values()].map(publicMember), meta: g.meta, events: g.events });
      }
      announce(code, me);
      return;
    }

    if (!me || role !== 'ui') return;
    const g = groups.get(code);

    switch (msg.type) {
      case 'loc':
        if (applyLocation(code, me, msg, { filter: false })) announce(code, me);
        break;
      case 'stop':
        stopMember(code, me);
        break;
      case 'leave':
        g.members.delete(me.id);
        broadcast(code, { type: 'left', id: me.id });
        me = null;
        break;
      case 'zoneSave': {
        const z = sanitizeZone(msg.zone || {});
        if (!z) return;
        const i = g.meta.zones.findIndex((x) => x.id === z.id);
        if (i >= 0) g.meta.zones[i] = z;
        else if (g.meta.zones.length < MAX_ZONES) g.meta.zones.push(z);
        for (const m of g.members.values()) delete m.zoneIn[z.id]; // sessizce yeniden hesapla
        for (const m of g.members.values()) checkZones(code, m);
        g.meta.rev++; dirty = true; sendMeta(code);
        break;
      }
      case 'zoneDelete':
        g.meta.zones = g.meta.zones.filter((z) => z.id !== msg.id);
        g.meta.rev++; dirty = true; sendMeta(code);
        break;
      case 'settings': {
        const lim = num(msg.speedLimit);
        if (lim !== null) g.meta.speedLimit = Math.max(0, Math.min(300, Math.round(lim)));
        g.meta.rev++; dirty = true; sendMeta(code);
        break;
      }
      case 'restoreMeta':
        // Sunucu sıfırlandıysa (yeniden kurulum vb.) telefondaki son kopyadan geri yükle
        if (g.meta.rev === 0 && msg.meta && Array.isArray(msg.meta.zones)) {
          g.meta.zones = msg.meta.zones.map(sanitizeZone).filter(Boolean).slice(0, MAX_ZONES);
          if (num(msg.meta.speedLimit) !== null) g.meta.speedLimit = Math.max(0, Math.min(300, num(msg.meta.speedLimit)));
          g.meta.rev = Math.max(1, num(msg.meta.rev) || 1);
          dirty = true; sendMeta(code);
        }
        break;
      case 'sos': {
        const text = clean(msg.text, 120);
        const where = me.loc ? ' Konumu haritada.' : '';
        notify(code, { kind: 'sos', about: me.id, except: me.id, title: `🆘 ACİL: ${me.name} yardım istiyor!`, body: (text || 'Acil durum bildirimi gönderdi.') + where });
        sendTo(ws, { type: 'sent', kind: 'sos' });
        break;
      }
      case 'nudge': {
        const target = g.members.get(clean(msg.to, 64));
        if (!target || target.id === me.id) return;
        notify(code, { kind: 'nudge', about: me.id, to: target.id, title: `📳 ${me.name}`, body: clean(msg.text, 120) || 'Sana titreşimli bildirim gönderdi' });
        const reach = target.services.size > 0 || target.sockets.size > 0;
        sendTo(ws, { type: 'sent', kind: 'nudge', reach });
        break;
      }
    }
  });

  ws.on('close', () => {
    if (!me || !code) return;
    me.sockets.delete(ws);
    me.services.delete(ws);
    me.lastSeen = Math.max(me.lastSeen, Date.now());
    announce(code, me);
  });
});

// ----------------- Periyodik kontroller -----------------
setInterval(() => {
  for (const ws of wss.clients) {
    if (!ws.isAlive) { ws.terminate(); continue; }
    ws.isAlive = false;
    ws.ping();
  }
  const now = Date.now();
  for (const [code, g] of groups) {
    for (const [id, m] of g.members) {
      const online = isOnline(m, now);
      // Paylaşım açıkken 15 dk'dır haber yok
      if (m.sharing && m.native && !m.alerts.offline && now - m.lastPost > OFFLINE_ALERT_MS) {
        m.alerts.offline = true;
        notify(code, { kind: 'offline', about: m.id, except: m.id, title: `⚫ Haber yok: ${m.name} (${Math.round((now - m.lastPost) / 60000)} dk)`, body: 'Telefonu kapanmış ya da interneti kesilmiş olabilir' });
      }
      if (!online && now - m.lastSeen > MEMBER_KEEP_MS) {
        g.members.delete(id);
        broadcast(code, { type: 'left', id });
        dirty = true;
      } else if (online !== m._wasOnline) {
        announce(code, m);
      }
    }
    if (g.members.size === 0 && g.meta.zones.length === 0 && g.meta.rev === 0) groups.delete(code);
  }
}, +process.env.SWEEP_MS || 20 * 1000);

// ----------------- Kalıcı kayıt (data.json) -----------------
let dirty = false;
function save() {
  if (!dirty) return;
  dirty = false;
  const out = {};
  for (const [code, g] of groups) {
    out[code] = {
      meta: g.meta, events: g.events,
      members: Object.fromEntries([...g.members.values()].map((m) => [m.id, { name: m.name, color: m.color, lastSeen: m.lastSeen, route: m.route }])),
    };
  }
  try {
    fs.writeFileSync(DATA_FILE + '.tmp', JSON.stringify(out));
    fs.renameSync(DATA_FILE + '.tmp', DATA_FILE);
  } catch (e) { console.error('Kayıt hatası:', e.message); }
}
function load() {
  try {
    const data = JSON.parse(fs.readFileSync(DATA_FILE, 'utf8'));
    for (const [code, gd] of Object.entries(data)) {
      const g = getGroup(code);
      g.meta = { zones: [], speedLimit: 120, rev: 0, ...gd.meta };
      g.events = gd.events || [];
      for (const [id, md] of Object.entries(gd.members || {})) {
        const m = newMember(id);
        Object.assign(m, { name: md.name, color: md.color, lastSeen: md.lastSeen || Date.now(), route: md.route || [] });
        g.members.set(id, m);
      }
    }
    console.log(`Kayıt yüklendi: ${groups.size} grup`);
  } catch { /* ilk çalıştırma */ }
}
load();
setInterval(save, 30 * 1000);
for (const sig of ['SIGTERM', 'SIGINT']) process.on(sig, () => { dirty = true; save(); process.exit(0); });

server.listen(PORT, () => console.log(`Konum Takip çalışıyor: http://localhost:${PORT}`));
