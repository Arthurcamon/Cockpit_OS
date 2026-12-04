/**
 * Cockpit OS — PANNEAU FANATEC PARTAGÉ (S6, 2026-11-25).
 *
 * Un seul panneau, deux utilisateurs : l'onglet Fanatec de l'iPad (combine.html) et l'onglet Fanatec de l'app maître
 * (tabs/fanatec.html). Écrit en ES5 pour Safari 15 ; styles dans css/fanatec-panel.css (classes `fp-`).
 *
 *   var p = FanatecPanel.create(hoteDOM);   p.activate();  …  p.deactivate();
 *   FanatecPanel.create(hote, { views: true, stateEl: element })   // présentation de l'iPad (D2a)
 *
 * `views` (iPad, D2a, 2026-12-01) : deux vues « Favoris » / « Tous les réglages », une ligne par réglage sur toute la largeur,
 * étoile pour choisir les favoris (liste unique enregistrée sur le PC : `fanatec.favorites` / `fanatec.favorites.set`),
 * pastille d'état placée dans `stateEl` (l'en-tête de l'iPad). Sans `views` (app maître), la présentation est inchangée.
 *
 * CURSEUR DE ROTATION (iPad, D2b) : glisser ou toucher choisit une valeur SANS RIEN ÉCRIRE ; « Appliquer » envoie
 * `fanatec.ramp` et le PC y va pas à pas (la base n'accepte qu'un pas à la fois). « Arrêter » à tout moment. Pendant ce
 * temps les autres réglages sont bloqués sur les deux écrans.
 *
 * APPUI SÛR (les deux écrans) : le panneau défile ; un réglage n'est envoyé qu'au RELÂCHEMENT d'un appui resté immobile. Un
 * doigt qui glisse (défilement) n'écrit rien. La répétition ne commence qu'après un appui maintenu sans bouger.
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
  var MOVE_CANCEL_PX = 10;                                  // au-delà, le doigt fait défiler : l'appui est annulé
  var VIEW_KEY = 'combine_fz_view';
  var STEP_SECONDS = 0.6;                                   // durée estimée d'un pas (écriture + relecture)
  var PIVOT = 1080, PIVOT_PCT = 75;                         // curseur : jusqu'à 1080° sur les trois quarts
  var TICKS = [90, 360, 540, 720, 900, 1080, 2520];
  var SHORT_METHOD = { voiture: 'd\'après la télémétrie', equipe: 'd\'après la télémétrie', etat: 'd\'après la base', manuel: 'choisi à la main' };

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

  var STAR = 'M12 3.5l2.6 5.4 5.9.8-4.3 4.1 1.1 5.8-5.3-2.9-5.3 2.9 1.1-5.8-4.3-4.1 5.9-.8z';

  function create(host, opts) {
    opts = opts || {};
    var S = null;                       // dernier fanatec.state
    var ws = null, retry = null, active = false;
    var tableKey = '', keys = [];
    var target = {}, seq = 0, temp = null, eventSeq = null, hold = null, ask = null;
    var el = {};                        // éléments mémorisés
    var views = !!opts.views;           // présentation de l'iPad : deux vues et favoris
    var favs = null;                    // liste des favoris (null tant que le PC ne l'a pas envoyée)
    var view = 'fav';
    if (views) { try { if (window.localStorage.getItem(VIEW_KEY) === 'all') view = 'all'; } catch (e) { /* ignoré */ } }
    function isFav(k) { return !!favs && favs.indexOf(k) !== -1; }
    var pend = null;                    // valeur choisie au curseur, pas encore envoyée
    var ramp = null;                    // changement pas à pas en cours (message `fanatec.ramp`), sinon null
    var drag = null;                    // doigt sur le curseur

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
        '<div class="fp-views" data-r="views" role="group" aria-label="Vue des réglages" hidden>' +
          '<button type="button" class="fp-view" data-view="fav"><svg viewBox="0 0 24 24" aria-hidden="true"><path d="' + STAR + '"/></svg><span data-r="favlabel">Favoris</span></button>' +
          '<button type="button" class="fp-view" data-view="all">Tous les réglages</button>' +
        '</div>' +
        '<div class="fp-msg is-empty" data-r="msgbox"><span data-r="msg"></span><button type="button" class="fp-btn fp-unlock" data-r="unlock" hidden>Débloquer</button>' +
          '<button type="button" class="fp-btn fp-stop" data-r="rampstop" hidden>Arrêter</button></div>' +
        '<div class="fp-body" data-r="body">' +
          '<div class="fp-nobase" data-r="nobase" hidden><i class="fp-nodot"></i><b>Base non connectée</b><p data-r="nobasetxt"></p></div>' +
          '<div class="fp-groups" data-r="groups"></div>' +
          '<div class="fp-nofav" data-r="nofav" hidden><b>Aucun favori</b><p>Dans « Tous les réglages », touche l\'étoile d\'un réglage pour le retrouver ici.</p>' +
            '<button type="button" class="fp-btn" data-r="goall">Voir tous les réglages</button></div>' +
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
      if (views) {
        host.classList.add('fp-v');
        if (opts.stateEl) {                       // la pastille d'état vit dans l'en-tête de l'iPad
          opts.stateEl.setAttribute('data-r', 'state');
          el.state.parentNode.removeChild(el.state);
          el.state = opts.stateEl;
        }
      }
    }

    // ── Curseur de rotation : position (0-100 %) ↔ degrés ──
    function toPct(d, v) {
      v = Math.max(d.min, Math.min(d.max, v));
      return v <= PIVOT ? (v - d.min) / (PIVOT - d.min) * PIVOT_PCT : PIVOT_PCT + (v - PIVOT) / (d.max - PIVOT) * (100 - PIVOT_PCT);
    }
    function toValue(d, pct) {
      pct = Math.max(0, Math.min(100, pct));
      var v = pct <= PIVOT_PCT ? d.min + pct / PIVOT_PCT * (PIVOT - d.min) : PIVOT + (pct - PIVOT_PCT) / (100 - PIVOT_PCT) * (d.max - PIVOT);
      return Math.max(d.min, Math.min(d.max, d.min + Math.round((v - d.min) / d.step) * d.step));
    }
    function sliderHtml(d) {
      var ticks = TICKS.filter(function (t) { return t >= d.min && t <= d.max; }).map(function (t) {
        return '<span class="fp-tick" style="left:' + toPct(d, t).toFixed(1) + '%">' + t + '</span>';
      }).join('');
      return '<div class="fp-slider" data-slider="' + esc(d.key) + '" role="slider" aria-label="' + esc(d.name) + '" aria-valuemin="' + d.min + '" aria-valuemax="' + d.max + '">' +
          '<div class="fp-rail"><i class="fp-track"></i><i class="fp-fill"></i><i class="fp-ghost" hidden></i><i class="fp-thumb"></i>' + ticks + '</div></div>' +
        '<div class="fp-ramp" hidden><p><span class="fp-ramp-t"></span><small class="fp-ramp-s"></small><span class="fp-prog" hidden><u></u></span></p>' +
          '<button type="button" class="fp-btn" data-ramp="no">Annuler</button><button type="button" class="fp-btn fp-act--main" data-ramp="go">Appliquer</button>' +
          '<button type="button" class="fp-btn fp-stop" data-ramp="stop">Arrêter</button></div>';
    }
    function paintSlider(item, d, value, writable) {
      var sl = item.querySelector('.fp-slider'), box = item.querySelector('.fp-ramp');
      if (!sl || !box) return;
      var known = typeof value === 'number';
      var mine = ramp && ramp.key === d.key ? ramp : null;
      var target = mine ? mine.target : pend;
      var at = known ? toPct(d, value) : 0;
      sl.querySelector('.fp-thumb').style.left = at + '%';
      sl.querySelector('.fp-thumb').hidden = !known;
      sl.querySelector('.fp-fill').style.width = at + '%';
      var ghost = sl.querySelector('.fp-ghost');
      ghost.hidden = target === null || target === undefined;
      if (!ghost.hidden) ghost.style.left = toPct(d, target) + '%';
      setCls(sl, 'is-off', !writable || !!ramp);
      sl.setAttribute('aria-valuenow', known ? String(Math.min(value, d.max)) : '');
      box.hidden = !mine && pend === null;
      if (box.hidden) return;
      var go = box.querySelector('[data-ramp=go]'), no = box.querySelector('[data-ramp=no]'), halt = box.querySelector('[data-ramp=stop]');
      go.hidden = no.hidden = !!mine; halt.hidden = !mine;
      box.querySelector('.fp-prog').hidden = !mine;
      if (mine) {
        setText(box.querySelector('.fp-ramp-t'), 'En cours : ' + txt(d, mine.value) + ' → ' + txt(d, mine.target));
        setText(box.querySelector('.fp-ramp-s'), '');
        box.querySelector('.fp-prog u').style.width = Math.round(mine.done / Math.max(1, mine.total) * 100) + '%';
      } else {
        var steps = !known ? 0 : (value > d.max ? 1 + (d.max - pend) / d.step : Math.abs(value - pend) / d.step);
        setText(box.querySelector('.fp-ramp-t'), 'Nouvelle valeur : ' + txt(d, pend));
        setText(box.querySelector('.fp-ramp-s'), 'rien n\'est encore écrit · ' + steps + ' pas, environ ' + Math.max(1, Math.round(steps * STEP_SECONDS)) + ' s');
        go.disabled = !writable;
      }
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
        if (views) {
          var star = '<button type="button" class="fp-star" data-star="' + esc(d.key) + '" aria-pressed="false" aria-label="Favori : ' + esc(d.abbr) + '"><svg viewBox="0 0 24 24" aria-hidden="true"><path d="' + STAR + '"/></svg></button>';
          var name = '<div class="fp-itn"><span class="fp-abbr">' + esc(d.abbr) + '<em class="fp-name">' + esc(d.name) + '</em></span><span class="fp-prof" data-p="' + esc(d.key) + '"></span></div>';
          var num = '<span class="fp-num"><b data-v="' + esc(d.key) + '">--</b><small data-u="' + esc(d.key) + '"></small></span>';
          // la valeur est entre − et + ; pour Linear / Peak le bouton sélectionné la montre
          var ctl = d.kind === 'toggle' ? '<span class="fp-hide">' + num + '</span>' + btns : btns.replace('</button><button', '</button>' + num + '<button');
          var extra = d.kind === 'sen' ? sliderHtml(d) : '';
          return '<div class="fp-it' + (extra ? ' fp-it--slider' : '') + '" id="fp-it-' + esc(d.key) + '" data-key="' + esc(d.key) + '">' + star + name + ctl + extra + '</div>';
        }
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
      if (prof && views) {
        shared = (prof.sharedCount > 1 ? 'utilisé par ' + prof.sharedCount + ' voitures' : (prof.sharedCount === 1 ? 'utilisé par 1 voiture' : 'lié à aucune voiture'))
               + (SHORT_METHOD[prof.method] ? ' · ' + SHORT_METHOD[prof.method] : '');
      } else if (prof) {
        shared = prof.sharedCount > 1 ? prof.sharedCount + ' voitures utilisent ce profil' : (prof.sharedCount === 1 ? '1 voiture utilise ce profil' : 'lié à aucune voiture');
        if (METHOD[prof.method]) shared += ' · ' + METHOD[prof.method];
      }
      setText(el.shared, shared);

      var lock = st.lock && st.lock.active ? (st.lock.reason || 'anomalie détectée') : '';
      var msg = '', error = false;
      var blocked = !online || (!noBase && (status === 'readonly' || lock || !!ramp || (st.app && st.app.running && st.app.blocking)));
      if (temp && Date.now() < temp.until && (temp.error || !blocked)) { msg = temp.text; error = temp.error; }   // un blocage durable prime sur un message d'information
      else if (!online) { msg = 'Serveur Fanatec injoignable'; error = true; }
      else if (noBase) { msg = ''; }
      else if (status === 'readonly') { msg = 'Lecture seule : base non reconnue comme un Podium DD1'; error = true; }
      else if (lock) { msg = 'Écritures bloquées : ' + lock; error = true; }
      else if (st.app && st.app.running && st.app.blocking) { msg = 'Application Fanatec ouverte : écritures désactivées'; error = true; }
      else if (ramp) { var rd2 = byKey(ramp.key); msg = rd2 ? rd2.abbr + ' en cours de changement : ' + txt(rd2, ramp.value) + ' → ' + txt(rd2, ramp.target) : 'Changement en cours'; }
      else if (st.app && st.app.running) { msg = 'Application Fanatec ouverte : ne règle pas depuis les deux à la fois'; error = true; }
      else if (n) {
        msg = n + (n > 1 ? ' modifications non enregistrées' : ' modification non enregistrée');
        // « Enregistrer » porte sur TOUS les écarts : dire ceux que la vue Favoris ne montre pas
        if (views && view === 'fav' && favs) {
          var out = diffs.filter(function (k) { return !isFav(k); }).length;
          if (out) msg += ', dont ' + out + ' hors favoris';
        }
      }
      setText(el.msg, msg);
      setCls(el.msgbox, 'is-error', error);
      setCls(el.msgbox, 'is-empty', !msg && !lock);
      el.unlock.hidden = !lock || noBase;
      el.rampstop.hidden = !ramp;
      if (noBase) pend = null;

      // Valeurs visées : abandonnées dès que la base les a atteintes (ou après un délai, ou sans base).
      Object.keys(target).forEach(function (k) {
        var tg = target[k];
        if (noBase || vals[k] === tg.value || Date.now() - tg.at > TARGET_MAX_AGE_MS) delete target[k];
      });
      var writable = !!st.writable && online && !ramp;       // pendant un changement pas à pas, tout le reste attend
      var canProfile = !!prof && n > 0 && writable && !Object.keys(target).length;
      el.revert.setAttribute('aria-disabled', canProfile ? 'false' : 'true');
      el.save.setAttribute('aria-disabled', canProfile ? 'false' : 'true');
      setCls(el.groups, 'is-readonly', !writable);

      for (var i = 0; i < keys.length; i++) {
        var d = keys[i], k = d.key, v = noBase ? null : vals[k], item = host.querySelector('#fp-it-' + k);
        if (!item) continue;
        var tg = target[k];
        var shown = tg ? tg.value : v;
        if (views) {
          setCls(item, 'is-fav', isFav(k));
          var st2 = item.querySelector('.fp-star');
          st2.setAttribute('aria-pressed', isFav(k) ? 'true' : 'false');
          st2.disabled = !online || favs === null;
        }
        if (views && d.kind === 'sen') {
          if (pend !== null && v === pend) pend = null;
          paintSlider(item, d, noBase ? null : shown, !!st.writable && online);
        }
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
      if (views) paintViews(noBase);
    }

    /* iPad : vue affichée, étoiles, réglages masqués dans la vue Favoris. */
    function paintViews(noBase) {
      el.views.hidden = noBase;
      var fav = view === 'fav';
      var bs = el.views.querySelectorAll('.fp-view');
      for (var i = 0; i < bs.length; i++) {
        var on = bs[i].getAttribute('data-view') === view;
        setCls(bs[i], 'is-on', on);
        bs[i].setAttribute('aria-pressed', on ? 'true' : 'false');
      }
      setText(el.favlabel, favs && favs.length ? 'Favoris · ' + favs.length : 'Favoris');
      setCls(el.groups, 'is-fav', fav);
      var groups = el.groups.querySelectorAll('.fp-g');
      for (var g = 0; g < groups.length; g++) setCls(groups[g], 'is-nofav', fav && !groups[g].querySelector('.fp-it.is-fav'));
      var empty = !noBase && fav && !!favs && !favs.length;
      el.nofav.hidden = !empty;
      if (empty) el.groups.hidden = true;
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
      if (!S || !S.writable || !open() || ramp) return;
      var d = byKey(key), actual = S.values ? S.values[key] : null;
      if (!d || actual === null || actual === undefined) return;
      var from = target[key] ? target[key].value : actual, next;
      if (d.kind === 'toggle') next = dir;
      else if (key === 'sen' && from > d.max) {            // AUTO : seul « − » (vers la valeur max), AUTO n'est jamais écrit
        if (dir > 0) return;
        next = d.max;
      } else next = Math.max(d.min, Math.min(d.max, from + dir * d.step));
      if (next === from) return;
      if (d.kind === 'sen') pend = null;                       // un pas à la main abandonne la valeur choisie au curseur
      temp = null;                                             // un nouvel appui efface le message précédent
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

    // Appui en cours : { btn, id, x, y, fired, t, i }. Rien n'est envoyé à la pose du doigt (le panneau défile).
    // ── Curseur : le doigt choisit une valeur, rien n'est envoyé ──
    function sliderAt(sl, clientX) {
      var d = byKey(sl.getAttribute('data-slider')), r = sl.querySelector('.fp-rail').getBoundingClientRect();
      return d ? toValue(d, (clientX - r.left) / r.width * 100) : null;
    }
    function sliderPick(d, v) {
      var cur = S && S.values ? S.values[d.key] : null;
      pend = v === cur ? null : v;
      paint();
    }
    function bindSlider() {
      host.addEventListener('pointerdown', function (ev) {
        var sl = ev.target.closest ? ev.target.closest('.fp-slider') : null;
        if (!sl || sl.classList.contains('is-off')) return;
        drag = { sl: sl, id: ev.pointerId, x: ev.clientX, y: ev.clientY, moving: false, before: pend };
        try { sl.setPointerCapture(ev.pointerId); } catch (err) { /* ignoré */ }
      });
      host.addEventListener('pointermove', function (ev) {
        if (!drag || ev.pointerId !== drag.id) return;
        var dx = Math.abs(ev.clientX - drag.x), dy = Math.abs(ev.clientY - drag.y);
        if (!drag.moving && dx > MOVE_CANCEL_PX && dx > dy) drag.moving = true;
        if (drag.moving) { pend = sliderAt(drag.sl, ev.clientX); paint(); }
      });
      host.addEventListener('pointerup', function (ev) {
        if (!drag || ev.pointerId !== drag.id) return;
        var dr = drag, d = byKey(dr.sl.getAttribute('data-slider'));
        drag = null;
        var still = Math.abs(ev.clientX - dr.x) <= MOVE_CANCEL_PX && Math.abs(ev.clientY - dr.y) <= MOVE_CANCEL_PX;
        if (d && (dr.moving || still)) sliderPick(d, sliderAt(dr.sl, ev.clientX));
      });
      host.addEventListener('pointercancel', function (ev) {       // la liste défile : on revient à l'état d'avant
        if (!drag || ev.pointerId !== drag.id) return;
        pend = drag.before; drag = null; paint();
      });
      host.addEventListener('click', function (ev) {
        var b = ev.target.closest ? ev.target.closest('[data-ramp]') : null;
        if (!b || b.disabled) return;
        var what = b.getAttribute('data-ramp');
        if (what === 'no') { pend = null; paint(); }
        else if (what === 'stop') send({ type: 'fanatec.ramp.cancel' });
        else if (what === 'go' && pend !== null && !ramp && S && S.writable && open()) {
          var item = b.closest('.fp-it');
          b.disabled = true;                                        // un seul envoi : le PC répond par la progression
          send({ type: 'fanatec.ramp', key: item.getAttribute('data-key'), target: pend, id: ++seq });
        }
      });
      el.rampstop.addEventListener('click', function () { send({ type: 'fanatec.ramp.cancel' }); });
    }
    function onRamp(d) {
      ramp = d.active ? d : null;
      if (ramp) { pend = null; target = {}; temp = null; }
      paint();
    }
    function onRampResult(r) {
      pend = null;
      say(r.message || 'Changement refusé', !(r.status === 'ok' || r.status === 'cancelled' || r.status === 'noop'), r.status === 'ok' ? 5000 : 9000);
    }

    function holdStop() { if (!hold) return; clearTimeout(hold.t); clearInterval(hold.i); hold = null; }

    function act(btn) {
      var key = btn.getAttribute('data-key'), opt = btn.getAttribute('data-opt');
      if (opt !== null) press(key, opt); else press(key, parseInt(btn.getAttribute('data-dir'), 10));
    }
    function setView(v) {
      view = v;
      try { window.localStorage.setItem(VIEW_KEY, v); } catch (e) { /* ignoré */ }
      el.body.scrollTop = 0;
      paint();
    }

    function bind() {
      host.addEventListener('pointerdown', function (ev) {
        holdStop();
        var btn = ev.target.closest ? ev.target.closest('.fp-b') : null;
        if (!btn || btn.getAttribute('aria-disabled') === 'true' || (ev.button && ev.button !== 0)) return;
        var h = hold = { btn: btn, id: ev.pointerId, x: ev.clientX, y: ev.clientY, fired: false };
        // répétition après un appui maintenu SANS bouger ; jamais pour SEN ni pour Linear / Peak
        if (btn.getAttribute('data-opt') === null && btn.getAttribute('data-key') !== 'sen') {
          h.t = setTimeout(function () {
            if (hold !== h) return;
            h.fired = true; act(btn);
            h.i = setInterval(function () { act(btn); }, HOLD_PERIOD_MS);
          }, HOLD_DELAY_MS);
        }
      });
      host.addEventListener('pointermove', function (ev) {
        if (!hold || ev.pointerId !== hold.id) return;
        if (Math.abs(ev.clientX - hold.x) > MOVE_CANCEL_PX || Math.abs(ev.clientY - hold.y) > MOVE_CANCEL_PX) holdStop();
      });
      host.addEventListener('pointerup', function (ev) {
        if (!hold || ev.pointerId !== hold.id) return;
        var h = hold, over = ev.target.closest ? ev.target.closest('.fp-b') : null;
        holdStop();
        if (!h.fired && over === h.btn && h.btn.getAttribute('aria-disabled') !== 'true') act(h.btn);
      });
      host.addEventListener('pointercancel', holdStop);        // le navigateur prend le geste pour faire défiler
      host.addEventListener('pointerleave', holdStop);
      el.body.addEventListener('scroll', holdStop);
      host.addEventListener('click', function (ev) {
        var t = ev.target.closest ? ev.target.closest('.fp-view, .fp-star') : null;
        if (!t) return;
        if (t.classList.contains('fp-view')) { setView(t.getAttribute('data-view')); return; }
        var key = t.getAttribute('data-star');
        if (!t.disabled) send({ type: 'fanatec.favorites.set', key: key, on: !isFav(key) });   // le PC répond par la nouvelle liste
      });
      el.goall.addEventListener('click', function () { setView('all'); });
      bindSlider();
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
        else if (d && d.type === 'fanatec.favorites') { favs = d.keys || []; paint(); }
        else if (d && d.type === 'fanatec.ramp') onRamp(d);
        else if (d && d.type === 'fanatec.rampResult') onRampResult(d);
        else if (d && d.type === 'fanatec.result') onResult(d);
        else if (d && d.type === 'fanatec.saveResult') onSave(d);
      };
      sock.onopen = function () { paint(); };
      sock.onclose = function () {
        if (ws !== sock) return;                                   // socket remplacée ou fermée volontairement
        ws = null;
        holdStop(); target = {}; pend = null; ramp = null; drag = null;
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
      pend = null; ramp = null; drag = null;                       // quitter l'onglet arrête aussi le changement (côté PC)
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
