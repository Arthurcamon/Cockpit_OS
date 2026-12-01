/**
 * Cockpit OS — Fondations partagées : config, état global, utilitaires DOM.
 * Doit être chargé en premier (tous les autres fichiers app-*.js en dépendent).
 */

'use strict';

function createThrottled(fn, delay) {
  var lastCall = 0;
  var scheduled = null;
  return function() {
    var args = arguments;
    var now = Date.now();
    if (now - lastCall >= delay) {
      lastCall = now;
      fn.apply(null, args);
    } else {
      if (scheduled) clearTimeout(scheduled);
      scheduled = setTimeout(function() {
        lastCall = Date.now();
        fn.apply(null, args);
      }, delay - (now - lastCall));
    }
  };
}

// ═══════════════════════════════════════════════════════════════════════════
// Mise à l'échelle du canevas 1920x1200 (#app-shell, index.html)
// La maquette de référence est un fichier figé à 1920x1200px (unités fixes,
// pas de %/vw) — ce script applique un transform:scale() calculé pour que ce
// canevas tienne, centré, dans n'importe quelle fenêtre/écran réel, en
// préservant EXACTEMENT ses proportions (letterboxing si le ratio diffère)
// plutôt que de laisser les valeurs en pixels fixes du chrome se retrouver
// disproportionnées sur une fenêtre plus petite/différente. Sur la
// résolution cible réelle (tablette, 1920x1200), scale=1 : aucun effet.
// ═══════════════════════════════════════════════════════════════════════════
var APP_CANVAS_WIDTH = 1920;
var APP_CANVAS_HEIGHT = 1200;

// Clavier à l'écran (C3, 2026-11-26) : certains navigateurs (kiosque Android) RÉDUISENT la fenêtre quand le clavier
// s'ouvre ; toute l'app rétrécissait alors dans l'espace restant. Tant qu'un champ de saisie a le focus et que seule la
// hauteur a nettement diminué, on garde la taille sans clavier ; l'app est seulement remontée si le champ saisi serait caché.
var APP_KEYBOARD_MIN_PX = 120;   // en dessous, ce n'est pas un clavier (barre du navigateur, etc.)
var APP_FIELD_MARGIN_PX = 16;    // espace gardé entre le champ saisi et le clavier
var appFullSize = null;          // dernière taille de fenêtre sans clavier {w, h}

function appTypingField() {
  var a = document.activeElement;
  if (!a || a.getAttribute('inputmode') === 'none' || a.readOnly) return null;
  if (a.isContentEditable || a.tagName === 'TEXTAREA') return a;
  if (a.tagName === 'INPUT' && /^(text|search|password|email|number|url|tel)$/.test(a.type)) return a;
  return null;
}

function applyAppScale() {
  var shell = document.getElementById('app-shell');
  if (!shell) return;
  var w = window.innerWidth, h = window.innerHeight;
  var field = appTypingField();
  var keyboard = !!(field && appFullSize && w === appFullSize.w && appFullSize.h - h >= APP_KEYBOARD_MIN_PX);
  if (!keyboard) appFullSize = { w: w, h: h };
  var fullH = appFullSize.h;
  var scale = Math.min(w / APP_CANVAS_WIDTH, fullH / APP_CANVAS_HEIGHT);
  var offsetX = (w - APP_CANVAS_WIDTH * scale) / 2;
  var offsetY = (fullH - APP_CANVAS_HEIGHT * scale) / 2;
  shell.style.transform = 'translate(' + offsetX + 'px, ' + offsetY + 'px) scale(' + scale + ')';
  if (keyboard) {
    var box = field.getBoundingClientRect();                       // mesuré avec la transformation ci-dessus
    var hidden = box.bottom + APP_FIELD_MARGIN_PX - h;
    if (hidden > 0) {
      var lift = Math.min(hidden, Math.max(0, box.top - APP_FIELD_MARGIN_PX));   // le haut du champ reste visible
      shell.style.transform = 'translate(' + offsetX + 'px, ' + (offsetY - lift) + 'px) scale(' + scale + ')';
    }
  }
  document.documentElement.classList.toggle('kb-open', keyboard);
}

