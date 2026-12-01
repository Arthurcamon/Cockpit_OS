/* Combiné iPad — onglet FANATEC (S6) : panneau partagé js/fanatec-panel.js. La socket /ws/fanatec n'est ouverte
 * que pendant que l'onglet est affiché. Deux affichages : base connectée (13 réglages) ou « Base non connectée ». */
(function () {
  'use strict';
  var panel = null;
  function get() {
    if (!panel) panel = window.FanatecPanel.create(document.getElementById('fp-ipad'));
    return panel;
  }
  window.Combine.registerTab({ id: 'fanatec', label: 'Fanatec', order: 30,
    onShow: function () { get().activate(); },
    onHide: function () { if (panel) panel.deactivate(); } });
})();
