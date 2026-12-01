"""Vérifie la navigation Deezer de la maquette : accueil → résultats → détail → lecteur plein écran.

Données Deezer simulées (aucune requête réelle, rien n'est lancé sur le PC). Captures dans shots/dz-*.png.
Lancer : PYTHONUTF8=1 python docs/nothing/outils/verif_deezer.py
"""
from _base import check, finish, json, session

PL = [{"id": 1, "title": "Les Nocturnes", "nb_tracks": 12, "picture_medium": ""}]
TRACKS = [{"id": 100 + i, "title": f"Titre {i}", "artist": {"name": "Mara Voss"}, "album": {"title": "Halo"}, "duration": 200 + i}
          for i in range(1, 13)]


MEDIA = {"type": "media.state", "status": "playing", "title": "Titre 1", "artist": "Mara Voss", "album": "Halo",
         "position": 42, "duration": 200, "player": "deezer", "repeat": "none", "shuffle": False}


def vis(page, sel):
    return page.evaluate("s => { const e = document.querySelector(s); return !!e && getComputedStyle(e).display !== 'none' && e.offsetParent !== null; }", sel)


def crumb(page):
    return page.evaluate("document.getElementById('header-crumb').textContent.trim()")


def back_visible(page):
    return page.evaluate("(() => { const b = document.getElementById('header-back'); return !!b && !b.hidden && getComputedStyle(b).display !== 'none'; })()")


