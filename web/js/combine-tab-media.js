/* Combiné iPad — onglet MÉDIA (S5) : doublon de l'onglet Deezer de la Samsung.
 * ES5. Recherche Deezer (titres, artistes, albums, playlists), playlists avec navigation (playlist → pistes, artiste → albums →
 * pistes), lecteur (mini-lecteur toujours là + lecteur plein écran), FILE D'ATTENTE du serveur (services/deezer_queue.py :
 * voir, sauter, retirer, vider), feuille Volume (4 canaux du mixeur du PC). D1 (2026-12-01) : présentation aux proportions de la Samsung.
 *
 * Messages (mêmes que la Samsung) : deezer.search, deezer.playlists, deezer.playlist.tracks, deezer.album.tracks,
 * deezer.artist.albums ; lecture d'une liste = queue.play (le serveur suit la lecture et enchaîne) ; lecture d'un titre de la
 * recherche = deezer.play (comme la Samsung : hors file). S'appuie sur le noyau combine-core.js.
 *
 * Navigation : une pile de « vues » (accueil, recherche, pistes, albums, lecteur, file) ; le bouton Retour dépile.
 * Listes : lignes créées par paquets de 50 pendant le défilement (2 000 pistes d'une playlist ne se créent pas d'un coup :
 * iPad Air 2).
 */
