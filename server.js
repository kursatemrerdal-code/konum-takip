// Canlı Konum Takip - Sunucu
// Gruplar bellekte tutulur; konum verisi diske yazılmaz.
//  - Uygulama ekranı (harita) WebSocket ile bağlanır ve canlı güncellemeleri alır
//  - Telefondaki arka plan servisi konumu HTTP POST /api/loc ile gönderir
const express = require('express');
const http = require('http');
const path = require('path');
const crypto = require('crypto');
const { WebSocketServer } = require('ws');
const { createGpsFilter, distM } = require('./public/gpsfilter.js');

const PORT = process.env.PORT || 3000;
const OFFLINE_KEEP_MS = 24 * 60 * 60 * 1000; // çevrimdışı üyeyi 24 saat listede tut
const NATIVE_ONLINE_MS = +process.env.NATIVE_ONLINE_MS || 3 * 60 * 1000;      // arka plan servisinden 3 dk ses yoksa "çevrimdışı"
const VEHICLE_SPEED = 6.5;                   // m/s (~23 km/s) üstü: araçta
const VEHICLE_HOLD_MS = 3 * 60 * 1000;       // kırmızı ışıkta/trafikte "araçta" kalma süresi

const app = express();
// Telefon uygulamasının ekranı farklı bir adresten çalıştığı için çapraz kaynak izni
app.use((req, res, next) => {
  res.set('Access-Control-Allow-Origin', '*');
  res.set('Access-Control-Allow-Methods', 'GET, POST, OPTIONS');
  res.set('Access-Control-Allow-Headers', 'Content-Type');
  if (req.method === 'OPTIONS') return res.sendStatus(204);
  next();
});
app.use(express.json({ limit: '4kb' }));
app.use(express.static(path.join(__dirname, 'public')));
app.use('/vendor/leaflet', express.static(path.join(__dirname, 'node_modules/leaflet/dist')));
app.get('/health', (_req, res) => res.json({ ok: true }));

const server = http.createServer(app);
const wss = new WebSocketServer({ server, path: '/ws', maxPayload: 4096 });

// groups: Map<groupCode, Map<memberId, member>>
const groups = new Map();

const clean = (str, max) => String(str || '').replace(/[<>]/g, '').trim().slice(0, max);
const num = (v) => (v === null || v === undefined || v === '' ? null : Number.isFinite(+v) ? +v : null);

function isOnline(m, now = Date.now()) {
  return m.sockets.size > 0 || (m.sharing && m.native && now - m.lastPost < NATIVE_ONLINE_MS);
}

function publicMember(m) {
  return {
    id: m.id, name: m.name, color: m.color, loc: m.loc, sharing: m.sharing,
    online: isOnline(m), lastSeen: m.lastSeen, native: m.native,
    mode: m.sharing ? m.mode : null,
    phone: m.sharing && m.native ? m.phone : null,
  };
}

function broadcast(code, msg) {
  const group = groups.get(code);
  if (!group) return;
  const data = JSON.stringify(msg);
  for (const m of group.values()) {
    for (const ws of m.sockets) if (ws.readyState === 1) ws.send(data);
  }
}
const announce = (code, m) => {
  m._wasOnline = isOnline(m);
  broadcast(code, { type: 'member', member: publicMember(m) });
};

