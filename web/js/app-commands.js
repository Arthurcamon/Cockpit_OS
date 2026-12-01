/**
 * Cockpit OS — Commandes sortantes (média, audio, Deezer). Dépend de app-core.js
 * et app-ws.js (send), et de app-ui-*.js (skeletons/toast) au moment de l'appel.
 */

'use strict';

// ═══════════════════════════════════════════════════════════════════════════
// Commandes médias
// ═══════════════════════════════════════════════════════════════════════════

var Media = {
  command: function(cmd, extra) {
    if (extra === undefined) extra = {};
    var msg = { type: 'media.command', command: cmd };
    for (var k in extra) {
      if (extra.hasOwnProperty(k)) {
        msg[k] = extra[k];
      }
    }
    send(msg);
  },
  setVolume: function(val) {
    var v = Math.round(val);
    var activeEl = document.activeElement;

    // Synchroniser le slider de l'onglet Médias
    var mediaTabSlider = el('media-tab-volume-slider');
    if (mediaTabSlider && activeEl !== mediaTabSlider) {
      mediaTabSlider.value = v;
      mediaTabSlider.style.setProperty('background', sliderFillBackground(v), 'important');
    }

    // Synchroniser le slider Général de l'onglet Endurance
    var enduranceMasterSlider = el('vol-slider-master');
    var enduranceMasterText = el('vol-val-master');
    if (enduranceMasterSlider && activeEl !== enduranceMasterSlider) {
      enduranceMasterSlider.value = v;
      paintSlider(enduranceMasterSlider, v);
    }
    if (enduranceMasterText) {
      enduranceMasterText.textContent = v + '%';
    }
    if (typeof appVolumes !== 'undefined') {
      appVolumes['master'] = v;
    }

    send({ type: 'audio.command', command: 'audio.volume.set', value: v / 100 });
  },
  toggleMute: function() {
    send({ type: 'audio.command', command: 'audio.mute.toggle' });
  },
  seek: function(positionSeconds) {
    send({ type: 'media.command', command: 'seek', position: positionSeconds });
  },
};

// ═══════════════════════════════════════════════════════════════════════════
// File d'attente musicale — gérée par le SERVEUR (S4, services/deezer_queue.py) et partagée avec l'iPad.
// Le navigateur n'en garde aucune copie : il envoie des demandes et suit `queue.state` (State.queue).
// « Suivant » / « Précédent » restent de simples Media.command : le serveur passe par la file quand elle est active.
// ═══════════════════════════════════════════════════════════════════════════

var Queue = {
  // Piste compacte envoyée au serveur (une liste de 2 000 pistes Deezer complètes pèserait plus d'un méga-octet).
  compact: function(t) {
    var artist = t.artist && typeof t.artist === 'object' ? t.artist.name : t.artist;
    var album = t.album && typeof t.album === 'object' ? t.album : null;
    return { id: t.id, title: t.title || '', artist: artist || '', cover: t.cover || (album && (album.cover_small || album.cover)) || '', duration: t.duration || 0 };
  },
  // Remplace la file par `tracks` (dans l'ordre affiché) et joue la piste `index`.
  play: function(tracks, index, source) {
    var list = [];
    for (var i = 0; i < tracks.length && i < 2000; i++) if (tracks[i] && tracks[i].id) list.push(Queue.compact(tracks[i]));
    if (!list.length) return;
    send({ type: 'queue.play', tracks: list, index: index || 0, source: source || null });
  },
  jump: function(index) { send({ type: 'queue.jump', index: index }); },
  add: function(tracks, position) { send({ type: 'queue.add', tracks: tracks.map(Queue.compact), position: position || 'end' }); },
  remove: function(index) { send({ type: 'queue.remove', index: index }); },
  move: function(from, to) { send({ type: 'queue.move', from: from, to: to }); },
  clear: function() { send({ type: 'queue.clear' }); },
  // Identifiant de la piste en cours dans la file (ou null si la file est inactive)
  currentId: function() { return State.queue && State.queue.active && State.queue.current ? State.queue.current.id : null; }
};

// ═══════════════════════════════════════════════════════════════════════════
// Commandes Deezer
// ═══════════════════════════════════════════════════════════════════════════

