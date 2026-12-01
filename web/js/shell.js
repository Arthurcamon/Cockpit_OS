/* ═══════════════════════════════════════════════════════════════════════════
   COCKPIT OS — Coque (alimentation, confirmations)

   - Bouton Alimentation du header (#header-power-btn) → feuille
     « Alimentation du PC » (#ox-power-sheet).
   - Chaque action demande confirmation (#ox-confirm-modal), comme dans la
     maquette, puis appelle POST /shortcuts/system/{action} : la même route que
     le bloc « Actions système » de l'onglet Raccourcis (core/shortcuts.py).
   - Feuille et confirmation vivent hors des onglets (index.html) : elles
     s'affichent quel que soit l'onglet actif, contrairement aux modales
     internes à shortcuts.html / setup.html.

   Fermeture : bouton [data-ox-close], tap sur le fond, touche Échap.
   Retour visuel : UI.showToast (toast global, app-ui-core.js).
   ═══════════════════════════════════════════════════════════════════════════ */
(function () {
  'use strict';

  var POWER_LABELS = {
    lock: 'Verrouillage du PC',
    sleep: 'Mise en veille du PC',
    logoff: 'Fermeture de la session',
    restart: 'Redémarrage du PC (dans 10 s)',
    shutdown: 'Extinction du PC (dans 10 s)'
  };

  var powerSheet = document.getElementById('ox-power-sheet');
  var confirmModal = document.getElementById('ox-confirm-modal');
  var confirmTitle = document.getElementById('ox-confirm-title');
  var confirmText = document.getElementById('ox-confirm-text');
  var confirmBtn = document.getElementById('ox-confirm-btn');
  var powerBtn = document.getElementById('header-power-btn');
  if (!powerSheet || !confirmModal || !powerBtn) return;

  var pendingAction = null;
  var pendingFn = null;          // confirmation générique (CockpitConfirm) : fonction à lancer si on confirme
  var lastFocus = null;

  function open(overlay) {
    overlay.classList.add('is-open');
    overlay.setAttribute('aria-hidden', 'false');
    var first = overlay.querySelector('button');
    if (first) first.focus({ preventScroll: true });
  }

  function close(overlay) {
    overlay.classList.remove('is-open');
    overlay.setAttribute('aria-hidden', 'true');
  }

  function closeAll() {
    close(confirmModal);
    close(powerSheet);
    pendingAction = null;
    pendingFn = null;
    if (lastFocus && lastFocus.focus) lastFocus.focus({ preventScroll: true });
  }

  function toast(msg, type) {
    if (window.UI && UI.showToast) UI.showToast(msg, type);
  }

  function runSystemAction(action) {
    fetch('/shortcuts/system/' + encodeURIComponent(action), {
      method: 'POST',
      headers: { 'Authorization': 'Bearer ' + (window.AUTH_TOKEN || '') }
    })
      .then(function (res) {
        if (!res.ok) throw new Error('HTTP ' + res.status);
        toast(POWER_LABELS[action] || 'Action exécutée', 'info');
      })
      .catch(function () {
        toast('Action impossible : le PC n\'a pas répondu', 'error');
      });
  }

  // Ouverture de la feuille
  powerBtn.addEventListener('click', function () {
    lastFocus = powerBtn;
    open(powerSheet);
  });

  // Choix d'une action → confirmation (la feuille reste ouverte dessous)
  powerSheet.addEventListener('click', function (e) {
    if (e.target === powerSheet) { closeAll(); return; }
    var b = e.target.closest('[data-power]');
    if (!b) return;
    var parts = (b.getAttribute('data-confirm') || 'Confirmer ?|').split('|');
    pendingAction = b.getAttribute('data-power');
    confirmTitle.textContent = parts[0];
    confirmText.textContent = parts[1] || '';
    confirmBtn.textContent = b.textContent.trim();
    open(confirmModal);
  });

  confirmBtn.addEventListener('click', function () {
    var action = pendingAction;
    var fn = pendingFn;
    closeAll();
    if (fn) { fn(); return; }
    if (action) runSystemAction(action);
  });

  // Annuler dans la confirmation : retour à la feuille ; dans la feuille : tout fermer.
  confirmModal.addEventListener('click', function (e) {
    if (e.target === confirmModal || e.target.closest('[data-ox-close]')) {
      close(confirmModal);
      pendingAction = null;
      pendingFn = null;
    }
  });

  // Confirmation globale réutilisable (visible depuis n'importe quel onglet, notch comprise) :
  // CockpitConfirm('Fermer le jeu ?', 'X sera fermé sur le PC.', 'Fermer le jeu', function () { ... })
  window.CockpitConfirm = function (title, text, label, onConfirm) {
    pendingAction = null;
    pendingFn = onConfirm;
    confirmTitle.textContent = title;
    confirmText.textContent = text || '';
    confirmBtn.textContent = label || 'Confirmer';
    lastFocus = document.activeElement;
    open(confirmModal);
  };
  powerSheet.querySelector('[data-ox-close]').addEventListener('click', closeAll);

  document.addEventListener('keydown', function (e) {
    if (e.key !== 'Escape') return;
    if (confirmModal.classList.contains('is-open')) { close(confirmModal); pendingAction = null; }
    else if (powerSheet.classList.contains('is-open')) closeAll();
  });
})();
