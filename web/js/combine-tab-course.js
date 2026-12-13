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
      var c = t && num(t.carcassTemp) ? Math.round(celsius(t.carcassTemp)) : null;
      var w = t && num(t.wear) ? Math.round(wearPct(t.wear)) : null;
      e.querySelector('.t .num').textContent = c === null ? '—' : String(c);
      e.classList.toggle('cold', c !== null && c < 76);
      e.classList.toggle('hot', c !== null && c > 95);
      setNum(e.querySelector('.w b'), w === null ? '—' : String(w));
      e.classList.toggle('worn', w !== null && w < 75);
      e.querySelector('.bar i').style.width = (w === null ? 0 : Math.max(0, Math.min(100, w))) + '%';
    });
  }

  // Électronique : clé d'affichage → [champ télémétrie, groupe, couleur du groupe, format, libellé du jeu]
  var ELEC = {
    tc: ['tc', 'tc', 'var(--blue)', 'int'],
    tcs: ['tcSlip', 'tc', 'var(--blue)', 'int'],
    tcc: ['tcCut', 'tc', 'var(--blue)', 'int'],
    abs: ['abs', 'brk', 'var(--red)', 'int'],
    bb: ['brakeBias', 'brk', 'var(--red)', 'bb'],
    bbm: ['brakeMigration', 'brk', 'var(--red)', 'dec'],
    arbf: ['frontAntiSway', 'arb', 'var(--orange)', 'int', 'frontAntiSwayLabel'],
    arbr: ['rearAntiSway', 'arb', 'var(--orange)', 'int', 'rearAntiSwayLabel']
  };
  // Tableau des catégories (spec § 5.2, fait foi) : TC, SLIP, CUT et BB partout
  var CAT_ELEC = { HY: { abs: 0, bbm: 1, arbf: 1, arbr: 1 }, LMP2: { abs: 0, bbm: 1, arbf: 0, arbr: 0 }, LMP3: { abs: 0, bbm: 1, arbf: 0, arbr: 0 },
                   GT3: { abs: 1, bbm: 0, arbf: 0, arbr: 0 }, GTE: { abs: 0, bbm: 0, arbf: 0, arbr: 0 } };
  function fmt(v, kind) {
    if (!num(v)) return '—';
    if (kind === 'bb') return (v <= 1 ? v * 100 : v).toFixed(1);
    if (kind === 'dec') return Math.round(v * 10) / 10 + '';
    return String(Math.round(v));
  }
  function gameLabel(e, def) { return def[4] && typeof e[def[4]] === 'string' && e[def[4]] ? e[def[4]] : null; }
  function paintElec(e, cat) {
    e = e || {};
    var table = CAT_ELEC[cat] || null, prev = S.elec, next = {}, changed = null, count = { tc: 0, brk: 0, arb: 0 };
    var any = Object.keys(ELEC).some(function (k) { return num(e[ELEC[k][0]]) || !!gameLabel(e, ELEC[k]); });
    Object.keys(ELEC).forEach(function (k) {
      var def = ELEC[k], raw = e[def[0]], max = e[def[0] + 'Max'], label = gameLabel(e, def);
      // catégorie connue : le tableau ; inconnue : ce que la voiture transmet (tout, tant que rien n'est arrivé)
      var show = table ? (table[k] === undefined || table[k] === 1) : (!any || num(raw) || !!label);
      var cellBox = $('[data-e="' + k + '"]');
      cellBox.hidden = !show;
      if (!show) return;
      count[def[1]]++;
      // Essai en jeu (2026-12-11) : le libellé du jeu (« P16 », « D-P2 ») reste celui du garage, le chiffre suit vos réglages :
      // le chiffre d'abord ; le libellé seulement à 0 (barre détachée) ou sans chiffre
      var txt = num(max) && max === 0 ? '—' : (label && !(num(raw) && raw > 0) ? label : fmt(raw, def[3]));    // pas d'ABS (maximum 0) : « — »
      next[k] = txt;
      var cell = cellBox.querySelector('.num');
      cell.textContent = txt;
      cell.classList.toggle('long', txt.length > 5);          // libellé long du jeu : plus petit pour tenir dans la case
      if (prev && prev[k] !== undefined && prev[k] !== txt && txt !== '—' && prev[k] !== '—') changed = { key: k, from: prev[k], raw: raw, max: max, txt: txt };
    });
    ['tc', 'brk', 'arb'].forEach(function (g) { var sec = $('#el-' + g); sec.hidden = !count[g]; sec.style.flex = String(count[g] || 1); });
    S.elec = next;
    if (changed) showDial(changed);
  }

  var dialTimer = null, flashed = null;
  function showDial(c) {
    var def = ELEC[c.key], zone = $('#zone'), steps = $('#dial-steps');
    zone.style.setProperty('--dc', def[2]);
    $('#dial-l').textContent = $('[data-e="' + c.key + '"] .cap').textContent;
    $('#dial-from').textContent = c.from + ' →';
    $('#dial-v').textContent = c.txt;
    var html = '', i, n = num(c.max) && c.max > 0 && c.max <= 30 && num(c.raw) ? Math.round(c.max) : 0;
    for (i = 1; i <= n; i++) html += '<i' + (i <= Math.round(c.raw) ? ' class="on"' : '') + '></i>';
    steps.innerHTML = html;                                   // balises fixes seulement
    $('#dial-r').textContent = n ? Math.round(c.raw) + ' sur ' + n : (def[3] === 'bb' ? '% à l\u2019avant' : '');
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
    $('#lim-l').textContent = d.pitLimiterOn === true ? 'activé' : '';      // état réel du jeu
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
    $('#night-l').textContent = S.night ? 'activé' : '';
  }
  $('#b-night').addEventListener('pointerdown', function () {      // au premier contact (spec § 5.5)
    S.night = !S.night;
    try { window.localStorage.setItem(NIGHT_KEY, S.night ? '1' : '0'); } catch (e) { /* stockage indisponible */ }
    applyNight();
  });
  applyNight();

  // ═══ Case centrale selon la catégorie (spec § 5.1) : HY = batterie, deploy, regen, VE ; GT3 = VE et tours ; autres = litres et tours ═══
  function comma(v, n) { return v.toFixed(n).replace('.', ','); }
  function txt(id, text) { var e = $('#' + id); if (e.textContent !== text) e.textContent = text; }
  function pct(v) { return num(v) ? Math.max(0, Math.min(100, Math.round(v))) : 0; }
  function paintMid(d) {
    var cat = d.playerClass, f = d.fuel || {}, el = d.electronics || {}, v = (d.engineer || {}).values || {};
    var batt = num(d.hypercarBatteryPercent) ? d.hypercarBatteryPercent : null, ve = num(f.ersPercent) ? f.ersPercent : null;
    var laps = num(v.autonomyLaps) ? comma(v.autonomyLaps, 1) : '—';
    var kind = cat === 'HY' || (!cat && batt !== null && ve !== null) ? 'batt' : (cat === 'GT3' ? 've' : 'fuel');
    $('#mid').setAttribute('data-kind', kind);
    if (kind === 'batt') {
      txt('mid-cap', 'Batterie'); txt('mid-v', batt === null ? '—' : String(Math.round(batt))); txt('mid-u', '%');
      $('#mid-bar').style.width = pct(batt) + '%';
      // Essai en jeu (2026-12-11) : la carte moteur (mMotorMap) suit vos réglages ; engineMap restait figé
      var dep = num(el.motorMap) ? el.motorMap : el.engineMap;
      txt('mid-deploy', num(dep) ? String(Math.round(dep)) : '—');
      // Regen retirée (essais du 2026-12-12) : aucune valeur du jeu ne suit le réglage, on n'affiche pas un chiffre figé
      // Pas de % de VE ici (demande du 2026-12-12) : la ligne du bas est masquée pour les Hypercar
    } else if (kind === 've') {
      txt('mid-cap', 'Énergie'); txt('mid-v', ve === null ? '—' : String(Math.round(ve))); txt('mid-u', '%');
      $('#mid-bar').style.width = pct(ve) + '%';
      txt('mid-2', laps); txt('mid-2u', 'tours');
    } else {
      var l = num(f.liters) ? f.liters : null;
      txt('mid-cap', 'Carburant'); txt('mid-v', l === null ? '—' : comma(l, 1)); txt('mid-u', 'L');
      $('#mid-bar').style.width = (l !== null && num(f.maxCapacity) && f.maxCapacity > 0 ? pct(l / f.maxCapacity * 100) : 0) + '%';
      txt('mid-2', laps); txt('mid-2u', 'tours');
    }
  }

  // Couche multilink du volant : nom et couleur donnés par SimHub (#RRGGBB ou #AARRGGBB)
  function paintLayer(w) {
    var e = $('#mid-layer'), on = !!w && (num(w.layer) || !!w.layerName);
    e.hidden = !on;
    if (!on) return;
    txt('mid-layer', w.layerName ? String(w.layerName) : 'COUCHE ' + w.layer);
    var m = /^#(?:[0-9a-f]{2})?([0-9a-f]{6})$/i.exec(String(w.layerColor || '')), n = m ? parseInt(m[1], 16) : null;
    // texte sombre sur une couleur claire, blanc sur une couleur foncée
    var light = n !== null && 0.299 * (n >> 16) + 0.587 * ((n >> 8) & 255) + 0.114 * (n & 255) > 120;
    e.style.background = m ? '#' + m[1] : '';
    e.style.color = m ? (light ? '#0a0a0a' : '#fff') : '';
  }

  function paint(d) {
    if (!d || typeof d !== 'object') return;
    paintTyres(d.tires);
    paintMid(d);
    paintLayer(d.wheel);
    paintElec(d.electronics, d.playerClass);
    paintButtons(d);
  }
  /* ATTENTE : toutes les valeurs repassent à « — » (aucune donnée périmée à l'écran). Le mode nuit n'est pas touché. */
  function reset() {
    hideDial();
    S.elec = null;
    paintTyres(null); paintMid({}); paintLayer(null); paintElec({}); paintButtons({});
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
      if (!cfg || !cfg.key) { if (span) span.parentNode.removeChild(span); return; }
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
  var seatTimers = {};
  C.on('buttonbox.ack', function (d) {
    if (d.ok || d.action !== 'down') return;
    var b = $('[data-b="' + d.button + '"]');
    // Réglage du siège sans touche : rappel sur le bouton lui-même (1,5 s)
    if (b && /^seat_/.test(d.button) && /aucune touche/i.test(d.reason || '')) {
      var sm = b.querySelector('small');
      sm.textContent = 'à choisir dans les Réglages';
      clearTimeout(seatTimers[d.button]);
      seatTimers[d.button] = setTimeout(function () { sm.textContent = ''; }, 1500);
      return;
    }
    C.toast('Touche non envoyée : ' + (d.reason || 'refusée par le PC'));
  });

  // ═══ Actions de la page (dash simplifié) : Widgets, Siège / Retour, Repère ═══
  var HOLD_MS = 500, markTimer = null, held = null;
  function act(name, fn) { $('#bbx [data-act="' + name + '"]').addEventListener('pointerdown', function (e) { e.preventDefault(); fn(this, e); }); }
  // Widgets : appui bref = widget suivant à gauche de la Samsung ; appui long = à droite (envoyé dès les 500 ms)
  act('widgets', function (button, e) {
    if (held) clearTimeout(held.timer);
    held = { id: e.pointerId, timer: setTimeout(function () { held = null; C.send({ type: 'widgets.next', side: 'right' }); }, HOLD_MS) };
  });
  function lift(e, send) {                        // seul le doigt posé sur « Widgets » compte
    if (!held || e.pointerId !== held.id) return;
    clearTimeout(held.timer); held = null;
    if (send) C.send({ type: 'widgets.next', side: 'left' });
  }
  window.addEventListener('pointerup', function (e) { lift(e, true); });
  window.addEventListener('pointercancel', function (e) { lift(e, false); });
  act('seat', function () { $('#bbx').classList.add('seat-mode'); });
  act('back', function () { $('#bbx').classList.remove('seat-mode'); });
  act('marker', function (b) {
    C.send({ type: 'diag.marker' });
    b.classList.add('flash');
    clearTimeout(markTimer);
    markTimer = setTimeout(function () { b.classList.remove('flash'); }, 1000);
  });
  C.on('diag.marker.ack', function (d) { if (!d.recording) C.toast('Repère : aucun relevé en cours'); });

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

  window.CombineCourse = { state: S, paint: paint, reset: reset };      // inspection et tests
})();
