/**
 * Cockpit OS — Rendu UI du widget Réseau (onglet Setup) : cartes Wi-Fi/
 * Bluetooth (clic court = bascule activé/désactivé) et sur-menu étendu
 * (appui long = liste des réseaux/appareils, appui long simulé au clavier
 * inexistant sur tablette donc pointerdown/up avec délai).
 * Étend `UI` par assignation — DOIT être chargé après app-ui-core.js et
 * app-ui-audio.js (réutilise UI.toggleBluetoothPower / .toggleBluetoothDeviceConnection).
 * Bluetooth : données réelles déjà diffusées dans audio.state.bluetooth.
 * Wi-Fi : données réelles diffusées dans wifi.state (services/wifi_service.py).
 */

'use strict';

var NET_LONGPRESS_MS = 450;
var _netCardsInited = false;

// Mêmes pictogrammes que setup.html (cartes Wi-Fi/Bluetooth) — style trait
// 1.7px des icônes de l'onglet Raccourcis, couleur héritée (currentColor).
var NET_ICONS = {
  wifi: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round"><path d="M2 8.8a15 15 0 0 1 20 0"/><path d="M5 12.5a10 10 0 0 1 14 0"/><path d="M8.5 16.1a5 5 0 0 1 7 0"/><path d="M12 19.5h.01"/></svg>',
  bluetooth: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round"><path d="M7 7l10 10-5 5V2l5 5L7 17"/></svg>',
  location: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round"><path d="M20 10c0 6-8 12-8 12s-8-6-8-12a8 8 0 0 1 16 0z"/><circle cx="12" cy="10" r="3"/></svg>'
};

// err : vrai pour une panne (adaptateur absent, état inconnu) — classe is-error, pastille rouge sous Nothing (A3).
function netEmptyStateHtml(icon, title, sub, err) {
  return '<div class="empty-state' + (err ? ' is-error' : '') + '"><div class="ic">' + NET_ICONS[icon] + '</div>' +
    '<div class="t">' + esc(title) + '</div><div class="s">' + esc(sub) + '</div></div>';
}

function signalBarsHtml(pct) {
  var p = typeof pct === 'number' ? pct : 0;
  var thresholds = [1, 40, 70];
  var html = '<div class="signal-bars">';
  for (var i = 0; i < 3; i++) {
    html += '<span class="' + (p >= thresholds[i] ? 'active' : '') + '"></span>';
  }
  html += '</div>';
  return html;
}

function renderWifiOverlayColumn(state) {
  var sw = el('net-switch-wifi');
  var list = el('net-list-wifi');
  var enabled = !!(state && state.enabled);
  if (sw) sw.classList.toggle('on', enabled);
  if (!list) return;

  if (!state || state.error) {
    list.innerHTML = netEmptyStateHtml('wifi', 'Wi-Fi indisponible', (state && state.error) || 'Adaptateur introuvable', true);
    return;
  }
  if (!enabled) {
    list.innerHTML = netEmptyStateHtml('wifi', 'Wi-Fi désactivé', 'Activez le Wi-Fi pour voir les réseaux à proximité.');
    return;
  }
  if (state.location_disabled) {
    list.innerHTML = netEmptyStateHtml('location', 'Réseaux non détectables',
      'Activez les Services de localisation sur le PC (Confidentialité et sécurité) pour voir les réseaux Wi-Fi à proximité.');
    return;
  }
  var networks = state.networks || [];
  if (!networks.length) {
    list.innerHTML = netEmptyStateHtml('wifi', 'Aucun réseau détecté', 'Aucun réseau Wi-Fi à proximité pour le moment.');
    return;
  }

  list.innerHTML = networks.map(function(net) {
    var isConnected = !!(state.connected && state.ssid && net.ssid === state.ssid);
    return '<div class="net-list-row" data-ssid="' + esc(net.ssid) + '">' +
      '<div class="name">' + esc(net.ssid) + '</div>' +
      '<div class="meta' + (isConnected ? ' on' : '') + '">' + (isConnected ? 'Connecté' : '') + '</div>' +
      signalBarsHtml(net.signal_pct) +
    '</div>';
  }).join('');

  var rows = list.querySelectorAll('.net-list-row');
  for (var i = 0; i < rows.length; i++) {
    rows[i].addEventListener('click', function() {
      var ssid = this.getAttribute('data-ssid');
      if (state.connected && state.ssid === ssid) return; // déjà connecté
      UI.connectWifiNetwork(ssid);
    });
  }
}

