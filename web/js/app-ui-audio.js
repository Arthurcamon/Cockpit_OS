/**
 * Cockpit OS — Rendu UI mixeur audio (applications, périphériques) et Bluetooth.
 * Étend `UI` par assignation — DOIT être chargé après app-ui-core.js.
 * Dépend de app-core.js et app-commands.js (Media).
 */

'use strict';

// Force une reconstruction complète du DOM au tout premier état audio réel
// reçu, même si son nombre d'applications coïncide avec celui du contenu
// d'exemple statique (setup.html) : ce contenu d'exemple n'a pas d'attribut
// data-pid, donc la mise à jour "sur place" ci-dessous (basée sur ce sélecteur)
// ne trouverait jamais rien à mettre à jour et le mixeur resterait figé sur
// les valeurs de la maquette. Même principe que UI._systemPanelInitialized /
// UI._appsGridInitialized (app-ui-system.js).
UI._audioAppsInitialized = false;
// Volumes : colonne « Windows » fixe + applications par pages de 3 (liste de fonctions, point 2).
var AUDIO_PAGE_SIZE = 3;
UI._audioPage = 0;
UI._audioKey = '';

// ── Applications audio & Mixeur Volume ─────────────────────────────────────

// Repli quand le serveur n'a pas pu extraire l'icône de l'exécutable : A7, une seule icône de secours au trait
// (APP_FALLBACK_ICON, app-core.js) ; plus d'emoji par app.
function audioAppFallbackIcon(name) {
  return null;
}
// Audit XSS-02 : le pid vient du serveur (entier pycaw/psutil) mais est inséré dans un attribut HTML et dans un
// sélecteur CSS : toujours le ramener à un entier, quoi qu'il arrive.
function pidOf(app) {
  var n = parseInt(app && app.pid, 10);
  return isNaN(n) ? '' : String(n);
}

// le niveau (0-100) est aussi exposé en variable CSS --v sur le canal, pour la colonne de
// volume verticale (nothing.css). Aucun effet sans cette CSS.
// Curseurs tenus au doigt : sur tablette le curseur n'a pas le focus pendant le glissement, et l'état diffusé par le
// serveur le ramenait en arrière sous le doigt. Tenu = doigt posé + 1,2 s après le relâchement.
var _heldSliders = {};
function isAppSliderHeld(slider) {
  var pid = slider && slider.getAttribute('data-pid');
  return !!pid && !!_heldSliders[pid] && _heldSliders[pid] > Date.now();
}
window.isAppSliderHeld = isAppSliderHeld;
document.addEventListener('pointerdown', function(e) {
  var w = e.target && e.target.closest ? e.target.closest('.app-item-slider-wrapper') : null;
  var s = w ? w.querySelector('.audio-app-slider-modern') : null;
  if (s && s.getAttribute('data-pid')) _heldSliders[s.getAttribute('data-pid')] = Infinity;
}, true);
function _releaseHeldSliders() {
  Object.keys(_heldSliders).forEach(function(k) { if (_heldSliders[k] === Infinity) _heldSliders[k] = Date.now() + 1200; });
}
document.addEventListener('pointerup', _releaseHeldSliders, true);
document.addEventListener('pointercancel', _releaseHeldSliders, true);

function setChannelLevel(slider, vol) {
  var item = slider && slider.closest ? slider.closest('.audio-app-item-modern') : null;
  if (item) item.style.setProperty('--v', vol);
}

