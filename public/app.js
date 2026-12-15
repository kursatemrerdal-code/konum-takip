// Canlı Konum Takip - Ekran (harita, liste, izinler)
// Telefon uygulamasında konumu arka plandaki yerel servis gönderir (window.Native).
// Tarayıcıda açılırsa yedek olarak tarayıcının konum özelliği kullanılır.
const $ = (id) => document.getElementById(id);
const NATIVE = window.Native || null;
const store = {
  get: (k) => localStorage.getItem('kt_' + k),
  set: (k, v) => localStorage.setItem('kt_' + k, v),
  del: (k) => localStorage.removeItem('kt_' + k),
};

// Bu cihaza özel kalıcı kimlik
let clientId = store.get('clientId');
if (!clientId) {
  clientId = (crypto.randomUUID && crypto.randomUUID()) || String(Math.random()).slice(2) + Date.now();
  store.set('clientId', clientId);
}

let ws, myId, map, watchId = null, wakeLock = null, battery = null;
let follow = true, firstFix = true, reconnectDelay = 1000, reconnectTimer = null;
const members = new Map();   // id -> member
const markers = new Map();   // id -> { marker, circle, anim }

// ---------- Sunucu adresi ----------
function normalizeServer(s) {
  s = String(s || '').trim().replace(/\/+$/, '');
  if (s && !/^https?:\/\//i.test(s)) s = 'https://' + s;
  return s;
}
const serverBase = () => (NATIVE ? store.get('server') || '' : location.origin);
const wsUrl = () => serverBase().replace(/^http/i, 'ws') + '/ws';

// ---------- Giriş ----------
function randomCode() {
  const chars = 'ABCDEFGHJKLMNPQRSTUVWXYZ23456789';
  let s = '';
  for (const n of crypto.getRandomValues(new Uint32Array(8))) s += chars[n % chars.length];
  return s.slice(0, 4) + '-' + s.slice(4);
}

if (NATIVE) {
  $('serverWrap').classList.remove('hidden');
  $('permBtn').classList.remove('hidden');
}
$('genCode').onclick = () => ($('group').value = randomCode());
$('server').value = store.get('server') || '';
$('name').value = store.get('name') || '';
$('color').value = store.get('color') || '#3b82f6';
$('group').value = new URLSearchParams(location.search).get('g') || store.get('group') || '';

$('joinBtn').onclick = async () => {
  const name = $('name').value.trim();
  const group = $('group').value.trim().toUpperCase();
  const err = $('joinError');
  err.classList.add('hidden');
  const fail = (t) => { err.textContent = t; err.classList.remove('hidden'); };
  if (!name) return fail('Lütfen adınızı girin.');
  if (group.length < 4) return fail('Grup kodu en az 4 karakter olmalı. 🎲 ile üretebilirsiniz.');

  if (NATIVE) {
    const server = normalizeServer($('server').value);
    if (!server) return fail('Sunucu adresini girin.');
    $('joinBtn').disabled = true; $('joinBtn').textContent = 'Sunucu kontrol ediliyor…';
    try {
      const r = await fetch(server + '/health', { cache: 'no-store' });
      if (!r.ok) throw new Error();
    } catch {
      $('joinBtn').disabled = false; $('joinBtn').textContent = 'Gruba katıl';
      return fail('Sunucuya ulaşılamadı. Adresi ve internet bağlantınızı kontrol edin.');
    }
    $('joinBtn').disabled = false; $('joinBtn').textContent = 'Gruba katıl';
    store.set('server', server);
    $('server').value = server;
  }
  store.set('name', name); store.set('group', group); store.set('color', $('color').value);

  if (NATIVE) {
    const st = nativeState();
    if (st.fine && st.background && st.notif && st.battery) startApp(true);
    else { show('nperm'); renderNativePerms(); }
  } else {
    show('perm');
    if (navigator.permissions) {
      navigator.permissions.query({ name: 'geolocation' })
        .then((p) => { if (p.state === 'granted') startApp(true); }).catch(() => {});
    }
  }
};

function show(id) {
  for (const s of ['join', 'perm', 'nperm', 'app']) $(s).classList.toggle('hidden', s !== id);
}

// ---------- İzinler: telefon uygulaması ----------
function nativeState() {
  try { return JSON.parse(NATIVE.getState()); } catch { return {}; }
}

function renderNativePerms() {
  const st = nativeState();
  const set = (id, ok, enabled = true) => {
    const li = $(id);
    li.classList.toggle('done', !!ok);
    li.querySelector('button').textContent = ok ? '✓' : li.querySelector('button').dataset.label || li.querySelector('button').textContent;
    li.querySelector('button').disabled = !!ok || !enabled;
  };
  document.querySelectorAll('.steps button').forEach((b) => { if (!b.dataset.label) b.dataset.label = b.textContent; });
  set('stLoc', st.fine);
  set('stBg', st.background, st.fine);
  set('stNotif', st.notif);
  set('stBat', st.battery);
  $('npermGo').disabled = !st.fine;
  $('npermGo').textContent = st.fine ? 'Devam et ve paylaşmaya başla' : 'Önce konum iznini verin';
}

document.querySelectorAll('.steps button').forEach((b) => {
  b.onclick = () => {
    const a = b.dataset.act;
    if (a === 'loc') NATIVE.requestLocation();
    else if (a === 'bg') NATIVE.requestBackground();
    else if (a === 'notif') NATIVE.requestNotifications();
    else if (a === 'bat') NATIVE.requestBattery();
  };
});
$('npermGo').onclick = () => {
  const st = nativeState();
  if (!st.background && !confirm('"Her zaman izin ver" seçilmedi. Bu durumda uygulama kapalıyken konumunuz güncellenmeyebilir. Yine de devam edilsin mi?')) return;
  startApp(true);
};
$('npermSkip').onclick = () => startApp(false);
$('permBtn').onclick = () => { $('menu').classList.add('hidden'); show('nperm'); renderNativePerms(); };

// Yerel taraf izin sonuçlarında / uygulamaya dönüldüğünde bunu çağırır
window.onNativeState = () => {
  if (!$('nperm').classList.contains('hidden')) renderNativePerms();
  updateShareBtn();
};

// ---------- İzinler: tarayıcı (yedek) ----------
$('allowBtn').onclick = () => {
  const err = $('permError');
  err.classList.add('hidden');
  if (!('geolocation' in navigator) || !window.isSecureContext) {
    err.textContent = 'Konum için site HTTPS üzerinden açılmalı ve tarayıcı konumu desteklemeli.';
    return err.classList.remove('hidden');
  }
  navigator.geolocation.getCurrentPosition(
    () => startApp(true),
    (e) => {
      err.textContent = e.code === 1
        ? 'Konum izni reddedildi. Tarayıcı/telefon ayarlarından bu site için konum iznini açıp tekrar deneyin.'
        : 'Konum alınamadı: ' + e.message;
      err.classList.remove('hidden');
    },
    { enableHighAccuracy: true, timeout: 15000, maximumAge: 0 }
  );
};
$('skipBtn').onclick = () => startApp(false);

// ---------- Uygulama ----------
function startApp(share) {
  show('app');
  $('groupLabel').textContent = store.get('group');
  if (!map) initMap();
  if (!ws || ws.readyState > 1) connect();
  if (share) startSharing(); else updateShareBtn();
}

function initMap() {
  map = L.map('map', { zoomControl: false }).setView([39.0, 35.0], 6); // Türkiye
  if (!('ontouchstart' in window)) L.control.zoom({ position: 'topright' }).addTo(map);
  map.on('dragstart', () => setFollow(false));
  if (window.Features) Features.initMap(); // harita katmanı (normal / uydu), bölgeler
}

function connect() {
  clearTimeout(reconnectTimer);
  try { ws = new WebSocket(wsUrl()); } catch { return scheduleReconnect(); }
  setStatus('bağlanıyor…', '');
  ws.onopen = () => {
    reconnectDelay = 1000;
    ws.send(JSON.stringify({
      type: 'join', clientId,
      group: store.get('group'), name: store.get('name'), color: store.get('color'),
    }));
  };
  ws.onmessage = (e) => {
    const msg = JSON.parse(e.data);
    if (msg.type === 'welcome') {
      myId = msg.id;
      setStatus('bağlı', 'ok');
      for (const id of [...members.keys()]) if (!msg.members.find((m) => m.id === id)) removeMember(id);
      msg.members.forEach(upsert);
      if (lastFix) sendFix(lastFix, true);
      if (window.Features) Features.onWelcome(msg);
    } else if (msg.type === 'member') {
      upsert(msg.member);
    } else if (msg.type === 'left') {
      removeMember(msg.id);
    } else if (msg.type === 'error') {
      alert(msg.message); leave();
    } else if (window.Features) {
      Features.onMessage(msg);
    }
  };
  ws.onclose = () => { if (store.get('group')) scheduleReconnect(); };
}
function scheduleReconnect() {
  setStatus('yeniden bağlanıyor…', 'warn');
  clearTimeout(reconnectTimer);
  reconnectTimer = setTimeout(connect, reconnectDelay);
  reconnectDelay = Math.min(reconnectDelay * 2, 15000);
}
// Uygulamaya geri dönülünce hemen yeniden bağlan
document.addEventListener('visibilitychange', () => {
  if (document.visibilityState !== 'visible' || !store.get('group') || $('app').classList.contains('hidden')) return;
  if (!ws || ws.readyState > 1) { reconnectDelay = 1000; connect(); }
  if (watchId !== null) keepAwake();
  updateShareBtn();
});

function send(obj) {
  if (ws && ws.readyState === 1) { ws.send(JSON.stringify(obj)); return true; }
  return false;
}

// ---------- Konum paylaşımı ----------
const isSharing = () => (NATIVE ? !!nativeState().sharing : watchId !== null);

function startSharing() {
  if (NATIVE) {
    NATIVE.startSharing(JSON.stringify({
      server: store.get('server'), group: store.get('group'), clientId,
      name: store.get('name'), color: store.get('color'),
    }));
    setTimeout(updateShareBtn, 300);
    return updateShareBtn();
  }
  if (watchId !== null) return;
  filter.reset();
  watchId = navigator.geolocation.watchPosition(
    onPosition,
    (e) => { if (e.code === 1) { toast('Konum izni kapalı.'); stopSharing(); } },
    { enableHighAccuracy: true, maximumAge: 0, timeout: 30000 }
  );
  store.set('sharing', '1');
  keepAwake();
  updateShareBtn();
}

function stopSharing() {
  if (NATIVE) {
    NATIVE.stopSharing();
    fetch(serverBase() + '/api/stop', {
      method: 'POST', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ group: store.get('group'), clientId }),
    }).catch(() => {});
    setTimeout(updateShareBtn, 300);
    return updateShareBtn();
  }
  if (watchId !== null) navigator.geolocation.clearWatch(watchId);
  watchId = null; lastFix = null;
  filter.reset();
  send({ type: 'stop' });
  store.del('sharing');
  $('accBadge').classList.add('hidden');
  if (wakeLock) { wakeLock.release().catch(() => {}); wakeLock = null; }
  updateShareBtn();
}