var Deezer = {
  playTrack: function(trackId, title, playlistId, index, queueTrackIds, albumId) {
    if (playlistId === undefined) playlistId = null;
    if (albumId === undefined) albumId = null;
    var msg = { type: 'deezer.play', track_id: trackId, title: title };
    if (playlistId != null) msg.playlist_id = playlistId;
    if (albumId != null) msg.album_id = albumId;
    if (index !== undefined && index !== null) msg.index = index;
    send(msg);
  },
  playFlow: function() {
    send({ type: 'deezer.play', source: 'flow', title: 'Flow Deezer' });
  },
  playPlaylistInstantly: function(playlistId, title, coverUrl) {
    UI.showToast("Chargement de " + title, "info");
    State.playPlaylistInstantlyOnArrival = playlistId;
    send({ type: 'deezer.playlist.tracks', playlist_id: playlistId });
  },
  openPlaylist: function(playlistId, title, coverUrl, meta) {
    // 1. Initialiser le cache client s'il n'existe pas
    if (!State.playlistTracksCache) {
      State.playlistTracksCache = {};
    }

    // Définir le tracksContext immédiatement pour que les messages websocket correspondants soient acceptés
    State.tracksContext = { playlistId: playlistId };
    State.isPlaylistTransitionActive = true;

    // Toujours afficher le squelette au début pour que la transition de la sheet soit légère et fluide
    UI.showTracksSkeleton();

    // Enregistre l'ouverture dans l'historique local pour le tri
    try {
      var history = JSON.parse(localStorage.getItem('dz_playlist_history') || '{}');
      history[playlistId] = Date.now();
      localStorage.setItem('dz_playlist_history', JSON.stringify(history));
    } catch (e) {
      console.warn('Erreur stockage historique playlist :', e);
    }

    // Met à jour le hero en attendant
    el('dz-tracks-title').textContent = title || 'Playlist';
    el('dz-tracks-meta').textContent = meta || '';
    setImg('dz-tracks-cover', coverUrl);
    showView('tracks');
    pushBreadcrumb(title || 'Playlist', 'tracks', { type: 'playlist', id: playlistId, title: title, coverUrl: coverUrl, meta: meta });

    // Rendu différé et requête après la transition de 380ms pour garantir un glissement à 60 FPS
    setTimeout(function() {
      State.isPlaylistTransitionActive = false;

      // S'assurer que l'utilisateur est toujours sur cette playlist
      if (State.currentView === 'tracks' && State.tracksContext && String(State.tracksContext.playlistId) === String(playlistId)) {
        var cached = State.playlistTracksCache[playlistId];
        if (cached && cached.tracks && cached.tracks.length > 0) {
          UI.renderTracks(cached.tracks, { playlistId: playlistId });
        }

        // Demander les données actualisées au serveur en arrière-plan
        send({ type: 'deezer.playlist.tracks', playlist_id: playlistId });
      }
    }, 400);
  },
  openAlbum: function(albumId, title, coverUrl, artistName) {
    // Contexte posé avant la requête : une réponse tardive d'une playlist ou
    // d'un autre album ouvert juste avant ne doit pas s'afficher ici.
    State.tracksContext = { albumId: albumId };
    UI.showTracksSkeleton(); // Affiche le squelette de chargement des morceaux de l'album
    send({ type: 'deezer.album.tracks', album_id: albumId });
    el('dz-tracks-title').textContent = title || 'Album';
    el('dz-tracks-meta').textContent = artistName || '';
    setImg('dz-tracks-cover', coverUrl);
    showView('tracks');
    pushBreadcrumb(title || 'Album', 'tracks', { type: 'album', id: albumId, title: title, coverUrl: coverUrl, artistName: artistName });
  },
  openArtist: function(artistId, name, imgUrl) {
    State.albumsContext = { artistId: artistId };
    UI.showAlbumsSkeleton(); // Affiche le squelette de chargement des albums
    send({ type: 'deezer.artist.albums', artist_id: artistId });
    el('dz-artist-name').textContent = name || 'Artiste';
    setImg('dz-artist-img', imgUrl);
    showView('albums');
    pushBreadcrumb(name || 'Artiste', 'albums', { type: 'artist', id: artistId, name: name, imgUrl: imgUrl });
  },
  search: function(query, filter) {
    State.lastSearch = { query: query, filter: filter };
    UI.showSearchResultsSkeleton(); // Affiche le squelette de chargement des résultats de recherche
    send({ type: 'deezer.search', query: query, filter: filter });
  },
  loadPlaylists: function() {
    UI.showPlaylistsSkeleton(); // Affiche le squelette de chargement des playlists
    send({ type: 'deezer.playlists' });
  },
};
