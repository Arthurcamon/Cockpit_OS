/**
 * Cockpit OS — Réglages › Touches de la button box du combiné iPad (C4, 2026-11-26).
 *
 * Le serveur (services/scancode_input.py) donne la liste des boutons (`buttonbox.settings`) et enregistre un changement
 * (`buttonbox.set`) dans buttonbox_config.json après l'avoir contrôlé ; l'iPad reçoit aussitôt les nouvelles lettres.
 * La touche se choisit au toucher dans une grille : aucun clavier à l'écran.
 */
'use strict';

window.ButtonBoxSettings = (function () {
  var NAMES = { pit_limiter: 'Limiteur stand', headlights: 'Phares', wipers: 'Essuie-glace', pit_request: 'Demande d\'arrêt',
                ffb_reset: 'Reset FFB', ignition: 'Contact', starter: 'Démarreur', escape: 'Échap (menu du jeu)',
                seat_fov_down: 'Siège : vision −', seat_fov_up: 'Siège : vision +', seat_back: 'Siège : reculer',
                seat_forward: 'Siège : avancer', seat_down: 'Siège : descendre', seat_up: 'Siège : monter' };
  var MODS = [['ctrl', 'Ctrl'], ['shift', 'Maj'], ['alt', 'Alt']];
  var LINES = [
    '1 2 3 4 5 6 7 8 9 0', 'A Z E R T Y U I O P', 'Q S D F G H J K L M', 'W X C V B N',
    'F1 F2 F3 F4 F5 F6 F7 F8 F9 F10 F11 F12',
    'num0 num1 num2 num3 num4 num5 num6 num7 num8 num9',
    'Esc Enter Space Tab Backspace', 'up down left right home end pageup pagedown insert delete'
  ];
  var LABELS = { esc: 'Échap', enter: 'Entrée', space: 'Espace', backspace: 'Retour arrière', tab: 'Tab', up: '↑', down: '↓', left: '←', right: '→',
                 home: 'Origine', end: 'Fin', pageup: 'Page ↑', pagedown: 'Page ↓', insert: 'Inser', delete: 'Suppr', ctrl: 'Ctrl', shift: 'Maj', alt: 'Alt' };

  var list = [];                 // [{id, key, mode, default}]
  var edit = null;               // {id, key, mods: {}, waiting}
  var boundOn = null;            // page déjà branchée

  function $(id) { return document.getElementById(id); }
  function label(part) {
    var n = String(part).toLowerCase();
    if (LABELS[n]) return LABELS[n];
    if (/^num\d$/.test(n)) return 'Pavé ' + n.slice(3);
    return n.toUpperCase();
  }
  function pretty(spec) { return spec ? String(spec).split('+').map(label).join(' + ') : '—'; }
  function norm(spec) { return String(spec || '').toLowerCase().split('+').sort().join('+'); }
  function nameOf(id) { return NAMES[id] || id; }
  function find(id) { return list.filter(function (b) { return b.id === id; })[0]; }

  function paintList() {
    var host = $('rgx-bb-list');
    if (!host) return;
    var count = {};
    list.forEach(function (b) { if (b.key) count[norm(b.key)] = (count[norm(b.key)] || 0) + 1; });
    var dups = [];
    host.innerHTML = '';
    list.forEach(function (b) {
      var dup = !!b.key && count[norm(b.key)] > 1;
      if (dup) dups.push(nameOf(b.id));
      var row = document.createElement('button');
      row.type = 'button'; row.className = 'rgx-row rgx-bb-row'; row.setAttribute('data-bb', b.id);
      var n = document.createElement('b'); n.textContent = nameOf(b.id); row.appendChild(n);
      if (b.mode === 'hold') { var m = document.createElement('em'); m.textContent = 'touche maintenue'; row.appendChild(m); }
      var k = document.createElement('span'); k.className = 'rgx-bb-chip' + (dup ? ' is-dup' : ''); k.textContent = pretty(b.key); row.appendChild(k);
      host.appendChild(row);
    });
    var warn = $('rgx-bb-warn');
    if (warn) { warn.hidden = !dups.length; warn.textContent = dups.length ? 'Même touche pour : ' + dups.join(', ') + '.' : ''; }
  }

  function currentSpec() {
    if (!edit || !edit.key) return '';
    return MODS.filter(function (m) { return edit.mods[m[0]]; }).map(function (m) { return m[0]; }).concat([edit.key]).join('+');
  }
  function paintPicker() {
    if (!edit) return;
    $('rgx-bb-prev').textContent = pretty(currentSpec());
    [].forEach.call(document.querySelectorAll('#rgx-bb-over .rgx-bb-k'), function (b) {
      var mod = b.getAttribute('data-mod'), key = b.getAttribute('data-key');
      var on = mod ? !!edit.mods[mod] : key.toLowerCase() === String(edit.key).toLowerCase();
      b.classList.toggle('is-on', on);
      b.setAttribute('aria-pressed', on ? 'true' : 'false');
    });
    $('rgx-bb-ok').disabled = !edit.key || edit.waiting;
  }
  function keyButton(attr, value, text) {
    var b = document.createElement('button');
    b.type = 'button'; b.className = 'rgx-bb-k'; b.setAttribute(attr, value); b.textContent = text;
    return b;
  }
  function buildPicker() {
    var mods = $('rgx-bb-mods'), keys = $('rgx-bb-keys');
    if (!mods || keys.firstChild) return;
    MODS.forEach(function (m) { mods.appendChild(keyButton('data-mod', m[0], m[1])); });
    LINES.forEach(function (line) {
      var row = document.createElement('div'); row.className = 'rgx-bb-line';
      line.split(' ').forEach(function (k) { row.appendChild(keyButton('data-key', k, label(k))); });
      keys.appendChild(row);
    });
  }
  function setSpec(spec) {
    var parts = String(spec || '').split('+').filter(Boolean);
    edit.key = parts.length ? parts[parts.length - 1] : '';
    edit.mods = {};
    parts.slice(0, -1).forEach(function (m) { edit.mods[m.toLowerCase()] = true; });
  }
  function error(text) {
    var e = $('rgx-bb-err');
    e.hidden = !text; e.textContent = text || '';
  }
  function openPicker(id) {
    var b = find(id);
    if (!b) return;
    buildPicker();
    edit = { id: id, key: '', mods: {}, waiting: false };
    setSpec(b.key);
    $('rgx-bb-title').textContent = 'Touche : ' + nameOf(id);
    $('rgx-bb-def').hidden = !b['default'];
    error('');
    $('rgx-bb-over').hidden = false;
    paintPicker();
  }
  function closePicker() { edit = null; var o = $('rgx-bb-over'); if (o) o.hidden = true; }

  function onClick(e) {
    var t = e.target, el;
    if ((el = t.closest('[data-bb]'))) { openPicker(el.getAttribute('data-bb')); return; }
    if (!edit) return;
    if ((el = t.closest('#rgx-bb-over [data-mod]'))) { var m = el.getAttribute('data-mod'); edit.mods[m] = !edit.mods[m]; error(''); paintPicker(); return; }
    if ((el = t.closest('#rgx-bb-over [data-key]'))) { edit.key = el.getAttribute('data-key'); error(''); paintPicker(); return; }
    if (t.closest('#rgx-bb-def')) { setSpec(find(edit.id)['default']); error(''); paintPicker(); return; }
    if (t.closest('#rgx-bb-cancel')) { closePicker(); return; }
    if (t.closest('#rgx-bb-ok') && edit.key && !edit.waiting) {
      if (typeof send !== 'function') return;
      edit.waiting = true; paintPicker();
      var asked = edit;
      send({ type: 'buttonbox.set', button: edit.id, key: currentSpec() });
      setTimeout(function () { if (edit === asked && asked.waiting) { asked.waiting = false; error('Le PC n\'a pas répondu'); paintPicker(); } }, 4000);
    }
  }

  /* Appelé par les Réglages à l'ouverture de la page. */
  function open() {
    var page = document.querySelector('.rgx-page[data-page="bbox"]');
    if (page && boundOn !== page) { boundOn = page; page.addEventListener('click', onClick); }
    closePicker();
    if (typeof send === 'function') send({ type: 'buttonbox.settings.request' });
  }
  function onSettings(d) { list = (d && d.buttons) || []; paintList(); }
  function onResult(d) {
    if (!edit || !d || d.button !== edit.id) return;
    if (d.ok) { closePicker(); if (window.UI && UI.showToast) UI.showToast('Touche enregistrée', 'info'); }
    else { edit.waiting = false; error(d.reason || 'Refusé par le PC'); paintPicker(); }
  }

  return { open: open, onSettings: onSettings, onResult: onResult };
})();