function getMember(code, clientId, name, color) {
  if (!groups.has(code)) groups.set(code, new Map());
  const group = groups.get(code);
  let m = group.get(clientId);
  if (!m) {
    m = {
      id: clientId, sockets: new Set(), loc: null, sharing: false, native: false,
      lastSeen: Date.now(), lastPost: 0, mode: 'still', lastFastTs: 0,
      phone: null, filter: createGpsFilter(),
    };
    group.set(clientId, m);
  }
  if (name) m.name = name;
  if (!m.name) m.name = 'İsimsiz';
  if (/^#[0-9a-f]{6}$/i.test(color || '')) m.color = color;
  if (!m.color) m.color = '#3b82f6';
  return m;
}

// Hız ve hareket şekli: duruyor / yürüyor / hızlı (koşu-bisiklet) / araçta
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

// Konumu uygula (web: zaten filtrelenmiş; uygulama: sunucuda filtrelenir)
function applyLocation(m, d, { filter }) {
  const now = Date.now();
  const lat = num(d.lat), lng = num(d.lng);
  if (lat === null || lng === null || Math.abs(lat) > 90 || Math.abs(lng) > 180) return false;
  const acc = num(d.acc);
  let fix = { lat, lng, acc: acc !== null ? Math.round(acc) : null };
  if (filter) {
    fix = m.filter.process({ lat, lng, acc, speed: num(d.speed), ts: now });
    if (!fix) return false; // kayma olarak atıldı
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
  return true;
}

function applyScreen(m, screen) {
  if (!['in_use', 'locked', 'off'].includes(screen)) return;
  if (!m.phone || m.phone.state !== screen) m.phone = { state: screen, since: Date.now() };
}

// ----------------- Arka plan servisi (telefon uygulaması) -----------------
app.post('/api/loc', (req, res) => {
  const d = req.body || {};
  const code = clean(d.group, 32).toUpperCase();
  const clientId = clean(d.clientId, 64);
  if (code.length < 4 || !clientId) return res.status(400).json({ ok: false });
  const m = getMember(code, clientId, clean(d.name, 24), d.color);
  const now = Date.now();
  m.native = true;
  m.lastPost = now;
  m.lastSeen = now;
  m.sharing = true;
  applyScreen(m, d.screen);
  if (d.lat != null) applyLocation(m, d, { filter: true });
  if (num(d.battery) !== null && m.loc) m.loc.battery = Math.round(num(d.battery));
  if (typeof d.charging === 'boolean' && m.loc) m.loc.charging = d.charging;
  announce(code, m);
  res.json({ ok: true });
});

app.post('/api/stop', (req, res) => {
  const d = req.body || {};
  const code = clean(d.group, 32).toUpperCase();
  const m = groups.get(code)?.get(clean(d.clientId, 64));
  if (m) {
    m.sharing = false; m.loc = null; m.phone = null; m.filter.reset();
    announce(code, m);
  }
  res.json({ ok: true });
});

// ----------------- Harita ekranı (WebSocket) -----------------
wss.on('connection', (ws) => {
  let me = null;
  let code = null;
  ws.isAlive = true;
  ws.on('pong', () => (ws.isAlive = true));

  ws.on('message', (raw) => {
    let msg;
    try { msg = JSON.parse(raw); } catch { return; }

    if (msg.type === 'join') {
      code = clean(msg.group, 32).toUpperCase();
      const name = clean(msg.name, 24);
      if (code.length < 4 || !name) {
        return ws.send(JSON.stringify({ type: 'error', message: 'Grup kodu en az 4 karakter, isim zorunlu.' }));
      }
      const clientId = clean(msg.clientId, 64) || crypto.randomUUID();
      me = getMember(code, clientId, name, msg.color);
      me.sockets.add(ws);
      me.lastSeen = Date.now();
      const group = groups.get(code);
      ws.send(JSON.stringify({ type: 'welcome', id: me.id, members: [...group.values()].map(publicMember) }));
      announce(code, me);
      return;
    }

    if (!me) return;

    if (msg.type === 'loc') {
      if (applyLocation(me, msg, { filter: false })) announce(code, me);
    } else if (msg.type === 'stop') {
      me.sharing = false; me.loc = null; me.phone = null; me.filter.reset();
      announce(code, me);
    } else if (msg.type === 'leave') {
      groups.get(code)?.delete(me.id);
      broadcast(code, { type: 'left', id: me.id });
      me = null;
    }
  });

  ws.on('close', () => {
    if (!me || !code) return;
    me.sockets.delete(ws);
    me.lastSeen = Math.max(me.lastSeen, Date.now());
    announce(code, me);
  });
});

// Kopan bağlantıları tespit et, sessiz kalanları "çevrimdışı" yap, eskileri temizle
setInterval(() => {
  for (const ws of wss.clients) {
    if (!ws.isAlive) { ws.terminate(); continue; }
    ws.isAlive = false;
    ws.ping();
  }
  const now = Date.now();
  for (const [code, group] of groups) {
    for (const [id, m] of group) {
      const online = isOnline(m, now);
      if (!online && now - m.lastSeen > OFFLINE_KEEP_MS) {
        group.delete(id);
        broadcast(code, { type: 'left', id });
      } else if (online !== m._wasOnline) {
        announce(code, m);
      }
    }
    if (group.size === 0) groups.delete(code);
  }
}, +process.env.SWEEP_MS || 20 * 1000);

server.listen(PORT, () => console.log(`Konum Takip çalışıyor: http://localhost:${PORT}`));