// Tarayıcı yedeği: filtreleyip WebSocket ile gönder
const filter = GpsLib.createGpsFilter();
let lastFix = null, lastSent = 0, lastSentPt = null;
function onPosition(pos) {
  const c = pos.coords;
  showAccuracy(c.accuracy);
  const fix = filter.process({ lat: c.latitude, lng: c.longitude, acc: c.accuracy, speed: c.speed, ts: pos.timestamp || Date.now() });
  if (!fix) return;
  fix.speed = c.speed; fix.heading = c.heading;
  lastFix = fix;
  sendFix(fix);
}
function sendFix(fix, force) {
  const now = Date.now();
  if (!force) {
    if (now - lastSent < 1500) return;
    const same = lastSentPt && lastSentPt.lat === fix.lat && lastSentPt.lng === fix.lng;
    if (same && now - lastSent < 15000) return;
  }
  const ok = send({
    type: 'loc', lat: fix.lat, lng: fix.lng, acc: fix.acc, speed: fix.speed, heading: fix.heading,
    battery: battery ? battery.level * 100 : null,
  });
  if (ok) { lastSent = now; lastSentPt = { lat: fix.lat, lng: fix.lng }; }
}

function showAccuracy(acc) {
  const b = $('accBadge');
  if (acc == null) return b.classList.add('hidden');
  const a = Math.round(acc);
  b.textContent = `±${a} m`;
  b.className = 'badge ' + (a <= 15 ? 'ok' : a <= 40 ? 'warn' : 'bad');
  if (a > 40 && !showAccuracy.warned) {
    showAccuracy.warned = true;
    toast('Konum hassasiyeti düşük. Açık alana çıkın, Wi-Fi ve "Hassas konum"u açın.');
  }
}

