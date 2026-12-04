/* Sonde de la boîte noire (2026-12-04), Samsung et iPad. ES5 (Safari 15). Chargée en premier pour voir les erreurs.
 *
 * Envoie au PC (POST /api/diag/client) : les erreurs et avertissements JavaScript, et, pendant un relevé seulement,
 * ce que l'écran affiche et les textes coupés. Le PC répond s'il enregistre : au repos, un simple appel toutes les 10 s.
 * La sonde ne doit jamais gêner l'application : tout est protégé et rien n'est modifié à l'écran.
 */
(function () {
  'use strict';
  var FAST = 2000, SLOW = 10000, MAX_ERRORS = 20;
  var errors = [], recording = false, timer = null, busy = false;
  var device = location.pathname.indexOf('combine') !== -1 ? 'ipad' : 'samsung';
  if (location.search.indexOf('observateur') !== -1) device += '-pc';        // page ouverte sur le PC pour observer : ne pas la confondre

  function note(text) {
    if (errors.length < MAX_ERRORS) errors.push(String(text).slice(0, 300));
  }
  window.addEventListener('error', function (e) {
    note((e.message || 'erreur') + (e.filename ? ' @ ' + e.filename.split('/').pop() + ':' + e.lineno : ''));
  });
  window.addEventListener('unhandledrejection', function (e) { note('promesse refusée : ' + (e.reason && e.reason.message || e.reason)); });
  ['error', 'warn'].forEach(function (level) {
    var original = console[level];
    console[level] = function () {
      try { note('console.' + level + ' : ' + Array.prototype.join.call(arguments, ' ')); } catch (err) { /* rien */ }
      return original.apply(console, arguments);
    };
  });

  function token() {
    var t = window.AUTH_TOKEN;
    if (t && t.indexOf('__') !== 0) return t;
    return (location.search.match(/[?&]token=([^&]+)/) || [])[1] || '';
  }

  /* L'écran réellement affiché : la page de course ouverte, sinon l'onglet actif. */
  function view() {
    var el;
    if (device === 'ipad') {
      el = document.querySelector('[id^="tab-"].on') || document.body;
      return { root: el, name: el.id || 'page' };
    }
    var name = (typeof State !== 'undefined' && State.activeTab) || '';
    el = (name === 'endurance' && document.getElementById('en-root')) || document.getElementById('tab-' + name) || document.body;
    return { root: el, name: name || 'page' };
  }

  function describe(report) {
    var v = view(), fields = {}, cut = [], count = 0, all = v.root.querySelectorAll('*'), i, el, text, key, parent, box;
    for (i = 0; i < all.length && i < 1500; i++) {
      el = all[i];
      if (el.children.length || !el.getClientRects().length) continue;
      text = (el.textContent || '').trim();
      if (!text) continue;
      parent = el; key = '';
      while (parent && parent !== v.root && !key) {
        key = parent.id || (parent.getAttribute && (parent.getAttribute('data-e') || parent.getAttribute('data-b'))) || '';
        parent = parent.parentNode;
      }
      if (key && count < 150) {
        if (fields[key] === undefined) { fields[key] = text.slice(0, 60); count++; }
        else if (fields[key].length < 60) fields[key] += ' | ' + text.slice(0, 30);
      }
      box = el.getBoundingClientRect();
      // « … » voulu : un texte raccourci avec points de suspension n'est pas un défaut
      if (cut.length < 10 && ((el.clientWidth && el.scrollWidth > el.clientWidth + 1 && getComputedStyle(el).textOverflow !== 'ellipsis') || box.right > window.innerWidth + 1 || box.bottom > window.innerHeight + 1)) {
        cut.push('#' + (el.id || key || el.className) + ' ' + text.slice(0, 30));
      }
    }
    report.tab = v.name;
    report.size = window.innerWidth + 'x' + window.innerHeight;
    report.fields = fields;
    report.cut = cut;
    report.text = (v.root.innerText || '').replace(/\n+/g, ' · ').slice(0, 3000);
  }

  function plan(delay) {
    clearTimeout(timer);
    timer = setTimeout(send, delay);
  }

  function send() {
    if (busy || document.hidden || !window.fetch) { plan(SLOW); return; }
    var report = { device: device, errors: errors.slice(0) };
    try { if (recording) describe(report); } catch (err) { report.errors.push('sonde : ' + err.message); }
    var sentErrors = report.errors.length;
    busy = true;
    fetch('/api/diag/client?token=' + encodeURIComponent(token()), { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(report) })
      .then(function (r) { if (!r.ok) throw new Error('refus'); return r.json(); })
      .then(function (answer) {
        busy = false;
        var was = recording;
        recording = !!answer.recording;
        if (recording) errors.splice(0, sentErrors);                 // gardées tant qu'aucun relevé ne les a reçues
        plan(recording ? (was ? FAST : 200) : SLOW);
      })
      .catch(function () { busy = false; recording = false; plan(SLOW); });
  }

  plan(1000);
})();