// Le doigt SUIT le niveau (Pointer Events sur toute la colonne) ; la glissière reste l'élément qui porte la valeur.
function attachColumnDrag(wrapper, slider) {
    var active = null;
    // Zone de points = ::before de la colonne (top / bottom en px, voir nothing.css « 4.2 » et « C.3 »).
    // Le niveau est mesuré sur CETTE zone : le point sous le doigt est le dernier allumé.
    // Au-dessus (chiffre) = 100 %, en dessous (bouton muet) = 0 %.
    function dotsZone(r) {
      var cs = getComputedStyle(wrapper, '::before');
      var top = parseFloat(cs.top), bottom = parseFloat(cs.bottom);
      if (!isFinite(top)) top = 84;
      if (!isFinite(bottom)) bottom = 100;
      return { bottom: r.bottom - bottom, height: Math.max(1, r.height - top - bottom) };
    }
    function setFromY(y) {
      var r = wrapper.getBoundingClientRect();
      var z = dotsZone(r);
      // + ½ point (DOT/2) : les points allumés sont arrondis au point le plus proche (nothing.css, pas de 22 px) ;
      // sans ce demi-pas le point touché resterait éteint. Descendre sous la zone (muet) donne 0.
      var DOT = 22;
      var v = Math.round(Math.max(0, Math.min(100, (z.bottom - y + DOT / 2) / z.height * 100)));      if (String(v) !== slider.value) {
        slider.value = v;
        slider.dispatchEvent(new Event('input', { bubbles: true }));
      }
    }
    // Suivi au niveau du document (pas de capture du pointeur) : le geste continue même si le doigt sort de la colonne.
    function move(e) { if (e.pointerId === active) setFromY(e.clientY); }
    function end(e) {
      if (e.pointerId !== active) return;
      active = null;
      document.removeEventListener('pointermove', move, true);
      document.removeEventListener('pointerup', end, true);
      document.removeEventListener('pointercancel', end, true);
    }
    wrapper.addEventListener('pointerdown', function(e) {
      if (active !== null || (e.pointerType === 'mouse' && e.button !== 0)) return;
      active = e.pointerId;
      document.addEventListener('pointermove', move, true);
      document.addEventListener('pointerup', end, true);
      document.addEventListener('pointercancel', end, true);
      setFromY(e.clientY);
    });
}

// ── Colonne « Windows » (volume principal) et pagination des applications ───────────────────────────────
function buildMasterColumn(vol, muted) {
  var div = document.createElement('div');
  div.className = 'audio-app-item-modern is-master';
  div.innerHTML =
    '<div class="app-item-info">' +
      '<button class="audio-app-mute-btn ' + (muted ? 'muted' : '') + '" data-pid="master" title="Muet Windows">' +
        '<svg viewBox="0 0 24 24" fill="currentColor"><path d="M3 9v6h4l5 5V4L7 9H3zm13.5 3c0-1.77-1.02-3.29-2.5-4.03v8.05c1.48-.73 2.5-2.25 2.5-4.02z"/></svg>' +
      '</button>' +
      '<span class="app-item-icon"><svg class="ox-ic" aria-hidden="true"><use href="#i-monitor"/></svg></span>' +
      '<span class="audio-app-name-modern">Windows</span>' +
    '</div>' +
    '<div class="app-item-slider-wrapper">' +
      '<input type="range" class="audio-app-slider-modern" data-pid="master" min="0" max="100" value="' + vol + '" aria-label="Volume Windows" />' +
      '<span class="audio-app-value-modern font-mono-value">' + vol + '</span>' +
    '</div>';
  var slider = div.querySelector('.audio-app-slider-modern');
  var valLabel = div.querySelector('.audio-app-value-modern');
  function paint() {
    var v = parseFloat(slider.value) || 0;
    slider.style.setProperty('background', sliderFillBackground(v), 'important');
    setChannelLevel(slider, v);
    valLabel.textContent = slider.value;
  }
  paint();
  slider.addEventListener('input', function() {
    paint();
    var v = parseInt(slider.value, 10) || 0;
    if (typeof window.setAppVolume === 'function') window.setAppVolume('master', v);
    else if (window._sendMasterVolThrottled) window._sendMasterVolThrottled(v);
  });
  // même geste au doigt que les autres colonnes (voir plus bas) : relâcher envoie la valeur définitive
  div.querySelector('.app-item-slider-wrapper').addEventListener('pointerup', function() {
    if (typeof window.setAppVolumeCommit === 'function') window.setAppVolumeCommit('master', slider.value);
  });
  div.querySelector('.audio-app-mute-btn').addEventListener('click', function(e) {
    e.currentTarget.classList.toggle('muted');
    if (typeof window.toggleAppMute === 'function') window.toggleAppMute('master');
  });
  attachColumnDrag(div.querySelector('.app-item-slider-wrapper'), slider);
  return div;
}

function updateMasterColumn(container, vol, muted, activeEl) {
  var slider = container.querySelector('.is-master .audio-app-slider-modern');
  if (!slider) return;
  if (activeEl !== slider && !isAppSliderHeld(slider) && !(typeof window.isMasterVolumeHeld === 'function' && window.isMasterVolumeHeld())) {
    slider.value = vol;
    var label = slider.closest('.app-item-slider-wrapper').querySelector('.audio-app-value-modern');
    if (label) label.textContent = vol;
    slider.style.setProperty('background', sliderFillBackground(vol), 'important');
    setChannelLevel(slider, vol);
  }
  var mute = container.querySelector('.is-master .audio-app-mute-btn');
  if (mute) mute.classList.toggle('muted', !!muted);
}

