/**
 * Cockpit OS — Réglages : thème, palette, fond, disposition (onglets, jaquettes),
 * bandeau du haut, écran de veille.
 *
 * Tout est stocké dans le localStorage de la TABLETTE (décision D3) :
 *   cockpitos.settings  → { theme, nPalId, nPal, wall, veil, jq, idle, tabs, notch }
 *   cockpitos.pals      → palettes personnalisées
 *
 * Palette à 3 couleurs (direction 8 « Nothing », docs/nothing/JOURNAL-portage-Nothing.md) : Principale 1 = fond (h/hs),
 * Principale 2 = blanc a*, Accent rouge = b*, c* = miroir de b* ; choix gardé dans nPalId / nPal.
 * Les réglages sont appliqués dès le chargement du script (avant l'ouverture de l'onglet Réglages) ;
 * l'interface de l'onglet (fragment tabs/settings.html) est branchée par CockpitSettings.bind(), appelée
 * par app.js une fois le fragment injecté.
 * Ne touche ni Endurance, ni Cockpit, ni Automobile (aucune de leurs classes ni de leurs variables).
 */
'use strict';

(function() {
  var KEY = 'cockpitos.settings';
  var KEY_PALS = 'cockpitos.pals';
  var root = document.documentElement;
  var VAR_KEYS = ['h', 'hs', 'ah', 'as', 'al', 'bh', 'bs', 'bl', 'ch', 'cs', 'cl'];
  var TAB_IDS = ['shortcuts', 'setup', 'deezer', 'automobile', 'remote', 'fanatec'];
  var RACE_TABS = ['automobile', 'dashboard', 'endurance'];   // jamais d'écran de veille par-dessus
  var IDLE_DELAY_MS = 120000;

  // ── Palettes prédéfinies (maquette direction 8) ───────────────────────────────────────────────────
  // Palettes Nothing (maquette direction 8) : N(id, nom, fond h/s, Principale 2 h/s/l, Accent h/s/l), c* = b*.
  function N(id, n, h, hs, ah, as, al, bh, bs, bl) {
    return { id: id, n: n, v: 3, h: h, hs: hs, ah: ah, as: as, al: al, bh: bh, bs: bs, bl: bl, ch: bh, cs: bs, cl: bl };
  }
  var NPALETTES = [
    N('nothing', 'Nothing', 0, 0, 0, 0, 95, 357, 85, 48), N('mono', 'Mono', 0, 0, 0, 0, 95, 0, 0, 66),
    N('graphite', 'Graphite', 215, 7, 214, 10, 94, 24, 92, 56), N('bleu', 'Bleu', 222, 10, 220, 10, 94, 215, 90, 60),
    N('sauge', 'Sauge', 100, 6, 98, 8, 93, 140, 60, 50), N('ambre', 'Ambre', 30, 6, 40, 10, 94, 38, 95, 55),
    N('cockpit', 'Cockpit', 150, 6, 150, 8, 94, 150, 70, 48), N('rose', 'Rose', 320, 6, 320, 10, 94, 330, 85, 58)
  ];
  var WALLS = [['uni', 'Uni'], ['points', 'Points'], ['halo', 'Halo'], ['duo', 'Duo'], ['aube', 'Aube'], ['brume', 'Brume']];

  var DEFAULTS = {
    theme: 'dark', nPalId: 'nothing', nPal: null, wall: 'uni', veil: 35, jq: true, idle: false, hap: true,
    tabs: { shortcuts: true, setup: true, deezer: true, automobile: true, remote: true, fanatec: true },
    notch: { music: true, game: true }
  };

  // ── Stockage ──────────────────────────────────────────────────────────────────────────────────────
  function readJson(key, fallback) {
    try { var v = JSON.parse(localStorage.getItem(key)); return v == null ? fallback : v; } catch (e) { return fallback; }
  }
  function writeJson(key, value) { try { localStorage.setItem(key, JSON.stringify(value)); } catch (e) { /* stockage plein / refusé */ } }

  var S = readJson(KEY, {});
  if (!S || typeof S !== 'object') S = {};
  (function mergeDefaults() {
    var out = JSON.parse(JSON.stringify(DEFAULTS));
    Object.keys(DEFAULTS).forEach(function(k) {
      if (S[k] === undefined) return;
      if (k === 'tabs' || k === 'notch') { Object.keys(out[k]).forEach(function(t) { if (typeof S[k][t] === 'boolean') out[k][t] = S[k][t]; }); }
      else out[k] = S[k];
    });
    S = out;
  })();
  var customPals = readJson(KEY_PALS, []);
  if (!Array.isArray(customPals)) customPals = [];
  function save() { writeJson(KEY, S); }

  function builtins() { return NPALETTES; }
  function selId() { return S.nPalId; }
  function selDraft() { return S.nPal; }
  function setSel(id, pal) { S.nPalId = id; S.nPal = pal; }

  // ── Couleurs ──────────────────────────────────────────────────────────────────────────────────────
  function lum(r, g, b) {
    var f = function(v) { v /= 255; return v <= 0.03928 ? v / 12.92 : Math.pow((v + 0.055) / 1.055, 2.4); };
    return 0.2126 * f(r) + 0.7152 * f(g) + 0.0722 * f(b);
  }
  function hsl2rgb(h, s, l) {
    s /= 100; l /= 100;
    var k = function(n) { return (n + h / 30) % 12; }, a = s * Math.min(l, 1 - l);
    var f = function(n) { return l - a * Math.max(-1, Math.min(k(n) - 3, Math.min(9 - k(n), 1))); };
    return [f(0) * 255, f(8) * 255, f(4) * 255];
  }
  function hex2hsl(x) {
    var r = parseInt(x.substr(1, 2), 16) / 255, g = parseInt(x.substr(3, 2), 16) / 255, b = parseInt(x.substr(5, 2), 16) / 255;
    var mx = Math.max(r, g, b), mn = Math.min(r, g, b), l = (mx + mn) / 2, d = mx - mn, h = 0, sa = 0;
    if (d) {
      sa = d / (1 - Math.abs(2 * l - 1));
      h = mx === r ? ((g - b) / d) % 6 : (mx === g ? (b - r) / d + 2 : (r - g) / d + 4);
      h *= 60; if (h < 0) h += 360;
    }
    return { h: Math.round(h), s: Math.round(sa * 100), l: Math.round(l * 100) };
  }
  function hsl2hex(h, sa, l) {
    return '#' + hsl2rgb(h, sa, l).map(function(v) { return ('0' + Math.round(v).toString(16)).slice(-2); }).join('').toUpperCase();
  }
  // Codes affichés dans l'éditeur, dans l'ordre des champs (voir EDITOR_ROWS).
  function palHex(p) {
    return [hsl2hex(p.h, p.hs, 6), hsl2hex(p.ah, p.as, p.al), hsl2hex(p.bh, p.bs, p.bl)];
  }
  function allPals() { return builtins().concat(customPals); }
  function findPal(id) { return allPals().filter(function(p) { return p.id === id; })[0] || builtins()[0]; }
  // Texte posé sur une couleur : quasi noir ou blanc, celui qui contraste le plus (formule de la maquette).
  function onColor(h, s, l) {
    var c = hsl2rgb(h, s, l), L = lum(c[0], c[1], c[2]);
    return ((L + 0.05) / 0.0575 > 1.05 / (L + 0.05)) ? '#0b0d12' : '#ffffff';
  }

  // ── Application des réglages ──────────────────────────────────────────────────────────────────────
  function applyTheme(t) {
    root.setAttribute('data-theme', t === 'light' ? 'light' : 'dark');
    var meta = document.querySelector('meta[name="color-scheme"]');
    if (meta) meta.setAttribute('content', t === 'light' ? 'light' : 'dark');
  }
  function applyPal(p) {
    VAR_KEYS.forEach(function(k) { root.style.setProperty('--' + k, p[k]); });
    // En clair, l'encre (Principale 2) est assombrie par la CSS → texte clair dessus ;
    // la touche rouge est éclaircie de 6 points en sombre, assombrie de 8 en clair (comme nothing-tokens.css),
    // et son texte est choisi par contraste (accents clairs : Mono, Ambre → texte noir).
    var light = root.getAttribute('data-theme') === 'light';
    root.style.setProperty('--on-accent', light ? '#f6f3ec' : onColor(p.ah, p.as, p.al));
    var tl = Math.max(0, Math.min(100, p.bl + (light ? -8 : 6)));
    // Si ni le noir ni le blanc n'atteignent 4,5:1 sur la touche (ex. bleu moyen en clair), on décale sa
    // luminosité d'un point à la fois (assombrie en clair, éclaircie en sombre) jusqu'au seuil.
    for (var i = 0; i < 30 && bestRatio(p.bh, p.bs, tl) < 4.5; i++) tl = Math.max(0, Math.min(100, tl + (light ? -1 : 1)));
    root.style.setProperty('--tl', String(tl));
    root.style.setProperty('--on-touch', onColor(p.bh, p.bs, tl));
    applyText(p, light);
  }
  // Texte = Principale 2 (réponse N-Q5). Trois niveaux de la même teinte : --text, --text-2 (−17 points),
  // --text-3 (−40 points) en sombre ; en clair, valeurs inversées (texte foncé de la même teinte : 100 − l + 4,
  // puis +14 et +26 points). Chaque niveau est ensuite décalé d'un point à la fois jusqu'à son contraste
  // minimal sur la surface la plus claire (sombre) / la plus foncée (clair), --card2 : 7:1 pour le texte,
  // 6:1 pour --text-2, 4,5:1 pour --text-3 → lisible quelle que soit la Principale 2 choisie (même sombre).
  function applyText(p, light) {
    var s = Math.min(Number(p.as) || 0, 60);
    var surf = light ? hsl2rgb(p.h, 14, 87) : hsl2rgb(p.h, Math.min(Number(p.hs) || 0, 30), 15);
    var Ls = lum(surf[0], surf[1], surf[2]);
    function ratioL(l) { var c = hsl2rgb(p.ah, s, l), L = lum(c[0], c[1], c[2]); return (Math.max(L, Ls) + 0.05) / (Math.min(L, Ls) + 0.05); }
    function fit(l, target) {
      l = Math.max(0, Math.min(100, l));
      for (var i = 0; i < 100 && ratioL(l) < target; i++) l = Math.max(0, Math.min(100, l + (light ? -1 : 1)));
      return l;
    }
    var base = light ? 100 - p.al + 4 : p.al;
    var l1 = fit(base, 7), l2 = fit(light ? l1 + 14 : l1 - 17, 6), l3 = fit(light ? l1 + 26 : l1 - 40, 4.5);
    root.style.setProperty('--text', hsl2hex(p.ah, s, l1));
    root.style.setProperty('--text-2', hsl2hex(p.ah, s, l2));
    root.style.setProperty('--text-3', hsl2hex(p.ah, s, l3));
  }
  function bestRatio(h, s, l) {
    var c = hsl2rgb(h, s, l), L = lum(c[0], c[1], c[2]);
    var D = lum(11, 13, 18) + 0.05;                     // luminance exacte de #0b0d12 (texte foncé)
    return Math.max((L + 0.05) / D, 1.05 / (L + 0.05));
  }
  var veilEl = null, veilRaf = 0;
  function applyVeil() {
    // Opacité posée directement sur l'élément (une image par frame au plus) : aucune variable CSS héritée.
    if (!veilEl) {
      var shell = document.getElementById('app-shell');
      if (!shell) return;
      veilEl = document.createElement('div');
      veilEl.id = 'ox-veil';
      shell.insertBefore(veilEl, shell.firstChild);
    }
    if (veilRaf) return;
    veilRaf = requestAnimationFrame(function() {
      veilRaf = 0;
      veilEl.style.opacity = S.wall === 'uni' ? '0' : String(S.veil / 100);
    });
  }
  function applyWall(id) { root.setAttribute('data-wall', id); applyVeil(); }
  function applyJq(on) { root.setAttribute('data-jq', on ? 'soft' : 'color'); }
  function applyNotch() {
    var n = document.getElementById('header-notch');
    if (!n) return;
    n.classList.toggle('ox-no-music', !S.notch.music);
    n.classList.toggle('ox-no-game', !S.notch.game);
    // Mode « multi » (maquette) : les deux pastilles visibles → compactes. Le jeu n'a de pastille que s'il y a un jeu.
    var gameState = (window.UI && UI._notchState && UI._notchState.game) || 'idle';
    n.classList.toggle('ox-multi', S.notch.music && S.notch.game && gameState !== 'idle');
  }
  function firstVisibleTab() {
    for (var i = 0; i < TAB_IDS.length; i++) if (S.tabs[TAB_IDS[i]]) return TAB_IDS[i];
    return 'shortcuts';
  }
  function applyTabs() {
    TAB_IDS.forEach(function(id) {
      var btn = document.querySelector('.tab-nav__btn[data-tab="' + id + '"]');
      if (btn) btn.hidden = !S.tabs[id];
    });
    var rail = document.querySelector('.tab-nav__rail');
    if (rail) rail.style.setProperty('--rail-n', TAB_IDS.filter(function(id) { return S.tabs[id]; }).length);
    if (typeof setActiveNavButton === 'function' && window.State && State.activeTab) setActiveNavButton(State.activeTab);
  }
  function applyAll() {
    applyTheme(S.theme);
    applyPal(currentPal());
    applyWall(S.wall); applyVeil(); applyJq(S.jq); applyNotch(); armIdle();
    // Les boutons du rail peuvent ne pas encore exister selon l'ordre de chargement : on réessaie à DOMContentLoaded.
    applyTabs();
  }

  // ── Écran de veille ───────────────────────────────────────────────────────────────────────────────
  var idleEl = null, idleTimer = null, clockTimer = null;
  function pad2(n) { return (n < 10 ? '0' : '') + n; }
  function paintIdle() {
    if (!idleEl) return;
    var d = new Date();
    idleEl.querySelector('.ox-idle__clock').textContent = pad2(d.getHours()) + ':' + pad2(d.getMinutes());
    var date = d.toLocaleDateString('fr-FR', { weekday: 'long', day: 'numeric', month: 'long' });
    idleEl.querySelector('.ox-idle__date').textContent = date;
    var m = (window.State && State.mediaState) || {};
    var np = idleEl.querySelector('.ox-idle__np');
    if (m.title) {
      np.hidden = false;
      idleEl.querySelector('.ox-idle__np-t').textContent = m.title;
      idleEl.querySelector('.ox-idle__np-s').textContent = m.artist || '';
    } else {
      np.hidden = true;
    }
  }
  function buildIdle() {
    if (idleEl) return idleEl;
    var shell = document.getElementById('app-shell');
    if (!shell) return null;
    idleEl = document.createElement('div');
    idleEl.id = 'ox-idle';
    idleEl.className = 'ox-idle';
    idleEl.setAttribute('role', 'dialog');
    idleEl.setAttribute('aria-label', 'Écran de veille');
    idleEl.setAttribute('aria-hidden', 'true');
    idleEl.innerHTML =
      '<div class="ox-idle__clock">--:--</div>' +
      '<div class="ox-idle__date"></div>' +
      '<div class="ox-idle__np" hidden><span class="ox-idle__np-ic"><svg class="ox-ic" aria-hidden="true"><use href="#i-music"/></svg></span>' +
        '<span class="ox-idle__np-txt"><b class="ox-idle__np-t"></b><em class="ox-idle__np-s"></em></span></div>' +
      '<div class="ox-idle__hint">Touchez l\'écran pour revenir</div>';
    idleEl.addEventListener('click', hideIdle);
    shell.appendChild(idleEl);
    return idleEl;
  }
  function showIdle() {
    if (!buildIdle()) return;
    paintIdle();
    idleEl.classList.add('is-on');
    idleEl.setAttribute('aria-hidden', 'false');
    clearInterval(clockTimer);
    clockTimer = setInterval(paintIdle, 15000);
  }
  function hideIdle() {
    if (!idleEl) return;
    idleEl.classList.remove('is-on');
    idleEl.setAttribute('aria-hidden', 'true');
    clearInterval(clockTimer);
    armIdle();
  }
  function idleBlocked() {
    // Jamais pendant un jeu en cours, ni sur les écrans de course (pilotage : l'écran ne doit jamais se couvrir).
    var tab = window.State && State.activeTab;
    return !!(window.State && State.steamRunning) || RACE_TABS.indexOf(tab) !== -1 || document.body.classList.contains('automobile-fullscreen');
  }
  function armIdle() {
    clearTimeout(idleTimer);
    if (!S.idle) return;
    idleTimer = setTimeout(function() { if (idleBlocked()) armIdle(); else showIdle(); }, IDLE_DELAY_MS);
  }
  document.addEventListener('pointerdown', function() {
    if (!idleEl || !idleEl.classList.contains('is-on')) armIdle();
  }, true);

  // ── Retour tactile (amélioration A5) ──────────────────────────────────────────────────────────────
  // Vibration courte à l'appui sur un élément interactif (10 ms), marquée pour les actions destructives et les
  // confirmations (15-60-15 ms). Jamais sur le pavé tactile de Remote (geste continu), les curseurs (glisser) ni les
  // écrans de course (Cockpit / Endurance / Automobile : non modifiés). Désactivable dans Réglages > Disposition.
  // navigator.vibrate est ignoré par les navigateurs qui ne le gèrent pas, et par Chrome tant que la page n'a jamais
  // été touchée (activation utilisateur) : le tout premier appui ne vibre donc pas.
  var HAP_TARGET = 'button, a[href], [role=button], [role=switch], .rc-app-tile, .rc-game-card, .rc-macro-tile, .net-card, .close-badge, .rt-key, .notch__half';
  var HAP_SKIP = '#rt-touchpad, input, select, textarea, .rc-app-tile--empty, [disabled], [aria-disabled=true], #tab-dashboard, #tab-endurance, #tab-automobile';
  var HAP_STRONG = '.btn--danger, .ox-pbtn--danger, .notch-menu__quit-btn, #shortcuts-confirm-modal .btn--primary, #setup-confirm-modal .btn--primary';
  var hapLast = 0;
  function haptic(e) {
    if (!S.hap || typeof navigator.vibrate !== 'function' || document.body.classList.contains('automobile-fullscreen')) return;
    var t = e.target && e.target.closest ? e.target.closest(HAP_TARGET) : null;
    if (!t || e.target.closest(HAP_SKIP) || t.closest(HAP_SKIP)) return;
    var now = Date.now();
    if (now - hapLast < 60) return;                      // un seul retour par appui, même multi-doigts
    hapLast = now;
    try { navigator.vibrate(t.matches(HAP_STRONG) ? [15, 60, 15] : 10); } catch (err) { /* ignoré */ }
  }
  document.addEventListener('pointerdown', haptic, { capture: true, passive: true });

  // ── Interface de l'onglet Réglages ────────────────────────────────────────────────────────────────
  var bound = false, tabRoot = null, curPage = '', draft = null;

  function q(sel) { return tabRoot ? tabRoot.querySelector(sel) : null; }
  function qa(sel) { return tabRoot ? Array.prototype.slice.call(tabRoot.querySelectorAll(sel)) : []; }

  function showPage(page) {
    curPage = page || '';
    if (tabRoot) tabRoot.setAttribute('data-page', curPage);
    if (curPage === 'bbox' && window.ButtonBoxSettings) window.ButtonBoxSettings.open();     // C4
    if (curPage === 'widgets' && window.WidgetsSettings) window.WidgetsSettings.open();
  }

  function setToggle(btn, on) {
    btn.classList.toggle('on', !!on);
    btn.setAttribute('aria-checked', on ? 'true' : 'false');
  }
  function syncControls() {
    qa('[data-th]').forEach(function(b) { b.setAttribute('aria-pressed', b.getAttribute('data-th') === S.theme ? 'true' : 'false'); b.classList.toggle('on', b.getAttribute('data-th') === S.theme); });
    qa('[data-pal]').forEach(function(c) { var on = c.getAttribute('data-pal') === selId(); c.classList.toggle('on', on); c.setAttribute('aria-pressed', on ? 'true' : 'false'); });
    qa('[data-wall]').forEach(function(c) { if (!c.classList.contains('wall-card')) return; var on = c.getAttribute('data-wall') === S.wall; c.classList.toggle('on', on); c.setAttribute('aria-pressed', on ? 'true' : 'false'); });
    var veil = q('#rgx-veil'); if (veil) { veil.value = S.veil; q('#rgx-veil-v').textContent = S.veil + ' %'; veilFill(veil); }
    var jq = q('#rgx-jq'); if (jq) setToggle(jq, S.jq);
    var hap = q('#rgx-hap'); if (hap) setToggle(hap, S.hap);
    var idle = q('#rgx-idle'); if (idle) setToggle(idle, S.idle);
    // Bascules automatiques vers la course : réglage du SERVEUR (docs/ipad/TRANSITIONS.md, T-35), pas de la tablette
    var auto = q('#rgx-autoswitch'); if (auto) setToggle(auto, !(window.State && State.raceState && State.raceState.auto_switch === false));
    // Annonces vocales (phase 6 du dash simplifié) : réglage du SERVEUR, renvoyé dans race.state
    var voiceTog = q('#rgx-voice'); if (voiceTog) setToggle(voiceTog, !(window.State && State.raceState && State.raceState.voice === false));
    qa('[data-tabtog]').forEach(function(b) { setToggle(b, S.tabs[b.getAttribute('data-tabtog')]); });
    qa('[data-nx]').forEach(function(b) { setToggle(b, S.notch[b.getAttribute('data-nx')]); });
    var del = q('#rgx-pal-del'); if (del) del.hidden = !/^u/.test(selId());
    var swatches = palHex(currentPal());
    qa('.rgx-pe-in').forEach(function(inp, i) { if (document.activeElement !== inp && !inp.classList.contains('bad')) inp.value = swatches[i]; paintSw(i); });
  }
  function currentPal() { return selId() === 'draft' && selDraft() ? selDraft() : findPal(selId()); }

  // Champs de l'éditeur : [libellé, exemple, nom accessible].
  var EDITOR_ROWS = [
    ['Principale 1', '#0F0F0F', 'Principale 1 : fond'],
    ['Principale 2', '#F2F2F0', 'Principale 2 : texte et éléments actifs'],
    ['Accent', '#E8222C', 'Accent : états et actions']
  ];
  function renderEditorRows() {
    var box = q('#rgx-pe-rows');
    if (!box) return;
    box.innerHTML = EDITOR_ROWS.map(function(r, i) {
      return '<label class="rgx-pe__row"><i class="rgx-pe__sw" id="rgx-sw' + i + '"></i><span>' + r[0] + '</span>' +
        '<input class="rgx-pe-in" data-i="' + i + '" type="text" maxlength="7" inputmode="none" spellcheck="false" autocomplete="off" placeholder="' + r[1] + '" aria-label="' + r[2] + '"></label>';
    }).join('');
    var sub = q('#rgx-pe-sub');
    if (sub) sub.textContent = EDITOR_ROWS.length + ' couleurs · code hexadécimal';
  }
  function paintSw(i) {
    var inp = q('.rgx-pe-in[data-i="' + i + '"]'), sw = q('#rgx-sw' + i);
    if (!inp || !sw) return;
    var v = inp.value.trim(); if (v && v[0] !== '#') v = '#' + v;
    if (/^#[0-9a-fA-F]{6}$/.test(v)) sw.style.background = v;
  }

  function palCardHtml(p) {
    var st = VAR_KEYS.map(function(k) { return '--' + k + ':' + p[k]; }).join(';');
    return '<button class="rgx-pal" type="button" data-pal="' + p.id + '" style="' + st + '" aria-pressed="false">' +
      '<span class="rgx-pal__sw"></span><b>' + p.n + '</b>' +
      '<span class="rgx-ck"><svg class="ox-ic" aria-hidden="true"><use href="#i-check"/></svg></span></button>';
  }
  function renderPals() {
    var grid = q('#rgx-pal-grid');
    if (grid) grid.innerHTML = allPals().map(palCardHtml).join('');
    syncControls();
  }
  function renderWalls() {
    var grid = q('#rgx-wall-grid');
    if (!grid) return;
    grid.innerHTML = WALLS.map(function(w) {
      return '<button class="wall-card rgx-wall" type="button" data-wall="' + w[0] + '" aria-pressed="false">' +
        '<span class="rgx-wall__thumb"><i class="rgx-wall__bg" data-wall="' + w[0] + '"></i></span><b>' + w[1] + '</b>' +
        '<span class="rgx-ck"><svg class="ox-ic" aria-hidden="true"><use href="#i-check"/></svg></span></button>';
    }).join('');
    syncControls();
  }

  function setPal(id) {
    var p = findPal(id);
    setSel(p.id, null); save();
    applyPal(p); syncControls();
    qa('.rgx-pe-in').forEach(function(i) { i.classList.remove('bad'); });
  }
  function readEditor() {
    var out = [], ok = true;
    qa('.rgx-pe-in').forEach(function(inp) {
      var v = inp.value.trim(); if (v && v[0] !== '#') v = '#' + v;
      var good = /^#[0-9a-fA-F]{6}$/.test(v);
      inp.classList.toggle('bad', !good && v.length > 1);
      if (!good) ok = false;
      out.push(good ? hex2hsl(v) : null);
    });
    return ok ? out : null;
  }
  function onEditorInput() {
    qa('.rgx-pe-in').forEach(function(_, i) { paintSw(i); });
    var c = readEditor();
    if (!c) return;
    // Principale 1 → teinte / saturation du fond (la luminosité est dérivée par la CSS) ; c* = miroir de l'accent.
    draft = { id: 'draft', n: 'Perso', v: 3, h: c[0].h, hs: Math.min(c[0].s, 30), ah: c[1].h, as: c[1].s, al: c[1].l, bh: c[2].h, bs: c[2].s, bl: c[2].l, ch: c[2].h, cs: c[2].s, cl: c[2].l };
    setSel('draft', draft); save();
    applyPal(draft);
    qa('[data-pal]').forEach(function(card) { card.classList.remove('on'); card.setAttribute('aria-pressed', 'false'); });
    var del = q('#rgx-pal-del'); if (del) del.hidden = true;
  }
  function savePalette() {
    var p = JSON.parse(JSON.stringify(currentPal()));
    p.id = 'u' + Date.now(); p.n = 'Perso ' + (customPals.length + 1);
    p.v = 3;
    if (customPals.length >= 8) customPals.shift();
    customPals.push(p); writeJson(KEY_PALS, customPals);
    renderPals(); setPal(p.id);
  }
  function deletePalette() {
    customPals = customPals.filter(function(p) { return p.id !== selId(); });
    writeJson(KEY_PALS, customPals);
    renderPals(); setPal(builtins()[0].id);
  }

  // Clavier hexadécimal : saisie dans le champ sélectionné (les champs n'ouvrent pas le clavier du système).
  var hexTarget = null;
  function buildHexpad() {
    var pad = q('#rgx-hexpad');
    if (!pad || pad.childNodes.length) return;
    var keys = ['1', '2', '3', '4', '5', '6', 'A', 'B', 'C', '7', '8', '9', '0', 'D', 'E', 'F', '#', '⌫'];
    pad.innerHTML = keys.map(function(k) { return '<button type="button" class="rgx-hk' + (k === '⌫' ? ' rgx-hk--w' : '') + '" data-hk="' + k + '"' + (k === '⌫' ? ' aria-label="Effacer"><svg class="ox-ic" aria-hidden="true"><use href="#i-backspace"/></svg>' : '>' + k) + '</button>'; }).join('');
  }
  function hexKey(k) {
    if (!hexTarget) hexTarget = q('.rgx-pe-in[data-i="0"]');
    var v = hexTarget.value;
    if (k === '⌫') v = v.slice(0, -1);
    else if (v.length < 7) v += k;
    hexTarget.value = v;
    onEditorInput();
  }

  function setTab(id, on) {
    if (!on && TAB_IDS.filter(function(t) { return S.tabs[t]; }).length <= 1) return;   // toujours au moins un onglet
    S.tabs[id] = on; save();
    applyTabs();
    if (!on && window.State && State.activeTab === id && typeof activateTab === 'function') activateTab(firstVisibleTab());
    syncControls();
  }

  function onClick(e) {
    var t = e.target;
    var el;
    if ((el = t.closest('[data-go]'))) { showPage(el.getAttribute('data-go')); return; }
    if (t.closest('.rgx-back')) { showPage(''); return; }
    // A3 : page « Aperçu des états » — notifications d'exemple (rien n'est envoyé au PC)
    if ((el = t.closest('[data-toast]'))) {
      var err = el.getAttribute('data-toast') === 'error';
      if (window.UI && UI.showToast) UI.showToast(err ? 'Échec : le PC n\'a pas répondu' : 'Réglage enregistré', err ? 'error' : 'info');
      return;
    }
    if ((el = t.closest('[data-th]'))) { S.theme = el.getAttribute('data-th'); save(); applyTheme(S.theme); applyPal(currentPal()); syncControls(); return; }
    if ((el = t.closest('.rgx-pal'))) { setPal(el.getAttribute('data-pal')); return; }
    if ((el = t.closest('.rgx-wall'))) { S.wall = el.getAttribute('data-wall'); save(); applyWall(S.wall); syncControls(); return; }
    if (t.closest('#rgx-jq')) { S.jq = !S.jq; save(); applyJq(S.jq); syncControls(); return; }
    if (t.closest('#rgx-hap')) { S.hap = !S.hap; save(); syncControls(); if (S.hap) haptic({ target: t }); return; }
    if (t.closest('#rgx-idle')) { S.idle = !S.idle; save(); armIdle(); syncControls(); return; }
    if (t.closest('#rgx-idle-preview')) { showIdle(); return; }
    if (t.closest('#rgx-voice')) {
      var vOn = !(window.State && State.raceState && State.raceState.voice === false);
      if (typeof send === 'function') send({ type: 'voice.enabled', enabled: !vOn });      // le serveur répond par race.state → syncControls
      return;
    }
    if (t.closest('#rgx-autoswitch')) {
      var cur = !(window.State && State.raceState && State.raceState.auto_switch === false);
      if (typeof send === 'function') send({ type: 'race.auto_switch', enabled: !cur });   // le serveur répond par race.state → syncControls
      return;
    }
    if ((el = t.closest('[data-tabtog]'))) { setTab(el.getAttribute('data-tabtog'), !S.tabs[el.getAttribute('data-tabtog')]); return; }
    if ((el = t.closest('[data-nx]'))) { var k = el.getAttribute('data-nx'); S.notch[k] = !S.notch[k]; save(); applyNotch(); syncControls(); return; }
    if (t.closest('#rgx-pal-save')) { savePalette(); return; }
    if (t.closest('#rgx-pal-del')) { deletePalette(); return; }
    if ((el = t.closest('[data-hk]'))) { hexKey(el.getAttribute('data-hk')); return; }
  }

  // niveau du curseur en variable --p (0-100) : remplissage en points de la peau Nothing
  function veilFill(inp) { inp.style.setProperty('--p', ((inp.value - inp.min) / (inp.max - inp.min) * 100).toFixed(1)); }

  function bind() {
    tabRoot = document.getElementById('settings-root');
    if (!tabRoot || bound) return;
    bound = true;
    renderEditorRows(); renderPals(); renderWalls(); buildHexpad();
    tabRoot.addEventListener('click', onClick);
    var veil = q('#rgx-veil');
    if (veil) veil.addEventListener('input', function() { S.veil = parseInt(veil.value, 10) || 0; save(); applyVeil(); q('#rgx-veil-v').textContent = S.veil + ' %'; veilFill(veil); });
    qa('.rgx-pe-in').forEach(function(inp) {
      inp.addEventListener('input', onEditorInput);
      inp.addEventListener('focus', function() { hexTarget = inp; });
    });
    showPage('');
    syncControls();
  }

  // Ouverture depuis le bouton du header (toujours sur la liste d'accueil)
  function open() {
    if (typeof activateTab === 'function') activateTab('settings').then(function() { bind(); showPage(''); syncControls(); });
  }
  var headerBtnDone = false;
  function initHeaderButton() {
    var btn = document.getElementById('header-settings-btn');
    if (!btn || headerBtnDone) return;
    headerBtnDone = true;
    btn.addEventListener('click', open);
  }

  window.CockpitSettings = { applyNotch: applyNotch, bind: bind, open: open, state: function() { return S; }, showIdle: showIdle, hideIdle: hideIdle, syncControls: syncControls, applyAll: applyAll };

  applyAll();
  document.addEventListener('DOMContentLoaded', function() { applyTabs(); applyNotch(); initHeaderButton(); });
  if (document.readyState !== 'loading') { initHeaderButton(); }
})();