// Même principe que _APP_META (services/process_monitor.py) — noms alignés
// entre les deux tables pour les applis communes aux deux widgets (Setup).
var PROCESS_NAME_MAP = {
  'firefox': 'Firefox',
  'msedge': 'Microsoft Edge',
  'msedgewebview2': 'Microsoft Edge',
  'chrome': 'Google Chrome',
  'brave': 'Brave',
  'opera': 'Opera',
  'vlc': 'VLC Media Player',
  'spotify': 'Spotify',
  'discord': 'Discord',
  'steam': 'Steam',
  'steamwebhelper': 'Steam',
  'deezer': 'Deezer',
  'obs64': 'OBS Studio',
  'obs32': 'OBS Studio',
  'simhub': 'SimHub',
  'simhub64': 'SimHub',
  'claude': 'Claude',
  'foobar2000': 'foobar2000',
  'mpc-hc': 'MPC-HC',
  'mpc-hc64': 'MPC-HC',
  'wmplayer': 'Windows Media Player',
  'groove': 'Groove Musique'
};

function getDisplayNameForApp(rawName) {
  if (!rawName) return 'Application';
  var cleanName = rawName.replace(/\.exe$/i, '').trim();
  var lower = cleanName.toLowerCase();
  if (PROCESS_NAME_MAP[lower]) {
    return PROCESS_NAME_MAP[lower];
  }
  if (cleanName.length > 2) {
    return cleanName.charAt(0).toUpperCase() + cleanName.slice(1);
  }
  return cleanName || rawName;
}

// ═══════════════════════════════════════════════════════════════════════════
// Configuration
// ═══════════════════════════════════════════════════════════════════════════

var CONFIG = {
  // Utilise wss:// automatiquement si la page est servie en HTTPS (évite les erreurs mixed-content)
  // Le token (injecté par le serveur dans window.AUTH_TOKEN) authentifie la connexion WebSocket.
  WS_URL: (location.protocol === 'https:' ? 'wss' : 'ws') + '://' + location.host + '/ws?token=' + encodeURIComponent(window.AUTH_TOKEN || ''),
  WS_RECONNECT_DELAY_BASE: 2000, // ms de base avant reconnexion (croissance exponentielle)
  WS_RECONNECT_DELAY_MAX: 30000, // plafond de la reconnexion (essais illimités)
  SEARCH_DEBOUNCE: 500,          // ms d'attente après la frappe
};

// ═══════════════════════════════════════════════════════════════════════════
// État global (lecture seule depuis l'extérieur)
// ═══════════════════════════════════════════════════════════════════════════

var State = {
  ws: null,
  reconnectCount: 0,
  reconnectTimer: null,
  activeTab: null,
  mediaState: {},
  // Jeu réellement en cours sur le PC, détecté par le serveur (message
  // "game.state", appliqué par ShortcutsController.applyGameState) —
  // { appId, name } ou null.
  steamRunning: null,
  currentFilter: 'track',
  searchDebounceTimer: null,
  currentView: 'playlists',
  breadcrumb: [{ label: 'Accueil', view: 'playlists', data: null }],
  originalTracks: [],
  sortedTracks: [],
  tracksContext: {},
  allPlaylists: [],
  playlistsExpanded: false,
  // File d'attente musicale : SUR LE SERVEUR depuis S4 (services/deezer_queue.py). Dernier `queue.state` reçu :
  // { active, index, total, current, upcoming[4], version, source } — jamais de copie locale de la liste.
  queue: null,
  playPlaylistInstantlyOnArrival: null,
  playlistSortMode: 'recent',
};

/**
 * Dégradé de remplissage pour un slider de volume — lilas → violet
 * (même paire que .media-cover-container), pour relier visuellement le
 * volume à l'identité du lecteur média plutôt qu'introduire une couleur
 * de plus. `pct` est le pourcentage rempli (0–100).
 */
