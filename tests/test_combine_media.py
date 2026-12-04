"""S5 — Combiné iPad : onglet Média complet (recherche Deezer, playlists + pistes, artiste → albums, lecteur, file d'attente, volumes).

SÉCURITÉ : le WebSocket principal /ws de la page est remplacé par un FAUX serveur (page.route_web_socket) : aucune commande de
volume, de lecture ni de Deezer n'atteint le PC. Le test vérifie ce que l'iPad affiche et ce qu'il enverrait.
"""
import json

from playwright.sync_api import sync_playwright

from _common import BASE, OUT, TOKEN, check, finish

errors, sent = [], []
COVER = "data:image/svg+xml;utf8,<svg xmlns='http://www.w3.org/2000/svg'/>"
PLAYLISTS = [{"id": 100 + i, "title": f"Playlist {i + 1}", "picture_medium": COVER, "nb_tracks": 10 + i, "last_track_added_at": 1700000000 - i} for i in range(7)]


def trk(i, album=True):
    t = {"id": 5000 + i, "title": f"Piste {i}", "artist": {"name": f"Artiste {i % 3}"}, "duration": 180 + i}
    if album:
        t["album"] = {"cover_small": COVER}
    return t


PL_TRACKS = [trk(i) for i in range(120)]
SEARCH = {
    "track": [trk(900 + i) for i in range(5)],
    "artist": [{"id": 70 + i, "name": f"Groupe {i}", "picture_medium": COVER} for i in range(3)],
    "album": [{"id": 80 + i, "title": f"Album {i}", "cover_medium": COVER, "artist": {"name": "Groupe 1"}} for i in range(3)],
    "playlist": [{"id": 90 + i, "title": f"Liste {i}", "picture_medium": COVER, "nb_tracks": 30} for i in range(2)],
}
STATE = {
    "media": {"type": "media.state", "title": "Route de nuit", "artist": "Les Nocturnes", "status": "playing",
              "duration": 200, "position": 64, "shuffle": True, "repeat": "none", "cover_url": COVER},
    "audio": {"type": "audio.state", "master_volume": 0.7, "muted": False, "source": "windows", "applications": [
        {"name": "Le mans ultimate", "pid": 1, "volume": 0.85, "muted": False, "channel": "jeu"},
        {"name": "Deezer", "pid": 2, "volume": 0.4, "muted": False, "channel": "musique"},
        {"name": "Chrome", "pid": 3, "volume": 1.0, "muted": False, "channel": None}]},
}
QUEUE = [{"id": 6000 + i, "title": f"File {i}", "artist": "Art", "cover": "", "duration": 100} for i in range(5)]
QSTATE = {"type": "queue.state", "active": True, "index": 1, "total": 5, "version": 1, "state_version": 1, "source": None,
          "current": {"id": 5007, "title": "Piste 7", "artist": "Artiste 1", "cover": ""}, "upcoming": []}