for light in (False, True):
    label = "clair" if light else "sombre"
    with session(theme_light=light) as s:
        p = s.page
        print(f"--- thème {label} ---")
        s.goto_tab("deezer")
        s.msg({"type": "deezer.playlists.results", "playlists": PL})
        check(not back_visible(p) and crumb(p) == "Deezer", "accueil : pas de bouton retour, titre « Deezer »")
        check(vis(p, ".deezer-search-panel-modern") and vis(p, "#view-playlists"), "accueil : recherche et playlists visibles")
        s.shot(f"dz-{label}-1-accueil")

        # --- Résultats (titres) ---
        p.evaluate("State.lastSearch = {query: 'nocturne', filter: 'track'}; showView('search')")
        s.msg({"type": "deezer.search.results", "query": "nocturne", "filter": "track", "results": TRACKS})
        check(back_visible(p) and crumb(p) == "Résultats", "résultats : retour visible, titre « Résultats »")
        check(vis(p, ".deezer-search-panel-modern"), "résultats : recherche et filtres restent visibles")
        cols = p.evaluate("getComputedStyle(document.getElementById('dz-search-results')).gridTemplateColumns.split(' ').length")
        check(cols == 2, f"résultats « titres » sur 2 colonnes ({cols})")
        s.shot(f"dz-{label}-2-resultats-titres")

        # --- Résultats (albums) : grille de pochettes ---
        p.evaluate("State.lastSearch = {query: 'nocturne', filter: 'album'}")
        s.msg({"type": "deezer.search.results", "query": "nocturne", "filter": "album",
               "results": [{"id": i, "title": f"Album {i}", "artist": {"name": "Mara Voss"}, "cover_small": "", "cover_medium": ""} for i in range(1, 9)]})
        img = p.evaluate("(() => { const e = document.querySelector('#dz-search-results .result-item__img'); const r = e.getBoundingClientRect(); return [Math.round(r.width), Math.round(r.height)]; })()")
        check(img == [230, 230], f"résultats « albums » : pochettes 230×230 ({img})")
        s.shot(f"dz-{label}-3-resultats-albums")

        # --- Détail d'une playlist ---
        p.evaluate("window.send = function() {}")  # aucune requête vers le serveur : les réponses sont simulées
        p.evaluate("Deezer.openPlaylist(1, 'Les Nocturnes', '', '12 pistes')")
        p.wait_for_timeout(600)
        s.msg({"type": "deezer.playlist.tracks.results", "playlist_id": 1, "is_partial": False, "tracks": TRACKS})
        p.wait_for_timeout(500)
        check(back_visible(p) and crumb(p) == "Playlist", "détail : retour visible, titre « Playlist »")
        check(not vis(p, ".deezer-search-panel-modern"), "détail : recherche et filtres masqués")
        cov = p.evaluate("(() => { const r = document.querySelector('#view-tracks .playlist-hero__img-wrapper').getBoundingClientRect(); return [Math.round(r.width), Math.round(r.height)]; })()")
        check(cov == [480, 480], f"détail : pochette 480×480 ({cov})")
        pos = p.evaluate("(() => { const a = document.querySelector('#view-tracks .playlist-hero-modern').getBoundingClientRect(); const b = document.getElementById('dz-tracks-list').getBoundingClientRect(); return a.right <= b.left + 1; })()")
        check(pos, "détail : pochette à gauche, liste de titres à droite")
        position = p.evaluate("getComputedStyle(document.getElementById('view-tracks')).position")
        check(position != "fixed", f"détail : page pleine, plus de feuille coulissante (position {position})")
        check(not vis(p, "#dz-navigation-bar") and not vis(p, "#dz-sheet-overlay"), "détail : plus de fil d'Ariane ni de voile")
        check(not vis(p, "#view-search") and not vis(p, "#view-playlists"), "détail : les autres vues sont effacées")
        n = p.evaluate("document.querySelectorAll('#dz-tracks-list .track-item').length")
        check(n == 12, f"détail : 12 titres listés ({n})")
        s.shot(f"dz-{label}-4-detail")

        # --- Lecteur plein écran, via « Lecture » ---
        s.msg(MEDIA)
        p.evaluate("document.getElementById('dz-play-all').click()")
        p.wait_for_timeout(300)
        s.msg(MEDIA)  # le vrai serveur peut pousser son propre état entre-temps
        check(crumb(p) == "Lecture" and back_visible(p), "lecteur : titre « Lecture », retour visible")
        check(vis(p, "#view-player") and not vis(p, "#view-tracks"), "lecteur : vue plein écran affichée")
        # injection et lecture dans le même appel : le vrai serveur pousse son propre état à intervalles
        got = p.evaluate("(m) => { handleMessage(m); return [document.getElementById('dzp-title').textContent, document.getElementById('dzp-pos').textContent, document.getElementById('dzp-dur').textContent]; }", MEDIA)
        check(got[0] == "Titre 1", f"lecteur : titre du morceau en cours ({got[0]})")
        check(got[1] == "0:42" and got[2] == "3:20", f"lecteur : position 0:42 / durée 3:20 affichées ({got[1]} / {got[2]})")
        check(len(p.evaluate("[...document.querySelectorAll('#dzp-queue .dz-player__q-item')]")) >= 1, "lecteur : « À suivre » affiche les titres suivants")
        check(not vis(p, "#view-search"), "lecteur : les résultats de recherche ne restent pas derrière")
        sizes = p.evaluate("['dzp-prev','dzp-play','dzp-next','dzp-shuffle','dzp-repeat'].map(i => { const r = document.getElementById(i).getBoundingClientRect(); return Math.min(r.width, r.height); })")
        check(all(v >= 76 for v in sizes), f"lecteur : boutons ≥ 76 px ({[round(v) for v in sizes]})")
        s.shot(f"dz-{label}-5-lecteur")

        # --- Retours successifs ---
        p.click("#header-back")
        p.wait_for_timeout(300)
        check(crumb(p) == "Playlist", "retour depuis le lecteur : on revient au détail")
        p.click("#header-back")
        p.wait_for_timeout(300)
        check(crumb(p) == "Résultats" or crumb(p) == "Deezer", f"retour depuis le détail : résultats / accueil ({crumb(p)})")
        # --- Quitter l'onglet : le titre redevient celui de l'onglet, plus de retour ---
        s.goto_tab("setup")
        check(not back_visible(p) and crumb(p) == "Setup", "autre onglet : bouton retour masqué, titre « Setup »")
        s.goto_tab("deezer")

        # --- Lecteur depuis la pochette du menu de la notch ---
        s.goto_tab("shortcuts")
        p.click("#header-notch")
        p.wait_for_timeout(500)
        p.click("#notchmenu-cover-box")
        p.wait_for_timeout(900)
        check(crumb(p) == "Lecture" and vis(p, "#view-player"), "pochette de la notch : ouvre le lecteur dans l'onglet Deezer")
        # sans erreur ni action sur le PC
        check(not s.errors, f"aucune erreur JS ({s.errors[:2]})")
        check(not s.blocked, f"aucune action PC déclenchée ({s.blocked})")

finish()
