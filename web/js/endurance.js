/**
 * Cockpit OS — Dash « Le Mans Ultimate » de la Samsung : une page, deux emplacements à widgets (2026-12-12).
 *
 * Conception : docs/ipad/SPEC-widgets-samsung.md ; maquettes docs/ipad/maquette/widgets-2026-12/.
 * Le PC tient la sélection et le widget affiché de chaque côté (core/widgets.py, message widgets.state). Toucher un
 * emplacement demande le widget suivant ; maintenir montre le « coup d'œil » tant que le doigt reste. Les calculs, le
 * message, les situations (bloc gauche) et les bandeaux viennent du PC (core/engineer.py, champ `engineer` de chaque
 * trame) ; cette page ne fait qu'afficher. Une donnée absente s'affiche « -- ».
 * Chaque valeur a son élément, mis à jour seulement si elle change ; aucun HTML n'est reconstruit à la réception d'une trame.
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
  var SVGNS = 'http://www.w3.org/2000/svg';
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

  // ═══ SÉANCE ═════════════════════════════════════════════════════════════
  // La séance du jeu donne le nom dans l'en-tête et les colonnes du classement ; elle ne change plus de page.
  var KIND_TITLE = { race: 'Course', qualifying: 'Qualif', practice: 'Essais' };
  function sessionKind(s) {
    var t = String((s && s.type) || '').toLowerCase();
    if (t.indexOf('race') !== -1) return 'race';
    if (t.indexOf('qualif') !== -1) return 'qualifying';
    if (t.indexOf('practice') !== -1 || t.indexOf('warm') !== -1) return 'practice';
    return '';
  }
  function eng(d) { return d.engineer || {}; }
  function vals(d) { return eng(d).values || {}; }
  function kindOf(d) { return (KIND_TITLE[eng(d).session] ? eng(d).session : '') || sessionKind(d.session) || 'race'; }
  function comma(v, n) { return v.toFixed(n).replace('.', ','); }
  function signed(v, n) { return (v > 0.00001 ? '+' : (v < -0.00001 ? '−' : '')) + comma(Math.abs(v), n); }
  function hmsShort(sec) {
    var s = Math.max(0, Math.floor(sec));
    return Math.floor(s / 3600) + ':' + pad(Math.floor(s / 60) % 60) + ':' + pad(s % 60);
  }
  function shortLap(sec) { return isNum(sec) && sec > 0 ? lapTime(sec).slice(0, -2) : '--'; }
  function setHidden(el, hidden) { if (el && el.hidden !== hidden) el.hidden = hidden; }
  function setAttr(el, k, v) { v = String(v); if (el && el.getAttribute(k) !== v) el.setAttribute(k, v); }
  function setCls(el, cls) { if (el && el.getAttribute('class') !== cls) el.setAttribute('class', cls); }
  function hasVE(d) { var f = d.fuel || {}; return isNum(f.ersPercent) && f.ersPercent > 0; }

  // ── En-tête : séance, temps restant, tour ──
  function renderHeader(d) {
    var s = d.session || {}, kind = kindOf(d), race = kind === 'race';
    setAttr(root, 'data-page', kind);
    setText('en-stype', KIND_TITLE[kind]);
    setText('en-s-tl', isNum(s.timeLeftSeconds) ? hmsShort(s.timeLeftSeconds) : '--:--');
    var lap = isNum(s.lap) ? (race ? s.lap : Math.max(0, s.lap - 1)) : null;
    setText('en-s-lapn', lap !== null ? String(lap) : '--');
    setText('en-s-laps', race && isNum(s.totalLaps) && s.totalLaps > 0 ? '/' + s.totalLaps : '');
    setText('en-s-lapl', race ? 'tour' : 'tours');
  }

  // ── Message de l'ingénieur (titre seul) ou bandeau d'alerte ──
  function renderEngineer(d) {
    var e = eng(d), m = e.message || null, b = e.banner || null;
    setAttr($('en-eng'), 'data-level', m ? m.level : 'none');
    setText('en-eng-title', m ? m.title : '--');
    var kind = b && b.kind ? String(b.kind) : '', al = $('en-alert');
    if ((root.getAttribute('data-alert') || '') !== kind) { if (kind) root.setAttribute('data-alert', kind); else root.removeAttribute('data-alert'); }
    setHidden(al, !kind);
    setAttr(al, 'data-kind', kind);
    var parts = kind ? String(b.text || '').split(' · ') : [''];
    setText('en-alert-t', String(parts[0] || '').toUpperCase());
    setText('en-alert-s', parts.slice(1).join(' · '));
  }

  // ── Widget Chrono : meilleur, dernier, idéal, delta en direct, secteurs ──
  function renderChrono(d) {
    var s = d.session || {}, mine = eng(d).lastSectors || [], bests = eng(d).bestSectors || [], v = vals(d), i;
    setText('en-best', lapTime(s.bestLapTimeSeconds));
    setText('en-last', isNum(s.lastLapTimeSeconds) && s.lastLapTimeSeconds > 0 ? lapTime(s.lastLapTimeSeconds) : '--');
    setText('en-ideal', isNum(v.idealLap) ? lapTime(v.idealLap) : '--');
    // Delta en direct, barre depuis le centre (pleine échelle ±1 s) ; gris si le tour ne compte pas
    var lv = eng(d).live, dl = lv && isNum(lv.delta) ? lv.delta : null, half = dl === null ? 0 : Math.min(Math.abs(dl), 1) * 50;
    setText('en-delta-v', dl === null ? '--' : signed(dl, 2));
    setCls($('en-delta'), 'en-delta' + (dl === null ? '' : (!lv.valid ? ' is-off' : (dl < 0 ? ' is-fast' : ' is-slow'))));
    var bi = $('en-delta-i'), left = (dl !== null && dl < 0 ? 50 - half : 50) + '%';
    if (bi && bi._enL !== left) { bi._enL = left; bi.style.left = left; }
    setWidth('en-delta-i', Math.round(half * 10) / 10);
    // Secteurs (2026-12-13) : le PC donne ceux du tour en cours dès qu'ils finissent, les garde 5 s après la ligne
    var secs = eng(d).sectors || [], KIND = { violet: ' is-violet', green: ' is-fast', yellow: ' is-slow', off: ' is-off' };
    for (i = 0; i < 3; i++) {
      var sec = secs[i] || {};
      setText('en-sec' + (i + 1) + '-v', isNum(sec.gap) ? signed(sec.gap, 3) : '--');
      setCls($('en-sec' + (i + 1)), 'en-sec' + (KIND[sec.cls] || ''));
    }
  }

  // ── Cinq derniers tours : une colonne par tour, haute comme le temps perdu sur votre meilleur ──
  var paceKey = '';
  function renderPace(d) {
    var box = $('en-pace'), laps = (eng(d).stintLaps || []).slice(-5), best = (d.session || {}).bestLapTimeSeconds, i;
    if (!box) return;
    var key = JSON.stringify([laps, best]);
    if (key === paceKey) return;
    paceKey = key;
    box.textContent = '';
    if (!laps.length) {
      var none = document.createElement('p');
      none.className = 'en-lab';
      none.textContent = 'pas encore de tour chronométré';
      box.appendChild(none);
      return;
    }
    var times = laps.map(function (x) { return x[1]; }), ref = isNum(best) && best > 0 ? best : Math.min.apply(null, times);
    var lost = times.map(function (t) { return Math.max(t - ref, 0); }), worst = Math.max(Math.max.apply(null, lost), 0.3);
    for (i = 0; i < laps.length; i++) {
      var col = document.createElement('div'), value = document.createElement('b'), bar = document.createElement('i'), name = document.createElement('small');
      var record = lost[i] <= 0.0005;
      col.className = ((record ? 'best' : '') + (i === laps.length - 1 ? ' last' : '')).replace(/^ /, '');
      value.textContent = record ? 'record' : signed(lost[i], 3);
      bar.style.height = Math.round(6 + 94 * lost[i] / worst) + '%';
      name.textContent = 'T' + laps[i][0];
      var well = document.createElement('span');
      well.appendChild(bar);
      col.appendChild(value); col.appendChild(well); col.appendChild(name);
      box.appendChild(col);
    }
  }

  // ── Stratégie : prochain arrêt et barre des relais jusqu'à l'arrivée (plan calculé par le PC) ──
  var stratKey = '';
  function fillSpans(box, items) {
    box.textContent = '';
    items.forEach(function (it, i) {
      var sp = document.createElement('span');
      sp.textContent = it.text;
      sp.style.left = Math.min(Math.max(it.at, 8), 92) + '%';
      if (i === 0) sp.className = 'is-amber';
      box.appendChild(sp);
    });
  }
  function renderStrategy(d, v, ve) {
    // le niveau à atteindre comme au menu des stands (énergie virtuelle), sinon les litres à ajouter
    var amount = function (p) { return ve && isNum(p.ve) ? Math.round(p.ve) + ' %' : (isNum(p.liters) ? '+' + Math.round(p.liters) + ' L' : '--'); };
    var plan = v.plan && typeof v.plan.length === 'number' ? v.plan : null;
    var lap = (d.session || {}).lap, finish = v.finishLap, next = plan && plan.length ? plan[0] : null;
    setHidden($('en-nrg-finc'), !next);
    setCls($('en-nrg-finc'), 'en-next' + (next ? ' is-amber' : ''));
    var away = next && isNum(lap) ? next.lap - lap : null;
    setText('en-nrg-in', next ? 'Prochain arrêt' + (away === null ? '' : (away <= 0 ? ', ce tour-ci' : ', dans ' + away + (away > 1 ? ' tours' : ' tour'))) : '--');
    setText('en-nrg-when', next ? 'Fin du tour ' + next.lap : '--');
    setText('en-nrg-finl', next && !(ve && isNum(next.ve)) ? 'remettre' : 'remplir à');
    setText('en-nrg-fin', next ? amount(next) : '--');
    setText('en-nrg-strat', !plan ? 'Stratégie : en cours de mesure' : (plan.length ? 'Stratégie : ' + plan.length + (plan.length > 1 ? ' arrêts' : ' arrêt') : 'Stratégie : sans arrêt'));

    var shown = plan ? plan.slice(0, 3) : [], rest = plan ? plan.length - shown.length : 0;
    var key = JSON.stringify([plan === null, shown, rest, lap, finish, ve]);
    if (key === stratKey) return;
    stratKey = key;
    var bar = $('en-nrg-bar'), sizes = [], from = isNum(lap) ? lap : null, i;
    bar.textContent = '';
    if (plan) {
      for (i = 0; i < shown.length; i++) { sizes.push(from === null ? 1 : shown[i].lap - from + (i ? 0 : 1)); from = shown[i].lap; }
      // dernier relais jusqu'à l'arrivée ; au-delà de trois arrêts, un tronçon estompé pour la suite
      sizes.push(rest ? Math.max.apply(null, sizes) / 2 : (from !== null && isNum(finish) ? finish - from : (sizes.length ? sizes[sizes.length - 1] : 1)));
    }
    var total = 0, run = 0, cuts = [], fills = [];
    sizes = sizes.map(function (n) { return Math.max(n, 0.6); });
    sizes.forEach(function (n) { total += n; });
    sizes.forEach(function (n, k) {
      var seg = document.createElement('i');
      seg.style.flexGrow = n;
      seg.className = k === 0 ? 'now' : (rest && k === sizes.length - 1 ? 'more' : '');
      bar.appendChild(seg);
      run += n;
      if (k < shown.length) { cuts.push({ at: 100 * run / total, text: 'Tour ' + shown[k].lap }); fills.push({ at: 100 * run / total, text: amount(shown[k]) }); }
    });
    fillSpans($('en-nrg-cuts'), cuts);
    fillSpans($('en-nrg-fills'), fills);
    var end = plan && isNum(finish) ? 'arrivée : tour ' + finish : '';
    if (rest) end = 'puis ' + rest + (rest > 1 ? ' autres arrêts' : ' autre arrêt') + (end ? ' · ' + end : '');
    setText('en-nrg-end', end);
  }

  // ── Widget Énergie : ce qu'il reste à bord, la consommation, ce qu'il faut pour finir ──
  function renderEnergy(d) {
    var v = vals(d), f = d.fuel || {}, ve = hasVE(d), auto = isNum(v.autonomyLaps) ? v.autonomyLaps : null;
    setText('en-nrg-laps', auto !== null ? comma(auto, 1) : '--');
    setText('en-nrg-unit', 'tours' + (auto !== null && isNum(v.paceSeconds) ? ' · ' + Math.round(auto * v.paceSeconds / 60) + ' min' : ''));
    setHidden($('en-nrg-vec'), !ve);
    setHidden($('en-nrg-uvec'), !ve);
    setText('en-nrg-ve', ve ? String(Math.round(f.ersPercent)) : '--');
    setText('en-nrg-l', isNum(f.liters) ? comma(f.liters, 1) : '--');
    setText('en-nrg-uve', isNum(v.vePerLap) ? comma(v.vePerLap, 1) : '--');
    setText('en-nrg-ul', isNum(v.fuelPerLap) ? comma(v.fuelPerLap, 2) : '--');
    renderStrategy(d, v, ve);
    var eco = isNum(v.saveTarget) && isNum(v.saveRate), litres = v.saveUnit === 'L';
    setHidden($('en-nrg-ecoc'), !eco);
    setText('en-nrg-eco', eco ? comma(v.saveRate, 2) : '--');
    setText('en-nrg-eco-u', eco ? (litres ? 'L' : '% de VE') + ' par tour à viser (−' + comma(v.saveTarget, litres ? 2 : 1) + ')' : '');
  }

  function svgEl(svg, tag, attrs) {
    var e = document.createElementNS(SVGNS, tag), k;
    for (k in attrs) e.setAttribute(k, attrs[k]);
    svg.appendChild(e);
    return e;
  }

  // ── Situations du bloc gauche : Rentrez ce tour, Dégâts critiques, Pluie (calculées par l'ingénieur) ──
  function cellText(id, text, cls) {
    setText(id, text === null || text === undefined || text === '' ? '--' : String(text));
    setCls($(id), 'en-v' + (cls ? ' ' + cls : ''));
  }
  function renderSituation(d) {
    var sit = eng(d).situation || null, kind = sit && sit.kind ? String(sit.kind) : '', i;
    setAttr($('en-left'), 'data-sit', kind);
    if (kind === 'pit') {
      cellText('en-pit-auto', isNum(sit.autonomyLaps) ? comma(sit.autonomyLaps, 1) : null);
      cellText('en-pit-menu', sit.menu ? String(sit.menu).replace(' · ', '\n') : null);      // le niveau, puis les tours, sur deux lignes
      cellText('en-pit-need', sit.need, sit.needOver ? 'is-amber' : '');
      cellText('en-pit-tyres', sit.tyres, sit.tyresOver ? 'is-amber' : '');      // phase 3 : pneus usés non prévus au menu
      cellText('en-pit-time', isNum(sit.pitSeconds) ? '≈ ' + Math.round(sit.pitSeconds) + ' s' : null);
    } else if (kind === 'start') {                  // phase 6 : tour de formation puis feux
      var lightsOn = sit.phase === 'lights';
      setText('en-sd-title', lightsOn ? 'DÉPART' : 'TOUR DE FORMATION');
      cellText('en-sd-pos', isNum(sit.position) ? 'P' + sit.position + (isNum(sit.total) ? ' / ' + sit.total : '') : null);
      cellText('en-sd-tyres', isNum(sit.tyres) ? Math.round(sit.tyres) + ' °C' : null, sit.tyresCold ? 'is-amber' : '');
      cellText('en-sd-brakes', isNum(sit.brakes) ? Math.round(sit.brakes) + ' °C' : null, sit.brakesCold ? 'is-amber' : '');
      setText('en-sd-note', sit.pitLane ? 'Limiteur dans la voie des stands' : '');
      var lamps = $('en-sd-lights'), n = isNum(sit.redLights) ? sit.redLights : 5, lit = isNum(sit.lights) ? sit.lights : 0;
      setHidden(lamps, !lightsOn);
      for (i = 0; i < lamps.children.length; i++) {
        setHidden(lamps.children[i], i >= n);
        setClass(lamps.children[i], 'is-on', i < lit);
      }
    } else if (kind === 'stint') {                  // phase 5 : bilan du relais qui vient de finir
      setText('en-st-title', 'RELAIS ' + (isNum(sit.stint) ? sit.stint + ' ' : '') + 'TERMINÉ');
      cellText('en-st-laps', isNum(sit.laps) ? String(sit.laps) : null);
      cellText('en-st-avg', isNum(sit.average) ? lapTime(sit.average) : null);
      cellText('en-st-best', isNum(sit.best) ? lapTime(sit.best) : null, 'is-violet');
      cellText('en-st-use', isNum(sit.perLap) ? comma(sit.perLap, sit.unit === '%' ? 1 : 2) + ' ' + (sit.unit === '%' ? '%' : 'L') : null);
      var vs = isNum(sit.vsPrevious) && isNum(sit.stint) ? signed(sit.vsPrevious, 2) + ' s par tour contre le relais ' + (sit.stint - 1) : '';
      setText('en-st-vs', vs);
      setCls($('en-st-vs'), 'en-st-vs' + (vs ? (sit.vsPrevious < 0 ? ' is-green' : ' is-amber') : ''));
    } else if (kind === 'damage') {
      var parts = sit.parts || {}, names = ['aero', 'FL', 'FR', 'RL', 'RR'], rows = $('en-dlist').children, items = sit.items || [];
      for (i = 0; i < names.length; i++) setCls($('en-dp-' + names[i]), 'en-part' + (parts[names[i]] ? ' is-' + parts[names[i]] : ''));
      for (i = 0; i < 5; i++) {
        var it = items[i], r = rows[i];
        setHidden(r, !it);
        if (!it) continue;
        if (r.children[0].textContent !== it[0]) r.children[0].textContent = it[0];
        if (r.children[1].textContent !== it[1]) r.children[1].textContent = it[1];
        setCls(r.children[1], /crev|perdue/.test(it[1]) ? 'is-red' : 'is-amber');
      }
      setText('en-dmg-time', isNum(sit.repairSeconds) ? '≈ ' + Math.round(sit.repairSeconds) + ' s' : '--');
      setText('en-dmg-rep', sit.repair ? 'réparer : ' + sit.repair : '--');
    } else if (kind === 'rain') {
      var w = d.weather || {}, s = d.session || {}, nodes = sit.nodes || [], bars = $('en-forecast').children, t = (d.tires || {}).fl || {};
      setText('en-rain-t', String(sit.title || 'Pluie').toUpperCase());
      var minutes = w.sessionMinutes, el = isNum(minutes) && isNum(s.timeLeftSeconds) ? minutes * 60 - s.timeLeftSeconds : null;
      for (i = 0; i < 5; i++) {
        var p = nodes[i], b = bars[i], label = '--';
        if (el !== null) {
          var dt = minutes * 60 * i / 4 - el;
          label = i === 4 ? 'arrivée' : (dt <= 0 ? 'passé' : '+' + Math.max(1, Math.round(dt / 60)) + ' min');
        }
        if (b.children[0].textContent !== (isNum(p) ? Math.round(p) + ' %' : '--')) b.children[0].textContent = isNum(p) ? Math.round(p) + ' %' : '--';
        var h = (isNum(p) ? Math.max(3, Math.min(100, p)) * 0.7 : 0).toFixed(0) + '%';
        if (b.children[1]._h !== h) { b.children[1]._h = h; b.children[1].style.height = h; }
        setCls(b.children[1], isNum(p) && p >= 30 ? 'is-rain' : '');
        if (b.children[2].textContent !== label) b.children[2].textContent = label;
      }
      setText('en-rain-wet', isNum(w.trackWetness) ? 'piste mouillée ' + Math.round(w.trackWetness) + ' %' : '');
      cellText('en-rain-track', isNum(w.trackWetness) ? Math.round(w.trackWetness) + ' %' : null);
      cellText('en-rain-tyres', t.compound);
    }
  }
  // ═══ EMPLACEMENTS ═══════════════════════════════════════════════════════
  var SIDES = ['left', 'right'], HOLD_MS = 500;
  var widgets = null, panels = {}, quickSide = null, press = null;
  var DEFAULT_SHOWN = { left: 'chrono', right: 'classement' };
  function otherSide(side) { return side === 'left' ? 'right' : 'left'; }
  function sideState(side) { return (widgets && widgets.sides && widgets.sides[side]) || { active: [], quick: null, shown: DEFAULT_SHOWN[side] }; }
  /* Le widget à montrer : celui du PC, ou le « coup d'œil » pendant qu'on maintient (s'il n'est pas déjà de l'autre côté). */
  function shownOf(side) {
    var s = sideState(side);
    if (quickSide === side && s.quick && panels[s.quick] && s.quick !== sideState(otherSide(side)).shown) return s.quick;
    return s.shown;
  }
  function paintDots(side, shown) {
    var host = $('en-dots-' + side), list = sideState(side).active || [], key = list.join(',') + '|' + shown, i;
    if (!host || host._enKey === key) return;
    host._enKey = key;
    while (host.firstChild) host.removeChild(host.firstChild);
    if (list.length < 2) return;
    for (i = 0; i < list.length; i++) {
      var dot = document.createElement('i');
      if (list[i] === shown) dot.className = 'is-on';
      host.appendChild(dot);
    }
  }
  /* Déplace les panneaux : d'abord ranger ceux qui partent, puis poser ceux qui arrivent. */
  function place() {
    var pool = $('en-pool'), want = {}, name, i;
    if (!pool) return;
    for (i = 0; i < SIDES.length; i++) want[shownOf(SIDES[i])] = SIDES[i];
    for (name in panels) if (!want[name] && panels[name].parentNode !== pool) pool.appendChild(panels[name]);
    for (name in panels) {
      if (!want[name]) continue;
      var host = $('en-host-' + want[name]);
      if (panels[name].parentNode !== host) host.appendChild(panels[name]);
    }
    for (i = 0; i < SIDES.length; i++) paintDots(SIDES[i], shownOf(SIDES[i]));
  }
  function refresh() { place(); render(lastData); }

  // Toucher : widget suivant. Maintenir : coup d'œil. Une situation affichée à gauche ne se fait pas défiler.
  function pressStart(side, e) {
    if (press || (side === 'left' && $('en-left').getAttribute('data-sit'))) return;
    press = { side: side, id: e.pointerId, held: false, timer: setTimeout(function () {
      press.held = true;
      quickSide = side;
      refresh();
    }, HOLD_MS) };
  }
  function pressEnd(e, cancelled) {
    if (!press || e.pointerId !== press.id) return;
    var done = press;
    press = null;
    clearTimeout(done.timer);
    if (done.held) { quickSide = null; refresh(); }
    else if (!cancelled && typeof send === 'function') send({ type: 'widgets.next', side: done.side });
  }
  function bindSlots() {
    SIDES.forEach(function (side) {
      var slot = $('en-' + side);
      if (!slot) return;
      slot.addEventListener('pointerdown', function (e) {
        if (slot.setPointerCapture) { try { slot.setPointerCapture(e.pointerId); } catch (err) { /* déjà relâché */ } }
        pressStart(side, e);
      });
      slot.addEventListener('contextmenu', function (e) { e.preventDefault(); });   // appui long sur la tablette
    });
    // sur la fenêtre : le panneau touché peut avoir été déplacé entre-temps
    window.addEventListener('pointerup', function (e) { pressEnd(e, false); });
    window.addEventListener('pointercancel', function (e) { pressEnd(e, true); });
  }

  // ═══ CLASSEMENT DE LA CATÉGORIE ═════════════════════════════════════════
  // Le 1er, « ··· », puis vous ±2 (lignes contiguës quand elles se touchent). Course : écart à la voiture de devant et
  // dernier tour face au vôtre ; qualif / essais : meilleur tour (le 1er en violet) et écart face à vous.
  var STD_ROWS = 6, stdEls = null;
  var STD_COLOR = { HY: '#ed2630', P2: '#3d8bff', GT3: '#f4f4f2', P3: '#b061ff', GTE: '#2fd27a' };
  function stdBuild() {
    var host = $('en-std-rows');
    if (!host) return null;
    var rows = [], sep = document.createElement('div'), i;
    sep.className = 'en-rsep is-empty'; sep.textContent = '···';
    for (i = 0; i < STD_ROWS; i++) {
      var r = document.createElement('div');
      r.className = 'en-r is-empty';
      r.innerHTML = '<span></span><i></i><b></b><span></span><span></span>';
      host.appendChild(r);
      if (i === 0) host.appendChild(sep);
      rows.push(r);
    }
    return { rows: rows, sep: sep };
  }
  /* Écart face à moi : positif (rouge) = je suis plus lent que ce pilote. */
  function versus(mine, theirs, digits) {
    if (!isNum(mine) || mine <= 0 || !isNum(theirs) || theirs <= 0) return ['—', ''];
    var delta = mine - theirs;
    return [signed(delta, digits), delta > 0.0005 ? 'is-red' : (delta < -0.0005 ? 'is-green' : '')];
  }
  function lapsWord(n) { return '+' + n + (n > 1 ? ' tours' : ' tour'); }
  /* Écart de `e` à `ahead` (voiture de devant dans la catégorie), en secondes ou en tours. */
  function gapTo(e, ahead, forming) {     // forming : tour de formation, les écarts ne veulent rien dire
    // tours parcourus si connus : les retards sur le leader, tronqués un à un, donnent un faux « +1 tour »
    var lb = isNum(e.lapsDriven) && isNum(ahead.lapsDriven) ? Math.max(0, Math.floor(ahead.lapsDriven - e.lapsDriven))
      : (e.lapsBehindLeader || 0) - (ahead.lapsBehindLeader || 0);
    if (lb <= 0 && forming) return { text: '—', sec: null };
    if (lb > 0) return { text: lapsWord(lb), sec: null };
    if (ahead.position === e.position - 1 && isNum(e.gapNext)) return { text: signed(e.gapNext, 1), sec: e.gapNext };
    var base = isNum(ahead.gapLeader) ? ahead.gapLeader : (ahead.position === 1 ? 0 : null);
    if (isNum(e.gapLeader) && base !== null && e.gapLeader - base > -1) return { text: signed(e.gapLeader - base, 1), sec: e.gapLeader - base };
    return { text: '--', sec: null };
  }
  function renderStd(d, kind) {
    if (!stdEls) stdEls = stdBuild();
    if (!stdEls) return;
    var all = (d.standings || []).slice().sort(byPosition), s = d.session || {}, me = null, i, race = kind === 'race';
    var sit = eng(d).situation, forming = !!(sit && sit.phase === 'formation');
    for (i = 0; i < all.length; i++) if (all[i] && all[i].isPlayer) { me = all[i]; break; }
    var cat = me ? catOf(me.vehicleClass) : '', list = [];
    for (i = 0; i < all.length; i++) if (!me || catOf(all[i].vehicleClass) === cat) list.push(all[i]);
    var mi = me ? list.indexOf(me) : -1;
    // repli sans classement : la position générale donnée par le jeu
    var pos = isNum(s.positionInClass) && s.positionInClass > 0 ? s.positionInClass : (mi >= 0 ? mi + 1 : (isNum(s.position) && s.position > 0 ? s.position : null));
    var total = isNum(s.totalInClass) && s.totalInClass > 0 ? s.totalInClass : (list.length || (isNum(s.totalCars) && s.totalCars > 0 ? s.totalCars : 0));
    setText('en-s-posn', pos ? 'P' + pos : '--');
    var sub = total ? '/' + total : '';
    if (race && mi === 0) sub += ' · en tête';
    else if (race && mi > 0) { var g = gapTo(me, list[0], forming); if (g.text !== '--' && g.text !== '—') sub += ' · ' + g.text + (g.sec !== null ? ' s' : '') + ' du leader'; }
    setText('en-s-total', sub);
    setText('en-std-h1', race ? 'Écart' : 'Meilleur tour');
    setText('en-std-h2', race ? 'Dernier tour' : 'Face à vous');
    var shown = [];
    if (list.length) {
      var c = Math.max(mi, 0), a = Math.max(1, c - 2), b = Math.min(list.length, a + STD_ROWS - 1);
      a = Math.max(1, b - (STD_ROWS - 1));
      shown.push(0);
      for (i = a; i < b; i++) shown.push(i);
      stdEls.sep.classList.toggle('is-empty', a <= 1);
    } else stdEls.sep.classList.add('is-empty');
    for (var k = 0; k < STD_ROWS; k++) {
      var r = stdEls.rows[k], idx = shown[k];
      if (idx === undefined) { r.classList.add('is-empty'); continue; }
      var e = list[idx], cells, cols;
      if (race) {
        var gap = idx === 0 ? { text: '—', sec: null } : gapTo(e, list[idx - 1], forming);
        var last = e.isPlayer ? [shortLap(e.lastLapTime), ''] : (e.inPits ? ['STAND', ''] : versus(me && me.lastLapTime, e.lastLapTime, 1));
        cols = [[gap.text, idx === mi + 1 && mi >= 0 && gap.sec !== null && gap.sec < 1 ? 'is-amber' : ''], last];
      } else {
        var bt = isNum(e.bestLapTime) && e.bestLapTime > 0;
        cols = [[bt ? lapTime(e.bestLapTime) : '--', idx === 0 && bt ? 'is-violet' : ''], e.isPlayer ? ['', ''] : versus(me && me.bestLapTime, e.bestLapTime, 3)];
      }
      cells = r.children;
      r.classList.remove('is-empty');
      r.classList.toggle('is-me', !!e.isPlayer);
      if (cells[0].textContent !== String(idx + 1)) cells[0].textContent = String(idx + 1);          // place dans la catégorie
      var col = STD_COLOR[catOf(e.vehicleClass)] || '#55554f';
      if (cells[1]._bg !== col) { cells[1]._bg = col; cells[1].style.background = col; }
      var name = e.name || e.teamName || '--';
      if (cells[2].textContent !== name) cells[2].textContent = name;
      for (var j = 0; j < 2; j++) {
        if (cells[3 + j].textContent !== cols[j][0]) cells[3 + j].textContent = cols[j][0];
        if (cells[3 + j].className !== cols[j][1]) cells[3 + j].className = cols[j][1];
      }
    }
  }
  function renderClassement(d) { renderStd(d, kindOf(d)); }

  // ── Widget Devant / derrière : la voiture de la catégorie juste devant et juste derrière (calculé par l'ingénieur) ──
  function renderDuel(d) {
    var du = eng(d).duel || null;
    [['a', 'ahead', 'Devant'], ['b', 'behind', 'Derrière']].forEach(function (side) {
      var k = 'en-du-' + side[0] + '-', o = du ? du[side[1]] : null, v = '--', u = '', sub = '', cls = '', tint = '';
      if (du && !o && du.pos) sub = side[1] === 'ahead' ? 'vous êtes en tête de la catégorie' : 'personne derrière vous';
      else if (o && du.mode === 'best') {
        if (isNum(o.diff)) { v = signed(o.diff, 3); u = 's'; tint = side[1] === 'ahead' ? ' is-red' : ' is-green'; }
        if (isNum(o.best)) sub = 'son meilleur tour : ' + lapTime(o.best);
      } else if (o) {
        if (o.laps > 0) { v = '+' + o.laps; u = o.laps > 1 ? 'tours' : 'tour'; }
        else if (isNum(o.gap)) { v = comma(Math.max(o.gap, 0), 3); u = 's'; }
        if (o.inPits) sub = 'au stand';
        else if (isNum(o.closing)) {
          var x = comma(Math.abs(o.closing), 3) + ' s par tour', closes = o.closing > 0;
          if (Math.abs(o.closing) < 0.05) sub = 'écart stable';
          else if (side[1] === 'ahead') { sub = (closes ? 'vous reprenez ' + x : 'il s\'éloigne de ' + x); cls = closes ? 'is-green' : 'is-red'; }
          else { sub = (closes ? 'il reprend ' + x : 'vous le distancez de ' + x); cls = closes ? 'is-red' : 'is-green'; }
        }
      }
      setText(k + 't', o ? side[2] + ' · P' + o.pos + ' ' + o.name : side[2]);
      setText(k + 'v', v);
      setCls($(k + 'v'), 'en-v' + tint);
      setText(k + 'u', u);
      setText(k + 's', sub);
      setCls($(k + 's'), 'en-du-s' + (cls ? ' ' + cls : ''));
    });
  }

  // ── Widget Météo : pluie à venir, cinq prévisions, piste et air ──
  function renderWeather(d) {
    var w = d.weather || {}, s = d.session || {}, rain = eng(d).rain || null, bars = $('en-mt-bars').children, i;
    var hero = '--', sub = '';
    if (isNum(w.rainIntensity) && w.rainIntensity > 0) { hero = 'Pluie'; sub = 'en cours'; }
    else if (rain && isNum(rain.seconds)) { hero = 'Pluie'; sub = 'dans ≈ ' + Math.max(1, Math.round(rain.seconds / 60)) + ' min'; }
    else if (isNum(w.trackWetness) && w.trackWetness >= 5) { hero = 'Humide'; sub = 'pas de pluie annoncée'; }
    else if (isNum(w.trackWetness) || isNum(w.n0Rain)) { hero = 'Sec'; sub = 'pas de pluie annoncée'; }
    setText('en-mt-hero', hero);
    setText('en-mt-sub', sub);
    var minutes = w.sessionMinutes, gone = isNum(minutes) && minutes > 0 && isNum(s.timeLeftSeconds) ? minutes * 60 - s.timeLeftSeconds : null;
    for (i = 0; i < 5; i++) {
      var p = w['n' + i + 'Rain'], b = bars[i], label = '', pct = isNum(p) ? Math.round(p) + ' %' : '--';
      if (gone !== null) {
        var dt = minutes * 60 * i / 4 - gone;
        label = i === 4 ? 'fin' : (dt < -30 ? 'passé' : (dt < 30 ? 'maintenant' : '+' + Math.max(1, Math.round(dt / 60)) + ' min'));
      }
      if (b.children[0].textContent !== pct) b.children[0].textContent = pct;
      var h = (isNum(p) ? Math.max(4, Math.min(100, p)) * 2.2 : 0).toFixed(0) + 'px';
      if (b.children[1]._h !== h) { b.children[1]._h = h; b.children[1].style.height = h; }
      if (b.children[2].textContent !== label) b.children[2].textContent = label;
    }
    setText('en-mt-track', isNum(s.trackTemp) ? String(Math.round(s.trackTemp)) : '--');
    setText('en-mt-air', isNum(s.airTemp) ? String(Math.round(s.airTemp)) : '--');
    setText('en-mt-wet', isNum(w.trackWetness) ? String(Math.round(w.trackWetness)) : '--');
    setText('en-mt-hour', s.timeOfDay ? String(s.timeOfDay) : '--');
  }

  // ── Widget Voiture : dégâts sur le schéma et points de pénalité ──
  var CORNERS = [['FL', 'AVG'], ['FR', 'AVD'], ['RL', 'ARG'], ['RR', 'ARD']];
  var DAMAGE_MIN = 0.02;                                  // même seuil que l'ingénieur
  function renderCar(d) {
    var dmg = d.damage || null, red = [], amber = [], body = false, i;
    for (i = 0; i < CORNERS.length; i++) {
      var code = CORNERS[i][0], fr = CORNERS[i][1], state = '';
      if (dmg) {
        var susp = dmg['susp' + code];
        if (dmg['wheelOff' + code]) { red.push('Roue ' + fr + ' perdue'); state = 'is-bad'; }
        else if (dmg['flat' + code]) { red.push('Pneu ' + fr + ' crevé'); state = 'is-bad'; }
        if (isNum(susp) && susp >= DAMAGE_MIN) { amber.push('Suspension ' + fr + ' ' + Math.round(susp * 100) + ' %'); state = state || 'is-hit'; }
      }
      setCls($('en-car-' + code), 'en-car-part' + (state ? ' ' + state : ''));
    }
    if (dmg && isNum(dmg.aero) && dmg.aero >= DAMAGE_MIN) { amber.unshift('Carrosserie (aéro) ' + Math.round(dmg.aero * 100) + ' %'); body = true; }
    if (dmg && dmg.partDetached) { amber.push('Pièce arrachée'); body = true; }
    setCls($('en-car-body'), 'en-car-part' + (body ? ' is-hit' : ''));       // le jeu ne dit pas où : toute la carrosserie
    var lines = red.map(function (t) { return [t, 'is-red']; }).concat(amber.map(function (t) { return [t, 'is-amber']; }));
    if (!lines.length) lines = [[dmg ? 'Aucun dégât' : '--', '']];
    if (lines.length > 6) lines = lines.slice(0, 5).concat([['+' + (lines.length - 5) + ' autres dégâts', 'is-amber']]);
    var rows = $('en-car-list').children;
    for (i = 0; i < rows.length; i++) {
      setHidden(rows[i], !lines[i]);
      if (!lines[i]) continue;
      if (rows[i].textContent !== lines[i][0]) rows[i].textContent = lines[i][0];
      setCls(rows[i], lines[i][1]);
    }
    var v = vals(d), pts = v.trackLimitPoints, max = v.trackLimitAllowed;
    setText('en-car-pts', isNum(pts) ? trimmed(pts, 2).replace('.', ',') : '--');
    setText('en-car-max', isNum(max) && max > 0 ? 'sur ' + trimmed(max, 2).replace('.', ',') : '');
  }

  // ═══ CARTE DU CIRCUIT ═══════════════════════════════════════════════════
  // Le tracé est enregistré par le PC (core/track_map.py, /api/track-map) : points [x, z], l'indice = position sur la piste.
  // Les voitures viennent de trackMap.opp* (positions 0-1) ; leur place et leur catégorie, du classement (même nom).
  var MAP_COLOR = { HY: '#ed2630', P2: '#b061ff', P3: '#ffb020', GT3: '#3d8bff', GTE: '#2fd27a' };
  var MAP_RETRY_MS = 5000;
  var map = { name: '', points: null, asked: 0, busy: false, drawn: '', xy: null }, mapCars = {};

  function askTrack(name) {
    if (map.busy || Date.now() - map.asked < MAP_RETRY_MS || !window.fetch) return;
    map.busy = true;
    map.asked = Date.now();
    fetch('/api/track-map?token=' + encodeURIComponent(window.AUTH_TOKEN || '') + '&track=' + encodeURIComponent(name))
      .then(function (r) { return r.json(); })
      .then(function (answer) {
        map.busy = false;
        if (name !== map.name || !answer || answer.status !== 'ready' || !answer.points || answer.points.length < 10) return;
        map.points = answer.points;
        render(lastData);
      })
      .catch(function () { map.busy = false; });
  }
  /* Tracé et ligne de départ, à la taille de la case ; refait seulement si le circuit ou la taille changent. */
  function drawTrack(svg) {
    var W = svg.clientWidth || 832, H = svg.clientHeight || 760, key = map.name + '|' + W + 'x' + H;
    if (key === map.drawn) return;
    map.drawn = key;
    var pts = map.points, host = $('en-map-track'), M = 34, i, d = [];
    var xs = pts.map(function (p) { return p[0]; }), zs = pts.map(function (p) { return p[1]; });
    var minX = Math.min.apply(null, xs), minZ = Math.min.apply(null, zs);
    var spanX = Math.max.apply(null, xs) - minX || 1, spanZ = Math.max.apply(null, zs) - minZ || 1;
    var k = Math.min((W - 2 * M) / spanX, (H - 2 * M) / spanZ), ox = (W - k * spanX) / 2, oz = (H - k * spanZ) / 2;
    // x vers la droite, z vers le bas : l'inverse donne un circuit en miroir
    map.xy = function (p) { return [ox + (p[0] - minX) * k, oz + (p[1] - minZ) * k]; };
    svg.setAttribute('viewBox', '0 0 ' + W + ' ' + H);
    while (host.firstChild) host.removeChild(host.firstChild);
    for (i = 0; i < pts.length; i++) { var q = map.xy(pts[i]); d.push((i ? 'L' : 'M') + q[0].toFixed(0) + ',' + q[1].toFixed(0)); }
    var path = d.join(' ') + ' Z';
    svgEl(host, 'path', { d: path, fill: 'none', stroke: '#2c2c2c', 'stroke-width': 24, 'stroke-linejoin': 'round' });
    svgEl(host, 'path', { d: path, fill: 'none', stroke: '#8a8a86', 'stroke-width': 3, 'stroke-linejoin': 'round' });
    var a = map.xy(pts[0]), b = map.xy(pts[Math.floor(pts.length / 100) + 1]), dx = b[0] - a[0], dy = b[1] - a[1], n = Math.sqrt(dx * dx + dy * dy) || 1;
    svgEl(host, 'line', { x1: a[0] - dy / n * 26, y1: a[1] + dx / n * 26, x2: a[0] + dy / n * 26, y2: a[1] - dx / n * 26, stroke: '#f4f4f2', 'stroke-width': 7 });
  }
  function jsonList(v) {
    if (typeof v !== 'string') return [];
    try { var list = JSON.parse(v); return Array.isArray(list) ? list : []; } catch (err) { return []; }
  }
  /* Les voitures à montrer : [{key, pct, label, color, me, order}], vous en dernier (au-dessus). */
  function mapList(d) {
    var tm = d.trackMap || {}, pcts = jsonList(tm.oppPct), classes = jsonList(tm.oppClass), names = jsonList(tm.oppName);
    var all = (d.standings || []).slice().sort(byPosition), byName = {}, rank = {}, mine = null, out = [], found = false, i, e, cat;
    for (i = 0; i < all.length; i++) {
      e = all[i];
      if (!e) continue;
      cat = catOf(e.vehicleClass);
      rank[cat] = (rank[cat] || 0) + 1;                       // place dans la catégorie
      byName[e.name] = { entry: e, cat: cat, rank: rank[cat] };
      if (e.isPlayer) mine = byName[e.name];
    }
    for (i = 0; i < pcts.length; i++) {
      var car = byName[names[i]] || null, me = !!(car && car.entry.isPlayer);
      if (!isNum(pcts[i]) || pcts[i] < 0 || pcts[i] > 1 || (car && car.entry.inPits && !me)) continue;
      cat = car ? car.cat : catOf(classes[i]);
      found = found || me;
      out.push({ key: names[i] || 'n' + i, pct: pcts[i], label: car ? String(car.rank) : '', me: me, color: MAP_COLOR[cat] || '#8a8a86',
                 order: me ? 2 : (mine && cat === mine.cat ? 1 : 0) });
    }
    if (!found && isNum(tm.playerPct)) {                      // noms qui ne correspondent pas : votre propre position
      out = out.filter(function (c) { return Math.abs(c.pct - tm.playerPct) > 0.001; });
      out.push({ key: '(vous)', pct: tm.playerPct, label: mine ? String(mine.rank) : '', me: true, color: '', order: 2 });
    }
    return out.sort(function (a, b) { return a.order - b.order; });
  }
  function carNode(host, key) {
    if (mapCars[key]) return mapCars[key];
    var g = document.createElementNS(SVGNS, 'g');
    var c = svgEl(g, 'circle', { r: 19, stroke: '#121212', 'stroke-width': 3 });
    var t = svgEl(g, 'text', { y: 7, 'text-anchor': 'middle', 'font-size': 21, 'font-weight': 600 });
    host.appendChild(g);
    return (mapCars[key] = { g: g, c: c, t: t });
  }
  function paintCars(list) {
    var host = $('en-map-cars'), seen = {}, i, key;
    for (i = 0; i < list.length; i++) {
      var car = list[i], n = carNode(host, car.key), f = car.pct * map.points.length, at = Math.floor(f) % map.points.length;
      var a = map.points[at], b = map.points[(at + 1) % map.points.length], t = f - Math.floor(f);
      var q = map.xy([a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t]);
      seen[car.key] = true;
      setAttr(n.g, 'display', 'inline');
      setAttr(n.g, 'transform', 'translate(' + q[0].toFixed(0) + ',' + q[1].toFixed(0) + ')');
      setCls(n.g, car.me ? 'is-me' : '');
      setAttr(n.c, 'r', car.me ? 26 : 19);
      setAttr(n.c, 'fill', car.me ? '#f4f4f2' : car.color);
      setAttr(n.t, 'y', car.me ? 9 : 7);
      setAttr(n.t, 'font-size', car.me ? 26 : 21);
      setAttr(n.t, 'fill', car.me || car.color === '#ffb020' || car.color === '#2fd27a' ? '#0a0a0a' : '#ffffff');
      if (n.t.textContent !== car.label) n.t.textContent = car.label;
      if (host.children[i] !== n.g) host.insertBefore(n.g, host.children[i] || null);
    }
    for (key in mapCars) if (!seen[key]) setAttr(mapCars[key].g, 'display', 'none');
  }
  function renderMap(d) {
    var panel = panels.carte, svg = $('en-map-svg');
    if (!svg || !panel || panel.parentNode === $('en-pool')) return;           // rien à dessiner tant qu'elle n'est pas affichée
    var name = String((d.session && d.session.trackName) || '');
    if (name !== map.name) { map.name = name; map.points = null; map.asked = 0; map.drawn = ''; $('en-map-track').textContent = ''; }
    if (name && !map.points) askTrack(name);
    setHidden($('en-map-wait'), !!map.points);
    setText('en-map-wait', name ? 'Tracé en cours d\'enregistrement, faites un tour' : '--');
    if (!map.points) { paintCars([]); return; }
    drawTrack(svg);
    paintCars(mapList(d));
  }

  // ═══ MIXEUR GLOBAL ═══════════════════════════════════════════════════════
  // (S2) Le lecteur et les colonnes de volume de la page Média d'Endurance sont retirés (l'iPad a son onglet Média,
  // l'onglet Deezer de la Samsung son lecteur). Ce qui reste ci-dessous est ce dont la NOTCH a besoin : état audio,
  // volume général, muet (fonctions globales window.setAppVolume…, plus bas).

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
    if (data && data.type === 'widgets.state') { widgets = data; if (initialized) refresh(); return; }   // retenu même avant l'ouverture de l'onglet
    if (!initialized || !data) return;
    var k;
    switch (data.type) {
      case 'race.state': lastSummary = data.summary || null; setLive(data.state === 'live', data.age); break;
      case 'game.state': paintWait(); break;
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

  // Fonctions de rendu appelées à chaque trame de télémétrie (pendant LIVE seulement).
  var RENDERERS = [renderHeader, renderEngineer, renderSituation, renderClassement, renderChrono, renderPace, renderEnergy, renderMap, renderDuel, renderWeather, renderCar];
  var lastData = {}, warned = {};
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
  var ws = null, retry = null, live = false, knownTrack = '', waitSince = 0, waitTimer = null, lastSummary = null;
  /* Phase 6 : « Course · Silverstone — 23 tours · meilleur 1:51.700 · moyenne 1:52.430 · P5 en Hypercar · 2 arrêts ». */
  function summaryText(s) {
    if (!s || !isNum(s.laps) || s.laps <= 0) return '';
    var parts = [s.laps + (s.laps > 1 ? ' tours' : ' tour')];
    if (isNum(s.best)) parts.push('meilleur ' + lapTime(s.best));
    if (isNum(s.average)) parts.push('moyenne ' + lapTime(s.average));
    if (isNum(s.classPosition) && s.className) parts.push('P' + s.classPosition + ' en ' + s.className);
    else if (isNum(s.position)) parts.push('P' + s.position);
    if (isNum(s.stops) && s.stops > 0) parts.push(s.stops + (s.stops > 1 ? ' arrêts' : ' arrêt'));
    var head = (KIND_TITLE[s.session] || '') + (s.track ? (KIND_TITLE[s.session] ? ' · ' : '') + s.track : '');
    return (head ? head + ' — ' : '') + parts.join(' · ');
  }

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
    var last = summaryText(lastSummary);
    setHidden($('en-wait-last-row'), !last);
    setText('en-wait-last', last);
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

    var back = $('en-back');
    if (back) back.addEventListener('click', function () {
      if (typeof exitAutomobileFullscreen === 'function') exitAutomobileFullscreen();
    });
    [].forEach.call(root.querySelectorAll('.en-w'), function (p) { panels[p.getAttribute('data-w')] = p; });
    bindSlots();
    if (typeof State !== 'undefined' && State.audioState) onAudioState(State.audioState);   // état déjà reçu avant le chargement

    var rs = typeof State !== 'undefined' ? State.raceState : null;   // instantané reçu avant le chargement de l'onglet
    if (rs) lastSummary = rs.summary || null;
    setLive(!!(rs && rs.state === 'live'), rs ? rs.age : 0);
    place();
    render({});                     // état initial : tout à « -- »
    connect();
  }

  /* Appelés par activateTab() (app.js). */
  function onActivate() { document.body.classList.add('endurance-active'); }
  function onDeactivate() { document.body.classList.remove('endurance-active'); }

  return {
    init: init, onActivate: onActivate, onDeactivate: onDeactivate,
    onServerMessage: onServerMessage,
    isLive: function () { return live; },
    paint: render, render: render   // aussi utilisables en console pour tester une trame
  };
})();
