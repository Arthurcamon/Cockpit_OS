/**
 * Cockpit OS — PANNEAU FANATEC PARTAGÉ (S6, 2026-11-25).
 *
 * Un seul panneau, deux utilisateurs : l'onglet Fanatec de l'iPad (combine.html) et l'onglet Fanatec de l'app maître
 * (tabs/fanatec.html). Écrit en ES5 pour Safari 15 ; styles dans css/fanatec-panel.css (classes `fp-`).
 *
 *   var p = FanatecPanel.create(hoteDOM);   p.activate();  …  p.deactivate();
 *
 * La socket /ws/fanatec (même jeton que le reste de l'app) n'est ouverte que pendant que le panneau est actif.
 * Tout vient du serveur Fanatec (module fanatec/) : la TABLE des 13 réglages (sigles, unités, plages), l'état de la
 * base, le profil identifié, les écarts, la voiture. Le panneau n'en garde aucune copie.
 *
 * Deux affichages :
 *   • base connectée (ou en lecture seule) : les 13 réglages groupés, + / − (un appui = un pas = `fanatec.set`,
 *     maintien = 4 pas par seconde sauf SEN), écart avec le profil, « Enregistrer dans le profil » / « Revenir au
 *     profil » (confirmation qui LISTE les écarts, `ack` si le profil vient de la télémétrie), choix manuel du profil,
 *     déblocage des écritures ;
 *   • base non connectée : un écran « Base non connectée » (raison, état de l'app Fanatec), aucun réglage.
 */
'use strict';