// Points de pagination sous les colonnes (masqués s'il n'y a qu'une page) : un toucher change de page.
function renderAudioPages(pageCount) {
  var box = el('audio-pages');
  if (!box) return;
  box.hidden = pageCount <= 1;
  var key = pageCount + ':' + UI._audioPage;
  if (box.getAttribute('data-key') === key) return;
  box.setAttribute('data-key', key);
  box.innerHTML = '';
  for (var i = 0; i < pageCount; i++) {
    var b = document.createElement('button');
    b.type = 'button';
    b.className = 'vol-pages__dot' + (i === UI._audioPage ? ' on' : '');
    b.setAttribute('aria-label', 'Applications, page ' + (i + 1) + ' sur ' + pageCount);
    b.setAttribute('aria-current', i === UI._audioPage ? 'true' : 'false');
    b.setAttribute('data-page', String(i));
    b.innerHTML = '<i></i>';
    box.appendChild(b);
  }
}
document.addEventListener('click', function(e) {
  var b = e.target && e.target.closest ? e.target.closest('#audio-pages .vol-pages__dot') : null;
  if (!b) return;
  UI._audioPage = parseInt(b.getAttribute('data-page'), 10) || 0;
  UI._audioAppsInitialized = false;
  if (State.audioState) UI.updateAudioApps(State.audioState);
});