function updateShareBtn() {
  const on = isSharing();
  $('shareBtn').textContent = on ? '🟢 Paylaşıyorum' : '⚪ Paylaşım kapalı';
  $('shareBtn').classList.toggle('on', on);
}

$('shareBtn').onclick = () => {
  if (isSharing()) {
    if (confirm('Konum paylaşımını durdurmak istiyor musunuz? Konumunuz gruptan silinecek.')) stopSharing();
  } else if (NATIVE) {
    if (!nativeState().fine) { show('nperm'); renderNativePerms(); } else startSharing();
  } else {
    navigator.geolocation.getCurrentPosition(
      () => startSharing(), () => toast('Konum izni verilmedi.'),
      { enableHighAccuracy: true, timeout: 15000, maximumAge: 0 }
    );
  }
};

async function keepAwake() {
  try { if (!NATIVE && 'wakeLock' in navigator) wakeLock = await navigator.wakeLock.request('screen'); } catch {}
}
if (!NATIVE && navigator.getBattery) navigator.getBattery().then((b) => (battery = b)).catch(() => {});

// ---------- Durum yazıları ----------
const kmh = (ms) => Math.round(ms * 3.6);

// Hareket: 🚗 Araçta · 54 km/s, 🚶 Yürüyor vb.
function motionText(m) {
  const l = m.loc;
  if (!l || !m.online) return '';
  const sp = l.speed != null ? kmh(l.speed) : null;
  switch (m.mode) {
    case 'vehicle': return sp != null && sp >= 3 ? `🚗 Araçta · ${sp} km/s` : '🚗 Araçta · bekliyor';
    case 'fast': return `🏃 Hızlı · ${sp} km/s`;
    case 'walk': return '🚶 Yürüyor';
    default: return '🧍 Duruyor';
  }
}

