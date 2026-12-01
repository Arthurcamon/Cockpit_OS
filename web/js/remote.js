/**
 * Cockpit OS — Onglet Remote (souris + clavier déportés).
 * WebSocket dédiée /ws/remote (voir core/remote.py + services/remote_input.py),
 * connectée/fermée avec l'onglet (Remote.onActivate/onDeactivate, appelés par
 * activateTab() dans app.js) plutôt qu'ouverte en permanence comme /ws ou
 * /ws/telemetry : ce canal donne un contrôle total clavier+souris, mieux vaut
 * ne le tenir ouvert que le temps où l'onglet est réellement affiché.
 * Dépend de app-core.js (window.AUTH_TOKEN).
 */

'use strict';

window.Remote = (function () {

  // ── Réglages du geste de pavé tactile ─────────────────────────────────────
  var SENSITIVITY = 1.5;        // multiplicateur delta doigt -> delta curseur PC
  var TAP_MAX_MOVE_PX = 10;     // déplacement total sous ce seuil = tap, pas glissement
  var TAP_MAX_MS = 300;         // durée sous ce seuil = tap
  var SCROLL_STEP_PX = 24;      // px de glissement à 2 doigts = 1 cran de molette
  var SCROLL_INVERT = false;    // à inverser si le sens de la molette semble retourné

  var initialized = false;
  var ws = null;
  var reconnectTimer = null;
  var available = true;   // optimiste tant qu'on n'a pas reçu remote.status du serveur

  var els = {};

  // ── WebSocket ──────────────────────────────────────────────────────────────

  function connect() {
    if (ws && (ws.readyState === WebSocket.OPEN || ws.readyState === WebSocket.CONNECTING)) return;
    setStatus('connecting');
    var url = (location.protocol === 'https:' ? 'wss:' : 'ws:') + '//' + location.host +
      '/ws/remote?token=' + encodeURIComponent(window.AUTH_TOKEN || '');
    try {
      ws = new WebSocket(url);
    } catch (e) {
      setStatus('disconnected');
      scheduleReconnect();
      return;
    }
    ws.onopen = function () {
      clearTimeout(reconnectTimer);
      setStatus(available ? 'connected' : 'unavailable');
    };
    ws.onmessage = function (ev) {
      var msg;
      try { msg = JSON.parse(ev.data); } catch (e) { return; }
      if (msg.type === 'remote.status') {
        available = !!msg.available;
        if (!available) {
          console.warn('[Remote] pynput non installé côté serveur : le pavé tactile et le ' +
            'clavier n\'auront aucun effet tant que le PC n\'a pas "pip install pynput" ' +
            '(voir requirements.txt) et redémarré le serveur.');
        }
        setStatus(available ? 'connected' : 'unavailable');
      }
    };
    ws.onerror = function () { setStatus('disconnected'); };
    ws.onclose = function () { setStatus('disconnected'); scheduleReconnect(); };
  }

  function scheduleReconnect() {
    clearTimeout(reconnectTimer);
    reconnectTimer = setTimeout(connect, 2000);
  }

  function disconnect() {
    clearTimeout(reconnectTimer);
    if (ws) {
      var closing = ws;
      ws = null;
      try { closing.onclose = null; closing.close(); } catch (e) { /* déjà fermée */ }
    }
  }

  function send(obj) {
    if (ws && ws.readyState === WebSocket.OPEN) ws.send(JSON.stringify(obj));
  }

  function setStatus(state) {
    if (!els.statusBadge) return;
    els.statusBadge.className = 'rt-status rt-status--' + state;
    if (els.statusLabel) {
      els.statusLabel.textContent = {
        connected: 'PC CONNECTÉ',
        connecting: 'CONNEXION…',
        disconnected: 'DÉCONNECTÉ',
        unavailable: 'CONTRÔLE INDISPONIBLE'
      }[state] || state;
    }
  }

  // ── Pavé tactile ───────────────────────────────────────────────────────────
  // Un seul flux de pointeurs suivi ; dès qu'un 2ᵉ doigt se pose, le geste
  // entier bascule en défilement (voir le prompt : "glisser à 2 doigts").

  function initTouchpad() {
    var pad = els.touchpad;
    if (!pad) return;

    var pointers = {};          // pointerId -> {x, y}
    var mode = null;            // null | 'drag' | 'scroll'
    var startTime = 0;
    var totalMove = 0;          // distance cumulée du 1er doigt (tap vs glissement)
    var longPressTimer = null;
    var longPressFired = false;
    var scrollAccum = 0;
    var scrollCentroidY = null; // Y moyen des doigts actifs, référence du défilement

    function clearLongPress() {
      if (longPressTimer) { clearTimeout(longPressTimer); longPressTimer = null; }
    }

    // Moyenne des Y de tous les doigts actuellement posés — le défilement à 2
    // doigts suit ce centroïde plutôt que la somme des deltas de chaque doigt
    // (qui doublerait la vitesse perçue si les 2 doigts bougent ensemble, et
    // suit correctement le geste même si un seul des 2 doigts bouge vraiment).
    function centroidY() {
      var ids = Object.keys(pointers);
      if (!ids.length) return null;
      var sum = 0;
      for (var i = 0; i < ids.length; i++) sum += pointers[ids[i]].y;
      return sum / ids.length;
    }

    pad.addEventListener('pointerdown', function (e) {
      try { pad.setPointerCapture(e.pointerId); } catch (err) { /* facultatif */ }
      pointers[e.pointerId] = { x: e.clientX, y: e.clientY };
      var count = Object.keys(pointers).length;

      if (count === 1) {
        mode = 'drag';
        startTime = Date.now();
        totalMove = 0;
        longPressFired = false;
        pad.classList.add('is-active');
        clearLongPress();
        // plus de clic droit à l'appui long (le bouton « Clic droit » le remplace) : le pavé garde curseur, clic gauche et défilement
      } else if (count >= 2 && mode !== 'scroll') {
        mode = 'scroll';
        clearLongPress();   // un 2e doigt annule l'appui long à 1 doigt en cours
        scrollAccum = 0;
        scrollCentroidY = centroidY();
      }
    });

    pad.addEventListener('pointermove', function (e) {
      var p = pointers[e.pointerId];
      if (!p) return;
      var dx = e.clientX - p.x, dy = e.clientY - p.y;
      p.x = e.clientX; p.y = e.clientY;

      if (mode === 'drag') {
        totalMove += Math.abs(dx) + Math.abs(dy);
        if (totalMove > TAP_MAX_MOVE_PX) clearLongPress();
        send({ type: 'mouse.move', dx: dx * SENSITIVITY, dy: dy * SENSITIVITY });
      } else if (mode === 'scroll') {
        var cy = centroidY();
        if (cy === null) return;
        if (scrollCentroidY === null) scrollCentroidY = cy;
        var cdy = cy - scrollCentroidY;
        scrollCentroidY = cy;
        var sdy = SCROLL_INVERT ? -cdy : cdy;
        scrollAccum += sdy;
        while (Math.abs(scrollAccum) >= SCROLL_STEP_PX) {
          var step = scrollAccum > 0 ? 1 : -1;
          send({ type: 'mouse.scroll', dy: step });
          scrollAccum -= step * SCROLL_STEP_PX;
        }
      }
    });

    function end(e) {
      if (!pointers[e.pointerId]) return;
      delete pointers[e.pointerId];
      if (Object.keys(pointers).length > 0) {
        // D'autres doigts restent : le geste de défilement continue avec eux —
        // on resynchronise juste la référence pour ne pas produire un saut
        // brutal égal à la position du doigt qui vient de se lever.
        if (mode === 'scroll') scrollCentroidY = centroidY();
        return;
      }

      pad.classList.remove('is-active');
      clearLongPress();
      if (mode === 'drag' && !longPressFired &&
          totalMove <= TAP_MAX_MOVE_PX && (Date.now() - startTime) <= TAP_MAX_MS) {
        send({ type: 'mouse.click', button: 'left' });
      }
      mode = null;
      scrollCentroidY = null;
    }
    pad.addEventListener('pointerup', end);
    pad.addEventListener('pointercancel', end);
  }

  // ── Clavier ─────────────────────────────────────────────────────────────
  // Maj/Verr. Maj ne pilotent QUE le choix du caractère envoyé (voir
  // effectiveChar) : l'injection de caractère (services/remote_input.py::
  // type_char, Unicode) ignore totalement l'état Maj/Verr.Maj réel du PC —
  // c'est le client qui doit donc décider lui-même quel caractère envoyer.
  // Les vraies touches Ctrl/Alt/Alt Gr/Win/Maj sont EN PLUS maintenues côté
  // PC (key.down/key.up) pour rester utilisables dans des combinaisons avec
  // des touches nommées (Maj+Tab, Ctrl+lettre...) et compatibles avec les
  // logiciels qui lisent l'état clavier brut.

  var LETTER_RE = /^[a-zàâäéèêëïîôöùûüÿçñ]$/i;
  var shiftHeld = false;     // vrai tant qu'au moins une touche Maj est au doigt
  var capsActive = false;    // bascule persistante (Verr. Maj)

  // Comptage par référence des modificateurs : deux touches Maj (gauche/
  // droite) de la maquette ne doivent relâcher le VRAI Maj du PC que quand
  // le DERNIER doigt qui le tenait se lève, pas au premier des deux relâchés.
  var modCount = { ctrl: 0, alt: 0, altgr: 0, shift: 0, win: 0 };

  function effectiveChar(base, shifted) {
    if (!shifted) return base;
    var isLetter = LETTER_RE.test(base);
    // Lettres : Maj et Verr. Maj s'annulent l'un l'autre (comme un vrai
    // clavier). Symboles/chiffres : seul Maj compte, Verr. Maj n'a aucun
    // effet dessus sur un vrai clavier non plus.
    var useShifted = isLetter ? (capsActive !== shiftHeld) : shiftHeld;
    return useShifted ? shifted : base;
  }

  function setKeyVisual(btn, active) {
    btn.classList.toggle('is-active', active);
  }

  function modDown(name, btn) {
    modCount[name] = (modCount[name] || 0) + 1;
    if (btn) setKeyVisual(btn, true);
    if (modCount[name] === 1) {
      send({ type: 'key.down', name: name });
      if (name === 'shift') { shiftHeld = true; }
    }
  }

  function modUp(name, btn) {
    if (btn) setKeyVisual(btn, false);
    if (!modCount[name]) return;
    modCount[name] -= 1;
    if (modCount[name] === 0) {
      send({ type: 'key.up', name: name });
      if (name === 'shift') { shiftHeld = false; }
    }
  }

  function initKeyboard() {
    var kb = els.keyboard;
    if (!kb) return;

    // Touches caractère (lettres, chiffres/symboles AZERTY, espace).
    [].forEach.call(kb.querySelectorAll('[data-char]'), function (btn) {
      var base = btn.getAttribute('data-char');
      var shifted = btn.getAttribute('data-shift-char');
      btn.addEventListener('pointerdown', function (e) {
        e.preventDefault();
        send({ type: 'key.tap', char: effectiveChar(base, shifted) });
      });
    });

    // Espace : traité comme un caractère (voir remote.html), pas comme une
    // touche nommée — un simple espace injecté, aucun état à faire varier.
    var spaceBtn = kb.querySelector('[data-named="space"]');
    if (spaceBtn) {
      spaceBtn.addEventListener('pointerdown', function (e) {
        e.preventDefault();
        send({ type: 'key.tap', char: ' ' });
      });
    }

    // Touches nommées non imprimables : appui+relâchement immédiat côté PC.
    [].forEach.call(kb.querySelectorAll('[data-named]'), function (btn) {
      var name = btn.getAttribute('data-named');
      if (name === 'space') return;   // déjà câblée ci-dessus
      btn.addEventListener('pointerdown', function (e) {
        e.preventDefault();
        send({ type: 'key.tap', named: name });
      });
    });

    // Modificateurs : maintenus côté PC tant que le doigt reste posé.
    // setPointerCapture est important ici : sans lui, un doigt qui glisse
    // légèrement hors de la touche en se relevant déclencherait pointerup
    // sur un AUTRE élément, et le key.up ne partirait jamais (touche
    // "bloquée enfoncée" côté PC jusqu'au filet de sécurité de 15s du
    // serveur) — voir core/remote.py.
    [].forEach.call(kb.querySelectorAll('[data-mod]'), function (btn) {
      var name = btn.getAttribute('data-mod');
      btn.addEventListener('pointerdown', function (e) {
        e.preventDefault();
        try { btn.setPointerCapture(e.pointerId); } catch (err) { /* facultatif */ }
        modDown(name, btn);
      });
      ['pointerup', 'pointercancel', 'lostpointercapture'].forEach(function (ev) {
        btn.addEventListener(ev, function () { modUp(name, btn); });
      });
    });

    // Verr. Maj : bascule persistante côté client + vrai appui côté PC (pour
    // rester synchronisé avec un clavier physique éventuellement branché en
    // même temps — voir le commentaire en tête de section : sans effet sur
    // les caractères que CE clavier virtuel envoie, géré par capsActive).
    var capsBtn = kb.querySelector('[data-toggle="capslock"]');
    if (capsBtn) {
      capsBtn.addEventListener('pointerdown', function (e) {
        e.preventDefault();
        capsActive = !capsActive;
        capsBtn.classList.toggle('is-toggled', capsActive);
        send({ type: 'key.tap', named: 'capslock' });
      });
    }
  }

  function resetKeyboardState() {
    shiftHeld = false;
    capsActive = false;
    if (altTab) { clearTimeout(altTab.timer); clearInterval(altTab.keep); altTab = null; }   // Alt+Tab maintenu : abandonné
    modCount = { ctrl: 0, alt: 0, altgr: 0, shift: 0, win: 0 };
    if (!els.keyboard) return;
    [].forEach.call(els.keyboard.querySelectorAll('.is-active, .is-toggled'), function (btn) {
      btn.classList.remove('is-active', 'is-toggled');
    });
  }

  // ── Rangée de raccourcis ───────────────────────────────────────────────────
  // Un tap = UN message {"type":"shortcut", name}. La combinaison est
  // assemblée et séquencée côté serveur (services/remote_input.py) — jamais
  // reconstruite ici à partir de deux appuis réseau séparés.

  // Alt + Tab est MAINTENU : Alt reste enfoncé côté PC tant que le doigt reste sur le bouton,
  // donc le sélecteur de fenêtres de Windows reste affiché (un envoi Alt↓ Tab↓ Tab↑ Alt↑ d'un
  // seul bloc le fermait aussitôt). Appui bref = bascule vers la fenêtre précédente ; doigt
  // maintenu = sélecteur ; un 2ᵉ doigt sur le bouton (ou les flèches du clavier) passe à la
  // fenêtre suivante ; relâcher = ouvre la fenêtre sélectionnée. Alt passe par modDown/modUp :
  // il partage donc le comptage, le relâchement de sécurité et la touche Alt du clavier.
  var ALT_TAB_TAB_DELAY_MS = 40;     // laisse Windows enregistrer Alt avant le Tab
  var ALT_TAB_KEEPALIVE_MS = 5000;   // signe de vie : sinon le serveur relâche Alt après 15 s sans message
  var altTab = null;                 // {pointerId, btn, tabSent, timer, keep} pendant un maintien

  function altTabTap() { send({ type: 'key.tap', named: 'tab' }); }

  function altTabStart(btn, e) {
    if (altTab) { altTabTap(); return; }              // 2ᵉ doigt : fenêtre suivante, Alt reste enfoncé
    try { btn.setPointerCapture(e.pointerId); } catch (err) { /* facultatif */ }
    var st = altTab = { pointerId: e.pointerId, btn: btn, tabSent: false, timer: null, keep: null };
    modDown('alt', btn);
    st.timer = setTimeout(function () { st.tabSent = true; altTabTap(); }, ALT_TAB_TAB_DELAY_MS);
    st.keep = setInterval(function () { send({ type: 'ping' }); }, ALT_TAB_KEEPALIVE_MS);
  }

  function altTabEnd(e) {
    var st = altTab;
    if (!st || (e && e.pointerId !== undefined && e.pointerId !== st.pointerId)) return;
    altTab = null;
    clearTimeout(st.timer);
    clearInterval(st.keep);
    if (st.tabSent) {
      modUp('alt', st.btn);
    } else {                                           // appui très bref : le Tab part avant de relâcher Alt
      altTabTap();
      setTimeout(function () { modUp('alt', st.btn); }, ALT_TAB_TAB_DELAY_MS);
    }
  }

  function initShortcuts() {
    if (!els.shortcuts) return;
    // les raccourcis sont répartis entre la rangée de touches et la feuille clavier.
    [].forEach.call(document.querySelectorAll('#tab-remote [data-shortcut]'), function (btn) {
      var name = btn.getAttribute('data-shortcut');
      if (name === 'alt_tab') {
        btn.addEventListener('pointerdown', function (e) { e.preventDefault(); altTabStart(btn, e); });
        ['pointerup', 'pointercancel', 'lostpointercapture'].forEach(function (ev) {
          btn.addEventListener(ev, altTabEnd);
        });
        return;
      }
      btn.addEventListener('pointerdown', function (e) {
        e.preventDefault();
        send({ type: 'shortcut', name: name });
      });
    });
  }

  // ── Boutons de souris, défilement, vitesse, touches Tab / Entrée, feuille clavier ───────
  function initMouseButtons() {
    var tab = document.getElementById('tab-remote');
    if (!tab) return;
    [].forEach.call(tab.querySelectorAll('[data-rt-click]'), function (btn) {
      var kind = btn.getAttribute('data-rt-click');
      btn.addEventListener('pointerdown', function (e) {
        e.preventDefault();
        if (kind === 'double') {
          send({ type: 'mouse.click', button: 'left' });
          setTimeout(function () { send({ type: 'mouse.click', button: 'left' }); }, 130);
        } else {
          send({ type: 'mouse.click', button: kind });
        }
      });
    });
    [].forEach.call(tab.querySelectorAll('[data-rt-scroll]'), function (btn) {
      var dir = btn.getAttribute('data-rt-scroll') === 'up' ? 1 : -1;
      var timer = null;
      function stop() { clearInterval(timer); timer = null; }
      btn.addEventListener('pointerdown', function (e) {
        e.preventDefault();
        send({ type: 'mouse.scroll', dy: dir * 3 });
        stop();
        timer = setInterval(function () { send({ type: 'mouse.scroll', dy: dir * 3 }); }, 90);   // maintenu = défilement continu
      });
      ['pointerup', 'pointercancel', 'pointerleave'].forEach(function (ev) { btn.addEventListener(ev, stop); });
    });
    var speed = document.getElementById('rt-speed');
    if (speed) {
      var apply = function () {
        SENSITIVITY = (parseInt(speed.value, 10) || 6) * 0.25;   // 6 (défaut) = 1,5 comme avant
        speed.style.setProperty('--p', ((speed.value - speed.min) / (speed.max - speed.min) * 100).toFixed(1));   // remplissage (Nothing)
      };
      speed.addEventListener('input', apply);
      apply();
    }
    [].forEach.call(tab.querySelectorAll('[data-rt-key]'), function (btn) {
      btn.addEventListener('pointerdown', function (e) {
        e.preventDefault();
        send({ type: 'key.tap', named: btn.getAttribute('data-rt-key') });
      });
    });
    var sheet = document.getElementById('rt-kbsheet');
    var open = document.getElementById('rt-kb-open');
    var close = document.getElementById('rt-kb-close');
    function setSheet(on) {
      if (!sheet) return;
      sheet.classList.toggle('is-open', on);
      if (!on) resetKeyboardState();
    }
    if (open) open.addEventListener('click', function () { setSheet(true); });
    if (close) close.addEventListener('click', function () { setSheet(false); });
  }

  // ── Cycle de vie (appelé par activateTab(), app.js) ───────────────────────

  function init() {
    if (initialized) return;
    initialized = true;
    els.touchpad = document.getElementById('rt-touchpad');
    els.statusBadge = document.getElementById('rt-status-badge');
    els.statusLabel = document.getElementById('rt-status-label');
    els.shortcuts = document.getElementById('rt-shortcuts');
    els.keyboard = document.getElementById('rt-keyboard');
    if (!els.touchpad) { initialized = false; return; }   // contenu de l'onglet pas encore injecté
    initTouchpad();
    initKeyboard();
    initShortcuts();
    initMouseButtons();
  }

  function onActivate() {
    init();
    resetKeyboardState();
    connect();
  }

  function onDeactivate() {
    disconnect();
    resetKeyboardState();
    var sheet = document.getElementById('rt-kbsheet');
    if (sheet) sheet.classList.remove('is-open');
  }

  return { onActivate: onActivate, onDeactivate: onDeactivate };
})();
