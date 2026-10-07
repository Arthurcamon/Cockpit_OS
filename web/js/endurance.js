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
 */

'use strict';

window.Endurance = (function () {

  var C = { blue: '#6F97FF', violet: '#A66FFF', green: '#4ADE95', orange: '#FFAB5C',
            red: '#FF7A6B', cyan: '#22D3EE', white: '#FFFFFF', text2: '#A7B3CC', text3: '#626C85' };

  // Une trame toutes les ~80 ms en roulant : au-delà de ce délai sans trame,
  // la télémétrie est considérée hors ligne (jeu fermé, SimHub arrêté...).
  var OFFLINE_AFTER_MS = 3000;
  // Rapport en orange à partir de cette fraction du régime maxi (seuil de
  // passage). rpmShiftLight1/2 du plugin ne sont pas exploitables (1.0 / 0.88).
  var SHIFT_RPM_RATIO = 0.98;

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
  var FLAGS = {
    aucun:  { bg: 'transparent', border: '#232A44', fg: '#626C85', label: '', labelBg: 'transparent', aria: 'Aucun drapeau' },
    jaune:  { bg: '#FACC15', border: '#FACC15', fg: '#12172A', label: 'JAUNE' },
    bleu:   { bg: '#6F97FF', border: '#6F97FF', fg: '#12172A', label: 'BLEU' },
    blanc:  { bg: '#FFFFFF', border: '#FFFFFF', fg: '#12172A', label: 'BLANC' },
    vert:   { bg: '#4ADE95', border: '#4ADE95', fg: '#12172A', label: 'VERT' },
    orange: { bg: '#FFAB5C', border: '#FFAB5C', fg: '#12172A', label: 'ORANGE' },
    noir:   { bg: '#000000', border: '#FFFFFF', fg: '#FFFFFF', label: 'NOIR' },
    damier: { bg: 'repeating-conic-gradient(#FFFFFF 0% 25%, #000000 0% 50%) 0 0 / 18px 18px', border: '#FFFFFF', fg: '#FFFFFF', label: 'ARRIVÉE', labelBg: '#000000' }
  };
  var currentFlag = null, flagPulseUntil = 0;
  function setFlag(name) {
    var key = FLAGS[name] ? name : 'aucun';
    if (key === currentFlag) return;
    currentFlag = key;
    // Drapeau jaune / bleu : contour du widget central coloré, qui pulse 10 s après le changement.
    var ctr = en-center;
    setClass(ctr, 'is-flag-yellow', key === 'jaune');
    setClass(ctr, 'is-flag-blue', key === 'bleu');
    flagPulseUntil = (key === 'jaune' || key === 'bleu') ? Date.now() + 10000 : 0;
    var f = FLAGS[key], box = $('en-flag');
    if (!box) return;
    box.style.setProperty('--en-flag-bg', f.bg);
    box.style.setProperty('--en-flag-border', f.border);
    box.style.setProperty('--en-flag-fg', f.fg);
    box.style.setProperty('--en-flag-label-bg', f.labelBg || 'transparent');
    box.classList.toggle('is-waved', key !== 'aucun');
    box.setAttribute('aria-label', f.aria || ('Drapeau ' + f.label.toLowerCase()));
    setText('en-flag-label', f.label);
  }

  // ── Changement de page ───────────────────────────────────────────────────
  var PAGES = ['course', 'medias', 'boutons', 'classement', 'fanatec'];
  function setPage(id) {
    if (!root || PAGES.indexOf(id) === -1) return;
    root.setAttribute('data-page', id);
    var tabs = root.querySelectorAll('.en-tab');
    for (var i = 0; i < tabs.length; i++) {
      var on = tabs[i].getAttribute('data-page') === id;
      tabs[i].classList.toggle('is-selected', on);
      tabs[i].setAttribute('aria-selected', on ? 'true' : 'false');
    }
  }

  /* Changement de page avec fondu (150 ms) ; dans le fondu, un nouvel appel remplace le précédent. */
  var FADE_MS = 150, fadeT = null;
  function goPage(id) {
    if (!root || PAGES.indexOf(id) === -1 || id === root.getAttribute('data-page')) return;
    clearTimeout(fadeT);
    root.classList.add('is-fading');
    fadeT = setTimeout(function () { setPage(id); root.classList.remove('is-fading'); }, FADE_MS);
  }

  /* Swipe horizontal (boucle course → médias → boutons → classement → fanatec → course).
     Zones : widget central (Course) et bandeaux compact / STAND (autres pages), en
     touch-action: pan-y. Geste valide : |dx| ≥ 80 px, |dx| ≥ 1.8 × |dy|, ≤ 700 ms. */
  var SWIPE_MIN_DX = 80, SWIPE_RATIO = 1.8, SWIPE_MAX_MS = 700;
  function bindSwipe(el) {
    if (!el) return;
    var start = null;
    el.addEventListener('pointerdown', function (e) { start = { x: e.clientX, y: e.clientY, t: Date.now() }; });
    el.addEventListener('pointercancel', function () { start = null; });
    el.addEventListener('pointerup', function (e) {
      var a = start; start = null;
      if (!a) return;
      var dx = e.clientX - a.x, dy = e.clientY - a.y;
      if (Math.abs(dx) < SWIPE_MIN_DX || Math.abs(dx) < SWIPE_RATIO * Math.abs(dy) || Date.now() - a.t > SWIPE_MAX_MS) return;
      var i = PAGES.indexOf(root.getAttribute('data-page'));
      goPage(PAGES[(i + (dx < 0 ? 1 : PAGES.length - 1)) % PAGES.length]);
    });
  }

  // ═══ RENDU ══════════════════════════════════════════════════════════════

  /* Couleur du rapport : orange limiteur actif, bleu au régime de passage. */
  function gearColor(d) {
    if (d.pitLimiterOn) return C.orange;
    if (isNum(d.rpm) && isNum(d.maxRpm) && d.maxRpm > 0 && d.rpm >= d.maxRpm * SHIFT_RPM_RATIO) return C.blue;
    return C.white;
  }
  function gearText(d) {
    var g = d.gear;
    return (g === null || g === undefined || g === '') ? '–' : String(g).toUpperCase();
  }
  /* Delta : « −0.123 » (vert, en avance) ou « +0.123 » (rouge). */
  function deltaParts(v) {
    if (!isNum(v)) return { text: '--', color: C.text2 };
    return { text: (v < 0 ? '−' : '+') + Math.abs(v).toFixed(3), color: v < 0 ? C.green : C.red };
  }
  function fuelLaps(f) {
    if (isNum(f.estimatedLaps) && f.estimatedLaps > 0) return f.estimatedLaps;
    if (isNum(f.liters) && isNum(f.avgConsumptionPerLap) && f.avgConsumptionPerLap > 0) return f.liters / f.avgConsumptionPerLap;
    return null;
  }

  function renderTop(d) {
    var s = d.session || {};
    setText('en-remaining', hms(s.timeLeftSeconds));
    setText('en-position', isNum(s.position) ? String(s.position) : '--');
    setText('en-lap', isNum(s.lap) ? String(s.lap) : '--');
    setText('en-game-time', s.timeOfDay ? String(s.timeOfDay) : '--:--');
    setFlag('aucun');                                    // MANQUANT : drapeau
  }

  function renderBand(d) {
    var s = d.session || {}, dl = deltaParts(s.deltaToSessionBest), laps = fuelLaps(d.fuel || {});
    setText('en-band-gear', gearText(d));
    setColor('en-band-gear', gearColor(d));
    setText('en-band-speed', isNum(d.speedKmh) ? String(Math.round(d.speedKmh)) : '--');
    setText('en-band-delta', dl.text);
    setColor('en-band-delta', dl.color);
    setText('en-band-last', lapTime(s.lastLapTimeSeconds));
    setText('en-band-best', lapTime(s.bestLapTimeSeconds));
    setText('en-band-fuel-laps', laps !== null ? String(Math.floor(laps)) : '--');
    // Stand imposé ce tour : moins d'un tour de carburant. MANQUANT : tours d'énergie
    // virtuelle (la condition de la maquette est min(carburant, VE) < 1 tour).
    setClass(root, 'is-stand', laps !== null && laps < 1);
  }

  function renderBottom(d) {
    var e = d.electronics || {};
    setText('en-set-tc', trimmed(e.tc, 1));
    setText('en-set-tcCut', trimmed(e.tcCut, 1));
    setText('en-set-tcSlip', trimmed(e.tcSlip, 1));
    setText('en-set-arbF', trimmed(e.frontAntiSway, 1));
    setText('en-set-arbR', trimmed(e.rearAntiSway, 1));
    setText('en-set-abs', trimmed(e.abs, 1));
    setText('en-set-bb', isNum(e.brakeBias) ? e.brakeBias.toFixed(1) : '--');
    setText('en-set-mig', trimmed(e.brakeMigration, 2));

    // Batterie : critique < 10 % (panneau rouge), pleine > 95 %.
    var b = d.hypercarBatteryPercent, has = isNum(b);
    setText('en-hyb-pct', has ? String(Math.round(b)) : '--');
    setWidth('en-hyb-bar', clampPct(b));
    setBg('en-hyb-bar', levelColor(has ? b : 100));
    setClass($('en-hyb'), 'is-critical', has && b < 10);
    setText('en-hyb-alert', has && b < 10 ? 'CRITIQUE' : (has && b > 95 ? 'PLEINE' : ''));

    // Une seule mesure signée : > 0 déploiement, < 0 régénération.
    var kw = e.electricBoostPowerKw;
    setText('en-hyb-regen', isNum(kw) ? String(Math.round(kw < 0 ? -kw : 0)) : '--');
    setText('en-hyb-deploy', isNum(kw) ? String(Math.round(kw > 0 ? kw : 0)) : '--');
  }

  // ── Page Course ──────────────────────────────────────────────────────────

  /* Voyants. DRS : vert = ouvert, bleu = disponible, éteint sinon.
     Essuie-glaces : pastille 1 / 2 / A pour wipersMode 1 / 2 / 3. */
  var WIPER_BADGE = ['', '1', '2', 'A'];
  function setLed(id, on) {
    var e = $(id);
    if (!e) return;
    setClass(e, 'is-on', on);
    if (e.hasAttribute('aria-pressed')) e.setAttribute('aria-pressed', on ? 'true' : 'false');
  }
  function renderLeds(d) {
    setLed('en-led-lights', d.headlightsOn);
    var wm = isNum(d.wipersMode) ? d.wipersMode : 0;
    setLed('en-led-wipers', wm > 0);
    setText('en-led-wipers-badge', WIPER_BADGE[wm] || '');
    setLed('en-led-pit', d.pitLimiterOn);
    setLed('en-led-engine', d.engineRunning);
    var drs = $('en-led-drs'), active = !!d.drsEnabled, avail = !active && !!d.drsAvailable;
    setClass(drs, 'is-on', active || avail);
    setClass(drs, 'is-drs-active', active);
    setClass(drs, 'is-drs-available', avail);
  }

  /* Pneus. Température affichée ET colorée = couche INTERNE (innerTemp) :
     vert de 75 à 95 °C, orange en dehors, rouge au-dessus de 100 °C.
     Freins : orange au-dessus de 650 °C, rouge au-dessus de 750 °C. */
  var TIRE_POS = ['fl', 'fr', 'rl', 'rr'];
  var COMPOUND = { H: C.red, M: C.orange, S: C.white, W: C.blue, I: C.green };
  function tireColor(v) { return v > 100 ? C.red : (v < 75 || v > 95 ? C.orange : C.green); }
  function brakeColor(v) { return v > 750 ? C.red : (v > 650 ? C.orange : C.green); }
  function wearColor(w) { return w < 40 ? C.red : (w < 70 ? C.orange : C.white); }
  var CMPNAME = { H: 'Hard', M: 'Medium', S: 'Soft', W: 'Wet', I: 'Inter' };
  var tireAlert = false;
  function renderTires(d) {
    var tires = d.tires || {}, brakes = d.brakes || {}, letter0 = '';
    tireAlert = false;
    for (var i = 0; i < TIRE_POS.length; i++) {
      var p = TIRE_POS[i], t = tires[p] || {}, b = brakes[p];
      var hasT = isNum(t.innerTemp), alert = (hasT && t.innerTemp > 100) || (isNum(b) && b > 750);
      if (alert) tireAlert = true;
      setText('en-tire-temp-' + p, hasT ? String(Math.round(t.innerTemp)) : '--');
      setBg('en-tire-chip-' + p, hasT ? tireColor(t.innerTemp) : '#232A44');
      setClass($('en-tire-chip-' + p), 'is-alert', alert);
      setText('en-tire-psi-' + p, isNum(t.psi) ? t.psi.toFixed(1) : '--');
      setText('en-tire-brake-' + p, isNum(b) ? String(Math.round(b)) : '--');
      setColor('en-tire-brake-' + p, isNum(b) ? brakeColor(b) : C.white);
      setText('en-tire-wear-' + p, isNum(t.wear) ? String(Math.round(t.wear)) : '--');
      setColor('en-tire-wear-' + p, isNum(t.wear) ? wearColor(t.wear) : C.text2);
      if (!letter0 && t.compound) letter0 = String(t.compound).charAt(0).toUpperCase();
    }
    // Pastille de gomme (en-tête du panneau) : « M · Medium », couleur de la gomme.
    var cmp = $('en-tires-cmp');
    if (cmp) {
      cmp.hidden = !letter0;
      if (letter0) {
        setText('en-tires-cmp', letter0 + ' · ' + (CMPNAME[letter0] || letter0));
        cmp.style.color = COMPOUND[letter0] || C.orange;
      }
    }
  }
  /* Secteurs. Secteur bouclé ce tour : son temps, violet (record piste), vert
     (record de la session) ou orange (plus lent). Secteur en cours : « en
     cours », gris. Secteur pas encore atteint : « -- ». À la ligne d'arrivée,
     les 3 temps du tour bouclé restent affichés SECTOR_HOLD_MS avant de
     repartir sur le nouveau tour. */
  var SECTOR_HOLD_MS = 5000;
  var secKnown = [null, null, null], secLap = null, secHeld = null, secHoldUntil = 0;
  function sectorTime(t) { return t >= 60 ? lapTime(t) : t.toFixed(3); }
  function sectorState(s, n, t) {
    if (!isNum(t)) return { text: '--', color: C.text3 };
    var trackBest = s['sector' + n + 'BestSeconds'], sessBest = s['sector' + n + 'SessionBestSeconds'];
    var color = (isNum(trackBest) && t <= trackBest) ? C.violet : ((isNum(sessBest) && t <= sessBest) ? C.green : C.orange);
    return { text: sectorTime(t), color: color };
  }
  function showSector(n, st) {
    setColor('en-sector-' + n, st.color);          // pastille S1 / S2 / S3 : couleur seule, sans temps
  }
  function renderSectors(d) {
    var s = d.session || {}, cur = s.currentSectorIndex, now = Date.now(), n;
    for (n = 1; n <= 3; n++) if (isNum(s['sector' + n + 'Seconds'])) secKnown[n - 1] = s['sector' + n + 'Seconds'];

    if (isNum(s.lap)) {
      if (secLap !== null && s.lap !== secLap) {          // ligne franchie : on fige le tour bouclé
        secHeld = [sectorState(s, 1, secKnown[0]), sectorState(s, 2, secKnown[1]), sectorState(s, 3, secKnown[2])];
        secHoldUntil = now + SECTOR_HOLD_MS;
      }
      secLap = s.lap;
    } else { secLap = null; secHeld = null; secKnown = [null, null, null]; }

    if (secHeld && now < secHoldUntil) {
      for (n = 1; n <= 3; n++) showSector(n, secHeld[n - 1]);
      return;
    }
    secHeld = null;
    for (n = 1; n <= 3; n++) {
      if (!isNum(cur)) showSector(n, { text: '--', color: C.text3 });
      else if (n < cur) showSector(n, sectorState(s, n, s['sector' + n + 'Seconds']));
      else if (n === cur) showSector(n, { text: 'en cours', color: C.text3 });
      else showSector(n, { text: '--', color: C.text3 });
    }
  }

  /* « Prise de contrôle » du widget central : IGN OFF (rouge), ENG OFF (jaune),
     PIT LIMITER (bleu). MANQUANT : l'état du contact (ignitionOn n'existe pas dans
     la télémétrie) ; IGN OFF reste donc inactif tant que le champ n'existe pas. */
  function takeoverOf(d) {
    if (d.ignitionOn === false) return 'ign';
    if (d.engineRunning === false) return 'eng';
    if (d.pitLimiterOn) return 'pit';
    return '';
  }
  var TAKE_WORD = { ign: 'IGN', eng: 'ENG' };
  function renderCenter(d) {
    var s = d.session || {}, dl = deltaParts(s.deltaToSessionBest);
    var spd = isNum(d.speedKmh) ? String(Math.round(d.speedKmh)) : '--', gear = gearText(d);
    setText('en-delta', dl.text);
    setColor('en-delta-box', dl.color);
    setText('en-gear', gear);
    setColor('en-gear', gearColor(d));
    setText('en-rpm', isNum(d.rpm) ? Math.round(d.rpm).toLocaleString('fr-FR') : '--');
    setWidth('en-throttle', clampPct(d.throttle));
    setWidth('en-brake', clampPct(d.brake));
    setText('en-speed', spd);
    setText('en-air', isNum(s.airTemp) ? String(Math.round(s.airTemp)) : '--');
    setText('en-track', isNum(s.trackTemp) ? String(Math.round(s.trackTemp)) : '--');

    var tk = takeoverOf(d), ctr = $('en-center');
    if (ctr && ctr.getAttribute('data-take') !== tk) ctr.setAttribute('data-take', tk);
    setClass(ctr, 'has-limiter', !!d.pitLimiterOn);
    if (tk) {
      setText('en-take-speed', spd); setText('en-take-gear', gear);
      setText('en-take-speed2', spd); setText('en-take-gear2', gear);
      setText('en-take-word', TAKE_WORD[tk] || 'ENG');
    }
  }

  /* Une seule animation à la fois (pulsation < 1 Hz). Priorité :
     prise de contrôle > stand > drapeau > alerte carburant > alerte pneu. */
  var fuelAlert = false;
  function renderPulse(d) {
    var tk = takeoverOf(d), owner = '';
    if (tk === 'ign' || tk === 'eng') owner = 'tk';
    else if (root.classList.contains('is-stand')) owner = 'stand';
    else if (Date.now() < flagPulseUntil) owner = 'flag';
    else if (fuelAlert) owner = 'fuel';
    else if (tireAlert) owner = 'tire';
    if (root.getAttribute('data-pulse') !== owner) root.setAttribute('data-pulse', owner);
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
    setText('en-predicted', '--:--.---');                // MANQUANT : tour prédit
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
    fuelAlert = (isNum(pct) && fuelCol !== C.white) || (isNum(ve) && veCol !== C.white);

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

  // ═══ PAGE MÉDIAS & SON ═══════════════════════════════════════════════════
  // Aucune nouvelle API : le lecteur lit l'état média déjà diffusé par le
  // serveur (message `media.state`, le même que Deezer et la notch) et envoie
  // les mêmes commandes (objet Media, app-commands.js). Le mixeur lit
  // `audio.state` / `audio.*.updated` et envoie les `audio.command` existants.
  // Point d'entrée : onServerMessage(), appelé par handleMessage (app-ws.js).

  function clock(sec) {
    var s = Math.max(0, Math.floor(sec || 0));
    return Math.floor(s / 60) + ':' + pad(s % 60);
  }
  var media = { duration: 0 };
  function renderMedia(st) {
    st = st || {};
    var has = !!st.title, playing = st.status === 'playing';
    media.duration = st.duration || 0;
    var player = st.player && st.player !== 'windows' ? String(st.player).toUpperCase() : '';
    setText('en-media-source', !has ? 'AUCUNE LECTURE' : (playing ? 'EN LECTURE' : 'EN PAUSE') + (player ? ' · ' + player : ''));
    setText('en-media-title', has ? String(st.title) : '--');
    setText('en-media-artist', has ? (st.artist ? String(st.artist) : '') : '--');

    var cover = st.cover_b64 || st.cover_url || '', img = $('en-media-cover'), ph = $('en-media-cover-ph');
    if (img && img._enSrc !== cover) {
      img._enSrc = cover;
      if (cover) { img.src = cover; img.hidden = false; } else { img.hidden = true; img.removeAttribute('src'); }
      if (ph) ph.style.display = cover ? 'none' : '';
    }

    var pos = st.position || 0, dur = st.duration || 0;
    setWidth('en-media-progress', dur > 0 ? Math.min(100, pos / dur * 100).toFixed(1) : 0);
    setText('en-media-pos', clock(pos));
    setText('en-media-dur', clock(dur));

    var play = $('en-media-play');
    setClass(play, 'is-playing', playing);
    if (play) play.setAttribute('aria-label', playing ? 'Pause' : 'Lecture');
    var sh = $('en-media-shuffle');
    setClass(sh, 'is-on', st.shuffle);
    if (sh) sh.setAttribute('aria-pressed', st.shuffle ? 'true' : 'false');
    var rp = $('en-media-repeat'), rep = st.repeat || 'none', one = rep === 'track' || rep === 'one';
    setClass(rp, 'is-on', rep !== 'none');
    setClass(rp, 'is-one', one);
    if (rp) rp.setAttribute('aria-label', rep === 'none' ? 'Répétition désactivée' : (one ? 'Répéter ce titre' : 'Répéter la liste'));
  }

  function initMedia() {
    function cmd(id, fn) { var e = $(id); if (e) e.addEventListener('click', fn); }
    function media_(c) { if (typeof Media !== 'undefined') Media.command(c); }
    cmd('en-media-play', function () { media_('toggle'); });
    cmd('en-media-shuffle', function () { media_('shuffle.toggle'); });
    cmd('en-media-repeat', function () { media_('repeat.cycle'); });
    // Même règle que le mini-lecteur : la file Deezer personnalisée a priorité.
    cmd('en-media-prev', function () {
      if (typeof State !== 'undefined' && State.customQueueActive && typeof playPreviousQueueTrack === 'function') playPreviousQueueTrack();
      else media_('previous');
    });
    cmd('en-media-next', function () {
      if (typeof State !== 'undefined' && State.customQueueActive && typeof playNextQueueTrack === 'function') playNextQueueTrack();
      else media_('next');
    });
    cmd('en-media-seek', function (e) {
      if (!(media.duration > 0) || typeof Media === 'undefined') return;
      var r = e.currentTarget.getBoundingClientRect();
      var p = Math.max(0, Math.min(1, (e.clientX - r.left) / r.width));
      setWidth('en-media-progress', (p * 100).toFixed(1));
      Media.seek(p * media.duration);
    });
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
      case 'media.state': renderMedia(data); break;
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

  /* Maintien = répétition (380 ms puis toutes les 90 ms), comme la maquette. */
  var repT = null, repI = null;
  function stopRepeat() { clearTimeout(repT); clearInterval(repI); repT = repI = null; }
  function startRepeat(fn) {
    stopRepeat();
    fn();
    repT = setTimeout(function () { repI = setInterval(fn, 90); }, 380);
  }

  function initMixer() {
    MIX_KEYS.forEach(function (k) {
      var col = root.querySelector('.en-ch[data-ch="' + k + '"]');
      if (!col) return;
      var m = mix[k], slider = $('en-mix-slider-' + k);

      function fromPointer(e, commit) {
        var r = slider.getBoundingClientRect();
        setVolume(k, Math.max(0, Math.min(1, (r.bottom - e.clientY) / r.height)) * 100, commit);
      }
      slider.addEventListener('pointerdown', function (e) {
        if (m.vol === null) return;
        e.preventDefault();
        m.dragging = true;
        try { slider.setPointerCapture(e.pointerId); } catch (err) { /* facultatif */ }
        fromPointer(e, false);
      });
      slider.addEventListener('pointermove', function (e) { if (m.dragging) fromPointer(e, false); });
      function endDrag() { if (!m.dragging) return; m.dragging = false; setVolume(k, m.vol, true); }
      slider.addEventListener('pointerup', endDrag);
      slider.addEventListener('pointercancel', endDrag);
      slider.addEventListener('contextmenu', function (e) { e.preventDefault(); });

      [].forEach.call(col.querySelectorAll('.en-ch__step'), function (btn) {
        var delta = parseInt(btn.getAttribute('data-step'), 10) || 0;
        btn.addEventListener('pointerdown', function (e) {
          if (m.vol === null) return;
          e.preventDefault();
          startRepeat(function () { setVolume(k, m.vol + delta, false); });
        });
        ['pointerup', 'pointerleave', 'pointercancel'].forEach(function (ev) {
          btn.addEventListener(ev, function () { if (repT || repI) { stopRepeat(); setVolume(k, m.vol, true); } });
        });
        btn.addEventListener('contextmenu', function (e) { e.preventDefault(); });
      });

      var mute = $('en-mix-mute-' + k);
      if (mute) mute.addEventListener('click', function () { if (m.vol !== null) toggleMute(k); });
      paintChannel(k);
    });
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

  // ═══ PAGE BUTTON BOX ═════════════════════════════════════════════════════
  // Commandes existantes côté serveur (core/websocket.py, `game.action`) :
  // « escape » (touche Échap) et « exit » (Alt+F4). RIEN d'autre : Phares,
  // Appel de phares, Contact, Démarreur, Essuie-glaces, Limiteur et Vue caméra
  // sont affichés mais inactifs. Phares / Essuie-glaces / Limiteur reflètent
  // l'état reçu ; Contact et Vue caméra n'ont aucun état dans la télémétrie.
  var WIPER_LABEL = ['Arrêt', '1', '2', 'Auto'];
  function renderButtons(d) {
    var has = d.headlightsOn !== undefined && d.headlightsOn !== null;
    setClass($('en-bb-lights'), 'is-lit', d.headlightsOn);
    setText('en-bb-lights-state', !has ? '--' : (d.headlightsOn ? 'Allumés' : 'Éteints'));

    var wm = d.wipersMode, hasW = isNum(wm);
    setClass($('en-bb-wipers'), 'is-lit', hasW && wm > 0);
    setText('en-bb-wipers-state', 'Mode : ' + (hasW ? (WIPER_LABEL[wm] || String(wm)) : '--'));

    var hasL = d.pitLimiterOn !== undefined && d.pitLimiterOn !== null;
    setClass($('en-bb-limiter'), 'is-lit', d.pitLimiterOn);
    setText('en-bb-limiter-state', !hasL ? '--' : (d.pitLimiterOn ? 'Activé' : 'Désactivé'));
  }

  var toastT = null;
  function toast(text) {
    var t = $('en-toast');
    if (!t) return;
    t.textContent = text;
    t.hidden = false;
    clearTimeout(toastT);
    toastT = setTimeout(function () { t.hidden = true; }, 2200);
  }
  function gameAction(msg) {
    if (typeof send !== 'function') return false;
    send(msg);
    return true;
  }
  function initButtons() {
    var esc = $('en-bb-esc'), quit = $('en-bb-quit'), box = $('en-confirm');
    if (esc) esc.addEventListener('click', function () {
      if (gameAction({ type: 'game.action', action: 'escape', key: 'Escape' })) toast('Échap envoyé au jeu');
    });
    if (quit) quit.addEventListener('click', function () { if (box) box.hidden = false; });
    var cancel = $('en-confirm-cancel'), ok = $('en-confirm-ok');
    if (cancel) cancel.addEventListener('click', function () { box.hidden = true; });
    if (ok) ok.addEventListener('click', function () {
      box.hidden = true;
      if (gameAction({ type: 'game.action', action: 'exit' })) toast('Commande « Quitter » envoyée');
    });
  }

  // ═══ PAGE CLASSEMENT ═════════════════════════════════════════════════════
  // d.standings[] (grille complète, voir StandingEntry dans core/telemetry.py).
  // Fenêtre de 10 lignes autour du joueur (4 devant, lui, 5 derrière, comme la
  // maquette), glissante aux extrémités du peloton.
  //   GAP : `gap` du plugin = écart au LEADER DE LA CATÉGORIE (pas au leader
  //         général) ; vide pour le leader de catégorie.
  //   INT : calculé ici = gap − gap de la voiture précédente de la MÊME
  //         catégorie. Sans catégorie ou sans gap : « -- ».
  //   Position dans la catégorie : calculée ici (voitures de la même catégorie
  //         classées devant + 1).
  var ST_ROWS = 10, ST_AHEAD = 4;
  var CAT_STYLE = { HY: C.red, P2: C.blue, P3: C.violet, GT3: C.orange, GTE: C.green };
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
  function plus(v, d) { return (v < 0 ? '−' : '+') + Math.abs(v).toFixed(d); }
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
  function setRowColor(id, color) { var e = $(id); if (e && e._enColor !== color) { e._enColor = color; e.style.color = color; } }

  function renderStandings(d) {
    var src = d.standings, s = d.session || {};
    var list = (src && src.length) ? src.slice().sort(byPosition) : [];
    var n = list.length, me = -1, i;
    for (i = 0; i < n; i++) if (list[i].isPlayer) { me = i; break; }

    // En-tête : P14 / 24 · Hypercar P5
    var myPos = me >= 0 && isNum(list[me].position) ? list[me].position : (isNum(s.position) ? s.position : null);
    setText('en-st-mypos', myPos !== null ? String(myPos) : '--');
    setText('en-st-total', n ? String(n) : '--');
    var myCat = me >= 0 ? catOf(list[me].vehicleClass) : '', classPos = 0;
    if (me >= 0 && list[me].vehicleClass) {
      for (i = 0; i <= me; i++) if (list[i].vehicleClass === list[me].vehicleClass) classPos++;
    }
    setText('en-st-myclass', myCat ? (CAT_NAME[myCat] || myCat) : '--');
    setRowColor('en-st-myclass', CAT_STYLE[myCat] || C.text2);
    setText('en-st-myclasspos', classPos ? String(classPos) : '--');

    // Fenêtre de 10 lignes
    var size = Math.min(ST_ROWS, n);
    var start = me < 0 ? 0 : Math.max(0, Math.min(me - ST_AHEAD, n - size));
    for (var r = 0; r < ST_ROWS; r++) {
      var row = $('en-st-row-' + r);
      if (!row) continue;
      if (r >= size) { if (!row.hidden) row.hidden = true; continue; }
      var idx = start + r, e = list[idx], cat = catOf(e.vehicleClass), iv = intervalOf(list, idx);
      if (row.hidden) row.hidden = false;
      setClass(row, 'is-me', e.isPlayer);
      setText('en-st-pos-' + r, isNum(e.position) ? 'P' + e.position : '--');
      setText('en-st-num-' + r, e.vehicleNumber ? '#' + e.vehicleNumber : '--');
      setText('en-st-cat-' + r, cat);
      setRowColor('en-st-cat-' + r, CAT_STYLE[cat] || C.text2);
      setText('en-st-name-' + r, e.isPlayer ? 'Vous' : (e.name ? String(e.name) : '--'));
      setText('en-st-gap-' + r, isNum(e.gap) ? plus(e.gap, 3) : '--');
      setText('en-st-int-' + r, isNum(iv) ? plus(iv, 3) : '--');
    }
    var empty = $('en-st-empty');
    if (empty && empty.hidden !== (size > 0)) empty.hidden = size > 0;

    // Résumé des tours
    setText('en-sum-predicted', '--:--.---');            // MANQUANT : tour prédit
    setText('en-sum-last', lapTime(s.lastLapTimeSeconds));
    setText('en-sum-best', lapTime(s.bestLapTimeSeconds));
    setText('en-sum-avg', '--:--.---');                  // MANQUANT : tour moyen
    setText('en-sum-stops', '--');                       // MANQUANT : arrêts effectués
    setPositionsGained(null);                            // MANQUANT : positions depuis le départ
  }
  /* Point d'entrée pour le jour où la donnée existera : +4 (vert, flèche haut),
     −2 (rouge, flèche bas), 0, ou null = « -- ». */
  function setPositionsGained(v) {
    var box = $('en-sum-gain');
    setClass(box, 'is-up', isNum(v) && v > 0);
    setClass(box, 'is-down', isNum(v) && v < 0);
    setText('en-sum-gain-v', !isNum(v) ? '--' : (v > 0 ? '+' + v : (v < 0 ? '−' + (-v) : '0')));
  }

  // ═══ PAGE FANATEC (Podium DD1) — SOUS-ÉTAPES A et B ═════════════════════
  // L'état vient du serveur Fanatec (module fanatec/, WebSocket /ws/fanatec,
  // même jeton que le reste de l'app) : état de la base, les 13 valeurs lues,
  // le profil identifié et ses valeurs, les écarts, la voiture. La TABLE des
  // réglages (sigles, unités, plages) vient elle aussi du serveur : la page
  // n'en garde aucune copie.
  //
  // Sous-étape B : un appui sur + / − (ou sur Linear / Peak) = UN pas = une
  // commande fanatec.set {key, value, id} ; le serveur valide, met en file,
  // écrit et vérifie par relecture, puis répond fanatec.result. La page ne fait
  // que demander : la valeur réelle est toujours celle de l'état poussé. Une
  // valeur visée mais pas encore confirmée s'affiche « en cours » ; le résultat
  // la passe en « confirmé » ou « refusé » (puis retour à la valeur réelle).
  // Maintien enfoncé : 4 pas par seconde, sauf SEN (aucune répétition).
  //
  // Sous-étape C : « Enregistrer dans le profil » (écrit les écarts dans le .pws)
  // et « Revenir au profil » (ramène la base aux valeurs du .pws, un pas à la
  // fois) demandent d'abord une confirmation qui LISTE les écarts. Actifs
  // seulement s'il y a un profil identifié et au moins un écart ; le serveur
  // refuse si l'état a changé depuis l'affichage.
  //
  // Non fournis par le serveur (affichés « -- ») : température moteur, firmware.
  var FZ_ROW1_GROUPS = 2;                    // 1re rangée : 2 panneaux + BASE ; le reste en 2e rangée
  var FZ_METHOD = { voiture: 'identifié par la voiture', equipe: 'identifié par l\'équipe',
                    etat: 'identifié par l\'état de la base', manuel: 'choisi à la main' };
  var FZ_HOLD_DELAY_MS = 400, FZ_HOLD_PERIOD_MS = 250;   // maintien : 4 pas par seconde
  var FZ_TARGET_MAX_AGE_MS = 4000;           // une valeur visée jamais confirmée est abandonnée
  var fz = null, fzTableKey = '', fzKeys = [], fzWs = null, fzRetry = null;
  var fzTarget = {}, fzSeq = 0, fzTemp = null, fzEventSeq = null, fzHold = null, fzAsk = null;

  function fzFmt(d, v) {
    if (v === null || v === undefined) return '--';
    if (d.key === 'sen') return v > d.max ? 'AUTO' : String(v);
    if (d.key === 'bli') return v >= d.max ? 'OFF' : String(v);
    return String(v);
  }
  function fzUnit(d, v) {
    if (v === null || v === undefined) return '';
    if (d.key === 'sen') return v > d.max ? '' : d.unit;
    return d.unit || '';
  }

  /* Construit les panneaux à partir de la table reçue (une fois, puis seulement si elle change). */
  function fzBuild(table) {
    var host = $('en-fz-rows');
    if (!host) return;
    var groups = [], byTitle = {};
    table.forEach(function (d) {
      if (!byTitle[d.group]) { byTitle[d.group] = { title: d.group, items: [] }; groups.push(byTitle[d.group]); }
      byTitle[d.group].items.push(d);
    });
    function itemHtml(d) {
      var btns = d.kind === 'toggle'
        ? '<div class="en-fz-item__btns" role="radiogroup" aria-label="' + d.name + '">' + d.options.map(function (o) {
            return '<button type="button" class="en-fz-btn en-fz-btn--opt" role="radio" aria-checked="false" aria-disabled="true" data-key="' + d.key + '" data-opt="' + o + '">' + o + '</button>';
          }).join('') + '</div>'
        : '<div class="en-fz-item__btns">' +
            '<button type="button" class="en-fz-btn" aria-disabled="true" data-key="' + d.key + '" data-dir="1" aria-label="Augmenter ' + d.abbr + '">+</button>' +
            '<button type="button" class="en-fz-btn" aria-disabled="true" data-key="' + d.key + '" data-dir="-1" aria-label="Diminuer ' + d.abbr + '">−</button>' +
          '</div>';
      return '<div class="en-fz-item" id="en-fz-item-' + d.key + '">' +
        '<div class="en-fz-item__head"><span class="en-fz-item__abbr">' + d.abbr + '</span><span class="en-fz-item__name">' + d.name + '</span></div>' +
        '<div class="en-fz-item__body"><div class="en-fz-item__val">' +
          '<span class="en-fz-item__num"><b id="en-fz-v-' + d.key + '">--</b><small id="en-fz-u-' + d.key + '"></small></span>' +
          '<span class="en-fz-item__prof" id="en-fz-p-' + d.key + '"></span>' +
        '</div>' + btns + '</div></div>';
    }
    function panelHtml(g) {
      var n = g.items.length;
      return '<div class="en-fz-panel" style="grid-column: span ' + n + '"><span class="en-cap">' + g.title + '</span>' +
        '<div class="en-fz-items" style="grid-template-columns: repeat(' + n + ', minmax(0, 1fr))">' + g.items.map(itemHtml).join('') + '</div></div>';
    }
    var base = '<div class="en-fz-panel en-fz-panel--base"><span class="en-cap">BASE</span><div class="en-fz-base">' +
      '<div class="en-fz-base__id"><span class="en-fz-base__name" id="en-fz-base-name">--</span><span class="en-fz-base__sub" id="en-fz-base-info"></span></div>' +
      '<span class="en-fz-base__state is-off" id="en-fz-base-state">--</span>' +
      '<div class="en-fz-base__motor"><span class="en-fz-base__motor-l">MOTEUR</span><span class="en-fz-base__motor-v"><b id="en-fz-motor">--</b><small>°C</small></span></div>' +
      '<span class="en-fz-base__sub" id="en-fz-fw">Firmware --</span></div></div>';
    host.innerHTML =
      '<div class="en-fz-row">' + groups.slice(0, FZ_ROW1_GROUPS).map(panelHtml).join('') + base + '</div>' +
      '<div class="en-fz-row">' + groups.slice(FZ_ROW1_GROUPS).map(panelHtml).join('') + '</div>';
    cache = {};                               // les éléments viennent d'être recréés
    fzKeys = table;
  }

  function paintFanatec() {
    if (!fz) return;
    var status = fz.base ? fz.base.status : 'absent';
    var noBase = status !== 'connected' && status !== 'readonly';
    var prof = fz.profile, vals = fz.values || {}, diffs = fz.diffs || [];

    setText('en-fz-car', (fz.car && fz.car.name) || 'Voiture inconnue');
    setClass($('en-fz-car'), 'is-dim', !(fz.car && fz.car.name));
    setText('en-fz-profile', prof ? prof.name : (noBase ? '--' : 'Aucun profil pour cette voiture'));
    setClass($('en-fz-profile'), 'is-warn', !prof && !noBase);
    var shared = '';
    if (prof) {
      shared = prof.sharedCount > 1 ? prof.sharedCount + ' voitures utilisent ce profil'
             : (prof.sharedCount === 1 ? '1 voiture utilise ce profil' : 'lié à aucune voiture');
      if (FZ_METHOD[prof.method]) shared += ' · ' + FZ_METHOD[prof.method];
    }
    setText('en-fz-shared', shared);
    var pick = $('en-fz-pick');
    if (pick) pick.hidden = noBase || !(fz.candidates && fz.candidates.length);

    var lock = fz.lock && fz.lock.active ? fz.lock.reason : '';
    var msg = '', error = false, n = diffs.length;
    if (fzTemp && Date.now() < fzTemp.until) { msg = fzTemp.text; error = fzTemp.error; }
    else if (!fzWs || fzWs.readyState !== 1) { msg = 'Serveur Fanatec injoignable'; error = true; }
    else if (noBase) { msg = 'Base Fanatec non détectée'; error = true; }
    else if (status === 'readonly') { msg = 'Lecture seule : base non reconnue comme un Podium DD1'; error = true; }
    else if (lock) { msg = 'Écritures bloquées : ' + lock; error = true; }
    else if (n) msg = n + (n > 1 ? ' modifications non enregistrées' : ' modification non enregistrée');
    setText('en-fz-msg', msg);
    setClass($('en-fz-msg-box'), 'is-error', error);
    setClass($('en-fz-msg-box'), 'is-empty', !msg);
    var unlockBtn = $('en-fz-unlock');
    if (unlockBtn) unlockBtn.hidden = !lock;
    // Enregistrer / Revenir : un profil identifié, au moins un écart, rien en attente, base réglable.
    var canProfile = !!prof && n > 0 && !!fz.writable && !!fzWs && fzWs.readyState === 1 && !Object.keys(fzTarget).length;
    var revertBtn = $('en-fz-revert'), saveBtn = $('en-fz-save');
    if (revertBtn) revertBtn.setAttribute('aria-disabled', canProfile ? 'false' : 'true');
    if (saveBtn) saveBtn.setAttribute('aria-disabled', canProfile ? 'false' : 'true');

    var writable = !!fz.writable && !!fzWs && fzWs.readyState === 1;
    setClass($('en-fz-rows'), 'is-nobase', noBase);
    setClass($('en-fz-rows'), 'is-readonly', !writable);
    for (var i = 0; i < fzKeys.length; i++) {
      var d = fzKeys[i], k = d.key, v = noBase ? null : vals[k], item = $('en-fz-item-' + k);
      var tg = fzTarget[k];
      if (tg && (noBase || v === tg.value || Date.now() - tg.at > FZ_TARGET_MAX_AGE_MS)) { delete fzTarget[k]; tg = null; }
      var shown = tg ? tg.value : v;                    // valeur visée tant qu'elle n'est pas confirmée
      setText('en-fz-v-' + k, fzFmt(d, shown));
      setText('en-fz-u-' + k, fzUnit(d, shown));
      var modified = !noBase && (tg ? !!prof && shown !== prof.values[k] : diffs.indexOf(k) !== -1);
      setClass(item, 'is-modified', modified);
      setClass(item, 'is-pending', !!tg);
      setText('en-fz-p-' + k, prof ? 'profil ' + fzFmt(d, prof.values[k]) : '');
      if (item) {
        var btns = item.querySelectorAll('.en-fz-btn');
        for (var b = 0; b < btns.length; b++) btns[b].setAttribute('aria-disabled', writable ? 'false' : 'true');
      }
      if (d.kind === 'toggle' && item) {
        var opts = item.querySelectorAll('.en-fz-btn--opt');
        for (var j = 0; j < opts.length; j++) {
          var sel = !noBase && opts[j].getAttribute('data-opt') === shown;
          opts[j].classList.toggle('is-selected', sel);
          opts[j].setAttribute('aria-checked', sel ? 'true' : 'false');
        }
      }
    }
    setText('en-fz-base-name', (fz.base && fz.base.name) || '--');
    setText('en-fz-base-state', noBase ? 'Non détectée' : (status === 'readonly' ? 'Lecture seule' : 'Connectée'));
    setClass($('en-fz-base-state'), 'is-off', noBase || status === 'readonly');
    setText('en-fz-motor', '--');                        // MANQUANT : température moteur
    setText('en-fz-fw', 'Firmware --');                  // MANQUANT : version du firmware
  }

  /* POINT D'ENTRÉE : reçoit l'état complet poussé par le serveur Fanatec. */
  function setFanatecState(state) {
    fz = state || {};
    var table = fz.table || [], key = JSON.stringify(table);
    if (key !== fzTableKey) { fzTableKey = key; fzBuild(table); }
    // L'app Fanatec a rechargé un profil : on repart de zéro (valeurs visées oubliées) et on le dit.
    if (fz.eventSeq !== undefined && fz.eventSeq !== fzEventSeq) {
      if (fzEventSeq !== null && fz.event === 'profile-loaded') {
        fzTarget = {};
        if (fz.lost > 0) fzSay('L\'app Fanatec a rechargé un profil : ' + fz.lost +
          (fz.lost > 1 ? ' modifications non enregistrées perdues' : ' modification non enregistrée perdue'), true, 8000);
      }
      fzEventSeq = fz.eventSeq;
    }
    paintFanatec();
    fzPaintPicker();
  }

  // ── Réglage : un appui = un pas = une commande ────────────────────────────
  function fzByKey(key) {
    for (var i = 0; i < fzKeys.length; i++) if (fzKeys[i].key === key) return fzKeys[i];
    return null;
  }

  /* Message temporaire dans la ligne d'état (résultat d'un pas, rechargement de profil...). */
  function fzSay(text, error, ms) {
    fzTemp = { text: text, error: !!error, until: Date.now() + (ms || 4000) };
    paintFanatec();
    setTimeout(paintFanatec, (ms || 4000) + 60);
  }

  function fzFlash(key, cls) {
    var item = $('en-fz-item-' + key);
    if (!item) return;
    item.classList.add(cls);
    setTimeout(function () { item.classList.remove(cls); }, 900);
  }

  /* `dir` : +1 / −1 pour un réglage numérique, libellé d'option pour Linear / Peak. */
  function fzPress(key, dir) {
    if (!fz || !fz.writable || !fzWs || fzWs.readyState !== 1) return;
    var d = fzByKey(key), actual = fz.values ? fz.values[key] : null;
    if (!d || actual === null || actual === undefined) return;
    var from = fzTarget[key] ? fzTarget[key].value : actual, next;
    if (d.kind === 'toggle') {
      next = dir;
    } else if (key === 'sen' && from > d.max) {          // AUTO : seul « − » (vers 2520°), AUTO n'est jamais écrit
      if (dir > 0) return;
      next = d.max;
    } else {
      next = Math.max(d.min, Math.min(d.max, from + dir * d.step));
    }
    if (next === from) return;
    fzTarget[key] = { value: next, at: Date.now() };
    fzWs.send(JSON.stringify({ type: 'fanatec.set', key: key, value: next, id: ++fzSeq }));
    paintFanatec();
  }

  /* Résultat d'un pas, renvoyé par le serveur. */
  function fzOnResult(r) {
    var d = fzByKey(r.key), name = d ? d.abbr : String(r.key || '');
    if (r.status === 'ok') { fzFlash(r.key, 'is-confirmed'); return; }
    delete fzTarget[r.key];                              // retour à la valeur réelle
    if (r.status === 'noop') { paintFanatec(); return; }
    fzFlash(r.key, 'is-refused');
    var text = r.status === 'ignored' ? name + ' : valeur refusée par la base'
             : r.status === 'queue-full' ? name + ' : trop d\'appuis, ignoré'
             : (r.message || name + ' : refusé');
    fzSay(text, true, r.status === 'anomaly' ? 8000 : 4000);
  }

  // ── Enregistrer dans le profil / revenir au profil (sous-étape C) ─────────
  function fzValueText(d, v) { return fzFmt(d, v) + fzUnit(d, v); }

  /* Ouvre la confirmation : la liste des écarts (profil ↔ base) tels que le serveur les voit maintenant. */
  function fzOpenConfirm(mode) {
    var prof = fz && fz.profile, diffs = (fz && fz.diffs) || [];
    if (!prof || !diffs.length || !fz.writable) return;
    var save = mode === 'save', n = prof.sharedCount;
    $('en-fz-confirm-title').textContent = (save ? 'Enregistrer dans « ' : 'Revenir au profil « ') + prof.name + ' » ?';
    $('en-fz-confirm-text').textContent = save
      ? 'Ce profil est utilisé par ' + n + (n > 1 ? ' voitures : toutes seront modifiées. ' : ' voiture. ') +
        'Une sauvegarde du fichier est faite avant.'
      : 'La base sera remise aux valeurs du profil, réglage par réglage, un pas à la fois.';
    var list = $('en-fz-confirm-list');
    list.innerHTML = '';
    diffs.forEach(function (k) {
      var d = fzByKey(k);
      if (!d) return;
      var row = document.createElement('div');
      row.className = 'en-fz-diff__row';
      var a = document.createElement('span');
      a.className = 'en-fz-diff__abbr';
      a.textContent = d.abbr + ' · ' + d.name;
      var v = document.createElement('span');
      v.className = 'en-fz-diff__vals';
      var from = save ? prof.values[k] : fz.values[k], to = save ? fz.values[k] : prof.values[k];
      var strong = document.createElement('b');
      strong.textContent = fzValueText(d, to);
      v.appendChild(document.createTextNode(fzValueText(d, from) + ' → '));
      v.appendChild(strong);
      row.appendChild(a);
      row.appendChild(v);
      list.appendChild(row);
    });
    $('en-fz-confirm-ok').textContent = save ? 'Enregistrer' : 'Revenir au profil';
    fzAsk = { mode: mode, file: prof.file, keys: diffs.slice() };
    $('en-fz-confirm').hidden = false;
  }

  function fzConfirmOk() {
    var ask = fzAsk;
    $('en-fz-confirm').hidden = true;
    fzAsk = null;
    if (!ask || !fzWs || fzWs.readyState !== 1) return;
    if (ask.mode === 'save') {
      fzWs.send(JSON.stringify({ type: 'fanatec.save', file: ask.file, keys: ask.keys, id: ++fzSeq }));
      fzSay('Enregistrement dans le profil…', false, 10000);
    } else {
      fzWs.send(JSON.stringify({ type: 'fanatec.revert', file: ask.file, id: ++fzSeq }));
      fzSay('Retour au profil en cours…', false, 60000);
    }
  }

  /* Résultat d'un enregistrement ou d'un retour au profil. */
  function fzOnSave(r) {
    var ok = r.status === 'ok';
    var text = r.message || (ok ? 'Terminé' : 'Refusé');
    if (ok && r.skipped && r.skipped.length) text += ' · ' + r.skipped.join(' ; ');
    fzSay(text, !ok, ok ? 7000 : 9000);
  }

  function fzHoldStop() {
    if (!fzHold) return;
    clearTimeout(fzHold.t);
    clearInterval(fzHold.i);
    fzHold = null;
  }

  function fzBindControls() {
    var host = $('en-fz-rows');
    if (host) {
      host.addEventListener('pointerdown', function (ev) {
        var btn = ev.target.closest ? ev.target.closest('.en-fz-btn') : null;
        if (!btn || btn.getAttribute('aria-disabled') === 'true') return;
        var key = btn.getAttribute('data-key'), opt = btn.getAttribute('data-opt');
        if (opt !== null) { fzPress(key, opt); return; }          // Linear / Peak : bascule, pas de répétition
        var dir = parseInt(btn.getAttribute('data-dir'), 10);
        fzHoldStop();
        fzPress(key, dir);
        if (key === 'sen') return;                                 // SEN : 10° par appui, aucune répétition
        fzHold = { t: setTimeout(function () {
          fzHold.i = setInterval(function () { fzPress(key, dir); }, FZ_HOLD_PERIOD_MS);
        }, FZ_HOLD_DELAY_MS) };
      });
      ['pointerup', 'pointercancel', 'pointerleave'].forEach(function (name) {
        host.addEventListener(name, fzHoldStop);
      });
      host.addEventListener('contextmenu', function (ev) { ev.preventDefault(); });
    }
    window.addEventListener('blur', fzHoldStop);
    var unlock = $('en-fz-unlock');
    if (unlock) unlock.addEventListener('click', function () {
      if (fzWs && fzWs.readyState === 1) fzWs.send(JSON.stringify({ type: 'fanatec.unlock' }));
    });
    [['en-fz-save', 'save'], ['en-fz-revert', 'revert']].forEach(function (p) {
      var b = $(p[0]);
      if (b) b.addEventListener('click', function () {
        if (b.getAttribute('aria-disabled') !== 'true') fzOpenConfirm(p[1]);
      });
    });
    var no = $('en-fz-confirm-cancel'), yes = $('en-fz-confirm-ok');
    if (no) no.addEventListener('click', function () { $('en-fz-confirm').hidden = true; fzAsk = null; });
    if (yes) yes.addEventListener('click', fzConfirmOk);
  }

  // ── Choix manuel du profil (niveau 4) ────────────────────────────────────
  function fzPaintPicker() {
    var list = $('en-fz-picker-list'), box = $('en-fz-picker');
    if (!list || !box || box.hidden) return;
    var cands = (fz && fz.candidates) || [], cur = fz && fz.profile ? fz.profile.file : null;
    list.innerHTML = cands.map(function (c, i) {
      return '<button type="button" class="en-fz-picker__item' + (c.file === cur ? ' is-current' : '') + '" data-i="' + i + '">' +
        '<span class="en-fz-picker__name"></span><span class="en-fz-picker__cars"></span></button>';
    }).join('') || '<span class="en-fz-picker__empty">Aucun profil trouvé dans le dossier de l\'app Fanatec</span>';
    var btns = list.querySelectorAll('.en-fz-picker__item');
    for (var i = 0; i < btns.length; i++) {
      (function (btn, c) {
        btn.querySelector('.en-fz-picker__name').textContent = c.name;
        btn.querySelector('.en-fz-picker__cars').textContent = c.sharedCount + (c.sharedCount > 1 ? ' voitures' : ' voiture');
        btn.addEventListener('click', function () {
          if (fzWs && fzWs.readyState === 1) fzWs.send(JSON.stringify({ type: 'fanatec.profile.select', file: c.file }));
          $('en-fz-picker').hidden = true;
        });
      })(btns[i], cands[i]);
    }
  }

  function fzConnect() {
    if (fzWs && (fzWs.readyState === 0 || fzWs.readyState === 1)) return;
    var url = (location.protocol === 'https:' ? 'wss:' : 'ws:') + '//' + location.host +
      '/ws/fanatec?token=' + encodeURIComponent(window.AUTH_TOKEN || '');
    try { fzWs = new WebSocket(url); } catch (err) { fzWs = null; }
    if (!fzWs) { fzRetry = setTimeout(fzConnect, 2000); return; }
    fzWs.onmessage = function (ev) {
      var d;
      try { d = JSON.parse(ev.data); } catch (err) { return; }
      if (d && d.type === 'fanatec.state') setFanatecState(d);
      else if (d && d.type === 'fanatec.result') fzOnResult(d);
      else if (d && d.type === 'fanatec.saveResult') fzOnSave(d);
    };
    fzWs.onopen = function () { paintFanatec(); };
    fzWs.onclose = function () {
      // Serveur injoignable : on n'affiche plus de valeurs qui ne sont peut-être plus vraies.
      fzHoldStop();
      fzTarget = {};
      if (fz) { fz.base = { status: 'absent', name: fz.base && fz.base.name }; fz.values = null; fz.diffs = []; fz.writable = false; }
      paintFanatec();
      clearTimeout(fzRetry);
      fzRetry = setTimeout(fzConnect, 2000);
    };
  }

  function initFanatec() {
    var pick = $('en-fz-pick'), box = $('en-fz-picker'), close = $('en-fz-picker-close');
    if (pick && box) pick.addEventListener('click', function () { box.hidden = false; fzPaintPicker(); });
    if (close && box) close.addEventListener('click', function () { box.hidden = true; });
    setFanatecState({ base: { status: 'absent', name: 'Podium DD1' }, table: [], values: null, candidates: [] });
    fzBindControls();
    fzConnect();
  }

  // Fonctions de rendu appelées à chaque trame de télémétrie.
  var RENDERERS = [renderTop, renderBand, renderBottom,
                   renderLeds, renderTires, renderSectors, renderCenter, renderLapsFuel,
                   renderButtons, renderStandings, renderPulse];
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

  // ═══ TÉLÉMÉTRIE : WebSocket + état en direct / hors ligne ════════════════
  // « En direct » = des trames arrivent réellement. À la connexion, le serveur
  // renvoie la DERNIÈRE trame connue, qui peut dater de plusieurs heures : il
  // faut donc 2 trames reçues sur la connexion avant de passer en direct.
  var ws = null, retry = null, lastFrameAt = 0, framesOnSocket = 0, live = false;

  function setLive(on) {
    if (on === live) return;
    live = on;
    setClass(root, 'is-offline', !on);
    if (!on) render({});            // hors ligne : toutes les valeurs repassent à « -- »
  }
  function watchdog() {
    if (live && Date.now() - lastFrameAt > OFFLINE_AFTER_MS) setLive(false);
  }
  function onFrame(d) {
    framesOnSocket++;
    var prev = lastFrameAt;
    lastFrameAt = Date.now();
    if (!live) {
      if (framesOnSocket < 2 || lastFrameAt - prev > OFFLINE_AFTER_MS) return;
      setLive(true);
    }
    render(d);
  }
  function scheduleReconnect() {
    if (retry) return;
    retry = setTimeout(function () { retry = null; connect(); }, 2000);
  }
  function connect() {
    if (ws && (ws.readyState === 0 || ws.readyState === 1)) return;
    var url = (location.protocol === 'https:' ? 'wss:' : 'ws:') + '//' + location.host + '/ws/telemetry';
    try { ws = new WebSocket(url); } catch (err) { scheduleReconnect(); return; }
    framesOnSocket = 0;
    ws.onmessage = function (ev) {
      var d;
      try { d = JSON.parse(ev.data); } catch (err) { return; }
      onFrame(d);
    };
    ws.onclose = function () { setLive(false); scheduleReconnect(); };
    ws.onerror = function () { /* onclose suit */ };
  }

  // ═══ CYCLE DE VIE ════════════════════════════════════════════════════════

  /* Appelé par le <script> de web/tabs/endurance.html, une fois le fragment injecté. */
  function init() {
    root = document.getElementById('en-root');
    if (!root || initialized) return;
    initialized = true;
    cache = {};

    var tabs = root.querySelectorAll('.en-tab');
    for (var i = 0; i < tabs.length; i++) {
      (function (btn) {
        btn.addEventListener('click', function () { goPage(btn.getAttribute('data-page')); });
      })(tabs[i]);
    }
    bindSwipe($('en-center'));
    initFuelView();
    bindSwipe(root.querySelector('.en-band'));
    bindSwipe($('en-stand'));
    var back = $('en-back');
    if (back) back.addEventListener('click', function () {
      if (typeof exitAutomobileFullscreen === 'function') exitAutomobileFullscreen();
    });

    initMedia();
    initMixer();
    initButtons();
    initFanatec();
    if (typeof State !== 'undefined') {      // état déjà reçu avant le chargement de l'onglet
      if (State.mediaState && State.mediaState.type) renderMedia(State.mediaState);
      if (State.audioState) onAudioState(State.audioState);
    }

    render({});                     // état initial : tout à « -- »
    connect();
    setInterval(watchdog, 500);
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
    setPage: setPage, goPage: goPage, setFlag: setFlag, onServerMessage: onServerMessage,
    setFanatecState: setFanatecState,   // point d'entrée de l'état Fanatec (aussi utilisable en console)
    render: render                  // aussi utilisable en console pour tester une trame
  };
})();