// Telefon: 📱 Telefonda
function phoneText(m, long) {
  if (!m.phone || !m.online) return '';
  const since = m.phone.since ? dur(m.phone.since) : '';
  if (m.phone.state === 'in_use') return long ? `📱 Telefonla uğraşıyor${since ? ` (${since})` : ''}` : '📱 Telefonda';
  if (!long) return '';
  return m.phone.state === 'locked' ? '🔒 Ekran açık, kilitli' : `💤 Ekran kapalı${since ? ` (${since})` : ''}`;
}

function shortTag(m) {
  if (!m.loc || !m.online) return '';
  const parts = [];
  if (m.phone?.state === 'in_use') parts.push('📱');
  if (m.mode === 'vehicle') parts.push(m.loc.speed != null && kmh(m.loc.speed) >= 3 ? `🚗 ${kmh(m.loc.speed)} km/s` : '🚗');
  else if (m.mode === 'fast') parts.push(`🏃 ${kmh(m.loc.speed || 0)} km/s`);
  return parts.join(' ');
}

// ---------- Harita & liste ----------
function upsert(m) {
  members.set(m.id, m);
  drawMarker(m);
  renderList();
  if (m.id === myId && NATIVE) showAccuracy(m.loc ? m.loc.acc : null);
}

function removeMember(id) {
  members.delete(id);
  const mk = markers.get(id);
  if (mk) { cancelAnimationFrame(mk.anim); mk.marker.remove(); mk.circle.remove(); markers.delete(id); }
  renderList();
}

function icon(m) {
  const initials = m.name.split(/\s+/).map((w) => w[0]).join('').slice(0, 2).toUpperCase();
  const cls = ['pin'];
  if (!m.online) cls.push('stale');
  if (m.id === myId) cls.push('me');
  const tag = shortTag(m);
  return L.divIcon({
    className: '',
    html: `<div class="pinwrap"><div class="${cls.join(' ')}" style="--c:${m.color}"><span>${esc(initials)}</span></div>` +
      `<div class="pinname">${esc(m.name.split(' ')[0])}${tag ? ` · <b>${esc(tag)}</b>` : ''}</div></div>`,
    iconSize: [38, 38], iconAnchor: [19, 19], popupAnchor: [0, -18],
  });
}