window.FanatecPanel = (function () {
  var METHOD = { voiture: 'identifié d\'après la télémétrie (voiture)', equipe: 'identifié d\'après la télémétrie (équipe)',
                 etat: 'identifié par l\'état de la base', manuel: 'choisi à la main' };
  var TELEMETRY = { voiture: true, equipe: true };          // télémétrie non authentifiée : on le dit (audit FAN-02)
  var HOLD_DELAY_MS = 400, HOLD_PERIOD_MS = 250;            // maintien : 4 pas par seconde
  var TARGET_MAX_AGE_MS = 4000;                             // une valeur visée jamais confirmée est abandonnée

  function esc(s) {
    return String(s === undefined || s === null ? '' : s).replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;').replace(/"/g, '&quot;').replace(/'/g, '&#39;');
  }
  function fmt(d, v) {
    if (v === null || v === undefined) return '--';
    if (d.key === 'sen') return v > d.max ? 'AUTO' : String(v);
    if (d.key === 'bli') return v >= d.max ? 'OFF' : String(v);
    return String(v);
  }
  function unitOf(d, v) {
    if (v === null || v === undefined) return '';
    if (d.key === 'sen') return v > d.max ? '' : (d.unit || '');
    return d.unit || '';
  }
  function txt(d, v) { return fmt(d, v) + unitOf(d, v); }

  function create(host, opts) {
    opts = opts || {};
    var S = null;                       // dernier fanatec.state
    var ws = null, retry = null, active = false;
    var tableKey = '', keys = [];
    var target = {}, seq = 0, temp = null, eventSeq = null, hold = null, ask = null;
    var el = {};                        // éléments mémorisés

    function q(sel) { return host.querySelector(sel); }
    function setText(node, t) { if (node && node.textContent !== t) node.textContent = t; }
    function setCls(node, cls, on) { if (node) { if (on) node.classList.add(cls); else node.classList.remove(cls); } }
    function open() { return !!ws && ws.readyState === 1; }
    function send(o) { if (open()) ws.send(JSON.stringify(o)); }
    function byKey(key) { for (var i = 0; i < keys.length; i++) if (keys[i].key === key) return keys[i]; return null; }

    // ── Structure fixe ────────────────────────────────────────────────────
    function skeleton() {
      host.classList.add('fp');
      host.innerHTML =
        '<div class="fp-head">' +
          '<div class="fp-id"><b class="fp-base" data-r="base">Base Podium DD1</b><em class="fp-sub" data-r="basesub"></em></div>' +
          '<span class="fp-state is-off" data-r="state">--</span>' +
        '</div>' +
        '<div class="fp-car">' +
          '<div class="fp-carn"><span class="fp-lbl">Voiture</span><b data-r="car">--</b></div>' +
          '<div class="fp-carn"><span class="fp-lbl">Profil</span><b data-r="profile">--</b><em data-r="shared"></em></div>' +
          '<button type="button" class="fp-btn fp-pick" data-r="pick" hidden>Choisir le profil</button>' +
        '</div>' +
        '<div class="fp-msg is-empty" data-r="msgbox"><span data-r="msg"></span><button type="button" class="fp-btn fp-unlock" data-r="unlock" hidden>Débloquer</button></div>' +
        '<div class="fp-body" data-r="body">' +
          '<div class="fp-nobase" data-r="nobase" hidden><i class="fp-nodot"></i><b>Base non connectée</b><p data-r="nobasetxt"></p></div>' +
          '<div class="fp-groups" data-r="groups"></div>' +
        '</div>' +
        '<div class="fp-foot" data-r="foot">' +
          '<button type="button" class="fp-btn fp-act" data-r="revert" aria-disabled="true">Revenir au profil</button>' +
          '<button type="button" class="fp-btn fp-act fp-act--main" data-r="save" aria-disabled="true">Enregistrer dans le profil</button>' +
        '</div>' +
        '<div class="fp-over" data-r="confirm" hidden><div class="fp-sheet">' +
          '<b class="fp-sheet-t" data-r="ctitle"></b><p class="fp-sheet-p" data-r="ctext"></p>' +
          '<div class="fp-diff" data-r="clist"></div>' +
          '<div class="fp-sheet-b"><button type="button" class="fp-btn" data-r="cno">Annuler</button><button type="button" class="fp-btn fp-act--main" data-r="cok">OK</button></div>' +
        '</div></div>' +
        '<div class="fp-over" data-r="picker" hidden><div class="fp-sheet">' +
          '<b class="fp-sheet-t">Profil de la voiture</b>' +
          '<div class="fp-plist" data-r="plist"></div>' +
          '<div class="fp-sheet-b"><button type="button" class="fp-btn" data-r="pclose">Fermer</button></div>' +
        '</div></div>';
      var nodes = host.querySelectorAll('[data-r]');
      for (var i = 0; i < nodes.length; i++) el[nodes[i].getAttribute('data-r')] = nodes[i];
    }

    /* Construit les groupes de réglages à partir de la table reçue (une fois, puis seulement si elle change). */
    function build(table) {
      var groups = [], by = {};
      table.forEach(function (d) {
        if (!by[d.group]) { by[d.group] = { title: d.group, items: [] }; groups.push(by[d.group]); }
        by[d.group].items.push(d);
      });
      function itemHtml(d) {
        var btns = d.kind === 'toggle'
          ? '<div class="fp-bts" role="radiogroup" aria-label="' + esc(d.name) + '">' + d.options.map(function (o) {
              return '<button type="button" class="fp-b fp-b--opt" role="radio" aria-checked="false" aria-disabled="true" data-key="' + esc(d.key) + '" data-opt="' + esc(o) + '">' + esc(o) + '</button>';
            }).join('') + '</div>'
          : '<div class="fp-bts">' +
              '<button type="button" class="fp-b" aria-disabled="true" data-key="' + esc(d.key) + '" data-dir="-1" aria-label="Diminuer ' + esc(d.abbr) + '">−</button>' +
              '<button type="button" class="fp-b" aria-disabled="true" data-key="' + esc(d.key) + '" data-dir="1" aria-label="Augmenter ' + esc(d.abbr) + '">+</button>' +
            '</div>';
        return '<div class="fp-it" id="fp-it-' + esc(d.key) + '" data-key="' + esc(d.key) + '">' +
          '<div class="fp-itn"><span class="fp-abbr">' + esc(d.abbr) + '</span><span class="fp-name">' + esc(d.name) + '</span></div>' +
          '<div class="fp-itv"><span class="fp-num"><b data-v="' + esc(d.key) + '">--</b><small data-u="' + esc(d.key) + '"></small></span>' +
          '<span class="fp-prof" data-p="' + esc(d.key) + '"></span></div>' + btns + '</div>';
      }
      el.groups.innerHTML = groups.map(function (g) {
        return '<section class="fp-g"><span class="fp-lbl">' + esc(g.title) + '</span>' + g.items.map(itemHtml).join('') + '</section>';
      }).join('');
      keys = table;
    }

    // ── Peinture ──────────────────────────────────────────────────────────
    function paint() {
      var st = S || {}, base = st.base || { status: 'absent' };
      var status = base.status;
      var noBase = !S || (status !== 'connected' && status !== 'readonly');
      var prof = st.profile, vals = st.values || {}, diffs = st.diffs || [], n = diffs.length;
      var online = open();

      setText(el.base, 'Base ' + (base.name || 'Podium DD1'));
      setText(el.state, !online ? 'Hors ligne' : (noBase ? 'Non connectée' : (status === 'readonly' ? 'Lecture seule' : 'Connectée')));
      setCls(el.state, 'is-off', !online || noBase || status === 'readonly');
      setText(el.basesub, !online ? 'Serveur Fanatec injoignable' : (st.app && st.app.running ? (st.app.name || 'Application Fanatec') + ' ouverte' : 'Application Fanatec fermée'));

      // Affichage 2 : base non connectée
      el.nobase.hidden = !noBase;
      el.groups.hidden = noBase;
      el.foot.hidden = noBase;
      el.pick.hidden = noBase || !(st.candidates && st.candidates.length);
      if (noBase) {
        setText(el.nobasetxt, !online ? 'Le serveur Fanatec du PC ne répond pas. Les réglages reviendront dès qu\'il sera joignable.'
          : (base.reason || 'Branche la base et allume-la : les réglages apparaîtront ici dès qu\'elle sera détectée.'));
      }

      setText(el.car, (st.car && st.car.name) || 'Voiture inconnue');
      setCls(el.car, 'is-dim', !(st.car && st.car.name));
      setText(el.profile, prof ? prof.name : (noBase ? '--' : 'Aucun profil pour cette voiture'));
      setCls(el.profile, 'is-warn', !prof && !noBase);
      var shared = '';
      if (prof) {
        shared = prof.sharedCount > 1 ? prof.sharedCount + ' voitures utilisent ce profil' : (prof.sharedCount === 1 ? '1 voiture utilise ce profil' : 'lié à aucune voiture');
        if (METHOD[prof.method]) shared += ' · ' + METHOD[prof.method];
      }
      setText(el.shared, shared);

      var lock = st.lock && st.lock.active ? (st.lock.reason || 'anomalie détectée') : '';
      var msg = '', error = false;
      var blocked = !online || (!noBase && (status === 'readonly' || lock || (st.app && st.app.running && st.app.blocking)));
      if (temp && Date.now() < temp.until && (temp.error || !blocked)) { msg = temp.text; error = temp.error; }   // un blocage durable prime sur un message d'information
      else if (!online) { msg = 'Serveur Fanatec injoignable'; error = true; }
      else if (noBase) { msg = ''; }
      else if (status === 'readonly') { msg = 'Lecture seule : base non reconnue comme un Podium DD1'; error = true; }
      else if (lock) { msg = 'Écritures bloquées : ' + lock; error = true; }
      else if (st.app && st.app.running && st.app.blocking) { msg = 'Application Fanatec ouverte : écritures désactivées'; error = true; }
      else if (st.app && st.app.running) { msg = 'Application Fanatec ouverte : ne règle pas depuis les deux à la fois'; error = true; }
      else if (n) msg = n + (n > 1 ? ' modifications non enregistrées' : ' modification non enregistrée');
      setText(el.msg, msg);
      setCls(el.msgbox, 'is-error', error);
      setCls(el.msgbox, 'is-empty', !msg && !lock);
      el.unlock.hidden = !lock || noBase;

      // Valeurs visées : abandonnées dès que la base les a atteintes (ou après un délai, ou sans base).
      Object.keys(target).forEach(function (k) {
        var tg = target[k];
        if (noBase || vals[k] === tg.value || Date.now() - tg.at > TARGET_MAX_AGE_MS) delete target[k];
      });
      var writable = !!st.writable && online;
      var canProfile = !!prof && n > 0 && writable && !Object.keys(target).length;
      el.revert.setAttribute('aria-disabled', canProfile ? 'false' : 'true');
      el.save.setAttribute('aria-disabled', canProfile ? 'false' : 'true');
      setCls(el.groups, 'is-readonly', !writable);

      for (var i = 0; i < keys.length; i++) {
        var d = keys[i], k = d.key, v = noBase ? null : vals[k], item = host.querySelector('#fp-it-' + k);
        if (!item) continue;
        var tg = target[k];
        var shown = tg ? tg.value : v;
        setText(item.querySelector('[data-v]'), fmt(d, shown));
        setText(item.querySelector('[data-u]'), unitOf(d, shown));
        var modified = !noBase && (tg ? !!prof && shown !== prof.values[k] : diffs.indexOf(k) !== -1);
        setCls(item, 'is-modified', modified);
        setCls(item, 'is-pending', !!tg);
        setText(item.querySelector('[data-p]'), prof ? 'profil ' + fmt(d, prof.values[k]) : '');
        var bs = item.querySelectorAll('.fp-b');
        for (var b = 0; b < bs.length; b++) {
          bs[b].setAttribute('aria-disabled', writable ? 'false' : 'true');
          var opt = bs[b].getAttribute('data-opt');
          if (opt !== null) {
            var sel = !noBase && opt === shown;
            setCls(bs[b], 'is-selected', sel);
            bs[b].setAttribute('aria-checked', sel ? 'true' : 'false');
          }
        }
      }
    }

    function say(text, error, ms) {
      temp = { text: text, error: !!error, until: Date.now() + (ms || 4000) };
      paint();
      setTimeout(paint, (ms || 4000) + 60);
    }
    function flash(key, cls) {
      var item = host.querySelector('#fp-it-' + key);
      if (!item) return;
      item.classList.add(cls);
      setTimeout(function () { item.classList.remove(cls); }, 900);
    }

    function paintPicker() {
      if (el.picker.hidden) return;
      var cands = (S && S.candidates) || [], cur = S && S.profile ? S.profile.file : null;
      el.plist.innerHTML = cands.map(function (c, i) {
        return '<button type="button" class="fp-pi' + (c.file === cur ? ' is-current' : '') + '" data-i="' + i + '"><span class="fp-pi-n"></span><span class="fp-pi-c"></span></button>';
      }).join('') || '<span class="fp-empty">Aucun profil trouvé dans le dossier de l\'app Fanatec</span>';
      var btns = el.plist.querySelectorAll('.fp-pi');
      for (var i = 0; i < btns.length; i++) {
        (function (btn, c) {
          btn.querySelector('.fp-pi-n').textContent = c.name;
          btn.querySelector('.fp-pi-c').textContent = c.sharedCount + (c.sharedCount > 1 ? ' voitures' : ' voiture');
          btn.addEventListener('click', function () { send({ type: 'fanatec.profile.select', file: c.file }); el.picker.hidden = true; });
        })(btns[i], cands[i]);
      }
    }

    /* POINT D'ENTRÉE : l'état complet poussé par le serveur Fanatec. */
    function setState(state) {
      S = state || {};
      var table = S.table || [], key = JSON.stringify(table);
      if (key !== tableKey) { tableKey = key; build(table); }
      if (S.eventSeq !== undefined && S.eventSeq !== eventSeq) {
        if (eventSeq !== null && S.event === 'profile-loaded') {
          target = {};
          if (S.lost > 0) say('L\'app Fanatec a rechargé un profil : ' + S.lost + (S.lost > 1 ? ' modifications non enregistrées perdues' : ' modification non enregistrée perdue'), true, 8000);
        }
        eventSeq = S.eventSeq;
      }
      paint();
      paintPicker();
    }

    // ── Réglage : un appui = un pas = une commande ────────────────────────
    /* `dir` : +1 / −1 pour un réglage numérique, libellé d'option pour Linear / Peak. */
    function press(key, dir) {
      if (!S || !S.writable || !open()) return;
      var d = byKey(key), actual = S.values ? S.values[key] : null;
      if (!d || actual === null || actual === undefined) return;
      var from = target[key] ? target[key].value : actual, next;
      if (d.kind === 'toggle') next = dir;
      else if (key === 'sen' && from > d.max) {            // AUTO : seul « − » (vers la valeur max), AUTO n'est jamais écrit
        if (dir > 0) return;
        next = d.max;
      } else next = Math.max(d.min, Math.min(d.max, from + dir * d.step));
      if (next === from) return;
      target[key] = { value: next, at: Date.now() };
      send({ type: 'fanatec.set', key: key, value: next, id: ++seq });
      paint();
    }
    function onResult(r) {
      var d = byKey(r.key), name = d ? d.abbr : String(r.key || '');
      if (r.status === 'ok') { flash(r.key, 'is-confirmed'); return; }
      delete target[r.key];
      if (r.status === 'noop') { paint(); return; }
      flash(r.key, 'is-refused');
      say(r.status === 'ignored' ? name + ' : valeur refusée par la base'
        : r.status === 'queue-full' ? name + ' : trop d\'appuis, ignoré'
        : (r.message || name + ' : refusé'), true, r.status === 'anomaly' ? 8000 : 4000);
    }

    // ── Enregistrer dans le profil / revenir au profil ────────────────────
    function openConfirm(mode) {
      var prof = S && S.profile, diffs = (S && S.diffs) || [];
      if (!prof || !diffs.length || !S.writable) return;
      var save = mode === 'save', n = prof.sharedCount;
      el.ctitle.textContent = (save ? 'Enregistrer dans « ' : 'Revenir au profil « ') + prof.name + ' » ?';
      var warn = TELEMETRY[prof.method] ? ' ATTENTION : ce profil est identifié d\'après la télémétrie, qui n\'est pas authentifiée. Vérifie que c\'est bien la voiture en piste.' : '';
      el.ctext.textContent = (save
        ? 'Ce profil est utilisé par ' + n + (n > 1 ? ' voitures : toutes seront modifiées. ' : ' voiture. ') + 'Une sauvegarde du fichier est faite avant.'
        : 'La base sera remise aux valeurs du profil, réglage par réglage, un pas à la fois.') + warn;
      el.clist.innerHTML = '';
      diffs.forEach(function (k) {
        var d = byKey(k);
        if (!d) return;
        var row = document.createElement('div'); row.className = 'fp-diff__row';
        var a = document.createElement('span'); a.className = 'fp-diff__a'; a.textContent = d.abbr + ' · ' + d.name;
        var v = document.createElement('span'); v.className = 'fp-diff__v';
        var from = save ? prof.values[k] : S.values[k], to = save ? S.values[k] : prof.values[k];
        var strong = document.createElement('b'); strong.textContent = txt(d, to);
        v.appendChild(document.createTextNode(txt(d, from) + ' → ')); v.appendChild(strong);
        row.appendChild(a); row.appendChild(v); el.clist.appendChild(row);
      });
      el.cok.textContent = save ? 'Enregistrer' : 'Revenir au profil';
      ask = { mode: mode, file: prof.file, keys: diffs.slice(), ack: prof.method };
      el.confirm.hidden = false;
    }
    function confirmOk() {
      var a = ask;
      el.confirm.hidden = true; ask = null;
      if (!a || !open()) return;
      if (a.mode === 'save') { send({ type: 'fanatec.save', file: a.file, keys: a.keys, id: ++seq, ack: a.ack }); say('Enregistrement dans le profil…', false, 10000); }
      else { send({ type: 'fanatec.revert', file: a.file, id: ++seq, ack: a.ack }); say('Retour au profil en cours…', false, 60000); }
    }
    function onSave(r) {
      var ok = r.status === 'ok', t = r.message || (ok ? 'Terminé' : 'Refusé');
      if (ok && r.skipped && r.skipped.length) t += ' · ' + r.skipped.join(' ; ');
      say(t, !ok, ok ? 7000 : 9000);
    }

    function holdStop() { if (!hold) return; clearTimeout(hold.t); clearInterval(hold.i); hold = null; }

    function bind() {
      host.addEventListener('pointerdown', function (ev) {
        var btn = ev.target.closest ? ev.target.closest('.fp-b') : null;
        if (!btn || btn.getAttribute('aria-disabled') === 'true') return;
        var key = btn.getAttribute('data-key'), opt = btn.getAttribute('data-opt');
        if (opt !== null) { press(key, opt); return; }               // Linear / Peak : bascule, pas de répétition
        var dir = parseInt(btn.getAttribute('data-dir'), 10);
        holdStop();
        press(key, dir);
        if (key === 'sen') return;                                   // SEN : un pas par appui, aucune répétition
        hold = { t: setTimeout(function () { hold.i = setInterval(function () { press(key, dir); }, HOLD_PERIOD_MS); }, HOLD_DELAY_MS) };
      });
      ['pointerup', 'pointercancel', 'pointerleave'].forEach(function (name) { host.addEventListener(name, holdStop, true); });
      host.addEventListener('contextmenu', function (ev) { ev.preventDefault(); });
      window.addEventListener('blur', holdStop);
      el.unlock.addEventListener('click', function () { send({ type: 'fanatec.unlock' }); });
      el.save.addEventListener('click', function () { if (el.save.getAttribute('aria-disabled') !== 'true') openConfirm('save'); });
      el.revert.addEventListener('click', function () { if (el.revert.getAttribute('aria-disabled') !== 'true') openConfirm('revert'); });
      el.cno.addEventListener('click', function () { el.confirm.hidden = true; ask = null; });
      el.cok.addEventListener('click', confirmOk);
      el.pick.addEventListener('click', function () { el.picker.hidden = false; paintPicker(); });
      el.pclose.addEventListener('click', function () { el.picker.hidden = true; });
    }

    // ── Connexion ─────────────────────────────────────────────────────────
    function connect() {
      if (!active) return;
      if (ws && (ws.readyState === 0 || ws.readyState === 1)) return;
      var url = (opts.url ? opts.url : (location.protocol === 'https:' ? 'wss:' : 'ws:') + '//' + location.host + '/ws/fanatec') +
        '?token=' + encodeURIComponent(window.AUTH_TOKEN || '');
      var sock = null;
      try { sock = new WebSocket(url); } catch (err) { sock = null; }
      if (!sock) { retry = setTimeout(connect, 2000); return; }
      ws = sock;
      sock.onmessage = function (ev) {
        var d;
        try { d = JSON.parse(ev.data); } catch (err) { return; }
        if (d && d.type === 'fanatec.state') setState(d);
        else if (d && d.type === 'fanatec.result') onResult(d);
        else if (d && d.type === 'fanatec.saveResult') onSave(d);
      };
      sock.onopen = function () { paint(); };
      sock.onclose = function () {
        if (ws !== sock) return;                                   // socket remplacée ou fermée volontairement
        ws = null;
        holdStop(); target = {};
        // Serveur injoignable : on n'affiche plus de valeurs qui ne sont peut-être plus vraies.
        if (S) { S.base = { status: 'absent', name: S.base && S.base.name }; S.values = null; S.diffs = []; S.writable = false; }
        paint();
        clearTimeout(retry);
        if (active) retry = setTimeout(connect, 2000);
      };
    }

    function activate() {
      active = true;
      paint();
      connect();
    }
    function deactivate() {
      active = false;
      holdStop();
      clearTimeout(retry);
      var sock = ws; ws = null;
      if (sock) { try { sock.close(); } catch (err) { /* déjà fermée */ } }
    }

    skeleton();
    bind();
    S = null;
    paint();
    return { activate: activate, deactivate: deactivate, isActive: function () { return active; }, state: function () { return S; } };
  }

  return { create: create };
})();
