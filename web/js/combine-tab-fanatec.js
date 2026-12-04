/* Combiné iPad — onglet FANATEC (S6) : panneau partagé js/fanatec-panel.js. La socket /ws/fanatec n'est ouverte
 * que pendant que l'onglet est affiché. Deux affichages : base connectée (13 réglages, vues « Favoris » / « Tous », D2a) ou « Base non connectée ». */
(function () {
  'use strict';
  var panel = null;
  function get() {
    if (!panel) panel = window.FanatecPanel.create(document.getElementById('fp-ipad'), { views: true, stateEl: document.getElementById('hd-fzstate') });
    return panel;
  }
  function pill(show) { var e = document.getElementById('hd-fzstate'); if (e) e.hidden = !show; }
  window.Combine.registerTab({ id: 'fanatec', label: 'Fanatec', order: 30, header: true,
    icon: '<circle cx="12" cy="12" r="9"/><circle cx="12" cy="12" r="2.5"/><path d="M3.5 10.5l6.5.8M20.5 10.5l-6.5.8M12 14.5V21"/>',
    onShow: function () { get().activate(); pill(true); },
    onHide: function () { pill(false); if (panel) panel.deactivate(); } });
})();