function renderBluetoothOverlayColumn(bt) {
  var sw = el('net-switch-bluetooth');
  var list = el('net-list-bluetooth');
  var enabled = !!(bt && bt.enabled);
  if (sw) sw.classList.toggle('on', enabled);
  if (!list) return;

  if (bt && bt.unavailable) {
    list.innerHTML = netEmptyStateHtml('bluetooth', 'Bluetooth indisponible', bt.reason || 'État du Bluetooth inconnu', true);
    return;
  }

  if (!enabled) {
    list.innerHTML = netEmptyStateHtml('bluetooth', 'Bluetooth désactivé', 'Activez le Bluetooth pour voir les appareils appairés.');
    return;
  }
  var devices = (bt && bt.devices) || [];
  if (!devices.length) {
    list.innerHTML = netEmptyStateHtml('bluetooth', 'Aucun appareil connu', 'Les appareils déjà appairés au PC apparaîtront ici.');
    return;
  }

  list.innerHTML = devices.map(function(dev) {
    return '<div class="net-list-row" data-bt-id="' + esc(dev.id) + '" data-connected="' + (dev.connected ? '1' : '0') + '">' +
      '<div class="name">' + esc(dev.name) + '</div>' +
      '<div class="meta' + (dev.connected ? ' on' : '') + '">' + (dev.connected ? 'Connecté' : 'Déconnecté') + '</div>' +
    '</div>';
  }).join('');

  var rows = list.querySelectorAll('.net-list-row');
  for (var i = 0; i < rows.length; i++) {
    rows[i].addEventListener('click', function() {
      var id = this.getAttribute('data-bt-id');
      var connected = this.getAttribute('data-connected') === '1';
      UI.toggleBluetoothDeviceConnection(id, !connected);
    });
  }
}

// ── Cartes compactes (grille principale) ────────────────────────────────
UI.updateSetupWifi = function(state) {
  State.wifiState = state;
  var card = el('net-card-wifi');
  if (card) {
    var enabled = !!(state && state.enabled);
    card.classList.toggle('on', enabled);
    card.classList.toggle('is-disabled', WIFI_DISABLED);
    card.setAttribute('aria-disabled', WIFI_DISABLED ? 'true' : 'false');
    var sub = card.querySelector('.s');
    var stateEl = card.querySelector('.state');
    if (!state || state.error) {
      if (sub) sub.textContent = 'Indisponible';
      if (stateEl) stateEl.textContent = '—';
    } else if (!enabled) {
      if (sub) sub.textContent = '';
      if (stateEl) stateEl.textContent = 'Désactivé';
    } else if (state.connected && state.ssid) {
      if (sub) sub.textContent = state.ssid;
      if (stateEl) stateEl.textContent = 'Activé';
    } else {
      if (sub) sub.textContent = state.location_disabled ? 'Réseau non détectable' : 'Non connecté';
      if (stateEl) stateEl.textContent = 'Activé';
    }
  }
  renderWifiOverlayColumn(state);
  initNetCards();
};

