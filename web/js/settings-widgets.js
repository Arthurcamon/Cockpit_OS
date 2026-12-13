/**
 * Cockpit OS — Réglages › Widgets du dash (2026-12-12 ; docs/ipad/SPEC-widgets-samsung.md § 4).
 *
 * Une ligne par widget disponible ; pour chaque côté : Actif (case), Au départ (rond, un par côté), Coup d'œil (rond, un par
 * côté ou aucun). Chaque toucher envoie `widgets.set` ; l'affichage ne change qu'à la réponse du PC (`widgets.state`).
 */
'use strict';

window.WidgetsSettings = (function () {
  var NAMES = { classement: 'Classement', chrono: 'Chrono', energie: 'Énergie', carte: 'Carte',
                duel: 'Devant / derrière', meteo: 'Météo', voiture: 'Voiture' };
  var SIDES = ['left', 'right'], SIDE_NAMES = { left: 'gauche', right: 'droite' };
  var FIELDS = [['active', 'Actif'], ['start', 'Au départ'], ['quick', 'Coup d\'œil']];
  var built = '';                 // liste des widgets déjà dessinée
  var boundOn = null;

  function $(id) { return document.getElementById(id); }
  function state() { return typeof State !== 'undefined' ? State.widgets : null; }

  function build(host, list) {
    built = list.join(',');
    host.innerHTML = '';
    list.forEach(function (w) {
      var row = document.createElement('div');
      row.className = 'rgx-w-row';
      row.setAttribute('data-w', w);
      var name = document.createElement('div');
      name.className = 'rgx-w-name';
      var img = document.createElement('img');
      img.src = '/assets/widgets/' + w + '.png';
      img.alt = '';
      var b = document.createElement('b');
      b.textContent = NAMES[w] || w;
      name.appendChild(img); name.appendChild(b); row.appendChild(name);
      SIDES.forEach(function (side) {
        var cell = document.createElement('div');
        cell.className = 'rgx-w-side';
        FIELDS.forEach(function (f) {
          var btn = document.createElement('button');
          btn.type = 'button';
          btn.className = f[0] === 'active' ? 'rgx-w-box' : 'rgx-w-rad';
          btn.setAttribute('data-side', side);
          btn.setAttribute('data-field', f[0]);
          btn.setAttribute('aria-label', (NAMES[w] || w) + ', ' + SIDE_NAMES[side] + ' : ' + f[1]);
          cell.appendChild(btn);
        });
        row.appendChild(cell);
      });
      host.appendChild(row);
    });
  }

  // Molettes du volant (2026-12-13) : réglage tenu par le PC (`wheel.state`)
  function paintWheel() {
    var w = typeof State !== 'undefined' ? State.wheel : null;
    if (!w || !$('rgx-wh-layer')) return;
    $('rgx-wh-layer').textContent = w.layer;
    $('rgx-wh-swap').setAttribute('aria-pressed', w.swap ? 'true' : 'false');
    $('rgx-wh-invert').setAttribute('aria-pressed', w.invert ? 'true' : 'false');
  }

  function onWheel(e) {
    var btn = e.target.closest('button'), w = typeof State !== 'undefined' ? State.wheel : null;
    if (!btn || !w || typeof send !== 'function') return;
    if (btn.id === 'rgx-wh-swap') send({ type: 'wheel.set', field: 'swap', value: !w.swap });
    else if (btn.id === 'rgx-wh-invert') send({ type: 'wheel.set', field: 'invert', value: !w.invert });
    else send({ type: 'wheel.set', field: 'layer', value: (w.layer - 1 + (btn.id === 'rgx-wh-plus' ? 1 : 11)) % 12 + 1 });
  }

  function paint() {
    paintWheel();
    var host = $('rgx-w-list'), st = state();
    if (!host || !st) return;
    if (built !== st.available.join(',') || !host.querySelector('[data-w]')) build(host, st.available);
    [].forEach.call(host.querySelectorAll('button'), function (btn) {
      var w = btn.closest('[data-w]').getAttribute('data-w'), side = btn.getAttribute('data-side'), field = btn.getAttribute('data-field');
      var mine = st.sides[side], other = st.sides[side === 'left' ? 'right' : 'left'];
      var on = field === 'active' ? mine.active.indexOf(w) >= 0 : mine[field] === w;
      btn.setAttribute('aria-pressed', on ? 'true' : 'false');
      btn.disabled = field === 'start' && other.start === w;          // déjà « au départ » de l'autre côté
    });
  }

  function onClick(e) {
    var btn = e.target.closest('button[data-field]');
    if (!btn || btn.disabled || typeof send !== 'function') return;
    var field = btn.getAttribute('data-field'), on = btn.getAttribute('aria-pressed') === 'true';
    if (field === 'start' && on) return;                             // il en faut un
    send({ type: 'widgets.set', side: btn.getAttribute('data-side'), widget: btn.closest('[data-w]').getAttribute('data-w'), field: field, value: !on });
  }

  function open() {
    var host = $('rgx-w-list');
    if (!host) return;
    if (boundOn !== host) {
      boundOn = host; built = '';
      host.addEventListener('click', onClick);
      var knobs = host.parentNode.querySelector('.rgx-wh');
      if (knobs) knobs.addEventListener('click', onWheel);
    }
    paint();
  }

  return { open: open, onState: paint };
})();
