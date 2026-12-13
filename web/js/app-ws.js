/**
 * Cockpit OS — Connexion WebSocket, routage des messages entrants, file
 * d'attente Deezer personnalisée. Dépend de app-core.js.
 */

'use strict';

// ═══════════════════════════════════════════════════════════════════════════
// WebSocket — Connexion & messagerie
// ═══════════════════════════════════════════════════════════════════════════

function connectWS() {
  // Une connexion est déjà en cours ou ouverte : ne pas en empiler une deuxième
  // (appel possible depuis le réveil de l'écran ou le retour du réseau).
  if (State.ws && (State.ws.readyState === WebSocket.CONNECTING || State.ws.readyState === WebSocket.OPEN)) return;
  clearTimeout(State.reconnectTimer);
  UI.setStatus('connecting', 'Connexion…');

  var ws = new WebSocket(CONFIG.WS_URL);
  State.ws = ws;

  ws.onopen = function() {
    State.reconnectCount = 0;
    UI.setStatus('connected', 'Connecté au PC');
    UI.setOffline(false);
    // Cette app est l'écran maître (combiné iPad = esclave, voir docs/ipad/) ; annonce envoyée en premier.
    send({ type: 'device.hello', role: 'master' });
    // Demande de l'état initial au démarrage
    send({ type: 'media.state.request' });
    send({ type: 'audio.state.request' });
    send({ type: 'game.state.request' });
    send({ type: 'deezer.playlists' });
    syncSubscriptions();
  };

  ws.onmessage = function(event) {
    var data;
    try { data = JSON.parse(event.data); } catch (e) { return; }
    handleMessage(data);
  };

  ws.onerror = function() {
    if (ws !== State.ws) return;
    UI.setStatus('disconnected', 'Erreur');
  };

  ws.onclose = function() {
    if (ws !== State.ws) return;
    UI.setStatus('disconnected', 'Déconnecté');
    UI.setOffline(true);
    scheduleReconnect();
  };
}

// Tablette allumée en permanence : on ne renonce jamais, l'attente plafonne
// à WS_RECONNECT_DELAY_MAX entre deux essais.
function scheduleReconnect() {
  State.reconnectCount++;
  // Backoff exponentiel avec gigue pour éviter les tempêtes de reconnexion
  var jitter = Math.random() * 500;
  var delay = Math.min(
    CONFIG.WS_RECONNECT_DELAY_BASE * Math.pow(1.5, State.reconnectCount - 1) + jitter,
    CONFIG.WS_RECONNECT_DELAY_MAX
  );
  clearTimeout(State.reconnectTimer);
  UI.setStatus('connecting', 'Reconnexion dans ' + Math.round(delay / 1000) + 's…');
  State.reconnectTimer = setTimeout(connectWS, delay);
}

// Réessai immédiat, sans attendre la fin du délai en cours : écran rallumé,
// réseau revenu, ou bouton "Réessayer" du bandeau hors ligne.
function reconnectNow() {
  if (State.ws && State.ws.readyState === WebSocket.OPEN) return;
  State.reconnectCount = 0;
  connectWS();
}

/** Envoie un objet JSON via WebSocket. */
function send(obj) {
  if (State.ws && State.ws.readyState === WebSocket.OPEN) {
    State.ws.send(JSON.stringify(obj));
  }
}

// Flux coûteux côté PC, demandés uniquement par les onglets qui les
// affichent — et coupés quand l'écran de la tablette est éteint/masqué.
var TAB_TOPICS = {
  setup: ['system', 'apps', 'wifi'],
  shortcuts: ['apps']
};

function syncSubscriptions() {
  var topics = document.hidden ? [] : (TAB_TOPICS[State.activeTab] || []);
  send({ type: 'subscribe', topics: topics });
}

// État « course » décidé par le serveur (core/race_state.py, docs/ipad/TRANSITIONS.md). Au passage ATTENTE → LIVE
// (« switch » vrai : front montant ET bascules automatiques activées dans Réglages), la Samsung ouvre Endurance
// depuis n'importe quel onglet. Un message sans « switch » (instantané, passage en ATTENTE, réglage désactivé) ne
// change jamais d'écran : si on quitte Endurance pendant LIVE, elle ne se rouvre pas toute seule.
function onRaceState(data) {
  State.raceState = data;
  if (data.switch) {
    // Un écran de veille de Réglages éventuellement affiché ne doit pas couvrir la course
    if (window.CockpitSettings && typeof window.CockpitSettings.hideIdle === 'function') window.CockpitSettings.hideIdle();
    if (State.activeTab !== 'endurance' && typeof enterAutomobileFullscreen === 'function') enterAutomobileFullscreen('endurance');
  }
  if (window.CockpitSettings && typeof window.CockpitSettings.syncControls === 'function') window.CockpitSettings.syncControls();
}

