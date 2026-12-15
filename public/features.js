// Ek özellikler: güvenli bölgeler, SOS, titreşimli bildirim, uyarılar,
// gün içi rota, varış süresi, uydu görünümü.
// app.js'deki ortak değişkenleri kullanır: map, members, myId, send, store, serverBase, NATIVE, toast, esc, ago, $
(function () {
  const ICONS = ['🏠', '🏫', '💼', '🏥', '🛒', '🏋️', '❤️', '📍'];
  const NOTIF_KINDS = [
    ['zone', '🏠 Bölgeye giriş / çıkış'],
    ['battery', '🔋 Şarjı azalanlar'],
    ['offline', '⚫ Haber alınamayanlar'],
    ['speed', '🚨 Hız sınırını aşanlar'],
  ];

  let meta = { zones: [], speedLimit: 120, rev: 0 };
  let events = [];
  const zoneLayer = L.layerGroup();
  let routeLayer = null;
  let editing = null;      // düzenlenen bölge
  let previewCircle = null;
  let baseLayer = null, labelLayer = null;

  const metaKey = () => 'meta_' + store.get('group');
  const sheet = (title, html) => {
    $('sheetTitle').textContent = title;
    $('sheetBody').innerHTML = html;
    $('sheet').classList.remove('hidden');
    $('sheetBg').classList.remove('hidden');
    $('menu').classList.add('hidden');
  };
  const closeSheet = () => { $('sheet').classList.add('hidden'); $('sheetBg').classList.add('hidden'); };
  $('sheetClose').onclick = closeSheet;
  $('sheetBg').onclick = closeSheet;
  const fmtKm = (m) => (m >= 1000 ? `${(m / 1000).toFixed(1).replace('.', ',')} km` : `${Math.round(m)} m`);
  const fmtMin = (s) => (s < 3600 ? `${Math.max(1, Math.round(s / 60))} dk` : `${Math.floor(s / 3600)} sa ${Math.round((s % 3600) / 60)} dk`);
  const hhmm = (ts) => new Date(ts).toLocaleTimeString('tr-TR', { hour: '2-digit', minute: '2-digit' });

  // ================= Harita katmanı: normal / uydu =================
  function setBase(sat) {
    if (baseLayer) map.removeLayer(baseLayer);
    if (labelLayer) { map.removeLayer(labelLayer); labelLayer = null; }
    if (sat) {
      baseLayer = L.tileLayer('https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{z}/{y}/{x}', {
        maxZoom: 19, maxNativeZoom: 18, attribution: 'Uydu: Esri, Maxar',
      }).addTo(map);
      labelLayer = L.tileLayer('https://server.arcgisonline.com/ArcGIS/rest/services/Reference/World_Boundaries_and_Places/MapServer/tile/{z}/{y}/{x}', {
        maxZoom: 19, maxNativeZoom: 18,
      }).addTo(map);
    } else {
      baseLayer = L.tileLayer('https://tile.openstreetmap.org/{z}/{x}/{y}.png', { maxZoom: 19, attribution: '&copy; OpenStreetMap' }).addTo(map);
    }
    baseLayer.bringToBack();
    $('layerFab').classList.toggle('active', sat);
    store.set('sat', sat ? '1' : '');
  }
  $('layerFab').onclick = () => { setBase(!store.get('sat')); toast(store.get('sat') ? '🛰️ Uydu görünümü' : '🗺️ Normal harita'); };

  // ================= Güvenli bölgeler =================
  function drawZones() {
    if (!map) return;
    zoneLayer.clearLayers();
    for (const z of meta.zones) {
      if (editing && editing.id === z.id) continue;
      L.circle([z.lat, z.lng], { radius: z.r, color: '#22c55e', weight: 2, dashArray: '6 6', fillOpacity: 0.08, interactive: false }).addTo(zoneLayer);
      L.marker([z.lat, z.lng], {
        interactive: false,
        icon: L.divIcon({ className: '', html: `<div class="zonelabel">${esc(z.icon)} ${esc(z.name)}</div>`, iconSize: [0, 0] }),
      }).addTo(zoneLayer);
    }
  }

  function zoneOf(m) {
    if (!m.loc) return null;
    let best = null;
    for (const z of meta.zones) {
      const d = GpsLib.distM(m.loc, z);
      if (d <= z.r && (!best || d < best.d)) best = { z, d };
    }
    return best && best.z;
  }

  function openZones() {
    const rows = meta.zones.map((z) => {
      const inside = [...members.values()].filter((m) => m.online && zoneOf(m) === z).map((m) => esc(m.name.split(' ')[0]));
      return `<li><span class="zicon">${esc(z.icon)}</span><div class="grow"><b>${esc(z.name)}</b>
        <small>${z.r} m yarıçap${inside.length ? ' · içeride: ' + inside.join(', ') : ''}</small></div>
        <button class="chip small" data-fx="zoneGo" data-id="${z.id}">Göster</button>
        <button class="chip small" data-fx="zoneEdit" data-id="${z.id}">Düzenle</button>
        <button class="chip small danger" data-fx="zoneDel" data-id="${z.id}">Sil</button></li>`;
    }).join('');
    sheet('🏠 Güvenli bölgeler', `
      <p class="muted small left">Gruptan biri bir bölgeye girince ya da çıkınca herkese bildirim gider.</p>
      <ul class="list">${rows || '<li class="muted">Henüz bölge yok.</li>'}</ul>
      <button class="primary" data-fx="zoneNew">➕ Yeni bölge ekle</button>`);
  }

  function startZoneEdit(z) {
    closeSheet();
    editing = z ? { ...z } : { id: null, name: '', icon: '🏠', r: 150 };
    $('zeTitle').textContent = z ? 'Bölgeyi düzenle' : 'Yeni bölge';
    $('zeName').value = editing.name;
    $('zeR').value = editing.r; $('zeRval').textContent = editing.r;
    $('zeIcons').innerHTML = ICONS.map((i) => `<button class="${i === editing.icon ? 'sel' : ''}" data-icon="${i}">${i}</button>`).join('');
    if (z) map.setView([z.lat, z.lng], 16);
    else {
      const me = members.get(myId);
      if (me && me.loc) map.setView([me.loc.lat, me.loc.lng], 16);
    }
    setFollow(false);
    document.body.classList.add('editing');
    $('crosshair').classList.remove('hidden');
    $('zoneEditor').classList.remove('hidden');
    drawZones();
    previewCircle = true;
    $('zonePreview').classList.remove('hidden');
    map.on('move zoom zoomend', movePreview);
    movePreview();
  }
  // Önizleme dairesi ekranda ＋ işaretini merkez alarak çizilir (her zaman tam ortada)
  function movePreview() {
    if (!previewCircle) return;
    const lat = map.getCenter().lat;
    const mPerPx = (40075016.686 * Math.cos((lat * Math.PI) / 180)) / Math.pow(2, map.getZoom() + 8);
    const d = Math.max(4, (2 * +$('zeR').value) / mPerPx);
    const el = $('zonePreview');
    el.style.width = el.style.height = d + 'px';
  }
  function endZoneEdit() {
    editing = null;
    map.off('move zoom zoomend', movePreview);
    previewCircle = null;
    $('zonePreview').classList.add('hidden');
    document.body.classList.remove('editing');
    $('crosshair').classList.add('hidden');
    $('zoneEditor').classList.add('hidden');
    drawZones();
  }
  $('zeIcons').onclick = (e) => {
    const b = e.target.closest('[data-icon]');
    if (!b) return;
    editing.icon = b.dataset.icon;
    [...$('zeIcons').children].forEach((x) => x.classList.toggle('sel', x === b));
    if (!$('zeName').value) $('zeName').value = { '🏠': 'Ev', '🏫': 'Okul', '💼': 'İş', '🏥': 'Hastane', '🛒': 'Market', '🏋️': 'Spor salonu' }[b.dataset.icon] || '';
  };
  $('zeR').oninput = () => { $('zeRval').textContent = $('zeR').value; movePreview(); };
  $('zeCancel').onclick = endZoneEdit;
  $('zeSave').onclick = () => {
    const name = $('zeName').value.trim();
    if (!name) return toast('Bölgeye bir ad verin.');
    const c = map.getCenter();
    const ok = send({ type: 'zoneSave', zone: { id: editing.id || undefined, name, icon: editing.icon, lat: c.lat, lng: c.lng, r: +$('zeR').value } });
    if (!ok) return toast('Bağlantı yok, tekrar deneyin.');
    toast(`${editing.icon} ${name} kaydedildi`);
    endZoneEdit();
  };

  // ================= SOS ve titreşimli bildirim =================
  function openSos() {
    sheet('🆘 Acil durum', `
      <p class="muted small left">Gruptaki <b>herkesin</b> telefonu titreşimli ve sesli <b>acil bildirim</b> alır. Konumunuz haritada görünür.</p>
      <input id="sosText" maxlength="120" placeholder="İsteğe bağlı not (örn. Kaza yaptım, beni arayın)" />
      <button id="sosHold" class="sos-hold"><span id="sosFill"></span><b>Göndermek için 2 sn basılı tutun</b></button>`);
    const btn = $('sosHold'), fill = $('sosFill');
    let t0 = 0, raf = 0, sent = false;
    const step = () => {
      const p = Math.min((performance.now() - t0) / 2000, 1);
      fill.style.width = p * 100 + '%';
      if (p >= 1 && !sent) {
        sent = true;
        if (send({ type: 'sos', text: $('sosText').value.trim() })) {
          if (navigator.vibrate) navigator.vibrate([200, 100, 200]);
          btn.querySelector('b').textContent = '✓ Acil bildirim gönderildi';
          setTimeout(closeSheet, 1500);
        } else {
          btn.querySelector('b').textContent = 'Bağlantı yok! Tekrar deneyin';
          sent = false;
        }
        return;
      }
      if (!sent) raf = requestAnimationFrame(step);
    };
    const down = (e) => { e.preventDefault(); if (sent) return; t0 = performance.now(); raf = requestAnimationFrame(step); };
    const up = () => { cancelAnimationFrame(raf); if (!sent) fill.style.width = '0'; };
    btn.addEventListener('pointerdown', down);
    ['pointerup', 'pointerleave', 'pointercancel'].forEach((ev) => btn.addEventListener(ev, up));
    btn.oncontextmenu = (e) => e.preventDefault();
  }
  $('sosFab').onclick = openSos;

  function openNudge(id) {
    const m = members.get(id);
    if (!m) return;
    const quick = ['📞 Beni ara', '❓ Neredesin?', '🏠 Eve gel', '👍 Tamam', '🚗 Yoldayım', '⏰ Geç kaldın'];
    sheet(`📳 ${m.name}`, `
      <p class="muted small left">${esc(m.name)} adlı kişinin telefonu <b>titreşimli bildirim</b> alır.</p>
      <div class="quick">${quick.map((q) => `<button class="chip" data-fx="nudgeSend" data-id="${id}" data-text="${esc(q)}">${q}</button>`).join('')}</div>
      <div class="row"><input id="nudgeText" maxlength="120" placeholder="Kendi mesajınız" />
      <button class="chip" data-fx="nudgeSend" data-id="${id}">Gönder</button></div>`);
  }

  // ================= Gün içi rota =================
  async function showRoute(id) {
    const m = members.get(id);
    if (!m) return;
    closeSheet();
    hideRoute();
    const since = new Date().setHours(0, 0, 0, 0);
    let pts = [];
    try {
      const q = new URLSearchParams({ group: store.get('group'), id, since });
      pts = (await (await fetch(`${serverBase()}/api/route?${q}`)).json()).points || [];
    } catch { return toast('Rota alınamadı.'); }
    if (m.loc) pts.push([m.loc.lat, m.loc.lng, m.loc.ts]);
    if (pts.length < 2) return toast(`${m.name} için bugün kayıtlı rota yok.`);
    let dist = 0;
    for (let i = 1; i < pts.length; i++) dist += GpsLib.distM({ lat: pts[i - 1][0], lng: pts[i - 1][1] }, { lat: pts[i][0], lng: pts[i][1] });
    const ll = pts.map((p) => [p[0], p[1]]);
    routeLayer = L.layerGroup([
      L.polyline(ll, { color: '#0f172a', weight: 8, opacity: 0.35 }),
      L.polyline(ll, { color: m.color, weight: 5, opacity: 0.95 }),
      L.circleMarker(ll[0], { radius: 7, color: '#fff', weight: 2, fillColor: '#16a34a', fillOpacity: 1 })
        .bindTooltip(`Başlangıç ${hhmm(pts[0][2])}`, { permanent: true, direction: 'top', className: 'rtip' }),
    ]).addTo(map);
    setFollow(false);
    map.fitBounds(ll, { padding: [70, 70], maxZoom: 17 });
    $('routeText').textContent = `🛣️ ${m.name} · bugün ${fmtKm(dist)} · başlangıç ${hhmm(pts[0][2])}`;
    $('routeBar').classList.remove('hidden');
  }
  function hideRoute() {
    if (routeLayer) { routeLayer.remove(); routeLayer = null; }
    $('routeBar').classList.add('hidden');
  }
  $('routeClose').onclick = hideRoute;

  // ================= Varış süresi =================
  async function osrm(profile, a, b) {
    const url = `https://routing.openstreetmap.de/routed-${profile}/route/v1/driving/${a.lng},${a.lat};${b.lng},${b.lat}?overview=false`;
    const ctrl = new AbortController();
    const t = setTimeout(() => ctrl.abort(), 8000);
    try {
      const j = await (await fetch(url, { signal: ctrl.signal })).json();
      return j.routes && j.routes[0] ? { s: j.routes[0].duration, d: j.routes[0].distance } : null;
    } catch { return null; } finally { clearTimeout(t); }
  }

  async function openEta(id) {
    const m = members.get(id);
    if (!m || !m.loc) return;
    const targets = meta.zones.map((z) => ({ label: `${z.icon} ${z.name}`, lat: z.lat, lng: z.lng }));
    const me = members.get(myId);
    if (me && me.loc && id !== myId) targets.unshift({ label: '🙋 Size', lat: me.loc.lat, lng: me.loc.lng });
    if (!targets.length) {
      return sheet('⏱️ Varış süresi', '<p class="muted">Varış süresi için önce bir <b>güvenli bölge</b> (Ev, İş…) ekleyin.</p><button class="primary" data-fx="zoneNew">➕ Bölge ekle</button>');
    }
    sheet(`⏱️ ${m.name} ne zaman varır?`, `<ul class="list" id="etaList">${targets.map((t, i) =>
      `<li><div class="grow"><b>${esc(t.label)}</b><small id="eta${i}">hesaplanıyor…</small></div></li>`).join('')}</ul>
      <p class="muted small left">Süreler trafiksiz tahmindir.</p>`);
    targets.forEach(async (t, i) => {
      const straight = GpsLib.distM(m.loc, t);
      const el = () => document.getElementById('eta' + i);
      if (straight < 80) { if (el()) el().textContent = '✅ Şu an orada'; return; }
      const [car, foot] = await Promise.all([osrm('car', m.loc, t), straight < 15000 ? osrm('foot', m.loc, t) : null]);
      if (!el()) return;
      if (!car && !foot) {
        // Yol bilgisi alınamazsa kuş uçuşu tahmin
        el().textContent = `🚗 ~${fmtMin((straight * 1.4) / 11)} · ${fmtKm(straight)} (kuş uçuşu, yaklaşık)`;
        return;
      }
      const parts = [];
      if (car) parts.push(`🚗 ${fmtMin(car.s)}`);
      if (foot) parts.push(`🚶 ${fmtMin(foot.s)}`);
      parts.push(fmtKm((car || foot).d));
      el().textContent = parts.join(' · ');
    });
  }

  // ================= Bildirimler =================
  function notifPrefs() {
    try { return { zone: true, battery: true, offline: true, speed: true, ...JSON.parse(store.get('notifPrefs') || '{}') }; }
    catch { return { zone: true, battery: true, offline: true, speed: true }; }
  }

  function showBanner(ev) {
    $('bannerTitle').textContent = ev.title;
    $('bannerBody').textContent = ev.body || '';
    const b = $('banner');
    b.className = 'banner ' + (ev.kind === 'sos' ? 'sos' : ev.kind === 'nudge' ? 'nudge' : '');
    b.onclick = () => { b.classList.add('hidden'); if (ev.about) window.focusMember(ev.about); };
    clearTimeout(showBanner.t);
    showBanner.t = setTimeout(() => b.classList.add('hidden'), ev.kind === 'sos' ? 20000 : 7000);
    // Telefon uygulamasında titreşim ve sistem bildirimini arka plan servisi yapar
    if (!NATIVE && navigator.vibrate) navigator.vibrate(ev.kind === 'sos' ? [600, 200, 600, 200, 600] : [250, 120, 250]);
  }

  function openEvents() {
    $('evDot').classList.add('hidden');
    store.set('evSeen_' + store.get('group'), String(Date.now()));
    sheet('🔔 Son bildirimler', `<ul class="list">${events.map((e) =>
      `<li data-fx="focus" data-id="${e.about || ''}"><div class="grow"><b>${esc(e.title)}</b><small>${esc(e.body || '')} · ${ago(e.ts)}</small></div></li>`).join('')
      || '<li class="muted">Henüz bildirim yok.</li>'}</ul>`);
  }

  function openAlerts() {
    const p = notifPrefs();
    sheet('⚙️ Uyarı ayarları', `
      <p class="muted small left"><b>Bu telefonda</b> hangi bildirimleri almak istiyorsunuz? (🆘 Acil ve 📳 titreşimli bildirimler her zaman gelir.)</p>
      <ul class="list">${NOTIF_KINDS.map(([k, label]) =>
        `<li><label class="switch"><input type="checkbox" data-pref="${k}" ${p[k] ? 'checked' : ''}/> ${label}</label></li>`).join('')}</ul>
      <label class="left">🚨 Hız sınırı (tüm grup için, km/s — 0: kapalı)
        <div class="row"><input id="speedLimit" type="number" min="0" max="300" inputmode="numeric" value="${meta.speedLimit}" />
        <button class="chip" data-fx="saveLimit">Kaydet</button></div>
      </label>
      <p class="muted small left">Şarj uyarısı %15 ve %5'te, "haber yok" uyarısı 15 dakika sonra gelir.</p>`);
    $('sheetBody').querySelectorAll('[data-pref]').forEach((c) => {
      c.onchange = () => {
        const np = notifPrefs(); np[c.dataset.pref] = c.checked;
        store.set('notifPrefs', JSON.stringify(np));
        if (NATIVE && NATIVE.setNotifPrefs) NATIVE.setNotifPrefs(JSON.stringify(np));
      };
    });
  }

  // ================= Buton yönlendirme =================
  document.addEventListener('click', (e) => {
    const b = e.target.closest('[data-fx]');
    if (!b) return;
    const id = b.dataset.id;
    switch (b.dataset.fx) {
      case 'zoneNew': startZoneEdit(null); break;
      case 'zoneEdit': startZoneEdit(meta.zones.find((z) => z.id === id)); break;
      case 'zoneGo': { const z = meta.zones.find((x) => x.id === id); closeSheet(); setFollow(false); map.setView([z.lat, z.lng], 16); break; }
      case 'zoneDel': {
        const z = meta.zones.find((x) => x.id === id);
        if (z && confirm(`${z.icon} ${z.name} bölgesi silinsin mi?`)) { send({ type: 'zoneDelete', id }); closeSheet(); }
        break;
      }
      case 'nudge': map.closePopup(); openNudge(id); break;
      case 'nudgeSend': {
        const text = b.dataset.text || ($('nudgeText') && $('nudgeText').value.trim());
        if (!text) return toast('Bir mesaj seçin ya da yazın.');
        if (!send({ type: 'nudge', to: id, text })) return toast('Bağlantı yok, tekrar deneyin.');
        closeSheet();
        break;
      }
      case 'route': map.closePopup(); showRoute(id); break;
      case 'eta': map.closePopup(); openEta(id); break;
      case 'focus': if (id) { closeSheet(); window.focusMember(id); } break;
      case 'saveLimit': {
        const v = Math.max(0, Math.min(300, +$('speedLimit').value || 0));
        if (send({ type: 'settings', speedLimit: v })) { toast(v ? `Hız sınırı: ${v} km/s` : 'Hız uyarısı kapatıldı'); closeSheet(); }
        break;
      }
    }
  });
  $('zonesFab').onclick = openZones;
  $('zonesBtn').onclick = openZones;
  $('eventsFab').onclick = openEvents;
  $('eventsBtn').onclick = openEvents;
  $('alertsBtn').onclick = openAlerts;

  function applyMeta(m) {
    meta = m;
    localStorage.setItem('kt_' + metaKey(), JSON.stringify(meta));
    drawZones();
    renderList();
    for (const mm of members.values()) if (markers.has(mm.id)) markers.get(mm.id).marker.setPopupContent(popup(mm));
  }

  // ================= app.js'nin çağırdığı arayüz =================
  window.Features = {
    initMap() {
      setBase(!!store.get('sat'));
      zoneLayer.addTo(map);
      try { meta = JSON.parse(localStorage.getItem('kt_' + metaKey())) || meta; } catch {}
      drawZones();
    },
    onWelcome(msg) {
      // Sunucu sıfırlandıysa bölgeleri telefondaki kopyadan geri yükle
      let cached = null;
      try { cached = JSON.parse(localStorage.getItem('kt_' + metaKey())); } catch {}
      if (msg.meta.rev === 0 && cached && cached.rev > 0) send({ type: 'restoreMeta', meta: cached });
      else applyMeta(msg.meta);
      events = msg.events || [];
      const seen = +(store.get('evSeen_' + store.get('group')) || 0);
      $('evDot').classList.toggle('hidden', !events.some((e) => e.ts > seen));
      if (NATIVE && NATIVE.setNotifPrefs) NATIVE.setNotifPrefs(JSON.stringify(notifPrefs()));
      // Bildirime dokunarak açıldıysa o kişiyi göster
      const f = NATIVE && NATIVE.consumeFocus ? NATIVE.consumeFocus() : '';
      if (f) setTimeout(() => window.focusMember(f), 400);
    },
    onMessage(msg) {
      if (msg.type === 'meta') applyMeta(msg.meta);
      else if (msg.type === 'notify') {
        const ev = msg.event;
        if (ev.kind !== 'nudge') { events.unshift(ev); events.length = Math.min(events.length, 40); }
        const p = notifPrefs();
        if (p[ev.kind] === false) return;
        if (ev.kind !== 'nudge' && $('sheet').classList.contains('hidden')) $('evDot').classList.remove('hidden');
        showBanner(ev);
      } else if (msg.type === 'sent') {
        if (msg.kind === 'sos') toast('🆘 Acil bildirim gruba gönderildi');
        else toast(msg.reach ? '📳 Titreşimli bildirim gönderildi' : '📳 Gönderildi (kişinin telefonu şu an bağlı değil)');
      }
    },
    zoneLabel(m) {
      const z = m.online ? zoneOf(m) : null;
      return z ? `${z.icon} ${z.name} bölgesinde` : '';
    },
    popupButtons(m) {
      const btns = [];
      btns.push(`<button data-fx="route" data-id="${m.id}">🛣️ Bugünkü rota</button>`);
      if (m.loc) btns.push(`<button data-fx="eta" data-id="${m.id}">⏱️ Varış süresi</button>`);
      if (m.id !== myId) btns.push(`<button data-fx="nudge" data-id="${m.id}">📳 Titreşimli bildirim</button>`);
      return `<div class="popbtns">${btns.join('')}</div>`;
    },
  };

  // app.js haritayı bu dosya yüklenmeden önce oluşturduysa şimdi kur
  if (map) Features.initMap();
})();
