/**
 * Cockpit OS — onglet Fanatec de l'app maître (S6) : héberge le panneau partagé js/fanatec-panel.js.
 * FanatecPage.onActivate / onDeactivate sont appelés par app.js ; la socket /ws/fanatec n'est ouverte que pendant
 * que l'onglet est affiché. Le fragment tabs/fanatec.html est chargé à la demande : le panneau se crée au premier affichage.
 */
'use strict';

window.FanatecPage = (function () {
  var panel = null, hostEl = null;

  function ensure() {
    var h = document.getElementById('fp-master');
    if (!h || !window.FanatecPanel) return null;
    if (h !== hostEl) {                      // fragment (re)chargé : nouveau panneau
      if (panel) panel.deactivate();
      hostEl = h;
      panel = window.FanatecPanel.create(h);
    }
    return panel;
  }
  function onActivate() { var p = ensure(); if (p) p.activate(); }
  function onDeactivate() { if (panel) panel.deactivate(); }

  return { onActivate: onActivate, onDeactivate: onDeactivate };
})();