// ═══════════════════════════════════════════════════════════════════════════
// Gestion des messages entrants
// ═══════════════════════════════════════════════════════════════════════════

function highlightActiveTrackInUI(trackId) {
  var list = el('dz-tracks-list');
  if (!list) return;

  if (State.currentlyHighlightedTrackEl) {
    try {
      State.currentlyHighlightedTrackEl.classList.remove('track-item--active');
    } catch (e) {}
    State.currentlyHighlightedTrackEl = null;
  }

  var activeEl = list.querySelector('.track-item[data-track-id="' + trackId + '"]');
  if (!activeEl) {
    // Si le morceau n'est pas encore rendu dans le DOM (chargement paresseux)
    // On force le rendu paresseux des morceaux restants jusqu'à son index
    if (State.sortedTracks && State.sortedTracks.length > 0 && typeof State.renderNextTracksToIncludeId === 'function') {
      State.renderNextTracksToIncludeId(trackId);
      activeEl = list.querySelector('.track-item[data-track-id="' + trackId + '"]');
    }
  }

  if (activeEl) {
    activeEl.classList.add('track-item--active');
    State.currentlyHighlightedTrackEl = activeEl;
  } else {
    var found = false;
    var items = list.querySelectorAll('.track-item');
    for (var i = 0; i < items.length; i++) {
      var itemEl = items[i];
      if (itemEl.getAttribute('data-track-id') == trackId) {
        itemEl.classList.add('track-item--active');
        State.currentlyHighlightedTrackEl = itemEl;
        found = true;
      } else {
        itemEl.classList.remove('track-item--active');
      }
    }
  }
}

