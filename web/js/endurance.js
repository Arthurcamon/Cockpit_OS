/**
 * Cockpit OS — Onglet Endurance v2 (référence : Design_code/mockups/Main.dc.html).
 *
 * Une seule source de données course : le WebSocket /ws/telemetry (trames
 * SimHub relayées par core/telemetry.py). Les noms de champs sont ceux des
 * modèles Pydantic de ce fichier et du plugin ../DLL_Simhub — aucun nom deviné.
 * Une donnée absente s'affiche « -- », jamais une valeur inventée.
 *
 * Mises à jour légères : chaque valeur a son élément (id `en-…`), mis à jour
 * par textContent / style ciblé, et seulement si la valeur a changé. Aucun
 * HTML n'est reconstruit à la réception d'une trame.
 *
 * ÉTAPES 1.1-1.3 (+ page Médias & son, voir plus bas) : bandeau du haut, changement de page, bandeau compact, bas
 * d'écran (Réglages + Batterie), état hors ligne, page Course. Les autres
 * pages s'ajoutent ensuite (voir RENDERERS).
 *
 * DONNÉES MANQUANTES côté télémétrie (affichées « -- » ou état neutre, jamais inventées) :
 *   drapeau, tour prédit, tour moyen, arrêts effectués, positions gagnées depuis le
 *   départ, état du contact (IGN OFF), vue caméra, tours d'énergie virtuelle estimés
 *   et conso VE (tag LIMITANT, ratio VE/Fuel), température moteur et firmware Fanatec.
 *
 * Design v48 : tokens dans web/css/endurance-tokens.css ; capture + contrôles de mise en
 * page : python tests/endurance_shot.py.
 *
 * REFONTE R1 (2026-11-21, chantier combiné iPad, docs/ipad/) : palette « Nothing sombre » ; pages Course · Média ·
 * Classement (provisoire, entre dans Course en R2) · Fanatec ; page Button box retirée (sur l'iPad) ; onglets
 * synchronisés avec l'iPad (State.enduranceTab + sendScene / window.onEnduranceTabRequest, app-ws.js) ; bouton
 * « Touches » (message buttonbox.keys, relayé par le serveur au combiné iPad).
 *
 * REFONTE S2 (2026-11-25, docs/ipad/TRANSITIONS.md) : Endurance = PAGE UNIQUE. Retirés : onglets, pages Média / Fanatec /
 * Classement / Button box, synchronisation d'onglets avec l'iPad. LIVE / ATTENTE n'est plus déduit ici d'un délai sans
 * trame : il vient du SERVEUR (message `race.state`, core/race_state.py) et les deux tablettes restent d'accord ; en
 * ATTENTE, un écran d'attente animé remplace la page. Le code du panneau Fanatec (anciennes lignes « PAGE FANATEC ») est
 * dans archive/avant_S2_2026-11-25/web/js/endurance.js : il sert de base à l'étape S6. Le mixeur (curseurs de volume de
 * la notch) reste ici : la notch en dépend (window.setAppVolume…).
 *
 * REFONTE R2 (2026-11-21) : page Course = bandeau de session (renderSession) + classement 1er + vous ±4 avec filtre
 * de catégorie (renderStd) ; drapeau lu dans session.flag (plugin, dérivation firstActiveFlag) : case du drapeau,
 * puce du bandeau et bande jaune en haut ; puce de session dans la barre du haut ; onglet Classement retiré.
 *
 * REFONTE R3a (2026-11-25) : colonne droite = chronos (prédit / dernier / meilleur) + courbe des 10 derniers tours
 * (renderChrono), relais (verdict + frise, renderRelay), carburant / VE. Code mort de R2 retiré (pneus, voyants, secteurs,
 * widget central, case drapeau, bandeaux).
 *
 * R3b (2026-11-25) : carte du circuit (renderMap) : tracé enregistré par le serveur (core/track_map.py), voitures placées par
 * leur position sur la piste, vous en blanc cerclé ; sans tracé, un message.
 */

'use strict';