function animateTo(mk, ll) {
  cancelAnimationFrame(mk.anim);
  const from = mk.marker.getLatLng();
  const t0 = performance.now(), d = 1000;
  const step = (t) => {
    const p = Math.min((t - t0) / d, 1);
    const e = p < 0.5 ? 2 * p * p : 1 - (-2 * p + 2) ** 2 / 2;
    const cur = [from.lat + (ll[0] - from.lat) * e, from.lng + (ll[1] - from.lng) * e];
    mk.marker.setLatLng(cur);
    mk.circle.setLatLng(cur);
    if (p < 1) mk.anim = requestAnimationFrame(step);
  };
  mk.anim = requestAnimationFrame(step);
}

function drawMarker(m) {
  const mk = markers.get(m.id);
  if (!m.loc) {
    if (mk) { cancelAnimationFrame(mk.anim); mk.marker.remove(); mk.circle.remove(); markers.delete(m.id); }
    return;
  }
  const ll = [m.loc.lat, m.loc.lng];
  if (mk) {
    mk.marker.setIcon(icon(m));
    mk.circle.setRadius(m.loc.acc || 0);
    mk.marker.setPopupContent(popup(m));
    const cur = mk.marker.getLatLng();
    if (GpsLib.distM({ lat: cur.lat, lng: cur.lng }, m.loc) > 2000) { mk.marker.setLatLng(ll); mk.circle.setLatLng(ll); }
    else animateTo(mk, ll);
  } else {
    const circle = L.circle(ll, { radius: m.loc.acc || 0, color: m.color, weight: 1, fillOpacity: 0.1, interactive: false }).addTo(map);
    const marker = L.marker(ll, { icon: icon(m) }).addTo(map).bindPopup(popup(m));
    markers.set(m.id, { marker, circle, anim: 0 });
  }
  if (m.id === myId && (follow || firstFix)) {
    if (firstFix) map.setView(ll, 17);
    else map.panTo(ll, { animate: true, duration: 1 });
    firstFix = false;
  }
}

function popup(m) {
  const l = m.loc;
  const parts = [`<b>${esc(m.name)}</b>${m.id === myId ? ' (siz)' : ''}`];
  parts.push(m.online ? `Son konum: ${ago(l.ts)}` : `⚫ Çevrimdışı · ${ago(m.lastSeen)}`);
  const mt = motionText(m); if (mt) parts.push(mt);
  const pt = phoneText(m, true); if (pt) parts.push(pt);
  if (l.acc != null) parts.push(`Hassasiyet: ±${l.acc} m`);
  if (l.battery != null) parts.push(`🔋 %${l.battery}${l.charging ? ' ⚡ şarjda' : ''}`);
  const zl = window.Features ? Features.zoneLabel(m) : ''; if (zl) parts.splice(2, 0, zl);
  parts.push(`<a href="https://www.google.com/maps/dir/?api=1&destination=${l.lat},${l.lng}" target="_blank" rel="noopener">🧭 Yol tarifi</a>`);
  return parts.join('<br>') + (window.Features ? Features.popupButtons(m) : '');
}

function renderList() {
  const ul = $('members');
  ul.innerHTML = '';
  const sorted = [...members.values()].sort((a, b) => (a.id === myId ? -1 : b.id === myId ? 1 : a.name.localeCompare(b.name, 'tr')));
  for (const m of sorted) {
    const li = document.createElement('li');
    let info;
    if (!m.sharing || !m.loc) info = 'konum paylaşmıyor';
    else if (!m.online) info = '⚫ çevrimdışı · ' + ago(m.lastSeen);
    else {
      const zl = window.Features ? Features.zoneLabel(m) : '';
      info = [zl, motionText(m), ago(m.loc.ts), m.loc.battery != null ? `🔋%${m.loc.battery}` : ''].filter(Boolean).join(' · ');
    }
    const phone = m.sharing && m.loc ? phoneText(m, false) : '';
    li.innerHTML = `<span class="dot" style="background:${m.color}"></span>
      <div class="grow"><b>${esc(m.name)}${m.id === myId ? ' (siz)' : ''}</b>${phone ? ` <span class="tag">${phone}</span>` : ''}<small>${info}</small></div>`;
    if (m.loc) li.onclick = () => {
      setFollow(m.id === myId);
      map.setView([m.loc.lat, m.loc.lng], 18);
      markers.get(m.id)?.marker.openPopup();
    };
    ul.appendChild(li);
  }
}
setInterval(() => { renderList(); for (const m of members.values()) if (markers.has(m.id)) markers.get(m.id).marker.setPopupContent(popup(m)); }, 15000);