function sliderFillBackground(pct) {
  return 'linear-gradient(90deg, #c9c2f2 0%, #8577d9 ' + pct + '%, rgba(255,255,255,0.10) ' + pct + '%, rgba(255,255,255,0.10) 100%)';
}

// Peint le remplissage d'un slider APRÈS que sa .value a été posée. Les jauges
// de l'onglet Endurance (.ed-range) dessinent leur propre remplissage via
// --ed-p (voir endurance.css) : un gradient inline en !important (ci-dessus)
// l'écraserait, d'où cette exception ; edSyncRange est défini par le fragment
// endurance.html (absent tant que l'onglet n'est pas chargé : sans effet, le
// fragment resynchronise toutes ses jauges au chargement). Tous les autres
// sliders de l'app gardent exactement l'ancien comportement.
function paintSlider(slider, pct) {
  if (!slider) return;
  if (slider.classList && slider.classList.contains('ed-range')) {
    if (window.edSyncRange) window.edSyncRange(slider);
    return;
  }
  slider.style.setProperty('background', sliderFillBackground(pct), 'important');
}

// ═══════════════════════════════════════════════════════════════════════════
// Utilitaires DOM
// ═══════════════════════════════════════════════════════════════════════════

function el(id) { return document.getElementById(id); }

function setText(id, text) {
  var node = el(id);
  if (node) node.textContent = text;
}

function setImg(id, src) {
  var node = el(id);
  if (node && src) { node.src = src; node.style.display = 'block'; }
}

// Icône d'application : vraie icône extraite de l'exécutable par le serveur
// (iconUrl, services/app_icons.py) si disponible, sinon emoji de repli.
// Ne touche au DOM que si quelque chose a changé (appelée à chaque tick).
// A7 (Nothing) : une seule icône de secours au trait pour toute app sans logo (avant : un emoji choisi par
// le serveur ou par app-ui-audio.js). Le 3e paramètre est gardé pour compatibilité mais n'est plus affiché.
var APP_FALLBACK_ICON = '<svg class="ox-ic app-fallback-ic" aria-hidden="true"><use href="#i-app"/></svg>';
function renderAppIcon(container, iconUrl, fallbackEmoji) {
  if (!container) return;
  fallbackEmoji = APP_FALLBACK_ICON;
  var img = container.firstElementChild;
  if (iconUrl) {
    if (img && img.tagName === 'IMG' && img.getAttribute('src') === iconUrl) return;
    container.textContent = '';
    img = document.createElement('img');
    img.className = 'app-icon-img';
    img.alt = '';
    img.src = iconUrl;
    img.onerror = function() { container.innerHTML = fallbackEmoji; };
    container.appendChild(img);
  } else if (img || !container.querySelector('.app-fallback-ic')) {
    container.innerHTML = fallbackEmoji;
  }
}

function esc(str) {
  return String(str !== undefined && str !== null ? str : '')
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;')
    .replace(/"/g, '&quot;')
    .replace(/'/g, '&#39;');
}

function formatTime(seconds) {
  if (!seconds || isNaN(seconds)) return '0:00';
  var s = Math.floor(seconds);
  var m = Math.floor(s / 60);
  var rem = s % 60;
  return m + ':' + (rem < 10 ? '0' : '') + rem;
}

function debounce(fn, delay) {
  var timer;
  return function() {
    var context = this;
    var args = arguments;
    clearTimeout(timer);
    timer = setTimeout(function() {
      fn.apply(context, args);
    }, delay);
  };
}

// Appliquée tout de suite (le DOM de #app-shell existe déjà : ce script est
// chargé en toute fin de <body>) pour éviter un flash non mis à l'échelle,
// puis réappliquée au redimensionnement (rotation tablette, fenêtre PC).
applyAppScale();
window.addEventListener('resize', createThrottled(applyAppScale, 100));
// changement de champ pendant que le clavier est ouvert, ou fermeture : on recalcule
document.addEventListener('focusin', function() { setTimeout(applyAppScale, 60); });
document.addEventListener('focusout', function() { setTimeout(applyAppScale, 60); });
