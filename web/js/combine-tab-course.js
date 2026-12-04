/* Combiné iPad — onglet COURSE : pneus, électronique, cadran de réglage, button box, mode nuit (manuel), écran d'attente.
 * ES5. Deux sources : le noyau (combine-core.js : état « course » du serveur, messages du WebSocket principal) et
 * /ws/telemetry?profile=combine (flux allégé : pneus, électronique, états des boutons).
 *
 * LIVE / ATTENTE vient du SERVEUR (race.state). Les trames ne sont affichées que pendant LIVE ; en ATTENTE un écran animé
 * (jeu détecté, durée de l'attente, dernier circuit) remplace la page et les valeurs repassent à « — ». La dernière trame
 * mémorisée par le serveur à la connexion (parfois vieille de plusieurs heures) n'est donc jamais affichée en ATTENTE.
 */
(function () {
  'use strict';
  var C = window.Combine;
  var WS_BASE = (location.protocol === 'https:' ? 'wss://' : 'ws://') + location.host;
  var TOKEN = window.AUTH_TOKEN && window.AUTH_TOKEN.indexOf('__') !== 0 ? window.AUTH_TOKEN
    : ((location.search.match(/[?&]token=([^&]+)/) || [])[1] || '');
  var DIAL_MS = 2000;

  var S = {
    elec: null,           // dernières valeurs d'électronique affichées (détection d'un réglage)
    night: false,         // mode nuit : choisi au bouton seulement (C2), mémorisé sur l'iPad
    keys: null,           // correspondance boutons → touches (buttonbox.config)
    track: ''             // dernier circuit connu
  };

  function $(s) { return document.querySelector(s); }
  function $$(s) { return [].slice.call(document.querySelectorAll(s)); }
  function num(v) { return typeof v === 'number' && isFinite(v); }

  // ═══ Affichage des données du jeu ═══
  function setNum(el, text) { if (el.firstChild && el.firstChild.nodeType === 3) el.firstChild.nodeValue = text; else el.insertBefore(document.createTextNode(text), el.firstChild); }

  // Températures : le jeu donne la carcasse en kelvins ; le plugin peut déjà convertir → on accepte les deux.
  function celsius(v) { return v > 200 ? v - 273.15 : v; }
  function wearPct(v) { return v <= 1 ? v * 100 : v; }

  function paintTyres(tires) {
    $$('#tyres .ty').forEach(function (e) {
      var t = tires && tires[e.getAttribute('data-k')];
      var tEl = e.querySelector('.t .num'), wBox = e.querySelector('.w'), wEl = wBox.querySelector('.num');
      var c = t && num(t.carcassTemp) ? Math.round(celsius(t.carcassTemp)) : null;
      var w = t && num(t.wear) ? Math.round(wearPct(t.wear)) : null;
      tEl.textContent = c === null ? '—' : String(c);
      e.classList.toggle('cold', c !== null && c < 76);
      e.classList.toggle('hot', c !== null && c > 95);
      setNum(wEl, w === null ? '—' : String(w));
      wBox.classList.toggle('low', w !== null && w < 75);
      e.classList.toggle('worn', w !== null && w < 75);
      e.querySelector('.bar i').style.width = (w === null ? 0 : Math.max(0, Math.min(100, w))) + '%';
    });
  }

  // Électronique : clé d'affichage → [champ télémétrie, libellé, couleur du groupe, format]
  var ELEC = {
    abs: ['abs', 'ABS', 'var(--green)', 'int'],
    bb: ['brakeBias', 'BB', 'var(--red)', 'bb'],
    bbm: ['brakeMigration', 'BB-MIG', 'var(--red)', 'dec'],
    tc: ['tc', 'TC', 'var(--blue)', 'int'],
    tcs: ['tcSlip', 'TC-SLIP', 'var(--blue)', 'int'],
    tcc: ['tcCut', 'TC-CUT', 'var(--blue)', 'int'],
    arbf: ['frontAntiSway', 'ARB AV', 'var(--orange)', 'int', 'frontAntiSwayLabel'],
    arbr: ['rearAntiSway', 'ARB AR', 'var(--orange)', 'int', 'rearAntiSwayLabel']
  };
  function fmt(v, kind) {
    if (!num(v)) return '—';
    if (kind === 'bb') return (v <= 1 ? v * 100 : v).toFixed(1);
    if (kind === 'dec') return Math.round(v * 10) / 10 + '';
    return String(Math.round(v));
  }
  function paintElec(e) {
    e = e || {};
    var prev = S.elec, next = {}, changed = null;
    Object.keys(ELEC).forEach(function (k) {
      var def = ELEC[k], raw = e[def[0]], max = e[def[0] + 'Max'];
      var label = def[4] && typeof e[def[4]] === 'string' && e[def[4]] ? e[def[4]] : null;   // libellé du jeu (« P4 »)
      // Pas d'ABS sur la voiture (maximum annoncé à 0) : « — »
      var txt = num(max) && max === 0 ? '—' : (label || fmt(raw, def[3]));
      next[k] = txt;
      var cell = $('[data-e="' + k + '"] .num');
      cell.textContent = txt;
      cell.classList.toggle('long', txt.length > 5);          // libellé long du jeu : plus petit pour tenir dans la case
      if (prev && prev[k] !== txt && txt !== '—' && prev[k] !== '—') changed = { key: k, raw: raw, max: max, txt: txt };
    });
    S.elec = next;
    if (changed) showDial(changed);
  }

  var dialTimer = null, flashed = null;
  function showDial(c) {
    var def = ELEC[c.key], zone = $('#zone');
    zone.style.setProperty('--dc', def[2]);
    $('#dial-l').textContent = def[1];
    $('#dial-v').textContent = c.txt;
    var frac = null;
    if (def[3] === 'bb') frac = (parseFloat(c.txt) - 40) / 30;
    else if (num(c.max) && c.max > 0) frac = c.raw / c.max;
    $('#dial-arc').setAttribute('stroke-dasharray', (frac === null ? 0 : 471 * Math.max(0.02, Math.min(1, frac))).toFixed(0) + ' 628');
    $('#dial-r').textContent = def[3] === 'bb' ? '% avant · réglé au volant'
      : (num(c.max) && c.max > 0 ? 'sur ' + Math.round(c.max) + ' · réglé au volant' : 'réglé au volant');
    if (flashed) flashed.classList.remove('flash');
    flashed = $('[data-e="' + c.key + '"]'); flashed.classList.add('flash');
    zone.classList.add('show-dial');
    clearTimeout(dialTimer);
    dialTimer = setTimeout(function () { zone.classList.remove('show-dial'); if (flashed) flashed.classList.remove('flash'); flashed = null; }, DIAL_MS);
  }
  function hideDial() {
    clearTimeout(dialTimer);
    $('#zone').classList.remove('show-dial');
    if (flashed) { flashed.classList.remove('flash'); flashed = null; }
  }

  var WIPERS = ['arrêt', 'auto', 'lent', 'rapide'];      // wipersMode 0…3 (ordre à vérifier en jeu)
  function paintButtons(d) {
    function btn(id) { return $('[data-b="' + id + '"]'); }
    btn('pit_limiter').classList.toggle('amber', d.pitLimiterOn === true);
    $('#lim-l').textContent = d.pitLimiterOn === true ? 'activé' : '\u00a0';      // état réel du jeu
    btn('headlights').classList.toggle('on', d.headlightsOn === true);
    var w = d.wipersMode;
    btn('wipers').classList.toggle('on', num(w) && w > 0);
    $('#wip-l').textContent = num(w) ? (WIPERS[w] || 'mode ' + w) : '—';
    // Contact : état réel du jeu (ignitionOn) ; à défaut, moteur tournant
    btn('ignition').classList.toggle('on', typeof d.ignitionOn === 'boolean' ? d.ignitionOn : d.engineRunning === true);
    btn('starter').classList.toggle('on', d.starterActive === true);
    // Demande d'arrêt : « REQUEST » dans l'état des stands (valeur exacte à confirmer en jeu)
    btn('pit_request').classList.toggle('blue', typeof d.pitState === 'string' && /REQUEST/i.test(d.pitState));
  }

  // Mode nuit : au bouton seulement (le passage automatique selon l'heure de piste est retiré, C2).
  var NIGHT_KEY = 'combine_night';
  try { S.night = window.localStorage.getItem(NIGHT_KEY) === '1'; } catch (e) { /* stockage indisponible */ }
  function applyNight() {
    document.body.classList.toggle('night', S.night);
    $('#b-night').classList.toggle('on', S.night);
    $('#night-l').textContent = S.night ? 'activé' : 'désactivé';
  }
  $('#b-night').addEventListener('click', function () {
    S.night = !S.night;
    try { window.localStorage.setItem(NIGHT_KEY, S.night ? '1' : '0'); } catch (e) { /* stockage indisponible */ }
    applyNight();
  });
  applyNight();

  // ═══ Zone d'état (phase 6) : case centrale selon la séance, dégâts ═══
  var DAMAGE_MS = 10000, DAMAGE_MIN = 0.02, TEMP_LOW = 76, TEMP_HIGH = 95;
  var CORNERS = [['FL', 'AVG'], ['FR', 'AVD'], ['RL', 'ARG'], ['RR', 'ARD']];
  var damageTimer = null, damageLevel = 0, damaged = false;
  function comma(v, n) { return v.toFixed(n).replace('.', ','); }
  function tag(id, text, kind) {
    var e = $('#' + id);
    e.hidden = !text;
    if (text) { e.textContent = text; e.className = 'tag' + (kind ? ' ' + kind : ''); }
  }
  function txt(id, text) { var e = $('#' + id); if (e.textContent !== text) e.textContent = text; }

  function inRange(tires) {
    var k, n = 0;
    if (!tires) return false;
    for (k in tires) {
      if (!tires[k] || !num(tires[k].carcassTemp)) return false;
      var c = celsius(tires[k].carcassTemp);
      if (c < TEMP_LOW || c > TEMP_HIGH) return false;
      n++;
    }
    return n === 4;
  }

  function paintMid(d) {
    var eng = d.engineer || {}, v = eng.values || {}, f = d.fuel || {}, view = eng.session || 'race';
    var mid = $('#mid'), value = $('#mid-v');
    mid.setAttribute('data-view', view);
    value.className = 'num';
    var liters = num(f.liters) ? f.liters : null, auto = num(v.autonomyLaps) ? v.autonomyLaps : null, per = num(v.fuelPerLap) ? v.fuelPerLap : null;
    var extra = [num(f.ersPercent) ? 'énergie ' + Math.round(f.ersPercent) + ' %' : '', num(d.hypercarBatteryPercent) ? 'batterie ' + Math.round(d.hypercarBatteryPercent) + ' %' : ''];
    extra = extra.filter(Boolean);
    var tag1 = ['', ''], tag2 = ['', ''];
    if (view === 'practice') {
      txt('mid-cap', 'Consommation');
      txt('mid-v', per !== null ? comma(per, 2) : '—');
      txt('mid-sub', (per !== null ? 'litres par tour' : '') + (liters !== null ? String.fromCharCode(10) + Math.round(liters) + ' L à bord' + (auto !== null ? ' · ' + Math.floor(auto) + ' tours' : '') : ''));
      if (num(v.wearPerLap)) tag1 = ['usure ' + comma(v.wearPerLap, 1) + ' % / tour', ''];
    } else if (view === 'qualifying') {
      txt('mid-cap', 'Carburant');
      txt('mid-v', auto !== null ? String(Math.floor(auto)) : '—');
      txt('mid-sub', auto !== null ? 'tours possibles' + String.fromCharCode(10) + 'sur la fin de séance' : '');
      if (auto !== null && num(v.lapsRemaining)) {
        var enough = auto >= v.lapsRemaining + Math.min(0.5, v.lapsRemaining);
        tag1 = enough ? ['suffisant', 'ok'] : ['juste', 'warn'];
        value.className = 'num ' + (enough ? 'good' : 'bad');
      }
      if (inRange(d.tires)) tag2 = ['pneus à température', 'ok'];
    } else {
      txt('mid-cap', 'Carburant');
      txt('mid-v', auto !== null ? comma(auto, 1) : (liters !== null ? comma(liters, 1) : '—'));
      var line = [liters !== null && auto !== null ? comma(liters, 1) + ' L' : '', per !== null ? comma(per, 2) + ' L / tour' : ''].filter(Boolean).join(' · ');
      txt('mid-sub', (auto !== null ? 'tours à bord' : (liters !== null ? 'litres à bord' : '')) + (line ? String.fromCharCode(10) + line : ''));
      if (v.stops === 0) tag1 = ['sans arrêt', 'ok'];
      else if (num(v.pitLap)) tag1 = ['arrêt tour ' + v.pitLap, ''];
    }
    txt('mid-extra', extra.join(' · '));
    tag('mid-tag', tag1[0], tag1[1]);
    tag('mid-tag2', tag2[0], tag2[1]);
    var tyres = $$('#tyres .ty');
    tyres.forEach(function (e) {
      var t = d.tires && d.tires[e.getAttribute('data-k')];
      var c = t && num(t.carcassTemp) ? celsius(t.carcassTemp) : null;
      e.classList.toggle('ok', view === 'qualifying' && c !== null && c >= TEMP_LOW && c <= TEMP_HIGH);
    });
  }

  function damageItems(d) {
    var x = d.damage || {}, items = [], parts = {}, level = 0;
    if (num(x.aero) && x.aero >= DAMAGE_MIN) { items.push(['Carrosserie (aéro)', Math.round(x.aero * 100) + ' %']); parts.aero = 'hit'; level += x.aero; }
    CORNERS.forEach(function (c) {
      var susp = x['susp' + c[0]];
      if (x['wheelOff' + c[0]]) { items.push(['Roue ' + c[1], 'arrachée']); parts[c[0]] = 'bad'; level += 3; }
      else if (x['flat' + c[0]]) { items.push(['Pneu ' + c[1], 'crevé']); parts[c[0]] = 'bad'; level += 2; }
      if (num(susp) && susp >= DAMAGE_MIN) { items.push(['Suspension ' + c[1], Math.round(susp * 100) + ' %']); parts[c[0]] = parts[c[0]] || 'hit'; level += susp; }
    });
    return { items: items, parts: parts, level: level };
  }
  function showDamage(on) { $('#zone').classList.toggle('show-damage', on); }
  function paintDamage(d) {
    var info = damageItems(d), p = d.pit || {}, v = (d.engineer || {}).values || {};
    damaged = info.items.length > 0;
    if (!damaged) { clearTimeout(damageTimer); damageLevel = 0; showDamage(false); tag('mid-dmg', '', ''); return; }
    var rows = info.items.slice(0, 4);
    if (num(p.damageSeconds) && p.damageSeconds > 0) rows.push(['Réparation au stand', '≈ ' + Math.round(p.damageSeconds) + ' s']);
    if (num(v.autonomyLaps)) rows.push(['Carburant', comma(v.autonomyLaps, 1) + ' tours']);
    var html = rows.map(function (r) { return '<li><span>' + r[0] + '</span><b>' + r[1] + '</b></li>'; }).join('');
    var list = $('#dmg-list');
    if (list._html !== html) { list._html = html; list.innerHTML = html; }     // textes fixes et nombres seulement
    $$('#damage .part').forEach(function (e) {
      var state = info.parts[e.getAttribute('data-part')] || '';
      e.setAttribute('class', 'part' + (state ? ' ' + state : ''));
    });
    tag('mid-dmg', 'Dégâts · toucher', 'warn');
    if (info.level > damageLevel + 0.01) {                 // apparition ou aggravation
      showDamage(true);
      clearTimeout(damageTimer);
      damageTimer = setTimeout(function () { showDamage(false); }, DAMAGE_MS);
    }
    damageLevel = info.level;
  }
  $('#zone').addEventListener('click', function () {
    if (!damaged) return;
    clearTimeout(damageTimer);
    showDamage(!$('#zone').classList.contains('show-damage'));
  });

  function paint(d) {
    if (!d || typeof d !== 'object') return;
    paintTyres(d.tires);
    paintMid(d);
    paintDamage(d);
    paintElec(d.electronics);
    paintButtons(d);
  }
  /* ATTENTE : toutes les valeurs repassent à « — » (aucune donnée périmée à l'écran). Le mode nuit n'est pas touché. */
  function reset() {
    hideDial();
    paintTyres(null); paintMid({}); paintDamage({}); paintElec({}); paintButtons({});
  }
  window.CombineCourse = { paint: paint, reset: reset };      // aussi utilisé par les tests

  // ═══ Button box ═══
  // Envoi dès que le doigt touche (pointerdown) : plus réactif que le clic. Le relâchement est envoyé aussi :
  // le serveur s'en sert pour les touches maintenues (démarreur), il l'ignore pour les autres.
  var pressed = {};       // pointerId → identifiant du bouton
  function keyLabel(k) {
    var n = String(k || '').toLowerCase();
    return { esc: 'Échap', escape: 'Échap', echap: 'Échap', 'échap': 'Échap', enter: 'Entrée', space: 'Espace',
      up: '↑', down: '↓', left: '←', right: '→' }[n] || String(k).toUpperCase();
  }
  function paintKeys() {
    $$('.bbx .btn[data-b]').forEach(function (b) {
      var cfg = S.keys && S.keys[b.getAttribute('data-b')], span = b.querySelector('.key');
      if (!cfg) { if (span) span.parentNode.removeChild(span); return; }
      if (!span) { span = document.createElement('span'); span.className = 'key'; b.insertBefore(span, b.firstChild); }
      span.textContent = keyLabel(cfg.key);
    });
  }
  $$('.bbx .btn[data-b]').forEach(function (b) {
    var id = b.getAttribute('data-b');
    if (id === 'night') return;                       // local à l'iPad
    b.addEventListener('pointerdown', function (e) {
      pressed[e.pointerId] = id;
      b.classList.add('press');
      try { b.setPointerCapture(e.pointerId); } catch (err) { /* ignoré */ }
      C.send({ type: 'buttonbox.press', button: id, action: 'down' });
      e.preventDefault();
    });
    function release(e) {
      if (pressed[e.pointerId] !== id) return;
      delete pressed[e.pointerId];
      b.classList.remove('press');
      C.send({ type: 'buttonbox.press', button: id, action: 'up' });
    }
    b.addEventListener('pointerup', release);
    b.addEventListener('pointercancel', release);
    b.addEventListener('lostpointercapture', release);
  });
  C.on('buttonbox.config', function (d) { S.keys = d.buttons || {}; paintKeys(); });
  C.on('buttonbox.ack', function (d) {
    if (!d.ok && d.action === 'down') C.toast('Touche non envoyée : ' + (d.reason || 'refusée par le PC'));
  });

  // ═══ Écran d'attente : jeu détecté, durée de l'attente, dernier circuit connu ═══
  function fmtWait(ms) {
    var t = Math.max(0, Math.floor(ms / 1000)), p = function (n) { return (n < 10 ? '0' : '') + n; };
    return t < 3600 ? Math.floor(t / 60) + ':' + p(t % 60) : Math.floor(t / 3600) + ':' + p(Math.floor(t / 60) % 60) + ':' + p(t % 60);
  }
  function paintAttente() {
    if (C.raceLive()) return;
    var g = C.state.game;
    $('#att-game').textContent = g ? String(g.name || g.appId || g.id || 'Jeu') + ' détecté' : 'Aucun jeu détecté';
    var since = C.raceSince();
    $('#att-since').textContent = since ? fmtWait(Date.now() - since) : '--';
    $('#att-track').textContent = S.track || '--';
  }
  function applyRace(live) {
    $('#tab-course').classList.toggle('standby', !live);
    if (!live) { reset(); paintAttente(); }
  }
  C.registerTab({
    id: 'course', icon: '<path d="M5 12l2-5h10l2 5M3 12h18v5H3zM6 17v2M18 17v2"/>', label: 'Course', order: 20, autoOnLive: true,
    longPress: function () { C.setKeysShown(!document.body.classList.contains('keys-on')); },   // lettres des touches
    onShow: function () { applyRace(C.raceLive()); },
    onRace: function (live) { applyRace(live); }
  });
  C.onTick(paintAttente);
  C.on('game.state', paintAttente);
  applyRace(false);

  // ═══ Télémétrie (flux allégé), connectée en permanence (dernier circuit) ═══
  var telWs = null, telRetry = 0;
  function connectTelemetry() {
    var ws;
    try { ws = new WebSocket(WS_BASE + '/ws/telemetry?profile=combine&token=' + encodeURIComponent(TOKEN)); } catch (e) { retryTel(); return; }
    telWs = ws;
    ws.onopen = function () { telRetry = 0; };
    ws.onmessage = function (ev) {
      var d; try { d = JSON.parse(ev.data); } catch (e) { return; }
      if (d && d.session && d.session.trackName) S.track = String(d.session.trackName);
      if (C.raceLive()) paint(d);
    };
    ws.onclose = function () { if (ws === telWs) retryTel(); };
    ws.onerror = function () { /* onclose suit */ };
  }
  function retryTel() {
    telRetry++;
    setTimeout(connectTelemetry, Math.min(1000 * Math.pow(1.5, telRetry - 1), 8000));
  }
  connectTelemetry();

  window.CombineCourse = { state: S, paint: paint };      // inspection et tests
})();