def fake_ws(route):
    """Faux serveur /ws : répond comme le vrai, n'exécute rien."""
    def send(m): route.send(json.dumps(m))

    def on_msg(raw):
        m = json.loads(raw)
        sent.append(m)
        t = m.get("type")
        if t == "device.hello":
            send({"type": "race.state", "state": "standby", "age": 5, "event": None, "forced": None, "auto_switch": True, "switch": False})
            send({"type": "device.welcome", "role": "slave", "master": True, "masters": 1, "slaves": 1})
        elif t == "media.state.request": send(STATE["media"])
        elif t == "audio.state.request": send(STATE["audio"])
        elif t == "queue.state.request": send(QSTATE)
        elif t == "deezer.playlists": send({"type": "deezer.playlists.results", "playlists": PLAYLISTS})
        elif t == "deezer.search":
            send({"type": "deezer.search.results", "results": SEARCH[m["filter"]], "query": m["query"], "filter": m["filter"]})
        elif t == "deezer.playlist.tracks" and m["playlist_id"] == 101:      # playlist avec dates d'ajout (tri « Ajouts récents »)
            send({"type": "deezer.playlist.tracks.results", "playlist_id": 101, "is_partial": False,
                  "tracks": [dict(trk(i), time_add=1000 + i) for i in range(6)]})
        elif t == "deezer.playlist.tracks":
            send({"type": "deezer.playlist.tracks.results", "playlist_id": m["playlist_id"], "is_partial": True, "tracks": PL_TRACKS[:100]})
            send({"type": "deezer.playlist.tracks.results", "playlist_id": m["playlist_id"], "is_partial": False, "tracks": PL_TRACKS})
        elif t == "deezer.album.tracks":
            send({"type": "deezer.album.tracks.results", "album_id": m["album_id"], "tracks": [trk(300 + i, album=False) for i in range(4)]})
        elif t == "deezer.artist.albums":
            send({"type": "deezer.artist.albums.results", "artist_id": m["artist_id"], "albums": [
                {"id": 81, "title": "Premier album", "cover_medium": COVER, "release_date": "2019-05-01", "nb_tracks": 12},
                {"id": 82, "title": "Second album", "cover_medium": COVER, "release_date": "2022-01-01", "nb_tracks": 9}]})
        elif t == "subscribe" and "queue" in (m.get("topics") or []):
            send({"type": "queue.tracks", "version": 1, "index": 1, "active": True, "tracks": QUEUE})
        elif t == "queue.tracks.request":
            send({"type": "queue.tracks", "version": 1, "index": 1, "active": True, "tracks": QUEUE})
        elif t == "audio.command" and m.get("command") == "audio.app.mute.set":
            send({"type": "audio.app.mute.updated", "appKey": m["name"], "muted": m["muted"]})
    route.on_message(on_msg)


def of(t, **kw):
    return [m for m in sent if m.get("type") == t and all(m.get(k) == v for k, v in kw.items())]