$('fitBtn').onclick = () => {
  const pts = [...members.values()].filter((m) => m.loc).map((m) => [m.loc.lat, m.loc.lng]);
  if (pts.length) { setFollow(false); map.fitBounds(pts, { padding: [60, 60], maxZoom: 17 }); }
};

// ---------- Menü ----------
$('menuBtn').onclick = () => $('menu').classList.toggle('hidden');
$('copyBtn').onclick = async () => {
  const text = NATIVE
    ? `Konum Takip grubuma katıl!\nSunucu: ${store.get('server')}\nGrup kodu: ${store.get('group')}`
    : `Konum Takip grubuma katıl: ${location.origin}${location.pathname}?g=${encodeURIComponent(store.get('group'))}`;
  try {
    if (NATIVE && NATIVE.share) NATIVE.share(text);
    else if (navigator.share) await navigator.share({ title: 'Konum Takip', text });
    else { await navigator.clipboard.writeText(text); toast('Kopyalandı'); }
  } catch {}
  $('menu').classList.add('hidden');
};
$('followBtn').onclick = () => { setFollow(!follow); $('menu').classList.add('hidden'); };
$('leaveBtn').onclick = () => { if (confirm('Gruptan ayrılmak istiyor musunuz? Konum paylaşımı da durur.')) leave(); };

// Bildirime dokunulunca o kişiyi haritada göster
window.focusMember = (id) => {
  const m = members.get(id);
  if (!m || !m.loc || !map) return;
  setFollow(false);
  map.setView([m.loc.lat, m.loc.lng], 17);
  markers.get(id)?.marker.openPopup();
};

function setFollow(v) {
  follow = v;
  $('followBtn').textContent = `🎯 Beni takip et: ${v ? 'açık' : 'kapalı'}`;
}

function leave() {
  stopSharing();
  send({ type: 'leave' });
  store.del('group');
  clearTimeout(reconnectTimer);
  if (ws) ws.close();
  for (const id of [...members.keys()]) removeMember(id);
  $('menu').classList.add('hidden');
  history.replaceState(null, '', location.pathname);
  $('group').value = '';
  firstFix = true;
  show('join');
}

// ---------- Yardımcılar ----------
function setStatus(text, cls) {
  const s = $('status');
  s.textContent = text;
  s.className = 'badge ' + cls;
}
function toast(t) {
  const el = $('toast');
  el.textContent = t;
  el.classList.remove('hidden');
  clearTimeout(toast.t);
  toast.t = setTimeout(() => el.classList.add('hidden'), 3500);
}
function ago(ts) {
  const s = Math.max(0, Math.round((Date.now() - ts) / 1000));
  if (s < 20) return 'şimdi';
  if (s < 60) return `${s} sn önce`;
  if (s < 3600) return `${Math.round(s / 60)} dk önce`;
  if (s < 86400) return `${Math.round(s / 3600)} sa önce`;
  return `${Math.round(s / 86400)} gün önce`;
}
function dur(ts) {
  const s = Math.max(0, Math.round((Date.now() - ts) / 1000));
  if (s < 60) return 'az önce';
  if (s < 3600) return `${Math.round(s / 60)} dk'dır`;
  return `${Math.round(s / 3600)} sa'tir`;
}
function esc(s) {
  return String(s).replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
}

// ---------- Otomatik devam ----------
if (!NATIVE && 'serviceWorker' in navigator) navigator.serviceWorker.register('sw.js').catch(() => {});
if (store.get('group') && store.get('name') && (!NATIVE || store.get('server')) && !new URLSearchParams(location.search).get('g')) {
  if (NATIVE) startApp(false); // servis zaten çalışıyorsa paylaşım sürer
  else if (store.get('sharing') === '1' && navigator.permissions) {
    navigator.permissions.query({ name: 'geolocation' })
      .then((p) => startApp(p.state === 'granted')).catch(() => startApp(false));
  } else startApp(false);
}