(function () {
  'use strict';
  var C = window.Combine;
  var S = {
    media: null, mediaAt: 0, audio: {},
    playlists: [],
    stack: [{ v: 'home' }],
    search: { q: '', filter: 'track' },
    ctx: null,            // contexte de la vue pistes / albums : {kind: playlist|album|artist, id, title, cover, meta}
    items: [],            // pistes de la vue pistes
    queue: null,          // dernier queue.state
    qtracks: [], qIndex: 0, qActive: false,
    subscribed: false
  };

  function $(s) { return document.querySelector(s); }
  function $$(s) { return [].slice.call(document.querySelectorAll(s)); }
  function num(v) { return typeof v === 'number' && isFinite(v); }
  function esc(t) { return String(t == null ? '' : t).replace(/[&<>"]/g, function (c) { return { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]; }); }
  function mmss(sec) { sec = Math.max(0, Math.floor(sec || 0)); return Math.floor(sec / 60) + ':' + ('0' + sec % 60).slice(-2); }

  // ═══ Icônes ═══
  var IC = {
    shuffle: '<path d="M3 7h3c5 0 6 10 11 10h4M3 17h3c1.7 0 3-1 4-2.3M14 9.3C15 8 16.3 7 18 7h3M18 4l3 3-3 3M18 14l3 3-3 3"/>',
    previous: '<path d="M6 5v14M19 5 9 12l10 7z"/>',
    play: '<path d="M7 4l13 8-13 8z"/>',
    pause: '<path d="M8 5v14M16 5v14"/>',
    next: '<path d="M18 5v14M5 5l10 7-10 7z"/>',
    repeat: '<path d="M17 2l3 3-3 3M4 11V9a4 4 0 0 1 4-4h12M7 22l-3-3 3-3M20 13v2a4 4 0 0 1-4 4H4"/>',
    vol: '<path d="M3 9v6h4l5 5V4L7 9z"/>',
    mute: '<path d="M3 9v6h4l5 5V4L7 9z"/><path d="M16 9l5 5M21 9l-5 5"/>',
    close: '<path d="M6 6l12 12M18 6 6 18"/>'
  };
  function svg(name) { return '<svg class="ic" viewBox="0 0 24 24">' + IC[name] + '</svg>'; }

  // ═══ Lecteur : mini-lecteur + lecteur plein écran + commandes ═══
  var CTL = [['shuffle', 'shuffle.toggle', 'Aléatoire'], ['previous', 'previous', 'Précédent'], ['play', 'toggle', 'Lecture / pause'],
    ['next', 'next', 'Suivant'], ['repeat', 'repeat.cycle', 'Répéter']];
  $$('.js-ctl').forEach(function (box) {
    box.innerHTML = CTL.map(function (c) {
      return '<button class="rb' + (c[0] === 'play' ? ' big' : '') + '" data-mc="' + c[1] + '" aria-label="' + c[2] + '">' + svg(c[0]) + '</button>';
    }).join('');
  });
  $('#m-mctl').innerHTML = [['previous', 'previous', 'Précédent'], ['play', 'toggle', 'Lecture / pause'], ['next', 'next', 'Suivant']].map(function (c) {
    return '<button class="rb" data-mc="' + c[1] + '" aria-label="' + c[2] + '">' + svg(c[0]) + '</button>';
  }).join('');
  document.addEventListener('click', function (e) {
    var b = e.target.closest ? e.target.closest('[data-mc]') : null;
    if (b) C.send({ type: 'media.command', command: b.getAttribute('data-mc') });     // « suivant / précédent » : le serveur passe par la file si elle est active
  });

  function mediaPos() {
    var m = S.media; if (!m) return 0;
    var p = m.position || 0;
    if (m.status === 'playing') p += (Date.now() - S.mediaAt) / 1000;     // entre deux états reçus du PC
    return m.duration ? Math.min(p, m.duration) : p;
  }
  function paintProgress() {
    var m = S.media || {}, pos = mediaPos(), dur = m.duration || 0, pct = dur ? Math.min(100, pos / dur * 100) : 0;
    $$('.js-prog').forEach(function (e) {
      e.querySelector('.js-pos').textContent = mmss(pos);
      e.querySelector('.js-dur').textContent = mmss(dur);
      e.querySelector('.tr i').style.width = pct + '%';
      e.querySelector('.tr u').style.left = pct + '%';
    });
    $('#m-mfill').style.width = pct + '%';
  }
  function paintMedia() {
    var m = S.media || {}, playing = m.status === 'playing';
    $$('.js-title').forEach(function (e) { e.textContent = m.title || 'Rien en lecture'; });
    $$('.js-artist').forEach(function (e) { e.textContent = m.artist || ''; });
    $$('[data-mc="toggle"]').forEach(function (b) { b.innerHTML = svg(playing ? 'pause' : 'play'); b.setAttribute('aria-label', playing ? 'Pause' : 'Lecture'); });
    $$('[data-mc="shuffle.toggle"]').forEach(function (b) { b.classList.toggle('on', !!m.shuffle); });
    $$('[data-mc="repeat.cycle"]').forEach(function (b) { b.classList.toggle('on', !!m.repeat && m.repeat !== 'none'); });
    var cover = m.cover_b64 || m.cover_url || '';
    $$('.js-cover').forEach(function (e) { e.style.backgroundImage = cover ? 'url("' + cover.replace(/"/g, '%22') + '")' : ''; });
    paintProgress();
  }
  // Toucher la barre de progression du lecteur plein écran = se placer à cet endroit du morceau
  $('#m-seek .tr').addEventListener('click', function (e) {
    var m = S.media, r = this.getBoundingClientRect();
    if (!m || !(m.duration > 0)) return;
    var f = Math.max(0, Math.min(1, (e.clientX - r.left) / r.width));
    C.send({ type: 'media.command', command: 'seek', position: f * m.duration });
  });

  // ═══ Volumes : 4 canaux du mixeur du PC (mêmes canaux que le mixeur global, services/windows_audio.py) ═══
  var CHANNELS = [['master', 'Général'], ['jeu', 'Jeu'], ['musique', 'Musique'], ['vocal', 'Discord']];
  var CH_ALIAS = { music: 'musique', discord: 'vocal', simu: 'jeu', 'volume principal': 'master', 'général': 'master', general: 'master' };
  function chKey(name) { var k = String(name || '').toLowerCase(); return CH_ALIAS[k] || k; }
  $$('.js-vols').forEach(function (box) {
    box.innerHTML = CHANNELS.map(function (c) {
      return '<div class="vol absent" data-ch="' + c[0] + '"><span class="num">—</span><span class="col"></span>' +
        '<button class="rb" data-mute aria-label="Muet ' + c[1] + '">' + svg('vol') + '</button><span class="cap">' + c[1] + '</span></div>';
    }).join('');
  });
  function onAudioState(d) {
    if (d.error || d.unavailable) return;
    var a = { master: num(d.master_volume) ? { v: d.master_volume, muted: !!d.muted } : null, jeu: null, musique: null, vocal: null };
    (d.applications || []).forEach(function (app) {
      var k = app.channel;
      if (k && a.hasOwnProperty(k) && !a[k]) a[k] = { v: app.volume, muted: !!app.muted };
    });
    S.audio = a; paintVolumes();
  }
  function setChannel(name, patch) {
    var k = chKey(name);
    if (!S.audio[k]) return;                    // application absente : on attend le prochain audio.state
    if (patch.v !== undefined && drag && drag.ch === k) return;   // le doigt est dessus : il a la priorité
    for (var p in patch) if (patch.hasOwnProperty(p)) S.audio[k][p] = patch[p];
    paintVolumes();
  }
  function paintVolumes() {
    $$('.vol[data-ch]').forEach(function (e) {
      var c = S.audio[e.getAttribute('data-ch')];
      e.classList.toggle('absent', !c);
      e.classList.toggle('muted', !!(c && c.muted));
      var pct = c && num(c.v) ? Math.round(c.v * 100) : 0;
      e.querySelector('.num').textContent = c ? String(pct) : '—';
      e.querySelector('.col').style.setProperty('--v', pct + '%');
      var mb = e.querySelector('[data-mute]');
      mb.classList.toggle('on', !!(c && c.muted));
      mb.innerHTML = svg(c && c.muted ? 'mute' : 'vol');
    });
  }
  function sendVolume(ch, v) {
    if (ch === 'master') C.send({ type: 'audio.command', command: 'audio.volume.set', value: v });
    else C.send({ type: 'audio.command', command: 'audio.app.volume.set', name: ch, value: v });
  }
  document.addEventListener('click', function (e) {
    var b = e.target.closest ? e.target.closest('[data-mute]') : null;
    if (!b) return;
    var ch = b.parentNode.getAttribute('data-ch'), c = S.audio[ch];
    if (!c) return;
    if (ch === 'master') C.send({ type: 'audio.command', command: 'audio.mute.set', muted: !c.muted });
    else C.send({ type: 'audio.command', command: 'audio.app.mute.set', name: ch, muted: !c.muted });
  });
  // Glisser sur une colonne : la valeur suit le doigt, envoi au plus toutes les 80 ms (le serveur garde le plus récent)
  var drag = null;
  function dragApply(e) {
    var r = drag.col.getBoundingClientRect();
    var v = Math.round(Math.max(0, Math.min(1, (r.bottom - e.clientY) / r.height)) * 100) / 100, c = S.audio[drag.ch];
    c.v = v; paintVolumes();
    var now = Date.now();
    if (now - drag.sentAt >= 80) { drag.sentAt = now; sendVolume(drag.ch, v); drag.pending = null; }
    else drag.pending = v;
  }
  document.addEventListener('pointerdown', function (e) {
    var col = e.target.closest ? e.target.closest('.vol .col') : null;
    if (!col) return;
    var ch = col.parentNode.getAttribute('data-ch');
    if (!S.audio[ch]) return;
    drag = { ch: ch, col: col, sentAt: 0, pending: null, id: e.pointerId };
    try { col.setPointerCapture(e.pointerId); } catch (err) { /* ignoré */ }
    dragApply(e); e.preventDefault();
  });
  document.addEventListener('pointermove', function (e) { if (drag && e.pointerId === drag.id) dragApply(e); });
  function dragEnd(e) {
    if (!drag || e.pointerId !== drag.id) return;
    if (drag.pending !== null) sendVolume(drag.ch, drag.pending);
    drag = null;
  }
  document.addEventListener('pointerup', dragEnd);
  document.addEventListener('pointercancel', dragEnd);
  function closeSheets() { $$('.over').forEach(function (o) { o.classList.remove('open'); }); }
  $('#open-vol').addEventListener('click', function () { $('#o-vol').classList.add('open'); });
  $$('[data-close]').forEach(function (b) { b.addEventListener('click', closeSheets); });
  $$('.over').forEach(function (o) { o.addEventListener('click', function (e) { if (e.target === o) closeSheets(); }); });

  // ═══ Listes : lignes créées par paquets de 50 au fil du défilement ═══
  var CHUNK = 50;
  function more(list) {
    var end = Math.min(list._items.length, list._n + CHUNK), html = '', i;
    for (i = list._n; i < end; i++) html += list._build(list._items[i], i);
    if (html) list.insertAdjacentHTML('beforeend', html);
    list._n = end;
  }
  function fill(list, items, build, keepScroll) {
    var st = keepScroll ? list.scrollTop : 0;
    list.innerHTML = ''; list._items = items; list._build = build; list._n = 0;
    more(list);
    while (list._n < items.length && list.scrollHeight < st + list.clientHeight + 700) more(list);
    list.scrollTop = st;
    if (!list._wired) {
      list._wired = true;
      list.addEventListener('scroll', function () {
        if (list._n < list._items.length && list.scrollTop + list.clientHeight > list.scrollHeight - 700) more(list);
      });
    }
    markNow();
  }
  function row(o) {
    var cv = o.cover ? ' style="background-image:url(&quot;' + esc(o.cover) + '&quot;)"' : '';
    return '<div class="m-row' + (o.cls ? ' ' + o.cls : '') + '" ' + o.attrs + '>' +
      '<span class="m-rcv' + (o.round ? ' round' : '') + '"' + cv + '>' + (o.cover ? '' : '<b>' + esc(o.n == null ? '' : o.n) + '</b>') + '</span>' +
      '<span class="m-rtx"><b>' + esc(o.title || '—') + '</b>' + (o.sub ? '<em>' + esc(o.sub) + '</em>' : '') + '</span>' +
      (o.right || '') + '</div>';
  }

  // ═══ Pistes en cours : repère « now » dans les listes ═══
  function nowId() {
    if (S.queue && S.queue.active && S.queue.current) return S.queue.current.id;
    return S.media && S.media.track_id ? S.media.track_id : null;
  }
  function markNow() {
    var id = nowId();
    $$('#mv-tracks .m-row[data-id], #mv-search .m-row[data-id]').forEach(function (r) { r.classList.toggle('now', id !== null && String(r.getAttribute('data-id')) === String(id)); });
    $$('#m-qlist .m-row[data-qi]').forEach(function (r) { r.classList.toggle('now', S.qActive && +r.getAttribute('data-qi') === S.qIndex); });
  }

  // ═══ Navigation : pile de vues ═══
  function top() { return S.stack[S.stack.length - 1]; }
  function render() {
    var t = top(), v = t.v;
    if (v === 'tracks' && t.data) { S.ctx = t.data.ctx; S.items = t.data.items; paintTracks(); }        // on revient sur une vue : ses propres données
    if (v === 'albums' && t.data) { S.ctx = t.data.ctx; S.albums = t.data.albums; paintAlbums(); }
    $$('.mv').forEach(function (e) { e.classList.toggle('on', e.id === 'mv-' + v); });
    $('#m-back').hidden = S.stack.length <= 1;
    $('#tab-media').setAttribute('data-view', v);
    $('#tab-media').classList.toggle('in-player', v === 'player');
    $('#m-queue-btn').classList.toggle('on', v === 'queue');
    syncQueueSub();
  }
  function show(v, data) { S.stack.push({ v: v, data: data || null }); render(); }
  function back() { if (S.stack.length > 1) { S.stack.pop(); render(); } }
  function toHome() { S.stack = [{ v: 'home' }]; render(); }
  $('#m-back').addEventListener('click', back);
  $('#m-mopen').addEventListener('click', function () { if (top().v !== 'player') show('player'); });
  $('#m-queue-btn').addEventListener('click', function () { if (top().v === 'queue') back(); else show('queue'); });

  // Abonnement à la liste complète de la file : seulement pendant que sa vue est ouverte
  function syncQueueSub() {
    var want = top().v === 'queue' && C.state.tab === 'media';
    if (want === S.subscribed) return;
    S.subscribed = want;
    C.send({ type: 'subscribe', topics: want ? ['queue'] : [] });
    if (want) C.send({ type: 'queue.tracks.request' });
  }

  // ═══ Accueil : playlists ═══
  // Même ordre que l'onglet Deezer de la Samsung (web/js/app-ui-deezer.js). Son tri « ouvertes récemment » n'est pas repris :
  // son historique n'existe que dans le navigateur de la Samsung.
  var PL_SORTS = [['recent', 'Récentes'], ['alpha', 'A-Z'], ['tracks', 'Nb de titres']], PL_KEY = 'combine_pl_sort';
  var plSort = 'recent';
  try { var savedSort = window.localStorage.getItem(PL_KEY); if (PL_SORTS.some(function (x) { return x[0] === savedSort; })) plSort = savedSort; } catch (e) { /* ignoré */ }
  function plTime(pl) {
    var t = parseInt(pl.last_track_added_at || 0, 10) * 1000;
    if (t === 0 && pl.creation_date) {
      if (typeof pl.creation_date === 'string') t = new Date(pl.creation_date.replace(/-/g, '/')).getTime() || 0;
      else if (typeof pl.creation_date === 'number') t = pl.creation_date;
    }
    return t;
  }
  function sortPlaylists() {
    S.playlists.sort(function (a, b) {
      if (plSort === 'alpha') return String(a.title || '').toLowerCase().localeCompare(String(b.title || '').toLowerCase(), 'fr');
      if (plSort === 'tracks') return (parseInt(b.nb_tracks || 0, 10)) - (parseInt(a.nb_tracks || 0, 10));
      return plTime(b) - plTime(a) || (b.id || 0) - (a.id || 0);
    });
  }
  function paintPlSort() {
    var name = PL_SORTS.filter(function (x) { return x[0] === plSort; })[0][1];
    $('#m-plsort').textContent = name + ' ▾';
    $('#m-plsort').setAttribute('aria-label', 'Tri des playlists : ' + name);
  }
  function renderGrid() {
    sortPlaylists();
    paintPlSort();
    var html = '';
    S.playlists.forEach(function (pl, i) {
      var pic = pl.picture_medium || pl.picture_big || pl.picture || '';
      html += '<button class="m-tile" data-act="tile" data-i="' + i + '"><span class="m-tcv"' + (pic ? ' style="background-image:url(&quot;' + esc(pic) + '&quot;)"' : '') + '></span><b>' + esc(pl.title || 'Playlist') + '</b></button>';
    });
    if (!S.playlists.length) html = '<div class="m-empty">Aucune playlist Deezer</div>';
    $('#m-grid').innerHTML = html;
  }
  $('#m-plsort').addEventListener('click', function () {
    var i = 0;
    while (i < PL_SORTS.length && PL_SORTS[i][0] !== plSort) i++;
    plSort = PL_SORTS[(i + 1) % PL_SORTS.length][0];
    try { window.localStorage.setItem(PL_KEY, plSort); } catch (e) { /* ignoré */ }
    renderGrid();
    $('#m-grid').scrollTop = 0;
  });
  paintPlSort();
  $('#m-flow').addEventListener('click', function () { C.send({ type: 'deezer.play', source: 'flow', title: 'Flow Deezer' }); });
  $('#m-expand').addEventListener('click', function () { if (top().v !== 'player') show('player'); });

  // ═══ Pistes d'une playlist / d'un album ═══
  function trackCover(t) { var a = t.album || {}; return t.cover || a.cover_small || a.cover_medium || a.cover || ''; }
  function trackArtist(t) { return t.artist && typeof t.artist === 'object' ? t.artist.name : (t.artist || ''); }
  function trackRow(t, i) {
    return row({ cover: trackCover(t), n: i + 1, title: t.title, sub: trackArtist(t), attrs: 'data-act="trk" data-i="' + i + '" data-id="' + esc(t.id) + '"',
      right: '<span class="m-rdu">' + (t.duration ? mmss(t.duration) : '') + '</span>' });
  }
  // Chaque vue empilée garde ses données (entrée.data) : revenir en arrière ne mélange pas deux playlists / albums.
  function paintTracks() {
    var ctx = S.ctx || {};
    $('#m-ht').textContent = ctx.title || (ctx.kind === 'album' ? 'Album' : 'Playlist');
    $('#m-hm').textContent = ctx.meta || '';
    $('#m-hcv').style.backgroundImage = ctx.cover ? 'url("' + String(ctx.cover).replace(/"/g, '%22') + '")' : '';
    $('#m-playall').disabled = !S.items.length;
    paintSort();
    var list = $('#m-tlist');
    if (S.items.length) fill(list, S.items, trackRow, false);
    else { list.innerHTML = '<div class="m-empty">' + (ctx.loaded ? 'Aucun morceau' : 'Chargement…') + '</div>'; list._items = []; }
  }
  function openTracks(ctx) {
    ctx = { kind: ctx.kind, id: ctx.id, title: ctx.title, cover: ctx.cover, meta: ctx.meta, loaded: false };
    S.ctx = ctx; S.items = [];
    show('tracks', { ctx: ctx, items: S.items });        // render() peint la vue
    if (ctx.kind === 'playlist') C.send({ type: 'deezer.playlist.tracks', playlist_id: ctx.id });
    else C.send({ type: 'deezer.album.tracks', album_id: ctx.id });
  }
  // ── Tri des pistes (C1), comme l'onglet Deezer de la Samsung : proposé pour les playlists ; « Ajouts récents » par défaut
  // quand le serveur donne des dates d'ajout (time_add). L'ordre affiché est aussi l'ordre de lecture (queue.play).
  function hasRecent(list) { return (list || []).some(function (t) { return t.time_add > 0; }); }
  function sortKey() {
    var ctx = S.ctx || {};
    if (ctx.kind !== 'playlist') return 'default';
    if (ctx.sort && (ctx.sort !== 'recent' || hasRecent(ctx.raw))) return ctx.sort;
    return hasRecent(ctx.raw) ? 'recent' : 'default';
  }
  function sorted(list, key) {
    var out = (list || []).slice();
    if (key === 'recent') out.sort(function (a, b) { return (b.time_add || 0) - (a.time_add || 0); });
    else if (key === 'title') out.sort(function (a, b) { return String(a.title || '').localeCompare(String(b.title || ''), 'fr'); });
    else if (key === 'artist') out.sort(function (a, b) { return trackArtist(a).localeCompare(trackArtist(b), 'fr') || String(a.title || '').localeCompare(String(b.title || ''), 'fr'); });
    return out;
  }
  function paintSort() {
    var ctx = S.ctx || {}, bar = $('#m-sort'), key = sortKey();
    bar.hidden = !(ctx.kind === 'playlist' && ctx.raw && ctx.raw.length > 1);
    $$('.m-sc').forEach(function (b) {
      var k = b.getAttribute('data-sort');
      b.classList.toggle('on', k === key);
      b.setAttribute('aria-pressed', k === key ? 'true' : 'false');
      b.disabled = k === 'recent' && !hasRecent(ctx.raw);
    });
  }
  function keepItems() {                      // la vue empilée garde la liste telle qu'affichée
    for (var i = S.stack.length - 1; i >= 0; i--) if (S.stack[i].data && S.stack[i].data.ctx === S.ctx) { S.stack[i].data.items = S.items; break; }
  }
  $('#m-sort').addEventListener('click', function (e) {
    var b = e.target.closest ? e.target.closest('.m-sc') : null;
    if (!b || b.disabled || !S.ctx || !S.ctx.raw) return;
    S.ctx.sort = b.getAttribute('data-sort');
    S.items = sorted(S.ctx.raw, sortKey());
    keepItems();
    paintSort();
    $('#m-tlist').scrollTop = 0;
    fill($('#m-tlist'), S.items, trackRow, false);
  });
  function setTracks(tracks, keep) {
    S.ctx.raw = tracks || [];
    S.items = sorted(S.ctx.raw, sortKey());
    S.ctx.loaded = true;
    keepItems();
    paintSort();
    $('#m-playall').disabled = !S.items.length;
    if (!S.items.length) { paintTracks(); return; }
    fill($('#m-tlist'), S.items, trackRow, keep);
  }
  function playFrom(index) {
    if (!S.items.length || !S.ctx) return;
    var list = [], i;
    for (i = 0; i < S.items.length && i < 2000; i++) {
      var t = S.items[i];
      if (t && t.id) list.push({ id: t.id, title: t.title || '', artist: trackArtist(t), cover: trackCover(t), duration: t.duration || 0 });
    }
    if (list.length) C.send({ type: 'queue.play', tracks: list, index: index, source: { type: S.ctx.kind, id: S.ctx.id } });
  }
  $('#m-playall').addEventListener('click', function () { playFrom(0); });

  // ═══ Recherche ═══
  var typeT = null;
  function runSearch() {
    var q = $('#m-q').value.trim();
    if (!q) return;
    S.search.q = q;
    if (top().v !== 'search') show('search');
    $('#m-results').innerHTML = '<div class="m-empty">Recherche…</div>'; $('#m-results')._items = [];
    C.send({ type: 'deezer.search', query: q, filter: S.search.filter });
  }
  function searchRow(r, i) {
    var f = S.search.filter, a = 'data-act="s-' + f + '" data-i="' + i + '"';
    if (f === 'artist') return row({ cover: r.picture_medium || r.picture || '', round: true, title: r.name, sub: 'Artiste', attrs: a });
    if (f === 'album') return row({ cover: r.cover_medium || r.cover_small || r.cover || '', title: r.title, sub: trackArtist(r), attrs: a });
    if (f === 'playlist') return row({ cover: r.picture_medium || r.picture || '', title: r.title, sub: r.nb_tracks ? r.nb_tracks + ' titres' : '', attrs: a });
    return row({ cover: trackCover(r), n: i + 1, title: r.title, sub: trackArtist(r), attrs: a + ' data-id="' + esc(r.id) + '"', right: '<span class="m-rdu">' + (r.duration ? mmss(r.duration) : '') + '</span>' });
  }
  function onSearchResults(d) {
    if (d.query !== undefined && (d.query !== S.search.q || d.filter !== S.search.filter)) return;      // réponse d'une recherche abandonnée
    var items = d.results || [];
    S.results = items;
    if (!items.length) { $('#m-results').innerHTML = '<div class="m-empty">Aucun résultat</div>'; $('#m-results')._items = []; return; }
    fill($('#m-results'), items, searchRow, false);
  }
  var qIn = $('#m-q'), panel = $('#tab-media');
  function updateClear() { $('#m-x').hidden = !qIn.value; }
  qIn.addEventListener('input', function () {
    updateClear(); clearTimeout(typeT);
    if (!qIn.value.trim()) { if (top().v === 'search') back(); return; }
    typeT = setTimeout(runSearch, 350);
  });
  qIn.addEventListener('keydown', function (e) { if (e.key === 'Enter') { clearTimeout(typeT); runSearch(); qIn.blur(); } });
  qIn.addEventListener('focus', function () { panel.classList.add('typing'); });     // clavier ouvert : on libère la place du mini-lecteur
  qIn.addEventListener('blur', function () { panel.classList.remove('typing'); });
  $('#m-x').addEventListener('click', function () { qIn.value = ''; updateClear(); clearTimeout(typeT); if (top().v === 'search') back(); });
  $('#m-chips').addEventListener('click', function (e) {
    var b = e.target.closest ? e.target.closest('[data-f]') : null;
    if (!b) return;
    S.search.filter = b.getAttribute('data-f');
    $$('.m-chip').forEach(function (c) { c.classList.toggle('on', c === b); });
    if (qIn.value.trim()) runSearch();
  });

  // ═══ File d'attente (état du serveur) ═══
  function qRow(t, i) {
    return row({ cover: t.cover || '', n: i + 1, title: t.title, sub: t.artist, attrs: 'data-act="qjump" data-qi="' + i + '"',
      right: '<button class="m-rm" data-act="qrm" data-qi="' + i + '" aria-label="Retirer"><svg class="ic" viewBox="0 0 24 24">' + IC.close + '</svg></button>' });
  }
  function renderQueue() {
    var n = S.qtracks.length;
    $('#m-qcount').textContent = n ? n + (n > 1 ? ' titres' : ' titre') + (S.qActive ? ' · en cours : ' + (S.qIndex + 1) : ' · file inactive') : 'File vide';
    $('#m-qclear').disabled = !n;
    if (!n) { $('#m-qlist').innerHTML = '<div class="m-empty">La file est vide.<br>Lancez une playlist ou un album pour la remplir.</div>'; $('#m-qlist')._items = []; return; }
    fill($('#m-qlist'), S.qtracks, qRow, true);
  }
  $('#m-qclear').addEventListener('click', function () { C.send({ type: 'queue.clear' }); });

  // ═══ Clics sur les listes (délégation) ═══
  // data-act : tile (playlist de l'accueil), trk (piste de la vue pistes), s-track / s-artist / s-album / s-playlist
  // (résultats de recherche), alb (album d'un artiste), qjump / qrm (file d'attente).
  $('#m-view').addEventListener('click', function (e) {
    var el = e.target.closest ? e.target.closest('[data-act]') : null;
    if (!el) return;
    var act = el.getAttribute('data-act'), i = +el.getAttribute('data-i'), qi = +el.getAttribute('data-qi');
    if (act === 'tile') { var pl = S.playlists[i]; if (pl) openTracks({ kind: 'playlist', id: pl.id, title: pl.title, cover: pl.picture_medium || pl.picture || '', meta: pl.nb_tracks ? pl.nb_tracks + ' titres' : '' }); return; }
    if (act === 'trk') { playFrom(i); return; }
    if (act === 'qjump') { C.send({ type: 'queue.jump', index: qi }); return; }
    if (act === 'qrm') { e.stopPropagation(); C.send({ type: 'queue.remove', index: qi }); return; }
    if (act === 'alb') {
      var a = S.albums && S.albums[i];
      if (a) openTracks({ kind: 'album', id: a.id, title: a.title, cover: a.cover_medium || a.cover || '', meta: (S.ctx && S.ctx.name) || '' });
      return;
    }
    var r = S.results && S.results[i];
    if (!r) return;
    if (act === 's-track') C.send({ type: 'deezer.play', track_id: r.id, title: r.title || '' });                 // comme la Samsung : hors file
    else if (act === 's-playlist') openTracks({ kind: 'playlist', id: r.id, title: r.title, cover: r.picture_medium || r.picture || '', meta: r.nb_tracks ? r.nb_tracks + ' titres' : '' });
    else if (act === 's-album') openTracks({ kind: 'album', id: r.id, title: r.title, cover: r.cover_medium || r.cover || '', meta: trackArtist(r) });
    else if (act === 's-artist') openArtist(r);
  });

  // ═══ Artiste → albums ═══
  function paintAlbums() {
    var list = $('#m-alist');
    if (S.albums.length) fill(list, S.albums, albumRow, false);
    else { list.innerHTML = '<div class="m-empty">' + (S.ctx && S.ctx.loaded ? 'Aucun album' : 'Chargement…') + '</div>'; list._items = []; }
  }
  function openArtist(a) {
    var ctx = { kind: 'artist', id: a.id, name: a.name || '', loaded: false };
    S.ctx = ctx; S.albums = [];
    show('albums', { ctx: ctx, albums: S.albums });
    C.send({ type: 'deezer.artist.albums', artist_id: a.id });
  }
  function albumRow(a, i) {
    return row({ cover: a.cover_medium || a.cover_small || a.cover || '', title: a.title, sub: [a.release_date ? String(a.release_date).slice(0, 4) : '', a.nb_tracks ? a.nb_tracks + ' titres' : ''].filter(Boolean).join(' · '),
      attrs: 'data-act="alb" data-i="' + i + '"' });
  }
  // ═══ Branchement sur le noyau ═══
  C.onConnect(function () {
    C.send({ type: 'media.state.request' });
    C.send({ type: 'audio.state.request' });
    C.send({ type: 'deezer.playlists' });
    C.send({ type: 'queue.state.request' });
    S.subscribed = false; syncQueueSub();                // ré-abonnement après une reconnexion
  });
  C.on('media.state', function (d) { S.media = d; S.mediaAt = Date.now(); paintMedia(); markNow(); });
  C.on('audio.state', onAudioState);
  C.on('audio.volume.updated', function (d) { setChannel('master', { v: d.value }); });
  C.on('audio.mute.updated', function (d) { setChannel('master', { muted: !!d.muted }); });
  C.on('audio.app.volume.updated', function (d) { setChannel(d.name, { v: d.value }); });
  C.on('audio.app.mute.updated', function (d) { setChannel(d.appKey, { muted: !!d.muted }); });
  C.on('deezer.playlists.results', function (d) { S.playlists = d.playlists || []; renderGrid(); });
  C.on('deezer.search.results', onSearchResults);
  C.on('deezer.playlist.tracks.results', function (d) {          // d'abord 100 pistes (partiel), puis la liste complète
    if (!S.ctx || S.ctx.kind !== 'playlist' || String(d.playlist_id) !== String(S.ctx.id)) return;
    var tracks = d.tracks || [];
    if (d.is_partial && S.items.length > tracks.length) return;       // un partiel tardif n'écrase pas une liste complète
    setTracks(tracks, S.items.length > 0);
  });
  C.on('deezer.album.tracks.results', function (d) {
    if (!S.ctx || S.ctx.kind !== 'album' || String(d.album_id) !== String(S.ctx.id)) return;
    setTracks(d.tracks || [], false);
  });
  C.on('deezer.artist.albums.results', function (d) {
    if (!S.ctx || S.ctx.kind !== 'artist' || String(d.artist_id) !== String(S.ctx.id)) return;
    S.albums = d.albums || [];
    S.ctx.loaded = true;
    for (var i = S.stack.length - 1; i >= 0; i--) if (S.stack[i].data && S.stack[i].data.ctx === S.ctx) { S.stack[i].data.albums = S.albums; break; }
    paintAlbums();
  });
  C.on('queue.state', function (d) {
    S.queue = d; S.qIndex = d.index; S.qActive = d.active;
    markNow();
    if (top().v === 'queue') {
      if (S.qtracks.length !== d.total) C.send({ type: 'queue.tracks.request' });   // la liste a changé sans qu'on l'ait reçue
      else $('#m-qcount').textContent = d.total + (d.total > 1 ? ' titres' : ' titre') + (d.active ? ' · en cours : ' + (d.index + 1) : ' · file inactive');
    }
  });
  C.on('queue.tracks', function (d) {
    S.qtracks = d.tracks || []; S.qIndex = d.index; S.qActive = d.active;
    if (top().v === 'queue') renderQueue();
  });
  C.onTick(function () { if (S.media && S.media.status === 'playing') paintProgress(); });

  C.registerTab({
    id: 'media', label: 'Média', order: 10, header: true,
    icon: '<path d="M9 18V5l11-2v13"/><circle cx="6.5" cy="18" r="2.5"/><circle cx="17.5" cy="16" r="2.5"/>',
    onShow: function () { paintMedia(); paintVolumes(); render(); if (top().v === 'queue') renderQueue(); },
    onHide: function () { closeSheets(); qIn.blur(); syncQueueSub(); }
  });
  paintMedia();
  window.CombineMedia = { state: S, show: show, back: back };       // inspection et tests
})();