with sync_playwright() as p:
    browser = p.chromium.launch(channel="msedge", headless=True)
    pg = browser.new_page(viewport={"width": 768, "height": 921}, device_scale_factor=2, has_touch=True)
    pg.on("pageerror", lambda e: errors.append("pageerror: " + str(e)))
    pg.on("console", lambda m: errors.append("console.error: " + m.text) if (m.type == "error" and "favicon" not in str(m.location.get("url"))) else None)
    pg.route_web_socket("**/ws?**", fake_ws)
    pg.goto(f"{BASE}/combine?token={TOKEN}")
    pg.wait_for_timeout(1500)
    ev = pg.evaluate
    view = lambda: ev("[...document.querySelectorAll('.mv.on')].map(e => e.id)")
    texts = lambda sel: ev(f"[...document.querySelectorAll('{sel}')].map(e => e.textContent.trim())")
    scroll_end = "(() => { const l = document.getElementById('m-tlist'); l.scrollTop = l.scrollHeight; })()"

    # ── Accueil, mini-lecteur ──
    check(ev("Combine.state.mode") == "active" and ev("Combine.state.tab") == "media" and view() == ["mv-home"], f"onglet Média, vue Accueil ({view()})")
    # ── D1 : en-tête, barre d'onglets, tri des playlists ──
    hd = ev("[document.getElementById('hd').hidden, document.getElementById('hd-title').textContent, document.getElementById('hd-time').textContent]")
    check(not hd[0] and hd[1] == "Média" and len(hd[2]) == 5 and hd[2][2] == ":", f"en-tête : titre et heure ({hd})")
    labels = ev("[...document.querySelectorAll('#nav .tab')].map(b => [b.dataset.tab, getComputedStyle(b.querySelector('em')).display !== 'none', !!b.querySelector('svg'), b.getAttribute('aria-label')])")
    check([x[1] for x in labels] == [True, False, False] and all(x[2] and x[3] for x in labels), f"barre : icônes ; seul l'onglet actif montre son nom ({labels})")
    check(texts("#m-plsort") == ["Récentes ▾"], "tri des playlists : « Récentes » par défaut")
    pg.click("#m-plsort"); pg.wait_for_timeout(100)
    check(texts("#m-plsort") == ["A-Z ▾"], "appui : A-Z")
    pg.click("#m-plsort"); pg.wait_for_timeout(100)
    check(texts("#m-grid .m-tile b")[0] == "Playlist 7" and ev("localStorage.getItem('combine_pl_sort')") == "tracks", "par nombre de titres, choix mémorisé")
    pg.click("#m-plsort"); pg.wait_for_timeout(100)
    check(texts("#m-grid .m-tile b")[0] == "Playlist 1" and texts("#m-plsort") == ["Récentes ▾"], "retour à « Récentes »")
    pg.click("#m-expand"); pg.wait_for_timeout(150)
    check(view() == ["mv-player"], "chevron du mini-lecteur : lecteur plein écran")
    pg.click("#m-back"); pg.wait_for_timeout(150)
    check(of("media.state.request") and of("audio.state.request") and of("deezer.playlists") and of("queue.state.request"), "états média / audio / playlists / file demandés")
    tiles = texts(".m-tile b")
    check(len(tiles) == 7 and tiles[0] == "Playlist 1" and tiles[-1] == "Playlist 7", f"7 playlists, les plus récentes d'abord ({tiles[:3]})")
    check(ev("document.querySelector('#m-mini .js-title').textContent") == "Route de nuit" and ev("getComputedStyle(document.getElementById('m-mini')).display") != "none", "mini-lecteur : titre affiché")
    check(ev("document.querySelector('#m-mctl [data-mc=toggle]').getAttribute('aria-label')") == "Pause", "mini-lecteur : en lecture → bouton Pause")
    fill = ev("document.getElementById('m-mfill').style.width")
    check(fill.startswith("3"), f"mini-lecteur : progression ≈ 32 % ({fill})")
    pg.screenshot(path=str(OUT / "combine_media.png"))
    pg.click("#m-mctl [data-mc=next]"); pg.wait_for_timeout(120)
    check(of("media.command", command="next") and not of("queue.next"), "mini-lecteur : Suivant = media.command (le serveur choisit la file)")
    pg.click("#m-flow"); pg.wait_for_timeout(120)
    check(of("deezer.play", source="flow"), "carte « Mon Flow » : deezer.play flow")

    # ── Playlist → pistes (partiel puis complet) → lecture dans la file ──
    pg.click("#m-grid [data-i='2']"); pg.wait_for_timeout(500)
    check(view() == ["mv-tracks"] and of("deezer.playlist.tracks", playlist_id=102), f"playlist 3 ouverte ({view()})")
    check(texts("#m-ht") == ["Playlist 3"] and texts("#m-hm") == ["12 titres"], "en-tête : titre et nombre de pistes")
    rows = ev("document.querySelectorAll('#m-tlist .m-row').length")
    check(50 <= rows < 120, f"120 pistes : seulement quelques dizaines de lignes créées d'abord ({rows})")
    now = ev("[...document.querySelectorAll('#m-tlist .m-row.now')].map(r => r.dataset.id)")
    check(now == ["5007"], f"piste en cours de la file repérée dans la liste ({now})")
    for _ in range(4):
        ev(scroll_end); pg.wait_for_timeout(250)
    check(ev("document.querySelectorAll('#m-tlist .m-row').length") == 120, "défilement : les 120 pistes finissent par être créées")
    ev("document.getElementById('m-tlist').scrollTop = 0")
    pg.click("#m-playall"); pg.wait_for_timeout(150)
    qp = of("queue.play")
    check(qp and qp[-1]["index"] == 0 and len(qp[-1]["tracks"]) == 120 and qp[-1]["source"] == {"type": "playlist", "id": 102}
          and qp[-1]["tracks"][0] == {"id": 5000, "title": "Piste 0", "artist": "Artiste 0", "cover": COVER, "duration": 180}, "« Tout lire » : queue.play (120 pistes compactes, index 0, source)")
    pg.locator("#m-tlist .m-row").nth(7).click(); pg.wait_for_timeout(150)
    check(of("queue.play")[-1]["index"] == 7, "toucher la 8e piste : queue.play avec l'index 7")

    # ── Tri des pistes (C1) ──
    first = lambda: ev("[...document.querySelectorAll('#m-tlist .m-row')].slice(0, 3).map(r => r.dataset.id)")
    sort_on = lambda: ev("[...document.querySelectorAll('#m-sort .m-sc.on')].map(b => b.dataset.sort)")
    check(ev("!document.getElementById('m-sort').hidden") and sort_on() == ["default"], f"playlist : barre de tri visible, « Défaut » sans dates d'ajout ({sort_on()})")
    check(ev("document.querySelector('#m-sort [data-sort=recent]').disabled"), "« Ajouts récents » grisé sans dates d'ajout")
    pg.click("#m-sort [data-sort=title]"); pg.wait_for_timeout(200)
    check(first() == ["5000", "5001", "5010"] or first() == ["5000", "5001", "5002"], f"tri par titre ({first()})")
    pg.click("#m-sort [data-sort=artist]"); pg.wait_for_timeout(200)
    arts = ev("[...document.querySelectorAll('#m-tlist .m-row .m-rtx em')].slice(0, 30).map(e => e.textContent)")
    check(arts == sorted(arts), f"tri par artiste ({arts[:3]})")
    shown = first()
    pg.click("#m-playall"); pg.wait_for_timeout(150)
    qp = of("queue.play")[-1]
    check([str(t["id"]) for t in qp["tracks"][:3]] == shown and len(qp["tracks"]) == 120, "la lecture suit l'ordre affiché")
    pg.click("#m-sort [data-sort=default]"); pg.wait_for_timeout(200)
    check(first() == ["5000", "5001", "5002"], f"retour à l'ordre par défaut ({first()})")
    pg.screenshot(path=str(OUT / "combine_media_tri.png"))

    # ── Retour, recherche ──
    pg.click("#m-back"); pg.wait_for_timeout(100)
    check(view() == ["mv-home"] and ev("document.getElementById('m-back').hidden"), "Retour : accueil, bouton masqué")
    pg.fill("#m-q", "daft"); pg.wait_for_timeout(700)
    s = of("deezer.search")
    check(s and s[-1] == {"type": "deezer.search", "query": "daft", "filter": "track"}, f"saisie : recherche « daft » après une courte pause ({s[-1:]})")
    check(view() == ["mv-search"] and len(texts("#m-results .m-row")) == 5, "résultats « titres » affichés")
    pg.click("#m-results .m-row >> nth=1"); pg.wait_for_timeout(120)
    d = of("deezer.play", track_id=5901)
    check(d and "queue" not in json.dumps(d[-1]), "toucher un titre trouvé : deezer.play (comme la Samsung : hors file)")
    pg.click("#m-chips [data-f=album]"); pg.wait_for_timeout(500)
    check(of("deezer.search")[-1]["filter"] == "album" and len(texts("#m-results .m-row")) == 3, "filtre Albums : nouvelle recherche, 3 albums")
    pg.click("#m-results .m-row >> nth=0"); pg.wait_for_timeout(400)
    check(view() == ["mv-tracks"] and of("deezer.album.tracks", album_id=80) and texts("#m-hm") == ["Groupe 1"] and len(texts("#m-tlist .m-row")) == 4, "album : pistes affichées, artiste en sous-titre")
    pg.click("#m-playall"); pg.wait_for_timeout(120)
    check(of("queue.play")[-1]["source"] == {"type": "album", "id": 80} and len(of("queue.play")[-1]["tracks"]) == 4, "album : « Tout lire » = queue.play de l'album")
    pg.click("#m-back"); pg.wait_for_timeout(100)
    pg.click("#m-chips [data-f=artist]"); pg.wait_for_timeout(500)
    pg.click("#m-results .m-row >> nth=2"); pg.wait_for_timeout(400)
    check(view() == ["mv-albums"] and of("deezer.artist.albums", artist_id=72) and len(texts("#m-alist .m-row")) == 2, "artiste : ses albums")
    pg.click("#m-alist .m-row >> nth=1"); pg.wait_for_timeout(400)
    check(view() == ["mv-tracks"] and texts("#m-ht") == ["Second album"] and texts("#m-hm") == ["Groupe 2"], "album de l'artiste : pistes, nom de l'artiste")
    pg.click("#m-back"); pg.click("#m-back"); pg.wait_for_timeout(100)
    check(view() == ["mv-search"] and ev("document.querySelector('.m-chip.on').dataset.f") == "artist", "Retour : on retrouve la recherche d'artistes")
    pg.click("#m-chips [data-f=playlist]"); pg.wait_for_timeout(500)
    pg.click("#m-results .m-row >> nth=1"); pg.wait_for_timeout(400)
    check(of("deezer.playlist.tracks", playlist_id=91) and view() == ["mv-tracks"] and texts("#m-ht") == ["Liste 1"], "playlist trouvée : ses pistes")
    # revenir en arrière ne mélange pas les données des vues empilées
    pg.click("#m-back"); pg.wait_for_timeout(100)
    pg.click("#m-chips [data-f=album]"); pg.wait_for_timeout(500)
    pg.click("#m-results .m-row >> nth=2"); pg.wait_for_timeout(400)
    check(texts("#m-ht") == ["Album 2"], "autre album ouvert depuis la même recherche")
    pg.click("#m-back"); pg.wait_for_timeout(100)
    pg.click("#m-x"); pg.wait_for_timeout(200)
    check(view() == ["mv-home"] and ev("document.getElementById('m-q').value") == "", "croix : saisie effacée, retour à l'accueil")
    # pile : accueil → playlist A → (retour) ; puis playlist B → retour : on retrouve bien A / B selon la pile
    pg.click("#m-grid [data-i='0']"); pg.wait_for_timeout(300)
    check(texts("#m-ht") == ["Playlist 1"], "playlist 1 ouverte")
    pg.click("#m-back"); pg.wait_for_timeout(100)
    pg.click("#m-grid [data-i='4']"); pg.wait_for_timeout(300)
    check(texts("#m-ht") == ["Playlist 5"] and of("deezer.playlist.tracks", playlist_id=104), "playlist 5 ouverte : son propre en-tête")
    pg.click("#m-back"); pg.wait_for_timeout(100)

    # ── Lecteur plein écran ──
    pg.click("#m-mopen"); pg.wait_for_timeout(150)
    check(view() == ["mv-player"] and ev("getComputedStyle(document.getElementById('m-mini')).display") == "none", "toucher le mini-lecteur : lecteur plein écran (mini-lecteur masqué)")
    check(ev("document.querySelector('#mv-player .js-title').textContent") == "Route de nuit" and ev("document.querySelector('#mv-player [data-mc=\"shuffle.toggle\"]').classList.contains('on')"), "lecteur : titre, aléatoire actif")
    box = pg.locator("#m-seek .tr").bounding_box()
    pg.mouse.click(box["x"] + box["width"] * 0.5, box["y"] + box["height"] / 2); pg.wait_for_timeout(120)
    sk = of("media.command", command="seek")
    check(sk and abs(sk[-1]["position"] - 100) < 8, f"toucher la barre au milieu : seek ≈ 100 s ({sk[-1:] and sk[-1]['position']})")
    pg.screenshot(path=str(OUT / "combine_player.png"))
    pg.click("#m-back"); pg.wait_for_timeout(100)

    # ── File d'attente (état du serveur) ──
    pg.click("#m-queue-btn"); pg.wait_for_timeout(500)
    check(view() == ["mv-queue"] and of("subscribe", topics=["queue"]), "bouton File : vue de la file, abonnement « queue »")
    count = texts("#m-qcount")[0]
    check(len(texts("#m-qlist .m-row")) == 5 and "5 titres" in count and "en cours : 2" in count, f"file : 5 titres, en cours n° 2 ({count})")
    check(ev("document.querySelectorAll('#m-qlist .m-row.now').length") == 1 and ev("document.querySelector('#m-qlist .m-row.now').dataset.qi") == "1", "piste en cours repérée")
    pg.click("#m-qlist .m-row >> nth=3"); pg.wait_for_timeout(120)
    check(of("queue.jump", index=3), "toucher une ligne : queue.jump 3")
    pg.click("#m-qlist .m-row >> nth=2 >> .m-rm"); pg.wait_for_timeout(120)
    check(of("queue.remove", index=2) and not of("queue.jump", index=2), "croix d'une ligne : queue.remove 2 (sans sauter dessus)")
    pg.screenshot(path=str(OUT / "combine_queue.png"))
    pg.click("#m-qclear"); pg.wait_for_timeout(120)
    check(of("queue.clear"), "Vider : queue.clear")
    pg.click("#m-queue-btn"); pg.wait_for_timeout(200)
    check(view() == ["mv-home"] and of("subscribe", topics=[]), "bouton File de nouveau : retour, désabonnement")

    # ── Volumes ──
    pg.click("#open-vol"); pg.wait_for_timeout(200)
    vols = ev("[...document.querySelectorAll('#o-vol .vol')].map(v => [v.dataset.ch, v.querySelector('.num').textContent, v.classList.contains('absent')])")
    check(vols == [["master", "70", False], ["jeu", "85", False], ["musique", "40", False], ["vocal", "—", True]], f"volumes : Général 70, Jeu 85, Musique 40, Discord absent ({vols})")
    col = pg.locator("#o-vol .vol[data-ch=musique] .col").bounding_box()
    x = col["x"] + col["width"] / 2
    pg.mouse.move(x, col["y"] + col["height"] * 0.6); pg.mouse.down(); pg.mouse.move(x, col["y"] + col["height"] * 0.25, steps=8); pg.mouse.up(); pg.wait_for_timeout(200)
    vs = of("audio.command", command="audio.app.volume.set", name="musique")
    check(vs and abs(vs[-1]["value"] - 0.75) < 0.03 and len(vs) < 12, f"glisser Musique : ≈ 0,75, envois limités ({len(vs)})")
    pg.locator("#o-vol .vol[data-ch=jeu] [data-mute]").click(); pg.wait_for_timeout(200)
    check(of("audio.command", command="audio.app.mute.set", name="jeu", muted=True) and ev("document.querySelector('#o-vol .vol[data-ch=jeu]').classList.contains('muted')"), "muet Jeu envoyé et affiché")
    pg.screenshot(path=str(OUT / "combine_volume.png"))
    pg.locator("#o-vol [data-close]").click(); pg.wait_for_timeout(150)

    # ── Clavier à l'écran : le mini-lecteur laisse la place ; rien ne dépasse ──
    pg.focus("#m-q"); pg.wait_for_timeout(150)
    check(ev("getComputedStyle(document.getElementById('m-mini')).display") == "none", "champ de recherche actif (clavier) : mini-lecteur masqué")
    pg.evaluate("document.getElementById('m-q').blur()"); pg.wait_for_timeout(100)
    box = ev("(() => { const t = document.getElementById('nav').getBoundingClientRect(), m = document.getElementById('m-mini').getBoundingClientRect(); return [Math.round(t.bottom), innerHeight, Math.round(m.bottom), Math.round(t.top)]; })()")
    check(box[0] <= box[1] and box[2] <= box[3], f"rien ne dépasse : barre ({box[0]} ≤ {box[1]}), mini-lecteur au-dessus de la barre ({box[2]} ≤ {box[3]})")
    check(not [m for m in sent if str(m.get("type", "")).startswith("scene.")], "aucun message scene.* envoyé")
    pg.reload(); pg.wait_for_timeout(1500)
    pg.click("#m-grid [data-i='1']"); pg.wait_for_timeout(500)
    check(ev("[...document.querySelectorAll('#m-sort .m-sc.on')].map(b => b.dataset.sort)") == ["recent"], "playlist avec dates d'ajout : « Ajouts récents » par défaut (comme la Samsung)")
    ids = ev("[...document.querySelectorAll('#m-tlist .m-row')].map(r => r.dataset.id)")
    check(ids == ["5005", "5004", "5003", "5002", "5001", "5000"], f"les plus récents d'abord ({ids})")
    browser.close()

check(not errors, f"aucune erreur JS ({errors})")
finish()
