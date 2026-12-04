/* Combiné iPad (écran esclave vertical) — NOYAU. Chantier docs/ipad/ (JOURNAL-combine-ipad.md, TRANSITIONS.md).
 * ES5 uniquement (WebKit de Safari 15).
 *
 * DEUX MODES (S3) :
 *   wait   — « maître absent » : aucune Samsung connectée, ou serveur injoignable (D4 : le combiné ne marche pas sans maître) ;
 *   active — onglets + barre du bas toujours visible.
 *
 * ÉTAT « COURSE » : décidé par le SERVEUR (core/race_state.py, message `race.state`), jamais déduit ici d'un délai.
 *   Au passage ATTENTE → LIVE (champ `switch` vrai : front montant ET bascules automatiques actives dans Réglages),
 *   l'iPad bascule sur l'onglet marqué `autoOnLive` (Course). Tout autre message ne change jamais d'onglet.
 *
 * REGISTRE D'ONGLETS : chaque onglet est un fichier js/combine-tab-XXX.js qui appelle
 *   Combine.registerTab({ id, label, order, icon, header, autoOnLive, onShow, onHide, onRace(live, msg), longPress })
 *   (`icon` = tracés SVG 24×24 de la barre du bas ; `header` vrai = en-tête commun au-dessus du panneau : titre, liaison, heure)
 * et dispose d'une <section class="tabpanel" id="tab-XXX"> dans combine.html. La barre du bas se construit toute seule.
 *
 * SERVICES POUR LES ONGLETS : Combine.send(obj), .on(type, fn) (messages du WebSocket principal), .onConnect(fn),
 *   .onTick(fn) (1 s), .toast(texte), .setKeysShown(bool), .raceLive(), .raceSince() ; Combine.state (inspection, tests).
 */