UI.updateSetupBluetooth = function(audioState) {
  var bt = (audioState && audioState.bluetooth) || null;
  var card = el('net-card-bluetooth');
  if (card) {
    var enabled = !!(bt && bt.enabled);
    card.classList.toggle('on', enabled);
    var sub = card.querySelector('.s');
    var stateEl = card.querySelector('.state');
    var devices = (bt && bt.devices) || [];
    if (bt && bt.unavailable) {
      card.classList.remove('on');
      if (sub) sub.textContent = 'Indisponible';
      if (stateEl) stateEl.textContent = '—';
    } else {
      if (sub) sub.textContent = enabled ? (devices.length ? devices.length + ' appareil' + (devices.length > 1 ? 's' : '') : 'Aucun appareil') : '';
      if (stateEl) stateEl.textContent = enabled ? 'Activé' : 'Désactivé';
    }
  }
  renderBluetoothOverlayColumn(bt);
  initNetCards();
};

// ── Actions ──────────────────────────────────────────────────────────────
// Wi-Fi : la bascule ne fonctionne pas encore. La tuile est grisée (is-disabled) et une notification
// l'explique ; pour réactiver, supprimer WIFI_DISABLED et la classe posée dans updateSetupWifi.
var WIFI_DISABLED = true;
UI.wifiNotReady = function() { UI.showToast('Le Wi-Fi sera disponible dans une prochaine version.', 'info'); };

UI.toggleWifiPower = function(enabled) {
  if (WIFI_DISABLED) { UI.wifiNotReady(); return; }
  send({ type: 'wifi.command', command: 'wifi.toggle', enabled: enabled });
  UI.showToast('Wi-Fi ' + (enabled ? 'activé' : 'désactivé'), 'info');
};

UI.connectWifiNetwork = function(ssid) {
  send({ type: 'wifi.command', command: 'wifi.connect', ssid: ssid });
  UI.showToast('Connexion à ' + ssid + '…', 'info');
};

UI.openNetOverlay = function() {
  var overlay = el('net-overlay');
  if (overlay) overlay.classList.add('is-open');
};

UI.closeNetOverlay = function() {
  var overlay = el('net-overlay');
  if (overlay) overlay.classList.remove('is-open');
};

// ── Cartes : clic court = bascule, appui long = sur-menu étendu ─────────
function initNetCards() {
  if (_netCardsInited) return;
  var wifiCard = el('net-card-wifi');
  var btCard = el('net-card-bluetooth');
  var overlay = el('net-overlay');
  if (!wifiCard || !btCard || !overlay) return; // setup.html pas encore injecté, réessaiera au prochain état
  _netCardsInited = true;

  [wifiCard, btCard].forEach(function(card) {
    var pressTimer = null;
    var longPressed = false;

    function clearTimer() {
      if (pressTimer) { clearTimeout(pressTimer); pressTimer = null; }
    }

    card.addEventListener('pointerdown', function() {
      longPressed = false;
      clearTimer();
      if (WIFI_DISABLED && card === wifiCard) return;
      pressTimer = setTimeout(function() {
        longPressed = true;
        UI.openNetOverlay();
      }, NET_LONGPRESS_MS);
    });

    card.addEventListener('pointerup', function() {
      clearTimer();
      if (longPressed) return; // l'appui long a déjà ouvert le sur-menu
      if (card === wifiCard) {
        UI.toggleWifiPower(!card.classList.contains('on'));
      } else {
        UI.toggleBluetoothPower(!card.classList.contains('on'));
      }
    });

    card.addEventListener('pointerleave', clearTimer);
    card.addEventListener('pointercancel', clearTimer);
    card.addEventListener('contextmenu', function(e) { e.preventDefault(); });
  });

  var closeBtn = el('net-overlay-close');
  if (closeBtn) closeBtn.addEventListener('click', UI.closeNetOverlay);
  overlay.addEventListener('click', function(e) {
    if (e.target === overlay) UI.closeNetOverlay();
  });

  var swWifi = el('net-switch-wifi');
  if (swWifi) swWifi.addEventListener('click', function() {
    UI.toggleWifiPower(!swWifi.classList.contains('on'));
  });
  var swBt = el('net-switch-bluetooth');
  if (swBt) swBt.addEventListener('click', function() {
    UI.toggleBluetoothPower(!swBt.classList.contains('on'));
  });
}