function handleMessage(data) {
  // Onglet Endurance : lecteur et mixeur de sa page Médias & son (endurance.js).
  if (window.Endurance) window.Endurance.onServerMessage(data);

  switch (data.type) {

    case 'race.state':
      onRaceState(data);
      break;

    // Widgets du dash : Endurance les a déjà reçus (ci-dessus) ; la page Réglages se redessine
    case 'widgets.state':
      State.widgets = data;
      if (window.WidgetsSettings) window.WidgetsSettings.onState(data);
      break;

    case 'wheel.state':
      State.wheel = data;
      if (window.WidgetsSettings) window.WidgetsSettings.onState(data);
      break;

    // C4 : réglage des touches de la button box (Réglages)
    case 'buttonbox.settings':
      if (window.ButtonBoxSettings) window.ButtonBoxSettings.onSettings(data);
      break;
    case 'buttonbox.set.result':
      if (window.ButtonBoxSettings) window.ButtonBoxSettings.onResult(data);
      break;

    case 'media.state':
      State.mediaState = data;
      UI.updateMediaPlayer(data);
      UI.updateHeaderNotch(data);
      UI.updateDashboardMedia(data);
      UI.updateDeezerMedia(data);
      UI.renderSessionPicker(data.sessions || []);
      break;

    case 'queue.state':
      // File d'attente du serveur : piste en cours (surbrillance dans la liste) et « À suivre » du lecteur plein écran
      State.queue = data;
      if (data.active && data.current) highlightActiveTrackInUI(data.current.id);
      if (UI.renderPlayerQueue) UI.renderPlayerQueue();
      break;

    case 'audio.state':
      State.audioState = data;
      UI.updateAudioApps(data);
      UI.updateSetupBluetooth(data);
      break;

    case 'system.state':
      State.systemState = data;
      UI.updateSystemPanel(data);
      break;

    case 'wifi.state':
      State.wifiState = data;
      UI.updateSetupWifi(data);
      break;

    case 'game.state':
      if (window.ShortcutsController) window.ShortcutsController.applyGameState(data.running);
      break;

    case 'wifi.error':
      if (data.message) UI.showToast(data.message, 'error');
      break;

    case 'apps.state':
      State.appsState = data;
      UI.updateAppsGrid(data);
      if (window.ShortcutsController) window.ShortcutsController.applyRunningStatus();
      break;

    case 'deezer.playlists.results':
      var playlistsResult = data.playlists || [];
      // Stocké ici (et pas seulement dans renderPlaylists, qui sort tôt si
      // l'onglet Deezer n'est pas encore chargé) pour pouvoir le rendre à
      // l'ouverture différée de l'onglet.
      State.allPlaylists = playlistsResult;
      UI.renderPlaylists(playlistsResult);
      break;

    case 'deezer.playlist.tracks.results':
      var playlistId = data.playlist_id;
      var tracks = data.tracks || [];
      var isPartial = data.is_partial || false;

      // 1. Initialiser le cache s'il n'existe pas
      if (!State.playlistTracksCache) {
        State.playlistTracksCache = {};
      }

      // 2. Mettre à jour le cache
      if (isPartial) {
        // On stocke le partiel uniquement si on n'a pas déjà un cache complet
        if (!State.playlistTracksCache[playlistId] || State.playlistTracksCache[playlistId].isPartial) {
          State.playlistTracksCache[playlistId] = { tracks: tracks, isPartial: true };
        }
      } else {
        // On écrase avec la version complète définitive
        State.playlistTracksCache[playlistId] = { tracks: tracks, isPartial: false };
      }

      // 3. Traiter la lecture instantanée ou l'affichage de l'UI
      if (State.playPlaylistInstantlyOnArrival === playlistId) {
        State.playPlaylistInstantlyOnArrival = null;
        if (tracks.length > 0) {
          console.log("[Queue] Lecture instantanée de la playlist " + playlistId + " : " + tracks.length + " morceaux.");
          Queue.play(tracks, 0, { type: 'playlist', id: playlistId });
          UI.showToast("Lecture de " + tracks[0].title, "info");
        } else {
          UI.showToast("La playlist est vide", "error");
        }
      } else {
        // Mettre à jour l'affichage uniquement si l'utilisateur regarde actuellement cette playlist
        if (State.currentView === 'tracks' && State.tracksContext && String(State.tracksContext.playlistId) === String(playlistId)) {
          if (State.isPlaylistTransitionActive) {
            console.log("[Deezer] Transition en cours, le rendu des morceaux de la playlist est différé.");
            break;
          }
          var currentRenderedLength = State.originalTracks ? State.originalTracks.length : 0;
          // Ne pas écraser les données complètes par des données partielles arrivées tardivement
          if (isPartial && currentRenderedLength > tracks.length) {
            break;
          }

          // OPTIMISATION 3 : Préservation de la position de défilement lors du remplacement de la liste partielle par la liste complète
          var listEl = el('dz-tracks-list');
          var savedScrollTop = (listEl && currentRenderedLength > 0 && listEl.scrollTop > 0) ? listEl.scrollTop : 0;

          UI.renderTracks(tracks, { playlistId: playlistId });

          if (savedScrollTop > 0 && listEl) {
            if (typeof State.renderNextTracksToScrollPos === 'function') {
              State.renderNextTracksToScrollPos(savedScrollTop);
            }
            listEl.scrollTop = savedScrollTop;
          }
        }
      }
      break;

    // Réponses tardives ignorées si l'utilisateur a déjà ouvert autre chose
    // entre la demande et l'arrivée de la réponse.
    case 'deezer.album.tracks.results':
      if (!State.tracksContext || String(State.tracksContext.albumId) !== String(data.album_id)) break;
      UI.renderTracks(data.tracks || [], { albumId: data.album_id });
      break;

    case 'deezer.artist.albums.results':
      if (!State.albumsContext || String(State.albumsContext.artistId) !== String(data.artist_id)) break;
      UI.renderAlbums(data.albums || []);
      break;

    case 'deezer.search.results':
      if (State.lastSearch && data.query !== undefined &&
          (data.query !== State.lastSearch.query || data.filter !== State.lastSearch.filter)) break;
      UI.renderSearchResults(data.results || [], data.filter);
      break;

    case 'deezer.player.launched':
      UI.showToast((data.title || 'Piste') + ' lancé dans Deezer Desktop');
      break;

    case 'deezer.player.error':
      UI.showToast(data.message, 'error');
      break;

    case 'audio.volume.updated':
      if (data.value !== undefined) {
        var masterVol = Math.round(data.value * 100);
        var activeEl = document.activeElement;

        var mediaTabSlider = el('media-tab-volume-slider');
        if (mediaTabSlider && activeEl !== mediaTabSlider) {
          mediaTabSlider.value = masterVol;
          mediaTabSlider.style.setProperty('background', sliderFillBackground(masterVol), 'important');
        }
        var enduranceMasterSlider = el('vol-slider-master');
        var enduranceMasterText = el('vol-val-master');
        if (enduranceMasterSlider && activeEl !== enduranceMasterSlider) {
          enduranceMasterSlider.value = masterVol;
          paintSlider(enduranceMasterSlider, masterVol);
        }
        if (enduranceMasterText) {
          enduranceMasterText.textContent = masterVol + '%';
        }
        if (typeof appVolumes !== 'undefined') {
          appVolumes['master'] = masterVol;
        }
      }
      break;

    case 'audio.mute.updated':
      if (data.muted !== undefined) {
        var isMuted = !!data.muted;
        if (typeof appMutes !== 'undefined') appMutes['master'] = isMuted;
        var btnMaster = el('vol-mute-master');
        if (btnMaster) btnMaster.classList.toggle('muted', isMuted);
        var btnMedia = el('media-mute');
        if (btnMedia) btnMedia.classList.toggle('muted', isMuted);
      }
      break;

    case 'audio.app.mute.updated':
      if (data.muted !== undefined) {
        var isAppMuted = !!data.muted;
        var appKey = (data.appKey || data.name || data.app || '').toLowerCase();

        var mappedKey = null;
        if (appKey.indexOf('deezer') !== -1 || appKey.indexOf('spotify') !== -1 || appKey === 'musique') mappedKey = 'musique';
        else if (appKey.indexOf('discord') !== -1 || appKey === 'vocal') mappedKey = 'vocal';
        else if (appKey === 'jeu' || appKey === 'simu') mappedKey = 'jeu';

        if (mappedKey) {
          if (typeof appMutes !== 'undefined') appMutes[mappedKey] = isAppMuted;
          var endMuteBtn = el('vol-mute-' + mappedKey);
          if (endMuteBtn) endMuteBtn.classList.toggle('muted', isAppMuted);
        }

        if (data.pid) {
          var appMuteBtn = document.querySelector('.audio-app-mute-btn[data-pid="' + data.pid + '"]');
          if (appMuteBtn) appMuteBtn.classList.toggle('muted', isAppMuted);
        }
      }
      break;

    case 'audio.app.volume.updated':
      if (data.value !== undefined) {
        var appVol = Math.round(data.value * 100);
        var appName = (data.name || data.app || '').toLowerCase();

        if (data.pid) {
          var appSlider = document.querySelector('.audio-app-slider-modern[data-pid="' + data.pid + '"]');
          if (appSlider && document.activeElement !== appSlider && !(window.isAppSliderHeld && window.isAppSliderHeld(appSlider))) {
            appSlider.value = appVol;
            var wrapper = appSlider.closest('.app-item-slider-wrapper');
            if (wrapper) {
              var valLabel = wrapper.querySelector('.audio-app-value-modern');
              if (valLabel) valLabel.textContent = appVol;
              setChannelLevel(appSlider, appVol);
            }
            appSlider.style.setProperty('background', sliderFillBackground(appVol), 'important');
          }
        }

        var endKey = null;
        if (appName.indexOf('deezer') !== -1 || appName.indexOf('spotify') !== -1 || appName === 'musique') {
          endKey = 'musique';
        } else if (appName.indexOf('discord') !== -1 || appName === 'vocal') {
          endKey = 'vocal';
        } else if (appName === 'jeu') {
          endKey = 'jeu';
        }

        if (endKey) {
          var endSlider = el('vol-slider-' + endKey);
          var endText = el('vol-val-' + endKey);
          if (endSlider && document.activeElement !== endSlider) {
            endSlider.value = appVol;
            paintSlider(endSlider, appVol);
          }
          if (endText) endText.textContent = appVol + '%';
          if (typeof appVolumes !== 'undefined') appVolumes[endKey] = appVol;
        }
      }
      break;

    case 'system.connected':
      break;

    case 'error':
      console.warn('[Cockpit OS] Erreur serveur :', data.message);
      if (data.message) {
        UI.showToast(data.message, 'error');
      }
      break;
  }
}
