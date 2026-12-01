/**
 * Cockpit OS — Sur-menu de la notch (header) : ouverture/fermeture au tap et
 * interactivité des contrôles (étapes 2 et 3 — cette dernière ajoute le
 * scale-up/fade depuis la position de la notch fermée, symétrique à la
 * fermeture). Réutilise EXACTEMENT les mêmes commandes que les lecteurs
 * Deezer/Dashboard (Media.*, app-commands.js) et le même flux de confirmation que les
 * actions système de Raccourcis (ShortcutsController.confirmGenericAction)
 * — pas de logique séparée à maintenir. Dépend de app-core.js (el/setText),
 * app-commands.js (Media), app-ws.js (State) et shortcuts.js (ShortcutsController).
 * « Précédent » / « Suivant » = Media.command : le serveur passe par la file d'attente quand elle est active (S4).
 */

'use strict';

// Durée de la transition scale/opacity du panneau (.notch-menu, style.css)
// — gardée ici pour resynchroniser le nettoyage du transform-origin après
// la fermeture (voir closeNotchMenu).
var NOTCH_MENU_TRANSITION_MS = 280;

// Calcule et pose le point d'origine du scale-up sur #notch-menu, en % de
// SA PROPRE boîte non transformée (offsetWidth/Height, insensibles au
// transform) — même principe que .modal-card--from-origin (shortcuts.js) :
// le panneau semble alors grandir depuis le centre exact de la notch
// fermée, quelle que soit l'échelle en cours (transform:translate(-50%,
// -50%) reste indépendant de cette origine, cf. spec CSS transform-origin).
function setNotchMenuOriginFromNotch() {
  var notch = el('header-notch');
  var menu = el('notch-menu');
  if (!notch || !menu) return;

  var notchRect = notch.getBoundingClientRect();
  var menuRect = menu.getBoundingClientRect();
  var menuCenterX = menuRect.left + menuRect.width / 2;
  var menuCenterY = menuRect.top + menuRect.height / 2;
  var naturalW = menu.offsetWidth;
  var naturalH = menu.offsetHeight;
  if (!naturalW || !naturalH) return;

  var notchCenterX = notchRect.left + notchRect.width / 2;
  var notchCenterY = notchRect.top + notchRect.height / 2;

  var originX = 50 + ((notchCenterX - menuCenterX) / naturalW) * 100;
  var originY = 50 + ((notchCenterY - menuCenterY) / naturalH) * 100;
  menu.style.transformOrigin = originX + '% ' + originY + '%';
}

function openNotchMenu(evt) {
  var scrim = el('notch-menu-scrim');
  var menu = el('notch-menu');
  var notch = el('header-notch');
  if (!menu) return;

  clearTimeout(menu._resetOriginTimer);
  // le panneau s'ouvre À LA PLACE de la notch (même haut, même centre), du côté touché.
  var side = (evt && evt.target && evt.target.closest && evt.target.closest('.notch__half--game')) ? 'game' : 'music';
  menu.setAttribute('data-open', side);
  if (notch) {
    var nr = notch.getBoundingClientRect();
    var shell = el('app-shell');
    var sr = shell ? shell.getBoundingClientRect() : { left: 0, top: 0, width: 1920 };
    var scale = (sr.width / 1920) || 1;     // le canevas est mis à l'échelle (applyAppScale, app-core.js)
    menu.style.left = (((nr.left + nr.width / 2) - sr.left) / scale) + 'px';
    menu.style.top = ((nr.top - sr.top) / scale) + 'px';
  }
  // Mesuré AVANT d'ajouter .is-open : le panneau est encore à son échelle
  // "fermée" (0.35, transform-origin remis à 50%/50% par la fermeture
  // précédente, voir plus bas) — un scale uniforme autour du centre
  // préserve le centre réel, donc la mesure reste fiable à chaque ouverture.
  setNotchMenuOriginFromNotch();

  if (notch) notch.classList.add('is-menu-open');
  if (scrim) scrim.classList.add('is-open');
  menu.classList.add('is-open');
}

function closeNotchMenu() {
  var scrim = el('notch-menu-scrim');
  var menu = el('notch-menu');
  var notch = el('header-notch');
  if (scrim) scrim.classList.remove('is-open');
  if (menu) menu.classList.remove('is-open');
  if (notch) notch.classList.remove('is-menu-open');

  // Remet l'origine à 50%/50% une fois la fermeture terminée (le panneau
  // est alors invisible, aucun à-coup visuel) — garantit que la PROCHAINE
  // mesure d'ouverture reparte d'un état neutre plutôt que de l'origine
  // décentrée de cette fois-ci, qui fausserait le calcul suivant.
  if (menu) {
    menu._resetOriginTimer = setTimeout(function() {
      menu.style.transformOrigin = '';
    }, NOTCH_MENU_TRANSITION_MS);
  }
}