UI.updateAudioApps = function(state) {
  var container = el('audio-apps-list');
  if (state.unavailable) {
    UI._audioAppsInitialized = false;
    if (container) container.innerHTML = '<p class="empty-state is-error">' + esc(state.error || 'Contrôle audio indisponible') + '</p>';
    return;
  }
  var masterVol = state.master_volume !== undefined ? Math.round(state.master_volume * 100) : 100;
  var masterMuted = !!state.muted;
  var activeEl = document.activeElement;

  if (typeof appMutes !== 'undefined') {
    appMutes['master'] = masterMuted;
  }

  // Toujours synchroniser le bouton Mute principal du lecteur média et de l'onglet Endurance
  var btnMaster = el('vol-mute-master');
  if (btnMaster) btnMaster.classList.toggle('muted', masterMuted);
  var btnMedia = el('media-mute');
  if (btnMedia) btnMedia.classList.toggle('muted', masterMuted);

  // Toujours synchroniser le slider de volume principal du lecteur média
  var mediaTabSlider = el('media-tab-volume-slider');
  if (mediaTabSlider && activeEl !== mediaTabSlider) {
    mediaTabSlider.value = masterVol;
    mediaTabSlider.style.setProperty('background', sliderFillBackground(masterVol), 'important');
  }

  // Toujours synchroniser le slider Général de l'onglet Endurance
  var enduranceMasterSlider = el('vol-slider-master');
  var enduranceMasterText = el('vol-val-master');
  if (enduranceMasterSlider && activeEl !== enduranceMasterSlider) {
    enduranceMasterSlider.value = masterVol;
    paintSlider(enduranceMasterSlider, masterVol);
  }
  if (enduranceMasterText) {
    enduranceMasterText.textContent = masterVol + '%';
  }

  // Toujours synchroniser le slider de volume du sur-menu de la notch —
  // sinon il reste figé à sa valeur HTML par défaut (100%) et ne reflète
  // jamais un changement fait ailleurs (Windows, autre onglet, autre
  // slider) : c'était le bug rapporté ("pas synchro avec le PC").
  var notchVolSlider = el('notchmenu-volume-slider');
  // Sauf pendant (et juste après) un réglage au doigt : sur tablette le curseur
  // n'a pas le focus pendant qu'on le glisse, et l'état diffusé toutes les 0,5 s
  // le ramenait en arrière sous le doigt (voir isMasterVolumeHeld, endurance.js).
  var notchHeld = typeof window.isMasterVolumeHeld === 'function' && window.isMasterVolumeHeld();
  if (notchVolSlider && activeEl !== notchVolSlider && !notchHeld) {
    notchVolSlider.value = masterVol;
    notchVolSlider.style.setProperty('--p', masterVol);   // remplissage (voir .notch-menu__vol-slider)
  }
  var notchMuteIcon = el('notchmenu-mute');
  if (notchMuteIcon) notchMuteIcon.classList.toggle('muted', masterMuted);
  if (typeof appVolumes !== 'undefined') {
    appVolumes['master'] = masterVol;
  }

  // Synchroniser les canaux spécifiques (Musique, Vocal, Jeu) depuis la liste des applications
  var rawAppsList = state.applications || [];
  rawAppsList.forEach(function(appItem) {
    if (!appItem || !appItem.name) return;
    var nm = String(appItem.name).toLowerCase();
    var avol = Math.round((appItem.volume || 0) * 100);
    var amuted = !!appItem.muted;
    var targetKey = null;

    // Le backend (services/windows_audio.py) étiquette chaque appli avec son
    // canal ; les noms en dur ci-dessous ne servent que de repli (ancien backend).
    if (appItem.channel) targetKey = appItem.channel;
    else if (nm.indexOf('deezer') !== -1 || nm.indexOf('spotify') !== -1 || nm === 'musique') targetKey = 'musique';
    else if (nm.indexOf('discord') !== -1 || nm === 'vocal') targetKey = 'vocal';
    else if (nm === 'jeu' || nm === 'simu') targetKey = 'jeu';

    if (targetKey) {
      if (typeof appVolumes !== 'undefined') appVolumes[targetKey] = avol;
      if (typeof appMutes !== 'undefined') appMutes[targetKey] = amuted;

      var endSlider = el('vol-slider-' + targetKey);
      var endText = el('vol-val-' + targetKey);
      var endMute = el('vol-mute-' + targetKey);

      if (endSlider && activeEl !== endSlider) {
        endSlider.value = avol;
        paintSlider(endSlider, avol);
      }
      if (endText) endText.textContent = avol + '%';
      if (endMute) endMute.classList.toggle('muted', amuted);
    }
  });

  if (!container) return;

  var rawApps = state.applications || [];

  // Filtrer les entrées système & dédupliquer par nom d'application (ex: 1 seule entrée Deezer / Chrome)
  var excludedNames = ['system', 'system audio', 'windows audio', 'audiodg', 'idle', 'host', 'volume principal'];
  var seenNames = {};
  var apps = [];

  rawApps.forEach(function(app) {
    if (!app || !app.name) return;
    var nameLower = String(app.name).trim().toLowerCase();
    if (excludedNames.indexOf(nameLower) !== -1) return;
    if (seenNames[nameLower]) return;
    seenNames[nameLower] = true;
    apps.push(app);
  });

  var pageCount = Math.max(1, Math.ceil(apps.length / AUDIO_PAGE_SIZE));
  if (UI._audioPage >= pageCount) UI._audioPage = pageCount - 1;
  var allApps = apps;
  apps = allApps.slice(UI._audioPage * AUDIO_PAGE_SIZE, UI._audioPage * AUDIO_PAGE_SIZE + AUDIO_PAGE_SIZE);
  var pageKey = UI._audioPage + ':' + apps.map(function(a) { return pidOf(a); }).join(',');
  renderAudioPages(pageCount);

  var appItems = container.querySelectorAll('.audio-app-item-modern:not(.is-master)');

  // Mettre à jour sur place si la structure DOM existe déjà (jamais lors du
  // tout premier état reçu — voir UI._audioAppsInitialized ci-dessus)
  if (UI._audioAppsInitialized && UI._audioKey === pageKey && container.querySelector('.is-master')) {
    updateMasterColumn(container, masterVol, masterMuted, activeEl);
    apps.forEach(function(app) {
      var slider = container.querySelector('.audio-app-slider-modern[data-pid="' + pidOf(app) + '"]');
      if (slider && activeEl !== slider && !isAppSliderHeld(slider)) {
        var vol = Math.round((app.volume || 0) * 100);
        slider.value = vol;
        var wrapper = slider.closest('.app-item-slider-wrapper');
        if (wrapper) {
          var valLabel = wrapper.querySelector('.audio-app-value-modern');
          if (valLabel) valLabel.textContent = vol;
        }
        slider.style.setProperty('background', sliderFillBackground(vol), 'important');
        setChannelLevel(slider, vol);
      }
      var muteBtn = container.querySelector('.audio-app-mute-btn[data-pid="' + pidOf(app) + '"]');
      if (muteBtn) {
        muteBtn.classList.toggle('muted', !!app.muted);
        var item = muteBtn.closest('.audio-app-item-modern');
        if (item) renderAppIcon(item.querySelector('.app-item-icon'), app.icon_url, audioAppFallbackIcon(app.name));
      }
    });
    return;
  }

  container.innerHTML = '';
  UI._audioAppsInitialized = true;
  UI._audioKey = pageKey;

  // Fonctions d'envoi réseau limitées en fréquence (40ms) pour une glissière 100% fluide
  if (!window._sendMasterVolThrottled) {
    window._sendMasterVolThrottled = createThrottled(function(vol) {
      Media.setVolume(vol);
    }, 40);
  }
  if (!window._sendAppVolThrottled) {
    window._sendAppVolThrottled = createThrottled(function(pid, appName, vol) {
      send({
        type: 'audio.command',
        command: 'audio.app.volume.set',
        pid: pid,
        name: appName,
        value: vol / 100,
      });
    }, 40);
  }

  // Colonne Windows (volume principal), toujours en premier et fixe
  container.appendChild(buildMasterColumn(masterVol, masterMuted));

  apps.forEach(function(app) {
    var div = document.createElement('div');
    div.className = 'audio-app-item-modern fade-in';
    var vol = Math.round((app.volume || 0) * 100);

    var displayName = getDisplayNameForApp(app.name);
    var icon = audioAppFallbackIcon(app.name);

    div.innerHTML =
      '<div class="app-item-info">' +
        '<button class="audio-app-mute-btn ' + (app.muted ? 'muted' : '') + '" data-pid="' + pidOf(app) + '" title="Mute/Démute ' + esc(displayName) + '">' +
          '<svg viewBox="0 0 24 24" fill="currentColor">' +
            '<path d="M3 9v6h4l5 5V4L7 9H3zm13.5 3c0-1.77-1.02-3.29-2.5-4.03v8.05c1.48-.73 2.5-2.25 2.5-4.02z"/>' +
          '</svg>' +
        '</button>' +
        '<span class="app-item-icon"></span>' +
        '<span class="audio-app-name-modern">' + esc(displayName) + '</span>' +
      '</div>' +
      '<div class="app-item-slider-wrapper">' +
        '<input type="range" class="audio-app-slider-modern" data-pid="' + pidOf(app) + '" min="0" max="100" value="' + vol + '" />' +
        '<span class="audio-app-value-modern font-mono-value">' + vol + '</span>' +
      '</div>';

    renderAppIcon(div.querySelector('.app-item-icon'), app.icon_url, icon);

    var slider = div.querySelector('.audio-app-slider-modern');
    var valLabel = div.querySelector('.audio-app-value-modern');
    var appMuteBtn = div.querySelector('.audio-app-mute-btn');

    if (appMuteBtn) {
      appMuteBtn.addEventListener('click', function() {
        var isCurrentlyMuted = appMuteBtn.classList.contains('muted');
        var targetMuted = !isCurrentlyMuted;
        appMuteBtn.classList.toggle('muted', targetMuted);
        send({
          type: 'audio.command',
          command: 'audio.app.mute.toggle',
          pid: app.pid,
          name: app.name,
          muted: targetMuted
        });
      });
    }

    function updateSliderBg() {
      var v = parseFloat(slider.value) || 0;
      slider.style.setProperty('background', sliderFillBackground(v), 'important');
      setChannelLevel(slider, v);
    }
    updateSliderBg();

    // Phase 8 : le doigt SUIT le niveau (la glissière native tournée ne suivait pas le glisser au tactile : elle ne
    // prenait que le point touché). Le geste est géré ici par Pointer Events sur toute la colonne ; la glissière reste
    // l'élément qui porte la valeur (mêmes événements « input », même envoi au PC).
    attachColumnDrag(div.querySelector('.app-item-slider-wrapper'), slider);

    slider.addEventListener('input', function() {
      updateSliderBg();
      valLabel.textContent = slider.value;
      window._sendAppVolThrottled(app.pid, app.name, parseInt(slider.value, 10));
    });

    container.appendChild(div);
  });
};

// ── Bluetooth (actions réutilisées par le widget Réseau de Setup) ────────
UI.toggleBluetoothPower = function(enabled) {
  send({
    type: 'bluetooth.command',
    command: 'bluetooth.toggle',
    enabled: enabled
  });
  UI.showToast("Bluetooth " + (enabled ? "activé" : "désactivé"), "info");
};

UI.toggleBluetoothDeviceConnection = function(deviceId, connect) {
  send({
    type: 'bluetooth.command',
    command: connect ? 'bluetooth.connect' : 'bluetooth.disconnect',
    device_id: deviceId
  });
  UI.showToast((connect ? "Connexion" : "Déconnexion") + " en cours...", "info");
};