window.Endurance = (function () {

  // Palette « Nothing sombre » (mêmes valeurs que web/css/endurance-tokens.css et le combiné iPad)
  var C = { blue: '#3d8bff', violet: '#b061ff', green: '#2fd27a', orange: '#ffb020',
            red: '#ed2630', cyan: '#2fc7d2', white: '#f2f2f0', text2: '#c8c8c4', text3: '#8f8f8b' };

  var root = null;
  var initialized = false;

  // ── Utilitaires DOM (écritures seulement si la valeur change) ─────────────
  var cache = {};
  function $(id) { return cache[id] || (cache[id] = document.getElementById(id)); }
  function setText(id, txt) { var e = $(id); if (e && e.textContent !== txt) e.textContent = txt; }
  function setColor(id, color) { var e = $(id); if (e && e._enColor !== color) { e._enColor = color; e.style.color = color; } }
  function setWidth(id, pct) { var e = $(id), w = pct + '%'; if (e && e._enW !== w) { e._enW = w; e.style.width = w; } }
  function setHeight(id, pct) { var e = $(id), h = pct + '%'; if (e && e._enH !== h) { e._enH = h; e.style.height = h; } }
  function setBg(id, color) { var e = $(id); if (e && e._enBg !== color) { e._enBg = color; e.style.background = color; } }
  function setClass(el, cls, on) { if (el) el.classList.toggle(cls, !!on); }

  // ── Formats (ceux de la maquette) ────────────────────────────────────────
  function isNum(v) { return typeof v === 'number' && isFinite(v); }
  function pad(n) { return (n < 10 ? '0' : '') + n; }
  function clampPct(v) { return isNum(v) ? Math.min(100, Math.max(0, v)) : 0; }
  /* 05:42:17 — durée de session. */
  function hms(sec) {
    if (!isNum(sec) || sec < 0) return '--:--:--';
    var s = Math.floor(sec);
    return pad(Math.floor(s / 3600)) + ':' + pad(Math.floor(s / 60) % 60) + ':' + pad(s % 60);
  }
  /* 1:52.906 — temps au tour. */
  function lapTime(sec) {
    if (!isNum(sec) || sec <= 0) return '--:--.---';
    var ms = Math.round(sec * 1000);
    var m = Math.floor(ms / 60000), s = (ms % 60000) / 1000;
    return m + ':' + (s < 10 ? '0' : '') + s.toFixed(3);
  }
  /* 4 / 2.5 / 56.4 — nombre sans décimale inutile. */
  function trimmed(v, d) { return isNum(v) ? String(parseFloat(v.toFixed(d))) : '--'; }
  /* Jauge : blanc, orange sous 15 %, rouge sous 5 %. */
  function levelColor(p) { return p < 5 ? C.red : (p < 15 ? C.orange : C.white); }

  // ── Drapeaux ─────────────────────────────────────────────────────────────
  // AUCUNE donnée de drapeau dans la télémétrie pour l'instant : la case reste
  // sur « aucun ». setFlag() est le point d'entrée à appeler quand le champ
  // existera (clés = celles de la maquette).
  var FLAGS = { aucun: 1, jaune: 1, bleu: 1, blanc: 1, vert: 1, orange: 1, noir: 1, damier: 1 };   // clés valides
  var currentFlag = null;
  // session.flag du plugin (nom anglais du drapeau agité, vide si aucun) → clé de FLAGS
  var FLAG_KEY = { yellow: 'jaune', blue: 'bleu', white: 'blanc', green: 'vert', orange: 'orange', black: 'noir', checkered: 'damier' };
  var FLAG_TEXT = { aucun: '--', jaune: 'Jaune', bleu: 'Bleu', blanc: 'Blanc', vert: 'Vert', orange: 'Orange', noir: 'Noir', damier: 'Arrivée' };
  var FLAG_CLS = { jaune: 'is-yellow', bleu: 'is-blue', blanc: 'is-white', vert: 'is-green', orange: 'is-orange', noir: 'is-black', damier: 'is-checkered' };
  function flagKeyOf(v) { return FLAG_KEY[String(v || '').toLowerCase()] || 'aucun'; }
  function setFlag(name) {
    var key = FLAGS[name] ? name : 'aucun';
    if (key === currentFlag) return;
    currentFlag = key;
    setClass(root, 'is-flag-yellow', key === 'jaune');     // bande jaune en haut de l'écran (R2)
    var chip = $('en-s-flag');
    if (chip) {
      chip.textContent = FLAG_TEXT[key];
      chip.className = 'en-chip en-chip--flag' + (FLAG_CLS[key] ? ' ' + FLAG_CLS[key] : '');
    }
  }

  // « Touches » : affiche / masque les lettres des touches sur les boutons de l'iPad (message buttonbox.keys).
  function paintKeysButton(show) {
    var b = $('en-keys');
    if (!b) return;
    b.classList.toggle('is-on', !!show);
    b.setAttribute('aria-pressed', show ? 'true' : 'false');
  }
  function initKeysButton() {
    var b = $('en-keys');
    if (!b) return;
    b.addEventListener('click', function () {
      var show = !b.classList.contains('is-on');
      paintKeysButton(show);
      if (typeof send === 'function') send({ type: 'buttonbox.keys', show: show });
    });
  }

  // ═══ RENDU ══════════════════════════════════════════════════════════════

  function fuelLaps(f) {
    if (isNum(f.estimatedLaps) && f.estimatedLaps > 0) return f.estimatedLaps;
    if (isNum(f.liters) && isNum(f.avgConsumptionPerLap) && f.avgConsumptionPerLap > 0) return f.liters / f.avgConsumptionPerLap;
    return null;
  }

  function renderTop(d) {
    var s = d.session || {};
    setFlag(flagKeyOf(s.flag));                          // session.flag (plugin) ; vide = aucun
    var TYPE = { race: 'Course', qualify: 'Qualification', qualifying: 'Qualification', practice: 'Essais', warmup: 'Warm-up', 'warm up': 'Warm-up' };
    var t = s.type ? (TYPE[String(s.type).toLowerCase()] || String(s.type)) : '';
    setText('en-stype', t || s.trackName ? [t, s.trackName].filter(Boolean).join(' · ') : '--');
  }

  /* 1:12:40 — durée tenable avec le carburant à bord. */
  function hmsShort(sec) {
    var s = Math.floor(sec);
    return Math.floor(s / 3600) + ':' + pad(Math.floor(s / 60) % 60) + ':' + pad(s % 60);
  }
  /* 6.3 → « 6 » ; sous un tour : « 0.6 ». */
  function lapsText(v) { return v === null ? '--' : (v < 1 ? v.toFixed(1) : String(Math.floor(v))); }

  // Temps au tour : un tour qui vient d'être bouclé est mis en évidence (contour blanc,
  // violet si c'est le meilleur) pendant LAP_FLASH_MS (durée choisie ici, pas dans la maquette).
  var LAP_FLASH_MS = 8000;
  var lastSeen = null, lapFlashUntil = 0, lapFlashBest = false;

  var fvView = 'fuel', lastData = {};
  function setFvView(v) {
    fvView = v;
    var box = $('en-fv');
    if (box) box.setAttribute('data-view', v);
    renderLapsFuel(lastData);
  }

  function renderLapsFuel(d) {
    var s = d.session || {}, f = d.fuel || {};
    setText('en-predicted', lapTime(s.predictedLapSeconds));      // tour prédit (PersistantTrackerPlugin)
    setText('en-last-lap', lapTime(s.lastLapTimeSeconds));
    setText('en-best-lap', lapTime(s.bestLapTimeSeconds));

    var last = s.lastLapTimeSeconds, best = s.bestLapTimeSeconds, now = Date.now();
    if (isNum(last) && last > 0) {
      if (lastSeen !== null && last !== lastSeen) { lapFlashUntil = now + LAP_FLASH_MS; lapFlashBest = isNum(best) && last <= best + 0.0005; }
      lastSeen = last;
    } else { lastSeen = null; lapFlashUntil = 0; }
    var flash = now < lapFlashUntil, box = $('en-laps');
    setClass(box, 'is-new', flash && !lapFlashBest);
    setClass(box, 'is-best', flash && lapFlashBest);

    // Réservoir : fuel.percent, sinon litres / capacité.
    var pct = isNum(f.percent) ? f.percent
            : (isNum(f.liters) && isNum(f.maxCapacity) && f.maxCapacity > 0 ? f.liters / f.maxCapacity * 100 : null);
    var ve = f.ersPercent;                                // énergie virtuelle (LMU)
    var fuelCol = levelColor(isNum(pct) ? pct : 100), veCol = levelColor(isNum(ve) ? ve : 100);

    var laps = fuelLaps(f), lapT = s.lastLapTimeSeconds, hasLap = isNum(lapT) && lapT > 0;
    var avg = (isNum(f.avgConsumptionPerLap) && f.avgConsumptionPerLap > 0) ? f.avgConsumptionPerLap : null;
    var lastC = (isNum(f.lastLapConsumption) && f.lastLapConsumption > 0) ? f.lastLapConsumption : null;

    // Onglets : mini-valeur de chaque ressource, toujours visible. MANQUANT : tours
    // d'énergie virtuelle, donc pas de tag « LIMITANT » (jamais affiché à tort).
    function tab(id, mini, col) {
      var el = $('en-fv-tab-' + id), low = col !== C.white;
      setText('en-fv-mini-' + id, mini);
      setColor('en-fv-mini-' + id, low ? col : C.text2);
      setClass(el, 'is-selected', fvView === id);
      if (el) { el.setAttribute('aria-selected', fvView === id ? 'true' : 'false'); setClass(el, 'is-low', low); el.style.setProperty('--fv-c', col); }
    }
    tab('fuel', isNum(f.liters) ? f.liters.toFixed(1) + ' L' : '--', isNum(pct) ? fuelCol : C.white);
    tab('ve', isNum(ve) ? Math.round(ve) + ' %' : '--', isNum(ve) ? veCol : C.white);

    var isFuel = fvView === 'fuel', col = isFuel ? fuelCol : veCol, level = isFuel ? pct : ve;
    setHeight('en-fv-gauge', clampPct(level));
    setBg('en-fv-gauge', isNum(level) ? col : C.text2);
    setText('en-fv-value', isFuel ? (isNum(f.liters) ? f.liters.toFixed(1) : '--') : (isNum(ve) ? String(Math.round(ve)) : '--'));
    setColor('en-fv-value', isNum(level) ? col : C.text2);
    setText('en-fv-unit', isFuel ? 'L' : '%');
    setText('en-fv-laps', isFuel ? lapsText(laps) : '--');              // VE : MANQUANT (tours d'énergie estimés)

    // À ajouter : valeur du plugin (refuelLiters) ; sinon estimation = tours
    // restants dans le temps de session × conso moyenne − litres à bord.
    var add = null;
    if (isNum(f.refuelLiters)) add = Math.max(0, f.refuelLiters);
    else if (avg !== null && hasLap && isNum(s.timeLeftSeconds) && s.timeLeftSeconds > 0 && isNum(f.liters)) {
      add = Math.max(0, s.timeLeftSeconds / lapT * avg - f.liters);
    }
    var showAdd = isFuel && add !== null;                               // VE : MANQUANT
    setText('en-fv-add', showAdd ? (add > 0 ? '+' : '') + add.toFixed(1) : '--');
    setColor('en-fv-add', showAdd && add > 0 ? C.green : C.white);
    setText('en-fv-add-u', isFuel ? 'L' : '%');
    setText('en-fuel-time', isFuel && laps !== null && hasLap ? hmsShort(laps * lapT) : '--');
    setText('en-fv-ratio', '--');                                       // MANQUANT : ratio VE / fuel optimal
    setText('en-fv-last', isFuel && lastC !== null ? lastC.toFixed(2) : '--');   // VE : MANQUANT
    setColor('en-fv-last', isFuel && lastC !== null && avg !== null ? (lastC > avg ? C.orange : C.green) : C.white);
    setText('en-fv-avg', isFuel && avg !== null ? avg.toFixed(2) : '--');
    var units = document.querySelectorAll('#en-fv .en-fv-cu');
    for (var i = 0; i < units.length; i++) if (units[i].textContent !== (isFuel ? 'L' : '%')) units[i].textContent = isFuel ? 'L' : '%';
  }

  // ═══ MIXEUR GLOBAL ═══════════════════════════════════════════════════════
  // (S2) Le lecteur et les colonnes de volume de la page Média d'Endurance sont retirés (l'iPad a son onglet Média,
  // l'onglet Deezer de la Samsung son lecteur). Ce qui reste ci-dessous est ce dont la NOTCH a besoin : état audio,
  // volume général, muet (fonctions globales window.setAppVolume…, plus bas).
  function clock(sec) {
    var s = Math.max(0, Math.floor(sec || 0));
    return Math.floor(s / 60) + ':' + pad(s % 60);
  }

  // ── Mixeur : 4 canaux fixes. `master` = volume général de Windows ; les 3
  // autres sont des canaux que le serveur traduit en applications
  // (services/windows_audio.py, _CHANNEL_KEYWORDS). Un canal dont aucune
  // application n'est ouverte reste à « -- », inactif.
  var MIX_KEYS = ['master', 'jeu', 'musique', 'vocal'];
  var MIX_THROTTLE_MS = 70;      // glisser = des dizaines d'événements/s, chaque envoi coûte un appel audio côté PC
  // Après un réglage fait ICI, on ignore pendant ce délai les volumes renvoyés par
  // le serveur pour ce canal : il diffuse l'état audio toutes les 0,5 s, et une
  // valeur partie avant notre dernier envoi ramènerait le curseur en arrière sous
  // le doigt (c'est ce qui faisait « bloquer » les curseurs).
  var MIX_HOLD_MS = 1200;
  var mix = {};
  for (var mi = 0; mi < MIX_KEYS.length; mi++) mix[MIX_KEYS[mi]] = { vol: null, muted: false, last: 0, timer: null, dragging: false, heldUntil: 0 };
  function held(k) { return mix[k].dragging || Date.now() < mix[k].heldUntil; }
  /* Curseur de volume du sur-menu de la notch = même réglage que « Général ». */
  function paintNotchSlider(v) {
    var ns = document.getElementById('notchmenu-volume-slider');
    if (!ns) return;
    if (String(ns.value) !== String(v)) ns.value = v;
    ns.style.setProperty('--p', v);            // remplissage dessiné en CSS (.notch-menu__vol-slider)
  }

  function paintChannel(k) {
    var m = mix[k], col = root ? root.querySelector('.en-ch[data-ch="' + k + '"]') : null, known = m.vol !== null;
    setText('en-mix-val-' + k, !known ? '--' : (m.muted ? 'Muet' : m.vol + '%'));
    var fill = $('en-mix-fill-' + k), h = (known ? m.vol : 0) + '%';
    if (fill && fill._enH !== h) { fill._enH = h; fill.style.height = h; }
    var thumb = $('en-mix-thumb-' + k);
    if (thumb && thumb._enB !== h) { thumb._enB = h; thumb.style.bottom = h; }
    setClass(col, 'is-muted', known && m.muted);
    setClass(col, 'is-absent', !known);
    var sl = $('en-mix-slider-' + k), mu = $('en-mix-mute-' + k);
    if (sl) sl.setAttribute('aria-valuenow', known ? String(m.vol) : '0');
    if (mu) mu.setAttribute('aria-pressed', known && m.muted ? 'true' : 'false');
  }
  function sendVolume(k, v) {
    if (typeof send !== 'function') return;
    if (k === 'master') send({ type: 'audio.command', command: 'audio.volume.set', value: v / 100 });
    else send({ type: 'audio.command', command: 'audio.app.volume.set', app: k, name: k, value: v / 100 });
  }
  /* `commit` = fin de geste : la valeur exacte part toujours, sans attendre. */
  function setVolume(k, v, commit) {
    var m = mix[k];
    if (!m) return;
    v = Math.max(0, Math.min(100, Math.round(v)));
    m.vol = v;
    m.heldUntil = Date.now() + MIX_HOLD_MS;
    paintChannel(k);
    if (k === 'master') paintNotchSlider(v);
    var wait = MIX_THROTTLE_MS - (Date.now() - m.last);
    if (commit || wait <= 0) {
      if (m.timer) { clearTimeout(m.timer); m.timer = null; }
      m.last = Date.now();
      sendVolume(k, v);
    } else if (!m.timer) {
      m.timer = setTimeout(function () { m.timer = null; m.last = Date.now(); sendVolume(k, m.vol); }, wait);
    }
  }
  function toggleMute(k) {
    var m = mix[k];
    if (!m || typeof send !== 'function') return;
    m.muted = !m.muted;
    paintChannel(k);
    // Une seule commande, avec la valeur voulue (pas une bascule « à l'aveugle »).
    send({ type: 'audio.command', command: 'audio.app.mute.toggle', app: k, muted: m.muted });
  }

  function channelOf(name) {
    var n = String(name || '').toLowerCase();
    if (mix[n]) return n;
    if (n.indexOf('deezer') !== -1 || n.indexOf('spotify') !== -1) return 'musique';
    if (n.indexOf('discord') !== -1) return 'vocal';
    return null;
  }
  function onAudioState(st) {
    var seen = {}, apps = st.applications || [], i, k;
    if (st.master_volume !== undefined && !held('master')) mix.master.vol = Math.round(st.master_volume * 100);
    mix.master.muted = !!st.muted;
    for (i = 0; i < apps.length; i++) {
      k = apps[i] && (apps[i].channel || channelOf(apps[i].name));
      if (!k || !mix[k] || k === 'master' || seen[k]) continue;   // plusieurs applis par canal : la première fait foi
      seen[k] = true;
      if (!held(k)) mix[k].vol = Math.round((apps[i].volume || 0) * 100);
      mix[k].muted = !!apps[i].muted;
    }
    for (i = 1; i < MIX_KEYS.length; i++) if (!seen[MIX_KEYS[i]] && !held(MIX_KEYS[i])) mix[MIX_KEYS[i]].vol = null;
    for (i = 0; i < MIX_KEYS.length; i++) paintChannel(MIX_KEYS[i]);
  }

  function onServerMessage(data) {
    if (!initialized || !data) return;
    var k;
    switch (data.type) {
      case 'race.state': setLive(data.state === 'live', data.age); break;
      case 'game.state': paintWait(); break;
      case 'buttonbox.keys': paintKeysButton(data.show); break;
      case 'device.welcome': if (data.keys_shown !== undefined) paintKeysButton(data.keys_shown); break;
      case 'audio.state': onAudioState(data); break;
      case 'audio.volume.updated':
        if (data.value !== undefined && !held('master')) { mix.master.vol = Math.round(data.value * 100); paintChannel('master'); }
        break;
      case 'audio.mute.updated':
        if (data.muted !== undefined) { mix.master.muted = !!data.muted; paintChannel('master'); }
        break;
      case 'audio.app.volume.updated':
        k = channelOf(data.name || data.app);
        if (k && data.value !== undefined && mix[k].vol !== null && !held(k)) { mix[k].vol = Math.round(data.value * 100); paintChannel(k); }
        break;
      case 'audio.app.mute.updated':
        k = channelOf(data.appKey || data.name || data.app);
        if (k && data.muted !== undefined) { mix[k].muted = !!data.muted; paintChannel(k); }
        break;
    }
  }

  // Le sur-menu de la notch (index.html) appelle ces 3 fonctions globales pour
  // son curseur de volume général et son bouton muet ; elles n'étaient plus
  // définies nulle part depuis l'ancienne refonte de cet onglet.
  window.setAppVolume = function (k, v) { setVolume(k, parseInt(v, 10) || 0, false); };
  window.setAppVolumeCommit = function (k, v) { setVolume(k, parseInt(v, 10) || 0, true); };
  window.toggleAppMute = function (k) { toggleMute(k); };
  /* Vrai tant qu'un réglage local du volume général est en cours ou tout récent :
     les autres scripts (app-ui-audio.js) ne doivent alors pas replacer le curseur. */
  window.isMasterVolumeHeld = function () { return held('master'); };

  // ═══ COURBE DES 10 DERNIERS TOURS (R3a) ═════════════════════════════════════
  // Source : session.lapHist0…9 (0 = le plus récent) + lapHistCur0…9 (tour de la session en cours ?), envoyés par le plugin
  // (PersistantTrackerPlugin.PreviousLap_0x). Plugin plus ancien (champs absents) : on retient les « dernier tour » vus
  // passer depuis l'ouverture de la page. Violet = meilleur tour de la série, orange = le plus lent ; le plus récent à droite.
  var SPARK_W = 640, SPARK_H = 90, SPARK_PAD = 10, SPARK_N = 10, SVGNS = 'http://www.w3.org/2000/svg';
  var seenLaps = [], seenLast = null, sparkEls = null;
  function lapSeries(s) {
    var out = [], i, any = false;
    for (i = 0; i < SPARK_N; i++) {
      var v = s['lapHist' + i];
      if (v !== undefined && v !== null) any = true;
      if (isNum(v) && v > 0 && s['lapHistCur' + i] !== false) out.push(v);       // hors tours d'une session précédente
    }
    if (any) return out.reverse();                         // du plus ancien au plus récent
    var last = s.lastLapTimeSeconds;
    if (isNum(last) && last > 0) {
      if (seenLast !== null && last !== seenLast) { seenLaps.push(last); if (seenLaps.length > SPARK_N) seenLaps.shift(); }
      else if (seenLast === null && !seenLaps.length) seenLaps.push(last);
      seenLast = last;
    } else { seenLast = null; }
    return seenLaps.slice();
  }
  function sparkBuild() {
    var svg = $('en-spark-svg');
    if (!svg) return null;
    var line = document.createElementNS(SVGNS, 'polyline'), dots = [];
    line.setAttribute('class', 'en-spark__line');
    svg.appendChild(line);
    for (var i = 0; i < SPARK_N; i++) {
      var c = document.createElementNS(SVGNS, 'circle');
      c.setAttribute('r', '7'); c.setAttribute('visibility', 'hidden');
      svg.appendChild(c); dots.push(c);
    }
    return { line: line, dots: dots };
  }
  function renderChrono(d) {
    var s = d.session || {}, series = lapSeries(s), n = series.length, box = $('en-spark');
    if (!sparkEls) sparkEls = sparkBuild();
    if (!sparkEls) return;
    setClass(box, 'has-data', n > 0);
    var lo = Infinity, hi = -Infinity, i;
    for (i = 0; i < n; i++) { lo = Math.min(lo, series[i]); hi = Math.max(hi, series[i]); }
    var span = Math.max(hi - lo, 0.3), pts = [];            // plage minimale 0,3 s : une série régulière reste plate
    for (i = 0; i < SPARK_N; i++) {
      var dot = sparkEls.dots[i];
      if (i >= n) { dot.setAttribute('visibility', 'hidden'); continue; }
      var x = SPARK_PAD + (SPARK_W - 2 * SPARK_PAD) * (n === 1 ? 0.5 : i / (n - 1));
      var y = SPARK_PAD + (SPARK_H - 2 * SPARK_PAD) * ((series[i] - lo) / span);      // plus rapide = plus haut
      pts.push(x.toFixed(1) + ',' + y.toFixed(1));
      var col = series[i] <= lo + 0.0005 ? C.violet : (series[i] >= hi - 0.0005 && n > 2 ? C.orange : C.white);
      dot.setAttribute('cx', x.toFixed(1)); dot.setAttribute('cy', y.toFixed(1));
      dot.setAttribute('fill', col); dot.setAttribute('visibility', 'visible');
    }
    var str = pts.join(' ');
    if (sparkEls.line._pts !== str) { sparkEls.line._pts = str; sparkEls.line.setAttribute('points', str); }
  }

  // ═══ RELAIS (R3a) : tient-on jusqu'à l'arrivée ? ═════════════════════════════
  // Autonomie = fuel.estimatedLaps (ressource limitante, calculée par le plugin) ou litres / conso moyenne. Tours restants =
  // totalLaps − tour en cours, sinon temps restant / durée d'un tour. « Arrêt prévu » est CALCULÉ (tour actuel + autonomie) :
  // le jeu ne donne pas de fenêtre d'arrêt. Rien d'inventé : une donnée absente laisse « -- ».
  function remainingLaps(s) {
    if (isNum(s.totalLaps) && s.totalLaps > 0 && isNum(s.lap) && s.lap > 0) return Math.max(0, s.totalLaps - s.lap + 1);
    var lapT = isNum(s.averageLapSeconds) && s.averageLapSeconds > 0 ? s.averageLapSeconds
             : (isNum(s.lastLapTimeSeconds) && s.lastLapTimeSeconds > 0 ? s.lastLapTimeSeconds : null);
    if (lapT !== null && isNum(s.timeLeftSeconds) && s.timeLeftSeconds >= 0) return Math.ceil(s.timeLeftSeconds / lapT);
    return null;
  }
  function renderRelay(d) {
    var s = d.session || {}, f = d.fuel || {}, box = $('en-rel');
    var A = fuelLaps(f), R = remainingLaps(s), lap = isNum(s.lap) ? s.lap : null;
    var verdict = '--', sub = '', col = C.text2, fill = 0, stopAt = -1, mid = '', right = 'Arrivée --';
    if (A !== null && R !== null) {
      if (R <= 0) { verdict = 'Dernier tour passé'; }
      else if (A >= R) { verdict = "Tient jusqu'à l'arrivée"; col = C.green; fill = 100; }
      else {
        var n = Math.floor(A);
        verdict = n < 1 ? 'Arrêt maintenant' : 'Arrêt dans ' + n + (n > 1 ? ' tours' : ' tour');
        col = n < 1 ? C.red : (n < 3 ? C.orange : C.white);
        fill = clampPct(A / R * 100); stopAt = fill;
        if (lap !== null) mid = 'Arrêt ~T' + (lap + n);
        if (isNum(f.refuelLiters) && f.refuelLiters > 0) sub = 'à ajouter ' + f.refuelLiters.toFixed(1) + ' L';
      }
      right = 'Arrivée' + (lap !== null ? ' ~T' + (lap + R - 1) : ' · ' + R + ' t');
    }
    setText('en-rel-v', verdict); setColor('en-rel-v', col);
    setText('en-rel-sub', sub);
    setWidth('en-rel-fill', fill); setBg('en-rel-fill', fill >= 100 ? C.green : col);
    var stop = $('en-rel-stop');
    if (stop && stop._at !== stopAt) { stop._at = stopAt; if (stopAt >= 0) stop.style.left = stopAt + '%'; }
    setClass(box, 'has-stop', stopAt >= 0);
    setText('en-rel-l', lap !== null ? 'Tour ' + lap : 'Tour --');
    setText('en-rel-m', mid); setText('en-rel-r', right);
  }

  // ═══ CARTE DU CIRCUIT (R3b) ═══════════════════════════════════════════════
  // Tracé : GET /api/track-map?track=<circuit> (enregistré par le serveur au premier tour roulé, core/track_map.py) ;
  // l'indice d'un point = position sur la piste (0-1 × nombre de points). Voitures : trackMap.oppPct / oppClass / oppName
  // (tableaux JSON du plugin, sous forme de texte) ; vous : trackMap.playerPct (point blanc cerclé). Sans tracé : un message,
  // jamais un dessin approximatif.
  var MAP_W = 640, MAP_H = 230, MAP_PAD = 22, MAP_MAX_CARS = 64, MAP_POLL_MS = 5000;
  var mapTrack = '', mapPts = null, mapProj = null, mapEls = null, mapFetchAt = 0, mapBusy = false, mapStatus = '', mapProgress = 0;
  function mapBuild() {
    var svg = $('en-map-svg');
    if (!svg) return null;
    function el(tag, cls) { var e = document.createElementNS(SVGNS, tag); if (cls) e.setAttribute('class', cls); svg.appendChild(e); return e; }
    var els = { road: el('polyline', 'en-map__path'), line: el('polyline', 'en-map__path en-map__path--c'), cars: [], me: null, ring: null };
    els.road.setAttribute('visibility', 'hidden'); els.line.setAttribute('visibility', 'hidden');
    for (var i = 0; i < MAP_MAX_CARS; i++) { var c = el('circle'); c.setAttribute('r', '6'); c.setAttribute('visibility', 'hidden'); els.cars.push(c); }
    els.ring = el('circle'); els.ring.setAttribute('r', '13'); els.ring.setAttribute('fill', 'none'); els.ring.setAttribute('stroke', C.white); els.ring.setAttribute('stroke-width', '3'); els.ring.setAttribute('visibility', 'hidden');
    els.me = el('circle'); els.me.setAttribute('r', '8'); els.me.setAttribute('fill', C.white); els.me.setAttribute('visibility', 'hidden');
    return els;
  }
  function mapProject(pts) {
    var minX = Infinity, maxX = -Infinity, minZ = Infinity, maxZ = -Infinity, i;
    for (i = 0; i < pts.length; i++) { minX = Math.min(minX, pts[i][0]); maxX = Math.max(maxX, pts[i][0]); minZ = Math.min(minZ, pts[i][1]); maxZ = Math.max(maxZ, pts[i][1]); }
    var k = Math.min((MAP_W - 2 * MAP_PAD) / Math.max(maxX - minX, 1), (MAP_H - 2 * MAP_PAD) / Math.max(maxZ - minZ, 1));
    var ox = (MAP_W - (maxX - minX) * k) / 2, oy = (MAP_H - (maxZ - minZ) * k) / 2, xy = [], str = [];
    for (i = 0; i < pts.length; i++) {
      var x = ox + (pts[i][0] - minX) * k, y = oy + (maxZ - pts[i][1]) * k;          // Z vers le haut de la carte
      xy.push([x, y]); str.push(x.toFixed(1) + ',' + y.toFixed(1));
    }
    if (pts.length) str.push(str[0]);                                                // circuit bouclé
    return { xy: xy, path: str.join(' ') };
  }
  function mapPoint(pct) {
    var n = mapProj.xy.length, f = (((pct % 1) + 1) % 1) * n, i = Math.floor(f) % n, j = (i + 1) % n, t = f - Math.floor(f);
    var a = mapProj.xy[i], b = mapProj.xy[j];
    return [a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t];
  }
  function mapFetch(track) {
    if (mapBusy || !window.fetch) return;
    mapBusy = true; mapFetchAt = Date.now();
    var url = '/api/track-map?track=' + encodeURIComponent(track) + '&token=' + encodeURIComponent(window.AUTH_TOKEN || '');
    fetch(url).then(function (r) { return r.json(); }).then(function (d) {
      mapBusy = false;
      if (track !== mapTrack) return;                          // le circuit a changé entre-temps
      mapStatus = d.status; mapProgress = d.progress || 0;
      if (d.status === 'ready' && d.points && d.points.length > 20) {
        mapPts = d.points; mapProj = mapProject(mapPts);
        mapEls.road.setAttribute('points', mapProj.path); mapEls.line.setAttribute('points', mapProj.path);
        mapEls.road.setAttribute('visibility', 'visible'); mapEls.line.setAttribute('visibility', 'visible');
        setClass($('en-map'), 'has-map', true);
        renderMap(lastData);                                   // dessine tout de suite les voitures de la dernière trame
      }
      mapMessage();
    }).catch(function () { mapBusy = false; });
  }
  function mapMessage() {
    var msg = !mapTrack ? 'pas de circuit'
            : (mapStatus === 'recording' ? "tracé en cours d'enregistrement · " + Math.round(mapProgress * 100) + ' %' : 'chargement du tracé…');
    setText('en-map-msg', msg);
  }
  function jsonList(v) { try { var a = JSON.parse(v); return Array.isArray(a) ? a : []; } catch (e) { return []; } }
  function renderMap(d) {
    var s = d.session || {}, m = d.trackMap || {}, track = s.trackName ? String(s.trackName) : '';
    if (!mapEls) mapEls = mapBuild();
    if (!mapEls) return;
    if (track !== mapTrack) {                                  // nouveau circuit (ou plus de données) : on repart de zéro
      mapTrack = track; mapPts = null; mapProj = null; mapStatus = ''; mapProgress = 0;
      mapEls.road.setAttribute('visibility', 'hidden'); mapEls.line.setAttribute('visibility', 'hidden');
      setClass($('en-map'), 'has-map', false);
      mapMessage();
    }
    if (track && !mapProj && Date.now() - mapFetchAt > (mapStatus ? MAP_POLL_MS : 0)) mapFetch(track);
    var show = !!mapProj, i;
    if (!show) {
      for (i = 0; i < MAP_MAX_CARS; i++) mapEls.cars[i].setAttribute('visibility', 'hidden');
      mapEls.me.setAttribute('visibility', 'hidden'); mapEls.ring.setAttribute('visibility', 'hidden');
      return;
    }
    var pct = jsonList(m.oppPct), cls = jsonList(m.oppClass), names = jsonList(m.oppName), me = null, list = d.standings || [], k = 0;
    for (i = 0; i < list.length; i++) if (list[i] && list[i].isPlayer) { me = list[i].name; break; }
    for (i = 0; i < pct.length && k < MAP_MAX_CARS; i++) {
      if (!isNum(pct[i]) || (me && names[i] === me)) continue;                       // le joueur est dessiné à part
      var pt = mapPoint(pct[i]), c = mapEls.cars[k++], cat = catOf(cls[i]);
      c.setAttribute('cx', pt[0].toFixed(1)); c.setAttribute('cy', pt[1].toFixed(1));
      c.setAttribute('fill', cat === 'HY' ? C.red : (cat === 'P2' ? C.blue : (cat === 'GT3' ? C.white : C.text3)));
      c.setAttribute('visibility', 'visible');
    }
    for (; k < MAP_MAX_CARS; k++) mapEls.cars[k].setAttribute('visibility', 'hidden');
    if (isNum(m.playerPct)) {
      var pp = mapPoint(m.playerPct);
      mapEls.me.setAttribute('cx', pp[0].toFixed(1)); mapEls.me.setAttribute('cy', pp[1].toFixed(1));
      mapEls.ring.setAttribute('cx', pp[0].toFixed(1)); mapEls.ring.setAttribute('cy', pp[1].toFixed(1));
      mapEls.me.setAttribute('visibility', 'visible'); mapEls.ring.setAttribute('visibility', 'visible');
    } else { mapEls.me.setAttribute('visibility', 'hidden'); mapEls.ring.setAttribute('visibility', 'hidden'); }
  }

  // ═══ BANDEAU DE SESSION (R2) ═════════════════════════════════════════════
  function renderSession(d) {
    var s = d.session || {}, list = d.standings || [], me = null, i;
    for (i = 0; i < list.length; i++) if (list[i] && list[i].isPlayer) { me = list[i]; break; }
    var pos = isNum(s.position) ? s.position : (me && isNum(me.position) ? me.position : null);
    var total = isNum(s.totalCars) ? s.totalCars : (list.length || (isNum(s.totalOpponents) ? s.totalOpponents + 1 : null));
    setText('en-s-pos', pos !== null ? 'P' + pos : '--');
    setText('en-s-total', total ? '/' + total : '');
    var cat = me ? catOf(me.vehicleClass) : '';
    setText('en-s-class', cat ? (CAT_NAME[cat] || cat) + (isNum(s.positionInClass) ? ' · P' + s.positionInClass : '') : '');
    setText('en-s-tl', isNum(s.timeLeftSeconds) && s.timeLeftSeconds >= 0 ? hmsShort(s.timeLeftSeconds) : '--:--');   // 3:41:12 (sans zéro devant les heures)
    setText('en-s-lap', isNum(s.lap) ? String(s.lap) : '--');
    setText('en-s-laps', isNum(s.totalLaps) && s.totalLaps > 0 ? '/' + s.totalLaps : '');
    setText('en-s-clock', s.timeOfDay ? String(s.timeOfDay) : '--:--');
    setText('en-s-track', isNum(s.trackTemp) ? Math.round(s.trackTemp) + '°' : '--');
    setText('en-s-air', isNum(s.airTemp) ? Math.round(s.airTemp) + '°' : '');
    var b = d.hypercarBatteryPercent, box = $('en-s-batt');
    setText('en-s-batt-v', isNum(b) ? String(Math.round(b)) : '--');
    setClass(box, 'is-low', isNum(b) && b < 20);
    var cells = $('en-s-batt-c'), on = isNum(b) ? Math.round(clampPct(b) / 10) : 0;
    if (cells && cells._on !== on) {
      cells._on = on;
      for (i = 0; i < cells.children.length; i++) cells.children[i].classList.toggle('is-on', i < on);
    }
  }

  // ═══ CLASSEMENT DE LA PAGE COURSE (R2) ═══════════════════════════════════
  // Le 1er (de la sélection), « ··· », puis vous et les 4 voitures devant / derrière (9 lignes). Filtre de catégorie
  // (Tous / HY / P2 / GT3) : vous restez toujours affiché. Les 10 lignes et le séparateur sont créés une seule fois ;
  // chaque trame ne change que leur texte. Écart = `gap` du plugin (gapLeader) ; Int. = gapNext, sinon calculé.
  var STD_SLOTS = 10, stdFilter = 'all', stdEls = null, lastStd = null;
  var STD_COLOR = { HY: 'var(--en-red)', P2: 'var(--en-blue)', GT3: 'var(--en-text)', P3: 'var(--en-violet)', GTE: 'var(--en-green)' };
  function stdBuild() {
    var host = $('en-std-rows');
    if (!host) return null;
    var rows = [], sep = document.createElement('div');
    sep.className = 'en-sr en-sr--sep'; sep.textContent = '···';
    for (var i = 0; i < STD_SLOTS; i++) {
      var r = document.createElement('div');
      r.className = 'en-sr is-empty';
      r.innerHTML = '<span class="en-sr__bar"></span><span class="en-sr__p"></span><span class="en-sr__n"></span><span class="en-sr__nm"></span><span></span><span></span><span class="en-sr__pit"></span>';
      host.appendChild(r);
      if (i === 0) host.appendChild(sep);
      rows.push(r);
    }
    return { rows: rows, sep: sep };
  }
  function lapsTxt(n) { return '+' + n + ' T'; }
  function stdGap(e, first) {
    if (first) return 'Tête';
    if (isNum(e.lapsBehindLeader) && e.lapsBehindLeader > 0) return lapsTxt(e.lapsBehindLeader);
    return isNum(e.gap) ? '+' + e.gap.toFixed(1) : '--';
  }
  function stdInt(list, i, e, first) {
    if (first) return '—';
    if (isNum(e.lapsBehindNext) && e.lapsBehindNext > 0) return lapsTxt(e.lapsBehindNext);
    if (isNum(e.gapNext)) return '+' + e.gapNext.toFixed(1);
    var v = intervalOf(list, i);
    return v === null ? '--' : '+' + v.toFixed(1);
  }
  function renderStd(d) {
    if (d) lastStd = d.standings || [];
    if (!stdEls) stdEls = stdBuild();
    if (!stdEls) return;
    var all = (lastStd || []).slice().sort(byPosition), i, me = -1;
    for (i = 0; i < all.length; i++) if (all[i].isPlayer) { me = i; break; }
    var myCat = me >= 0 ? catOf(all[me].vehicleClass) : '';
    var shown = [], sepAt = -1;          // indices dans « all » ; sepAt = ligne après laquelle s'affiche « ··· »
    if (stdFilter === 'all' || stdFilter === myCat || me < 0) {
      // Sélection (tous, ou ma catégorie) : le 1er, puis moi ±4
      var list = [];
      for (i = 0; i < all.length; i++) if (stdFilter === 'all' || catOf(all[i].vehicleClass) === stdFilter) list.push(i);
      var mi = list.indexOf(me);
      var a = Math.max(1, (mi < 0 ? 0 : mi) - 4), b = Math.min(list.length, a + STD_SLOTS - 1);
      a = Math.max(1, b - (STD_SLOTS - 1));
      if (list.length) shown.push(list[0]);
      if (a > 1) sepAt = 0;
      for (i = a; i < b; i++) shown.push(list[i]);
    } else {
      // Autre catégorie : ses 9 premières voitures, puis « ··· » et ma ligne (je reste toujours affiché)
      for (i = 0; i < all.length && shown.length < STD_SLOTS - 1; i++) if (catOf(all[i].vehicleClass) === stdFilter) shown.push(i);
      sepAt = shown.length - 1;
      shown.push(me);
    }
    // « ··· » placé par l'ordre d'affichage (flex) : lignes en positions paires, séparateur entre deux
    stdEls.sep.style.display = sepAt >= 0 && shown.length > 1 ? '' : 'none';
    stdEls.sep.style.order = String(sepAt * 2 + 1);
    for (var k = 0; k < STD_SLOTS; k++) {
      var r = stdEls.rows[k], idx = shown[k];
      r.style.order = String(k * 2);
      if (idx === undefined) { if (!r.classList.contains('is-empty')) r.classList.add('is-empty'); continue; }
      var e = all[idx], c = r.children;
      r.classList.remove('is-empty');
      r.classList.toggle('is-me', !!e.isPlayer);
      var col = STD_COLOR[catOf(e.vehicleClass)] || 'transparent';
      if (c[0]._bg !== col) { c[0]._bg = col; c[0].style.background = col; }
      var lead = k === 0;                // 1re ligne = tête de la sélection
      var vals = [isNum(e.position) ? String(e.position) : '--', e.vehicleNumber ? '#' + e.vehicleNumber : '',
        e.teamName || e.name || '--', stdGap(e, lead && idx === 0), stdInt(all, idx, e, lead && idx === 0), e.inPits ? 'STAND' : ''];
      for (var j = 0; j < vals.length; j++) if (c[j + 1].textContent !== vals[j]) c[j + 1].textContent = vals[j];
    }
  }
  function initStdFilters() {
    var bs = root.querySelectorAll('.en-filt');
    for (var i = 0; i < bs.length; i++) {
      (function (btn) {
        btn.addEventListener('click', function () {
          stdFilter = btn.getAttribute('data-f');
          for (var j = 0; j < bs.length; j++) bs[j].classList.toggle('is-on', bs[j] === btn);
          renderStd(null);
        });
      })(bs[i]);
    }
  }

  // ═══ OUTILS DE CLASSEMENT (catégorie, tri, intervalle) ═══════════════════════
  var CAT_NAME = { HY: 'Hypercar', P2: 'LMP2', P3: 'LMP3', GT3: 'LMGT3', GTE: 'GTE' };
  function catOf(vehicleClass) {
    if (!vehicleClass) return '';
    var c = String(vehicleClass).toLowerCase();
    if (c.indexOf('hyper') !== -1 || c === 'lmh' || c === 'lmdh') return 'HY';
    if (c.indexOf('p2') !== -1) return 'P2';
    if (c.indexOf('p3') !== -1) return 'P3';
    if (c.indexOf('gt3') !== -1) return 'GT3';
    if (c.indexOf('gte') !== -1) return 'GTE';
    return String(vehicleClass).toUpperCase().slice(0, 4);
  }
  function byPosition(a, b) {
    return (isNum(a.position) ? a.position : 1e9) - (isNum(b.position) ? b.position : 1e9);
  }
  function intervalOf(list, i) {
    var e = list[i];
    if (!isNum(e.gap) || !e.vehicleClass) return null;
    for (var j = i - 1; j >= 0; j--) {
      if (list[j].vehicleClass !== e.vehicleClass) continue;
      if (isNum(list[j].gap)) return e.gap - list[j].gap;
      // précédente sans gap : c'est le leader de la catégorie seulement si aucune autre n'est devant elle
      for (var k = j - 1; k >= 0; k--) if (list[k].vehicleClass === e.vehicleClass) return null;
      return e.gap;
    }
    return null;
  }

  // Fonctions de rendu appelées à chaque trame de télémétrie (pendant LIVE seulement).
  var RENDERERS = [renderTop, renderLapsFuel, renderChrono, renderRelay, renderMap, renderSession, renderStd];
  var warned = {};
  function render(d) {
    if (!initialized) return;
    d = d || {};
    lastData = d;
    for (var i = 0; i < RENDERERS.length; i++) {
      try { RENDERERS[i](d); }
      catch (err) {                 // une zone en erreur ne doit pas figer les autres
        if (!warned[i]) { warned[i] = true; console.warn('[Endurance] rendu ' + RENDERERS[i].name + ' :', err); }
      }
    }
  }

  // ═══ TÉLÉMÉTRIE ET ÉTAT « COURSE » (S2) ═════════════════════════════════
  // LIVE / ATTENTE est décidé par le SERVEUR (core/race_state.py ; message `race.state`) : les deux tablettes restent
  // d'accord. Les trames de /ws/telemetry ne servent qu'à remplir la page, et seulement pendant LIVE. À la connexion, le
  // serveur renvoie la DERNIÈRE trame connue (parfois vieille de plusieurs heures) : elle ne s'affiche jamais en ATTENTE.
  var ws = null, retry = null, live = false, knownTrack = '', waitSince = 0, waitTimer = null;

  function gameName() {
    var g = typeof State !== 'undefined' ? State.steamRunning : null;     // jeu détecté par le serveur (game.state)
    return g ? String(g.name || g.appId || g.id || 'Jeu') : '';
  }
  function fmtWait(ms) {
    var t = Math.max(0, Math.floor(ms / 1000));
    return t < 3600 ? Math.floor(t / 60) + ':' + pad(t % 60) : Math.floor(t / 3600) + ':' + pad(Math.floor(t / 60) % 60) + ':' + pad(t % 60);
  }
  /* Écran d'attente : jeu détecté, durée de l'attente, dernier circuit connu. */
  function paintWait() {
    if (live || !root) return;
    var g = gameName();
    setText('en-wait-game', g ? g + ' détecté' : 'Aucun jeu détecté');
    setText('en-wait-since', waitSince ? fmtWait(Date.now() - waitSince) : '--');
    setText('en-wait-track', knownTrack || '--');
  }
  /* `age` = secondes écoulées depuis le début de l'état, donné par le serveur (les horloges des tablettes ne sont pas fiables). */
  function setLive(on, age) {
    var changed = on !== live;
    live = on;
    setClass(root, 'is-offline', !on);
    if (!on) {
      if (changed || !waitSince) waitSince = Date.now() - (isNum(age) ? age : 0) * 1000;
      if (changed) render({});            // attente : toutes les valeurs repassent à « -- »
      paintWait();
      if (!waitTimer) waitTimer = setInterval(paintWait, 1000);
    } else if (waitTimer) {
      clearInterval(waitTimer); waitTimer = null;
    }
  }
  function onFrame(d) {
    if (d && d.session && d.session.trackName) knownTrack = String(d.session.trackName);
    if (live) render(d);
  }
  function scheduleReconnect() {
    if (retry) return;
    retry = setTimeout(function () { retry = null; connect(); }, 2000);
  }
  function connect() {
    if (ws && (ws.readyState === 0 || ws.readyState === 1)) return;
    var url = (location.protocol === 'https:' ? 'wss:' : 'ws:') + '//' + location.host + '/ws/telemetry';
    try { ws = new WebSocket(url); } catch (err) { scheduleReconnect(); return; }
    ws.onmessage = function (ev) {
      var d;
      try { d = JSON.parse(ev.data); } catch (err) { return; }
      onFrame(d);
    };
    ws.onclose = function () { scheduleReconnect(); };
    ws.onerror = function () { /* onclose suit */ };
  }

  // ═══ CYCLE DE VIE ════════════════════════════════════════════════════════

  /* Appelé par le <script> de web/tabs/endurance.html, une fois le fragment injecté. */
  function init() {
    root = document.getElementById('en-root');
    if (!root || initialized) return;
    initialized = true;
    cache = {};

    initFuelView();
    var back = $('en-back');
    if (back) back.addEventListener('click', function () {
      if (typeof exitAutomobileFullscreen === 'function') exitAutomobileFullscreen();
    });
    initKeysButton();
    initStdFilters();
    if (typeof State !== 'undefined' && State.audioState) onAudioState(State.audioState);   // état déjà reçu avant le chargement

    var rs = typeof State !== 'undefined' ? State.raceState : null;   // instantané reçu avant le chargement de l'onglet
    setLive(!!(rs && rs.state === 'live'), rs ? rs.age : 0);
    render({});                     // état initial : tout à « -- »
    connect();
  }

  /* Widget Fuel / VE : un tap sur le widget bascule, un tap sur un onglet choisit. */
  function initFuelView() {
    var box = $('en-fv');
    if (!box) return;
    box.addEventListener('click', function () { setFvView(fvView === 'fuel' ? 've' : 'fuel'); });
    ['fuel', 've'].forEach(function (id) {
      var tb = $('en-fv-tab-' + id);
      if (tb) tb.addEventListener('click', function (e) { e.stopPropagation(); setFvView(id); });
    });
  }

  /* Appelés par activateTab() (app.js). */
  function onActivate() { document.body.classList.add('endurance-active'); }
  function onDeactivate() { document.body.classList.remove('endurance-active'); }

  return {
    init: init, onActivate: onActivate, onDeactivate: onDeactivate,
    setFlag: setFlag, onServerMessage: onServerMessage,
    isLive: function () { return live; },
    render: render                  // aussi utilisable en console pour tester une trame
  };
})();