// Barre de progression — tap pour aller directement à une position, drag
// pour scruber en continu (pointer events : couvre souris ET tactile,
// setPointerCapture évite de perdre le geste si le doigt sort de la barre).
// Commit réel (Media.seek) seulement au relâchement, l'affichage pendant le
// drag est purement local (transform/position, pas de reflow ailleurs).
function initNotchMenuSeekDrag() { initSeekDrag('notchmenu-progress-bar', 'notchmenu-progress-fill', 'notchmenu-progress-thumb'); }
function initSeekDrag(barId, fillId, thumbId) {
  var bar = el(barId);
  if (!bar) return;
  var dragging = false;

  function pctFromEvent(evt) {
    var rect = bar.getBoundingClientRect();
    return Math.max(0, Math.min(1, (evt.clientX - rect.left) / rect.width));
  }
  function paint(pct) {
    var fill = el(fillId);
    var thumb = el(thumbId);
    if (fill) fill.style.width = (pct * 100) + '%';
    if (thumb) thumb.style.left = (pct * 100) + '%';
  }

  bar.addEventListener('pointerdown', function(evt) {
    var duration = State.mediaState ? State.mediaState.duration : 0;
    if (!duration) return;
    dragging = true;
    bar.setPointerCapture(evt.pointerId);
    paint(pctFromEvent(evt));
  });
  bar.addEventListener('pointermove', function(evt) {
    if (!dragging) return;
    paint(pctFromEvent(evt));
  });
  bar.addEventListener('pointerup', function(evt) {
    if (!dragging) return;
    dragging = false;
    var duration = State.mediaState ? State.mediaState.duration : 0;
    if (duration > 0) Media.seek(pctFromEvent(evt) * duration);
  });
  bar.addEventListener('pointercancel', function() { dragging = false; });
}

document.addEventListener('DOMContentLoaded', function() {
  var notch = el('header-notch');
  if (notch) notch.addEventListener('click', openNotchMenu);

  var closeBtn = el('notch-menu-close');
  if (closeBtn) closeBtn.addEventListener('click', closeNotchMenu);

  var scrim = el('notch-menu-scrim');
  if (scrim) scrim.addEventListener('click', closeNotchMenu);

  // --- Transport — mêmes commandes que #mini-prev/#mini-play/#mini-next
  // (app.js) : jamais de réimplémentation séparée. ---
  var prevBtn = el('notchmenu-prev');
  if (prevBtn) {
    prevBtn.addEventListener('click', function() { Media.command('previous'); });
  }
  var playBtn = el('notchmenu-play');
  if (playBtn) playBtn.addEventListener('click', function() { Media.command('toggle'); });
  var nextBtn = el('notchmenu-next');
  if (nextBtn) {
    nextBtn.addEventListener('click', function() { Media.command('next'); });
  }
  var shuffleBtn = el('notchmenu-shuffle');
  if (shuffleBtn) shuffleBtn.addEventListener('click', function() { Media.command('shuffle.toggle'); });
  var repeatBtn = el('notchmenu-repeat');
  if (repeatBtn) repeatBtn.addEventListener('click', function() { Media.command('repeat.cycle'); });

  initNotchMenuSeekDrag();

  // --- Lecteur plein écran de l'onglet Deezer (maquette) : mêmes commandes que le menu de la notch ---
  var dzp = {
    'dzp-prev': function() { Media.command('previous'); },
    'dzp-play': function() { Media.command('toggle'); },
    'dzp-next': function() { Media.command('next'); },
    'dzp-shuffle': function() { Media.command('shuffle.toggle'); },
    'dzp-repeat': function() { Media.command('repeat.cycle'); }
  };
  document.addEventListener('click', function(e) {
    var b = e.target.closest && e.target.closest('#view-player button');
    if (b && dzp[b.id]) dzp[b.id]();
    // Bandeau mini-lecteur : le bouton lecture / pause agit, le reste du bandeau ouvre le lecteur
    if (e.target.closest && e.target.closest('#dzm-play')) { Media.command('toggle'); return; }
    if (e.target.closest && e.target.closest('#dz-mini')) openPlayerView();
  });
  document.addEventListener('keydown', function(e) {
    if ((e.key === 'Enter' || e.key === ' ') && e.target.id === 'dz-mini') { e.preventDefault(); openPlayerView(); }
  });
  document.addEventListener('pointerdown', function(e) {
    // la barre de progression du lecteur naît avec le fragment Deezer (chargé à la demande)
    var bar = e.target.closest && e.target.closest('#dzp-progress-bar');
    if (bar && !bar._seekBound) { bar._seekBound = true; initSeekDrag('dzp-progress-bar', 'dzp-progress-fill', 'dzp-progress-thumb'); }
  }, true);

  // --- La pochette du menu de la notch ouvre le lecteur plein écran (maquette) ---
  var cbox = el('notchmenu-cover-box');
  if (cbox) {
    cbox.setAttribute('role', 'button');
    cbox.setAttribute('aria-label', 'Ouvrir le lecteur');
    cbox.addEventListener('click', function() {
      closeNotchMenu();
      State.pendingPlayerView = true;
      activateTab('deezer').then(function() {
        if (el('view-player') && State.pendingPlayerView) { State.pendingPlayerView = false; openPlayerView(); }
      });
    });
  }

  // --- "Fermer le jeu" — aucune commande de fermeture à distance n'existe
  // côté serveur. L'indicateur "en cours" suit désormais l'état réel du PC
  // (game.state), il n'y a donc plus rien à "réinitialiser" à la main. ---
  var quitBtn = el('notchmenu-quit-btn');
  if (quitBtn) {
    quitBtn.addEventListener('click', function() {
      if (quitBtn.disabled) return;
      // Phase 8 : la fermeture à distance existe (POST /shortcuts/game/close), avec confirmation.
      closeNotchMenu();
      if (window.ShortcutsController) ShortcutsController.closeRunningGame();
    });
  }
});
