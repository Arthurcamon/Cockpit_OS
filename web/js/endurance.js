/**
 * Cockpit OS — Dash « Le Mans Ultimate » de la Samsung : ingénieur de course (phase 5, 2026-12-04).
 *
 * Conception : docs/ipad/SPEC-ingenieur-LMU.md. Les calculs et le message viennent du PC (core/engineer.py, champ `engineer`
 * de chaque trame) ; cette page ne fait qu'afficher. Une donnée absente s'affiche « -- », jamais une valeur inventée.
 * Chaque valeur a son élément, mis à jour seulement si elle change ; aucun HTML n'est reconstruit à la réception d'une trame.
 *
 * Repris de l'ancien dash (archive/avant_phase5_2026-12-04/) : drapeaux, carte du circuit, mixeur de la notch, écran
 * d'attente, bouton « Touches ». Le carburant détaillé et l'état de la voiture passent sur l'iPad (phase 6).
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
      chip.className = 'en-chip' + (FLAG_CLS[key] ? ' ' + FLAG_CLS[key] : '');
      chip.hidden = key === 'aucun';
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

  var SVGNS = 'http://www.w3.org/2000/svg';

  // ═══ RENDU ══════════════════════════════════════════════════════════════
  function sessionKind(s) {
    var t = String((s && s.type) || '').toLowerCase();
    if (t.indexOf('race') !== -1) return 'race';
    if (t.indexOf('qualif') !== -1) return 'qualifying';
    if (t.indexOf('practice') !== -1 || t.indexOf('warm') !== -1) return 'practice';
    return '';
  }
  var KIND_TITLE = { race: 'Course', qualifying: 'Qualification', practice: 'Essais' };
  var STATS = { race: ['pos', 'tl', 'lap', 'last', 'best', 'fuel'], qualifying: ['tl', 'pos', 'last', 'best', 'pole', 'fuel'], practice: ['tl', 'lap', 'last', 'best', 'ideal', 'fuel'] };
  function eng(d) { return d.engineer || {}; }
  function vals(d) { return eng(d).values || {}; }
  function comma(v, n) { return v.toFixed(n).replace('.', ','); }
  function signed(v, n) { return (v > 0.00001 ? '+' : (v < -0.00001 ? '−' : '')) + comma(Math.abs(v), n); }
  function hmsShort(sec) {
    var s = Math.max(0, Math.floor(sec));
    return Math.floor(s / 3600) + ':' + pad(Math.floor(s / 60) % 60) + ':' + pad(s % 60);
  }
  function setHidden(el, hidden) { if (el && el.hidden !== hidden) el.hidden = hidden; }
  function myEntry(d) {
    var l = d.standings || [], i;
    for (i = 0; i < l.length; i++) if (l[i] && l[i].isPlayer) return l[i];
    return null;
  }
  function bestOfAll(d) {
    var l = d.standings || [], i, best = null;
    for (i = 0; i < l.length; i++) if (isNum(l[i].bestLapTime) && l[i].bestLapTime > 0 && (best === null || l[i].bestLapTime < best)) best = l[i].bestLapTime;
    return best;
  }

  // ── En-tête ──
  var shownStats = '';
  function renderHeader(d) {
    var s = d.session || {}, kind = sessionKind(s), me = myEntry(d), v = vals(d), i;
    setFlag(flagKeyOf(s.flag));
    setText('en-stype', KIND_TITLE[kind] || (s.type ? String(s.type) : '--'));
    var detail = [s.timeOfDay, isNum(s.trackTemp) ? 'piste ' + Math.round(s.trackTemp) + '°' : '', isNum(s.airTemp) ? 'air ' + Math.round(s.airTemp) + '°' : ''].filter(Boolean).join(' · ');
    var where = [s.trackName, detail].filter(Boolean).join('\n');
    setText('en-where', where || '--');
    var want = (STATS[kind] || STATS.race).join(',');
    if (want !== shownStats) {
      shownStats = want;
      var order = want.split(','), all = root.querySelectorAll('.en-stat');
      for (i = 0; i < all.length; i++) {
        var at = order.indexOf(all[i].getAttribute('data-k'));
        all[i].hidden = at < 0;
        all[i].style.order = String(at);
      }
    }
    var pos = isNum(s.position) && s.position > 0 ? s.position : (me && isNum(me.position) ? me.position : null);
    var total = isNum(s.totalCars) ? s.totalCars : (d.standings || []).length;
    setText('en-s-posn', pos !== null ? 'P' + pos : '--');
    setText('en-s-total', total ? '/' + total : '');
    setText('en-s-tl', isNum(s.timeLeftSeconds) ? hmsShort(s.timeLeftSeconds) : '--:--');
    var lap = isNum(s.lap) ? (kind === 'race' ? s.lap : Math.max(0, s.lap - 1)) : null;
    var cap = root.querySelector('.en-stat[data-k="lap"] .en-k'), label = kind === 'race' ? 'Tour' : 'Tours';
    if (cap && cap.textContent !== label) cap.textContent = label;
    setText('en-s-lapn', lap !== null ? String(lap) : '--');
    setText('en-s-laps', kind === 'race' && isNum(s.totalLaps) && s.totalLaps > 0 ? '/' + s.totalLaps : '');
    setText('en-s-last', lapTime(s.lastLapTimeSeconds));
    setText('en-s-best', lapTime(s.bestLapTimeSeconds));
    var s1 = s.sector1BestSeconds, s2 = s.sector2BestSeconds, s3 = s.sector3BestSeconds;
    setText('en-s-ideal', lapTime(isNum(s1) && isNum(s2) && isNum(s3) ? s1 + s2 + s3 : null));
    setText('en-s-pole', lapTime(bestOfAll(d)));
    var f = d.fuel || {};
    setText('en-s-fuel', isNum(v.autonomyLaps) ? comma(v.autonomyLaps, 1) + ' t' : (isNum(f.liters) ? comma(f.liters, 1) + ' L' : '--'));
    var sub = [isNum(v.autonomyLaps) && isNum(f.liters) ? comma(f.liters, 0) + ' L' : '', isNum(f.ersPercent) ? 'VE ' + Math.round(f.ersPercent) + ' %' : '',
      isNum(d.hypercarBatteryPercent) ? 'batt. ' + Math.round(d.hypercarBatteryPercent) + ' %' : ''].filter(Boolean).join(' · ');
    setText('en-s-fuel-sub', sub);
  }

  // ── Bandeau Ingénieur ──
  function figures(d, key) {
    var v = vals(d), s = d.session || {}, out = [], me = myEntry(d);
    function add(k, text) { if (text !== null) out.push([k, text]); }
    var refill = v.limiter === 'énergie' && isNum(v.refuelVePercent) ? v.refuelVePercent + ' %' : (isNum(v.refuelLiters) ? Math.round(v.refuelLiters) + ' L' : null);
    var autonomy = isNum(v.autonomyLaps) ? comma(v.autonomyLaps, 1) + ' t' : null;
    var remaining = isNum(v.lapsRemaining) ? comma(v.lapsRemaining, 1) + ' t' : null;
    if (key === 'arret' || key === 'carburant') { add('À remettre', refill); add('Autonomie', autonomy); }
    else if (key === 'plan') { add('Tours restants', remaining); add('Autonomie', autonomy); }
    else if (key === 'qualif') {
      var pole = bestOfAll(d);
      add('Écart pole', pole !== null && isNum(s.bestLapTimeSeconds) ? signed(s.bestLapTimeSeconds - pole, 3) : null); add('Autonomie', autonomy);
    } else if (key === 'meteo') { var w = d.weather || {}; add('Pluie', isNum(w.rainChance) && w.rainChance >= 0 ? Math.round(w.rainChance) + ' %' : null); add('À remettre', refill); }
    else if (key === 'degats') { var p = d.pit || {}; add('Réparation', isNum(p.damageSeconds) && p.damageSeconds > 0 ? Math.round(p.damageSeconds) + ' s' : null); }
    else if (key === 'limites' || key === 'tour_annule') {
      add('Points', isNum(v.trackLimitPoints) && isNum(v.trackLimitAllowed) ? String(v.trackLimitPoints).replace('.', ',') + ' / ' + v.trackLimitAllowed : null);
    } else if (key === 'secteurs') { add('Rang', me && isNum(me.position) ? 'P' + me.position : null); }
    return out;
  }
  function renderEngineer(d) {
    var m = eng(d).message || null, box = $('en-eng');
    if (!box) return;
    var level = m ? m.level : 'none';
    if (box.getAttribute('data-level') !== level) box.setAttribute('data-level', level);
    setText('en-eng-title', m ? m.title : '--');
    setText('en-eng-reason', m ? (m.reason || '') : '');
    var list = m ? figures(d, m.key) : [], figs = box.querySelectorAll('.en-fig'), i;
    for (i = 0; i < figs.length; i++) {
      setHidden(figs[i], !list[i]);
      setText('en-f' + (i + 1) + '-k', list[i] ? list[i][0] : '');
      setText('en-f' + (i + 1) + '-v', list[i] ? list[i][1] : '');
    }
  }

  // ═══ CLASSEMENT ═════════════════════════════════════════════════════════
  // Essais / qualification : meilleur tour et « face à vous » ; course : écart, intervalle et dernier tour face à vous.
  // Le 1er, « ··· », puis vous et les voitures autour (STD_SLOTS lignes créées une fois). Vous restez toujours affiché.
  var STD_SLOTS = 10, stdFilter = 'all', stdEls = null, lastStd = null, stdKind = 'race';
  var STD_COLOR = { HY: '#ed2630', P2: '#3d8bff', GT3: '#f4f4f2', P3: '#b061ff', GTE: '#2fd27a' };
  function stdBuild() {
    var host = $('en-std-rows');
    if (!host) return null;
    var rows = [], sep = document.createElement('div');
    sep.className = 'en-sr--sep'; sep.textContent = '···';
    for (var i = 0; i < STD_SLOTS; i++) {
      var r = document.createElement('div');
      r.className = 'en-sr is-empty';
      r.innerHTML = '<span></span><i></i><span></span><span></span><span></span><span></span><span></span>';
      host.appendChild(r);
      rows.push(r);
    }
    host.appendChild(sep);
    return { rows: rows, sep: sep };
  }
  function bestText(e) { return isNum(e.bestLapTime) && e.bestLapTime > 0 ? lapTime(e.bestLapTime) : '--'; }
  /* Écart face à moi : positif (rouge) = je suis plus lent que ce pilote. */
  function versus(mine, theirs, digits, unit) {
    if (!isNum(mine) || mine <= 0 || !isNum(theirs) || theirs <= 0) return ['—', ''];
    var delta = mine - theirs;
    return [signed(delta, digits) + unit, delta > 0.0005 ? 'is-red' : (delta < -0.0005 ? 'is-green' : '')];
  }
  function raceGap(e) {
    if (e.position === 1) return 'Tête';
    if (isNum(e.lapsBehindLeader) && e.lapsBehindLeader > 0) return '+' + e.lapsBehindLeader + (e.lapsBehindLeader > 1 ? ' tours' : ' tour');
    var g = isNum(e.gapLeader) ? e.gapLeader : e.gap;
    return isNum(g) ? '+' + comma(g, 1) : '--';
  }
  function raceInterval(e) {
    if (e.position === 1) return '—';
    if (isNum(e.lapsBehindNext) && e.lapsBehindNext > 0) return '+' + e.lapsBehindNext + (e.lapsBehindNext > 1 ? ' tours' : ' tour');
    return isNum(e.gapNext) ? '+' + comma(e.gapNext, 1) : '--';
  }
  function cells(e, me) {
    var out = [[isNum(e.position) ? String(e.position) : '--', ''], [e.name || e.teamName || '--', '']];
    if (stdKind === 'race') {
      var last = e.isPlayer ? [lapTime(e.lastLapTime), ''] : (e.inPits ? ['—', ''] : versus(me && me.lastLapTime, e.lastLapTime, 1, ' s'));
      out.push([raceGap(e), ''], [raceInterval(e), ''], last);
    } else {
      var diff = e.isPlayer ? ['—', ''] : versus(me && me.bestLapTime, e.bestLapTime, 3, '');
      out.push([bestText(e), e.position === 1 && isNum(e.bestLapTime) ? 'is-violet' : ''], diff, [isNum(e.lapsCompleted) ? String(e.lapsCompleted) : '--', '']);
    }
    out.push([e.inPits ? 'STAND' : '', '']);
    return out;
  }
  function renderStd(d) {
    if (d) {
      lastStd = d.standings || [];
      stdKind = sessionKind(d.session) || 'race';
      var race = stdKind === 'race';
      setText('en-std-title', race ? 'Classement · écarts en course' : 'Classement · meilleurs tours');
      setText('en-std-h1', race ? 'Écart' : 'Meilleur tour');
      setText('en-std-h2', race ? 'Intervalle' : 'Face à vous');
      setText('en-std-h3', race ? 'Dernier / vous' : 'Tours');
    }
    if (!stdEls) stdEls = stdBuild();
    if (!stdEls) return;
    var all = (lastStd || []).slice().sort(byPosition), i, me = -1;
    for (i = 0; i < all.length; i++) if (all[i].isPlayer) { me = i; break; }
    var myCat = me >= 0 ? catOf(all[me].vehicleClass) : '';
    var shown = [], sepAt = -1;
    if (stdFilter === 'all' || stdFilter === myCat || me < 0) {
      var list = [];
      for (i = 0; i < all.length; i++) if (stdFilter === 'all' || catOf(all[i].vehicleClass) === stdFilter) list.push(i);
      var mi = list.indexOf(me);
      var a = Math.max(1, (mi < 0 ? 0 : mi) - 4), b = Math.min(list.length, a + STD_SLOTS - 1);
      a = Math.max(1, b - (STD_SLOTS - 1));
      if (list.length) shown.push(list[0]);
      if (a > 1) sepAt = 0;
      for (i = a; i < b; i++) shown.push(list[i]);
    } else {
      for (i = 0; i < all.length && shown.length < STD_SLOTS - 1; i++) if (catOf(all[i].vehicleClass) === stdFilter) shown.push(i);
      sepAt = shown.length - 1;
      shown.push(me);
    }
    if (sepAt >= 0 && shown.length >= STD_SLOTS) shown.splice(sepAt + 1, 1);     // le séparateur prend la place d'une ligne
    stdEls.sep.style.display = sepAt >= 0 && shown.length > 1 ? '' : 'none';
    stdEls.sep.style.order = String(sepAt * 2 + 1);
    var mine = me >= 0 ? all[me] : null;
    for (var k = 0; k < STD_SLOTS; k++) {
      var r = stdEls.rows[k], idx = shown[k];
      r.style.order = String(k * 2);
      if (idx === undefined) { if (!r.classList.contains('is-empty')) r.classList.add('is-empty'); continue; }
      var e = all[idx], spans = r.querySelectorAll('span'), bar = r.querySelector('i'), row = cells(e, mine);
      r.classList.remove('is-empty');
      r.classList.toggle('is-me', !!e.isPlayer);
      var col = STD_COLOR[catOf(e.vehicleClass)] || 'transparent';
      if (bar._bg !== col) { bar._bg = col; bar.style.background = col; }
      for (var j = 0; j < spans.length; j++) {
        if (spans[j].textContent !== row[j][0]) spans[j].textContent = row[j][0];
        if (spans[j].className !== row[j][1]) spans[j].className = row[j][1];
      }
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

  // ═══ TRAFIC : 2 voitures devant et 2 derrière EN PISTE (pas au classement), hors stands ══════════════════
  function renderTraffic(d) {
    var list = $('en-rel-list');
    if (!list) return;
    var m = d.trackMap || {}, pct = jsonList(m.oppPct), names = jsonList(m.oppName), cls = jsonList(m.oppClass);
    var me = myEntry(d), s = d.session || {}, v = vals(d), byName = {}, i, cars = [];
    var table = d.standings || [];
    for (i = 0; i < table.length; i++) if (table[i].name) byName[table[i].name] = table[i];
    var pace = isNum(v.paceSeconds) ? v.paceSeconds : (isNum(s.bestLapTimeSeconds) ? s.bestLapTimeSeconds : null);
    var race = sessionKind(s) === 'race';
    if (isNum(m.playerPct) && me) {
      for (i = 0; i < pct.length; i++) {
        var e = byName[names[i]];
        if (!isNum(pct[i]) || names[i] === me.name || (e && e.inPits)) continue;
        var diff = ((pct[i] - m.playerPct) % 1 + 1.5) % 1 - 0.5;                  // > 0 : devant en piste
        cars.push({ diff: diff, name: names[i], cat: catOf(cls[i]), entry: e });
      }
    }
    var ahead = cars.filter(function (c) { return c.diff >= 0; }).sort(function (a, b) { return a.diff - b.diff; }).slice(0, 2).reverse();
    var behind = cars.filter(function (c) { return c.diff < 0; }).sort(function (a, b) { return b.diff - a.diff; }).slice(0, 2);
    var shown = (me && isNum(m.playerPct)) ? [ahead.length > 1 ? ahead[0] : null, ahead.length ? ahead[ahead.length - 1] : null, 'me', behind[0] || null, behind[1] || null] : [];
    var items = list.children;
    for (i = 0; i < items.length; i++) {
      var c = shown[i], li = items[i];
      setHidden(li, !c);
      if (!c) continue;
      var parts = li.children, own = c === 'me';
      var cat = own ? catOf(me.vehicleClass) : c.cat, note = '', gap = '';
      if (own) note = isNum(me.position) ? 'P' + me.position : '';
      else {
        var o = c.entry;
        note = o && isNum(o.position) ? 'P' + o.position : '';
        if (race && o && isNum(o.lapsCompleted) && isNum(me.lapsCompleted)) {
          if (c.diff >= 0 && o.lapsCompleted < me.lapsCompleted) note = 'à doubler';
          else if (c.diff < 0 && o.lapsCompleted > me.lapsCompleted) note = 'vous prend un tour';
        }
        if (pace !== null) gap = (c.diff >= 0 ? '−' : '+') + comma(Math.abs(c.diff) * pace, 1);
      }
      var color = STD_COLOR[cat] || '#55554f';
      if (parts[0]._bg !== color) { parts[0]._bg = color; parts[0].style.background = color; }
      var name = own ? 'Vous' : c.name;
      if (parts[1].textContent !== name) parts[1].textContent = name;
      if (parts[2].textContent !== note) parts[2].textContent = note;
      if (parts[3].textContent !== gap) parts[3].textContent = gap;
      li.classList.toggle('is-me', own);
      li.classList.toggle('is-near', !own && pace !== null && Math.abs(c.diff) * pace < 3);
    }
  }

  // ═══ BLOC PROPRE À LA SÉANCE ════════════════════════════════════════════
  var paceKey = '';
  function renderPace(d) {
    var laps = eng(d).stintLaps || [], svg = $('en-pace-svg'), key = JSON.stringify(laps);
    if (!svg || key === paceKey) return;
    paceKey = key;
    while (svg.firstChild) svg.removeChild(svg.firstChild);
    setText('en-pace-t', 'Votre rythme' + (laps.length ? ' · ' + laps.length + (laps.length > 1 ? ' tours' : ' tour') : ''));
    if (!laps.length) { setText('en-pace-l', ''); setText('en-pace-m', 'pas encore de tour chronométré'); setText('en-pace-r', ''); return; }
    var times = laps.map(function (x) { return x[1]; }), lo = Math.min.apply(null, times), hi = Math.max.apply(null, times), span = Math.max(hi - lo, 0.3);
    var pts = [], i;
    for (i = 0; i < times.length; i++) {
      var x = 10 + 522 * (times.length === 1 ? 0.5 : i / (times.length - 1)), y = 12 + 126 * ((times[i] - lo) / span);       // plus rapide = plus haut
      pts.push(x.toFixed(1) + ',' + y.toFixed(1));
      var c = document.createElementNS(SVGNS, 'circle');
      c.setAttribute('cx', x.toFixed(1)); c.setAttribute('cy', y.toFixed(1)); c.setAttribute('r', '5');
      c.setAttribute('fill', times[i] <= lo + 0.0005 ? '#b061ff' : '#f4f4f2');
      svg.appendChild(c);
    }
    var line = document.createElementNS(SVGNS, 'polyline');
    line.setAttribute('points', pts.join(' ')); line.setAttribute('fill', 'none'); line.setAttribute('stroke', '#f4f4f2'); line.setAttribute('stroke-width', '3');
    svg.insertBefore(line, svg.firstChild);
    setText('en-pace-l', 'Tour ' + laps[0][0] + ' · ' + lapTime(times[0]));
    setText('en-pace-m', 'Meilleur ' + lapTime(lo));
    setText('en-pace-r', 'Tour ' + laps[laps.length - 1][0] + ' · ' + lapTime(times[times.length - 1]));
  }
  function tile(id, label, value, sub, color) {
    setText('en-' + id + '-k', label); setText('en-' + id + '-v', value); setText('en-' + id + '-s', sub || '');
    var e = $('en-' + id + '-v'), cls = 'en-tv' + (color ? ' ' + color : '');
    if (e && e.className !== cls) e.className = cls;
  }
  function sectorTiles(d, reference, label) {
    var s = d.session || {}, mine = eng(d).lastSectors || [];
    for (var i = 0; i < 3; i++) {
      var ref = s['sector' + (i + 1) + reference], last = mine[i];
      var has = isNum(ref) && isNum(last) && ref > 0 && last > 0, delta = has ? last - ref : 0;
      tile('b' + (i + 1), 'Secteur ' + (i + 1), has ? signed(delta, 2) : '--', isNum(ref) && ref > 0 ? label + ' ' + ref.toFixed(3) : '',
        has && delta > 0.15 ? 'is-red' : (has && delta < 0 ? 'is-green' : ''));
    }
  }
  function weatherText(w) {
    if (isNum(w.trackWetness) && w.trackWetness >= 15) return ['Mouillée', 'is-amber'];
    if (isNum(w.trackWetness) && w.trackWetness >= 5) return ['Humide', 'is-amber'];
    return isNum(w.trackWetness) ? ['Sèche', ''] : ['--', ''];
  }
  function weatherTiles(d, prefix) {
    var w = d.weather || {}, s = d.session || {}, chance = isNum(w.rainChance) && w.rainChance >= 0 ? Math.round(w.rainChance) + ' %' : '--', track = weatherText(w);
    tile(prefix + '1', 'Pluie', chance, 'risque annoncé', isNum(w.rainChance) && w.rainChance >= 30 ? 'is-amber' : '');
    tile(prefix + '2', 'Piste · air', isNum(s.trackTemp) ? Math.round(s.trackTemp) + '°' : '--', isNum(s.airTemp) ? 'air ' + Math.round(s.airTemp) + '°' : '', '');
    tile(prefix + '3', 'État de la piste', track[0], isNum(w.trackWetness) ? comma(w.trackWetness, 0) + ' % de mouillage' : '', track[1]);
  }
  function damageOf(d) {
    var x = d.damage || {}, worst = isNum(x.aero) ? x.aero : 0, where = 'aéro', names = { FL: 'AVG', FR: 'AVD', RL: 'ARG', RR: 'ARD' }, k;
    for (k in names) {
      if (isNum(x['susp' + k]) && x['susp' + k] > worst) { worst = x['susp' + k]; where = 'suspension ' + names[k]; }
      if (x['flat' + k] || x['wheelOff' + k]) return { value: 'Crevé', where: 'pneu ' + names[k] };
    }
    return worst >= 0.02 ? { value: Math.round(worst * 100) + ' %', where: where } : null;
  }
  function renderBlock(d) {
    var box = $('en-block'), kind = sessionKind(d.session) || 'race', v = vals(d), m = eng(d).message || {}, damage = damageOf(d);
    if (!box) return;
    var view = kind === 'race' && (damage || m.key === 'meteo') ? 'alerte' : kind;
    if (box.getAttribute('data-view') !== view) box.setAttribute('data-view', view);
    if (kind === 'race') renderPace(d);
    if (view === 'race') {
      tile('b1', 'Régularité', isNum(v.regularitySeconds) ? '±' + comma(v.regularitySeconds, 2) : '--', 'secondes, ce relais', '');
      tile('b2', 'Évolution', isNum(v.trendSecondsPerLap) ? signed(v.trendSecondsPerLap, 2) : '--', 'secondes par tour',
        isNum(v.trendSecondsPerLap) && v.trendSecondsPerLap > 0.05 ? 'is-amber' : '');
      var times = (eng(d).stintLaps || []).map(function (x) { return x[1]; }), sum = 0, i;
      for (i = 0; i < times.length; i++) sum += times[i];
      tile('b3', 'Moyenne relais', times.length ? lapTime(sum / times.length).slice(0, -2) : '--', times.length ? times.length + ' tours' : '', '');
    } else if (view === 'alerte') {
      var w = d.weather || {}, s = d.session || {}, track = weatherText(w), p = d.pit || {};
      tile('b1', 'Météo', isNum(w.rainChance) && w.rainChance >= 0 ? Math.round(w.rainChance) + ' %' : '--', 'risque de pluie', isNum(w.rainChance) && w.rainChance >= 30 ? 'is-amber' : '');
      tile('b2', 'Piste', track[0], isNum(s.trackTemp) ? Math.round(s.trackTemp) + '° · air ' + (isNum(s.airTemp) ? Math.round(s.airTemp) + '°' : '--') : '', track[1]);
      tile('b3', 'Dégâts', damage ? damage.value : 'Aucun', damage ? damage.where + (isNum(p.damageSeconds) && p.damageSeconds > 0 ? ' · ≈ ' + Math.round(p.damageSeconds) + ' s' : '') : '', damage ? 'is-amber' : '');
    } else if (view === 'practice') {
      setText('en-bt1', 'Secteurs · dernier tour contre votre meilleur');
      sectorTiles(d, 'BestSeconds', 'meilleur');
      setText('en-bt2', 'Voiture');
      var worst = null, t = d.tires || {}, c;
      for (c in t) if (t[c] && isNum(t[c].wear) && (worst === null || t[c].wear < worst)) worst = t[c].wear;
      tile('c1', 'Conso / tour', isNum(v.fuelPerLap) ? comma(v.fuelPerLap, 2) + ' L' : '--', isNum(v.autonomyLaps) ? Math.floor(v.autonomyLaps) + ' tours à bord' : '', '');
      tile('c2', 'Usure / tour', isNum(v.wearPerLap) ? comma(v.wearPerLap, 1) + ' %' : '--', worst !== null ? 'gomme mini ' + Math.round(worst) + ' %' : '', '');
      tile('c3', 'Régularité', isNum(v.regularitySeconds) ? '±' + comma(v.regularitySeconds, 2) : '--', 'secondes', '');
    } else {
      setText('en-bt1', 'Secteurs contre le meilleur de la session');
      sectorTiles(d, 'SessionBestSeconds', 'record');
      setText('en-bt2', 'Météo et conditions');
      weatherTiles(d, 'c');
    }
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

  // ═══ CARTE DU CIRCUIT (R3b) ═══════════════════════════════════════════════
  // Tracé : GET /api/track-map?track=<circuit> (enregistré par le serveur au premier tour roulé, core/track_map.py) ;
  // l'indice d'un point = position sur la piste (0-1 × nombre de points). Voitures : trackMap.oppPct / oppClass / oppName
  // (tableaux JSON du plugin, sous forme de texte) ; vous : trackMap.playerPct (point blanc cerclé). Sans tracé : un message,
  // jamais un dessin approximatif.
  var MAP_W = 330, MAP_H = 280, MAP_PAD = 18, MAP_MAX_CARS = 64, MAP_POLL_MS = 5000;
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
  var RENDERERS = [renderHeader, renderEngineer, renderStd, renderTraffic, renderMap, renderBlock];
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