(function () {
  'use strict';

  var TOKEN = window.AUTH_TOKEN && window.AUTH_TOKEN.indexOf('__') !== 0 ? window.AUTH_TOKEN
    : ((location.search.match(/[?&]token=([^&]+)/) || [])[1] || '');
  var WS_BASE = (location.protocol === 'https:' ? 'wss://' : 'ws://') + location.host;
  var TAB_KEY = 'combine_tab', DEFAULT_TAB = 'media';

  var S = {
    linked: false,        // WebSocket principal ouvert
    master: false,        // au moins un maître connecté
    game: null,           // jeu détecté par le PC (game.state)
    race: null,           // dernier race.state reçu
    raceAt: 0,            // heure locale de sa réception
    mode: null,           // wait | active
    tab: null             // identifiant de l'onglet affiché
  };
  var tabs = [], handlers = {}, connectFns = [], tickFns = [];

  function $(s) { return document.querySelector(s); }
  function $$(s) { return [].slice.call(document.querySelectorAll(s)); }

  // ═══ Services pour les onglets ═══
  var mainWs = null, mainRetry = 0;
  function send(o) { if (mainWs && mainWs.readyState === 1) mainWs.send(JSON.stringify(o)); }
  function on(type, fn) { (handlers[type] = handlers[type] || []).push(fn); }

  var toastTimer = null;
  function toast(text) {
    var t = $('#toast');
    t.textContent = text; t.classList.add('show');
    clearTimeout(toastTimer); toastTimer = setTimeout(function () { t.classList.remove('show'); }, 2500);
  }

  // Lettres des touches sur les boutons (appui long sur l'onglet Course, ou bouton « Touches » de la Samsung) ; choix gardé.
  function setKeysShown(on) {
    document.body.classList.toggle('keys-on', !!on);
    try { localStorage.setItem('combine_keys_on', on ? '1' : '0'); } catch (e) { /* ignoré */ }
  }
  try { if (localStorage.getItem('combine_keys_on') === '1') document.body.classList.add('keys-on'); } catch (e) { /* ignoré */ }

  function raceLive() { return !!(S.race && S.race.state === 'live'); }
  /* Heure locale du début de l'état courant : le serveur donne l'âge (`age`), les horloges des tablettes ne sont pas fiables. */
  function raceSince() { return S.race ? S.raceAt - (typeof S.race.age === 'number' ? S.race.age : 0) * 1000 : 0; }

  // ═══ Registre d'onglets et barre du bas ═══
  function registerTab(def) {
    if (!def || !def.id) return;
    tabs.push(def);
    tabs.sort(function (a, b) { return (a.order || 0) - (b.order || 0); });
  }
  function tabById(id) { for (var i = 0; i < tabs.length; i++) if (tabs[i].id === id) return tabs[i]; return null; }
  function autoTab() { for (var i = 0; i < tabs.length; i++) if (tabs[i].autoOnLive) return tabs[i]; return null; }

  function selectTab(id) {
    var next = tabById(id) || tabs[0];
    if (!next) return;
    var prev = tabById(S.tab);
    if (prev && prev !== next && prev.onHide) prev.onHide();
    S.tab = next.id;
    $('#hd').hidden = !next.header;
    $('#hd-title').textContent = next.label;
    paintClock();
    $$('.tabpanel').forEach(function (p) { p.classList.toggle('on', p.id === 'tab-' + next.id); });
    $$('#nav [data-tab]').forEach(function (b) { b.classList.toggle('on', b.getAttribute('data-tab') === next.id); });
    try { localStorage.setItem(TAB_KEY, next.id); } catch (e) { /* ignoré */ }
    if (prev !== next && next.onShow) next.onShow();
  }

  function buildNav() {
    var nav = $('#nav');
    nav.innerHTML = '';
    tabs.forEach(function (t) {
      var b = document.createElement('button'), timer = null, fired = false;
      b.type = 'button';
      b.className = 'tab';
      b.setAttribute('data-tab', t.id);
      b.setAttribute('aria-label', t.label);
      b.innerHTML = '<svg class="ic" viewBox="0 0 24 24" aria-hidden="true">' + (t.icon || '<circle cx="12" cy="12" r="8"/>') + '</svg><em></em>';
      b.querySelector('em').textContent = t.label;
      b.addEventListener('click', function () {
        if (fired) { fired = false; return; }          // le doigt est resté posé : c'était un appui long, pas un changement d'onglet
        selectTab(t.id);
      });
      if (t.longPress) {                // appui long (0,6 s) : action cachée de l'onglet
        b.addEventListener('pointerdown', function () { fired = false; timer = setTimeout(function () { timer = null; fired = true; t.longPress(); }, 600); });
        var cancel = function () { if (timer) { clearTimeout(timer); timer = null; } };
        b.addEventListener('pointerup', cancel); b.addEventListener('pointercancel', cancel); b.addEventListener('pointerleave', cancel);
      }
      nav.appendChild(b);
    });
  }

  // ═══ En-tête commun (comme la Samsung) : heure et date de la tablette ═══
  var DAYS = ['Dimanche', 'Lundi', 'Mardi', 'Mercredi', 'Jeudi', 'Vendredi', 'Samedi'];
  var MONTHS = ['janvier', 'février', 'mars', 'avril', 'mai', 'juin', 'juillet', 'août', 'septembre', 'octobre', 'novembre', 'décembre'];
  function paintClock() {
    var d = new Date(), h = $('#hd-time'), day = $('#hd-date');
    if (!h) return;
    var time = ('0' + d.getHours()).slice(-2) + ':' + ('0' + d.getMinutes()).slice(-2);
    var date = DAYS[d.getDay()] + ' ' + d.getDate() + ' ' + MONTHS[d.getMonth()];
    if (h.textContent !== time) h.textContent = time;
    if (day.textContent !== date) day.textContent = date;
  }

  // ═══ Modes ═══
  function enterActive() {
    var saved = null;
    try { saved = localStorage.getItem(TAB_KEY); } catch (e) { /* ignoré */ }
    var live = autoTab();
    // T-02 : Course si la course est en cours, sinon le dernier onglet utilisé (défaut Média)
    selectTab(raceLive() && live ? live.id : (tabById(saved) ? saved : DEFAULT_TAB));
  }
  function render() {
    var mode = (!S.linked || !S.master) ? 'wait' : 'active';
    if (mode !== S.mode) {
      var was = S.mode;
      S.mode = mode;
      document.body.className = document.body.className.replace(/\bmode-\w+/g, '').trim() + ' mode-' + mode;
      if (mode === 'active') enterActive();
      else if (was === 'active') { var cur = tabById(S.tab); if (cur && cur.onHide) cur.onHide(); S.tab = null; }
    }
    if (mode === 'wait') {
      $('#wait-t').textContent = S.linked ? 'En attente du maître' : 'Connexion au PC…';
      $('#wait-p').textContent = S.linked
        ? 'Ouvrez Cockpit OS sur la tablette principale. Ce combiné se réveille tout seul dès qu\'elle est connectée.'
        : 'Le serveur Cockpit OS ne répond pas. Nouvel essai automatique.';
    }
  }

  // ═══ Liaison principale ═══
  function connectMain() {
    var ws;
    try { ws = new WebSocket(WS_BASE + '/ws?token=' + encodeURIComponent(TOKEN)); } catch (e) { retryMain(); return; }
    mainWs = ws;
    ws.onopen = function () {
      mainRetry = 0; S.linked = true;
      send({ type: 'device.hello', role: 'slave' });
      send({ type: 'game.state.request' });
      send({ type: 'race.state.request' });
      connectFns.forEach(function (fn) { fn(); });
      render();
    };
    ws.onmessage = function (ev) {
      var d; try { d = JSON.parse(ev.data); } catch (e) { return; }
      onMain(d);
    };
    ws.onclose = function () {
      if (ws !== mainWs) return;
      S.linked = false; S.master = false; render(); retryMain();
    };
    ws.onerror = function () { /* onclose suit */ };
  }
  function retryMain() {
    mainRetry++;
    setTimeout(connectMain, Math.min(1000 * Math.pow(1.5, mainRetry - 1), 8000));
  }

  function onRace(d) {
    S.race = d; S.raceAt = Date.now();
    var live = raceLive();
    tabs.forEach(function (t) { if (t.onRace) t.onRace(live, d); });
    if (d.switch && S.mode === 'active') { var t = autoTab(); if (t) selectTab(t.id); }     // T-10 : front montant seulement
  }

  function onMain(d) {
    switch (d.type) {
      case 'device.welcome':
        if (d.keys_shown === true) setKeysShown(true);
        S.master = !!d.master; render(); break;
      case 'devices.presence':
        S.master = !!d.master; render(); break;
      case 'buttonbox.keys':                // bouton « Touches » d'Endurance sur la Samsung
        setKeysShown(!!d.show); break;
      case 'game.state':
        S.game = d.running || null; break;
      case 'race.state':
        onRace(d); break;
    }
    var list = handlers[d.type];
    if (list) for (var i = 0; i < list.length; i++) list[i](d);
  }

  // ═══ Démarrage ═══
  function start() {
    buildNav();
    // Pas de zoom ni de menu au toucher long (Kiosk Browser / WebKit 15)
    document.addEventListener('gesturestart', function (e) { e.preventDefault(); });
    document.addEventListener('contextmenu', function (e) { e.preventDefault(); });
    setInterval(function () { paintClock(); tickFns.forEach(function (fn) { fn(); }); }, 1000);
    render();
    connectMain();
  }

  window.Combine = {
    state: S, start: start, send: send, on: on, toast: toast, setKeysShown: setKeysShown,
    registerTab: registerTab, selectTab: selectTab, raceLive: raceLive, raceSince: raceSince,
    onConnect: function (fn) { connectFns.push(fn); },
    onTick: function (fn) { tickFns.push(fn); },
    tabs: function () { return tabs.slice(); }
  };
})();
