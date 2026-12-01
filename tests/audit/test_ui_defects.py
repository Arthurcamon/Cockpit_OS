"""AUDIT — défauts fonctionnels de l'interface confirmés en phase 2 (FUN-02, 03, 06, 07, 08, 09, 10), en émulation tablette.
Chaque défaut est un `xfail` référencé ; les comportements voisins qui fonctionnent sont des `check` (témoins).
Aucune action réelle : requêtes d'actions PC interceptées, messages dangereux bloqués (voir _browser.py).
"""
import datetime
import json
import urllib.request
from urllib.parse import urlparse

import _browser as B
import _hermetic as H
from _hermetic import check, note, xfail
from playwright.sync_api import sync_playwright

H.use_sandbox()
H.start_server()
TOP = "(() => { const e = document.elementFromPoint(960, 640); const v = e && e.closest('.deezer-view'); return v ? v.id : (e ? e.tagName + '#' + e.id : null); })()"


def wait_top(page, view_id, timeout=6000):
    """Attend (au plus `timeout` ms) que la vue Deezer voulue soit au premier plan : évite les attentes fixes, instables."""
    try:
        page.wait_for_function("(id) => { const e = document.elementFromPoint(960, 640); const v = e && e.closest('.deezer-view'); return !!v && v.id === id; }", arg=view_id, timeout=timeout)
    except Exception:
        pass


def route_json(page, path, body, status=200):
    page.route(lambda u: urlparse(u).path == path, lambda r: r.fulfill(status=status, content_type="application/json", body=json.dumps(body)))


def post_frame(**over):
    f = {"timestamp": datetime.datetime.now().isoformat(), "game": "LMU", "gear": "4", "rpm": 7000, "maxRpm": 8500, "speedKmh": 200,
         "session": {"sector1Seconds": 28.412, "sector2Seconds": 31.077, "currentSectorIndex": 3, "lap": 2, "position": 3}}
    f.update(over)
    r = urllib.request.Request(H.BASE + "/telemetry/ingest", data=json.dumps(f).encode(), headers={"Content-Type": "application/json"}, method="POST")
    urllib.request.urlopen(r, timeout=5).read()


with sync_playwright() as p:
    browser, ctx, page = B.new_page(p)
    B.open_app(page)

    print("\n— FUN-07 : commandes du panneau musique quand rien ne joue")
    page.click("#header-notch")
    page.wait_for_timeout(600)
    eff = page.evaluate("""() => ['notchmenu-shuffle','notchmenu-prev','notchmenu-play','notchmenu-next','notchmenu-repeat'].map(i => { let e = document.getElementById(i), o = 1; for (; e; e = e.parentElement) o *= parseFloat(getComputedStyle(e).opacity); return o; })""")
    # FUN-07 INFIRMÉ en phase 4 : le conteneur de transport est atténué (opacité 0,4, style.css:595-603) ; le premier test mesurait chaque bouton sans tenir compte de l'opacité de ses ancêtres.
    check(all(o < 0.9 for o in eff), f"FUN-07 (retiré) : sans lecture, les 5 commandes sont visiblement atténuées (opacité effective {[round(o, 2) for o in eff]})")
    page.click("#notch-menu-close")
    page.wait_for_timeout(500)

    print("\n— FUN-03 : macros en cas d'erreur serveur")
    page.route(lambda u: urlparse(u).path == "/shortcuts/scenes", lambda r: r.fulfill(status=500, body="x"))
    page.evaluate("ShortcutsController.fetchScenes()")
    page.wait_for_timeout(700)
    fallback = [t.inner_text().strip() for t in page.query_selector_all("#shortcuts-scenes-list .rc-macro-tile")]
    check(fallback == [], f"aucune macro inventée ne doit être affichée quand le serveur échoue ; affichées : {fallback}")
    check("Réessayer" in page.inner_text("#shortcuts-scenes-list"), "FUN-03 : l'erreur de chargement des macros propose « Réessayer »")
    page.unroute_all()
    route_json(page, "/shortcuts/scenes", [{"id": "m1", "name": "Réelle", "icon_path": None, "order": 0, "steps": []}])
    page.evaluate("ShortcutsController.fetchScenes()")
    page.wait_for_timeout(600)
    check([t.inner_text().strip() for t in page.query_selector_all("#shortcuts-scenes-list .rc-macro-tile")] == ["Réelle"], "témoin : une macro réelle de la configuration est bien affichée")
    page.unroute_all()

    print("\n— FUN-06 : tap sur un jeu après un balayage tactile")
    GAMES = [{"id": f"g{i}", "name": f"Jeu {i}", "type": "game", "command": "x", "cover_path": None, "icon_path": None, "order": i} for i in range(1, 8)]
    route_json(page, "/shortcuts/apps", GAMES)
    page.evaluate("ShortcutsController.fetchGames()")
    page.wait_for_timeout(800)
    box = page.query_selector("#shortcuts-games-grid").bounding_box()
    y = box["y"] + box["height"] / 2
    gb = page.query_selector("#shortcuts-games-grid .rc-game-card").bounding_box()
    B.INTERCEPTED.clear()
    page.touchscreen.tap(gb["x"] + gb["width"] / 2, gb["y"] + gb["height"] / 2)
    page.wait_for_timeout(500)
    check(("POST", "/shortcuts/launch/g1") in B.INTERCEPTED, "témoin : un tap sans balayage préalable lance le jeu (requête interceptée)")
    page.evaluate("ShortcutsController.fetchGames()")
    page.wait_for_timeout(600)
    B.swipe(ctx, page, box["x"] + box["width"] - 100, box["x"] + 100, y)
    first = page.inner_text("#shortcuts-games-grid .rc-game-card .name").strip()
    check(first != "Jeu 1", f"témoin : le balayage change de page (premier jeu : {first})")
    B.INTERCEPTED.clear()
    page.evaluate("document.querySelector('#shortcuts-games-grid .rc-game-card').click()")
    page.wait_for_timeout(500)
    launched = [r for r in B.INTERCEPTED if "/launch/" in r[1]]
    check(len(launched) == 1, f"FUN-06 : le premier clic reçu après un balayage (plus de 350 ms plus tard) lance le jeu : requêtes émises {launched} (avant correction : le drapeau « consommer le prochain clic » restait levé et avalait ce clic)")
    gb = page.query_selector("#shortcuts-games-grid .rc-game-card").bounding_box()
    B.INTERCEPTED.clear()
    page.touchscreen.tap(gb["x"] + gb["width"] / 2, gb["y"] + gb["height"] / 2)
    page.wait_for_timeout(700)
    note(f"observation (évènements tactiles synthétiques CDP, à valider sur tablette P-C1) : tap tactile juste après le balayage → requêtes {[r for r in B.INTERCEPTED if '/launch/' in r[1]]} ; Chrome ne génère parfois aucun clic pour le tap qui suit un balayage CDP (touchend sur un nœud remplacé)")
    page.unroute_all()

    print("\n— FUN-02 : album ouvert depuis la page d'un artiste (données simulées)")
    B.goto_tab(page, "deezer", 1500)
    page.evaluate("Deezer.openArtist(10, 'Artiste test', '')")
    page.wait_for_timeout(300)
    page.evaluate("handleMessage({type: 'deezer.artist.albums.results', artist_id: 10, albums: [{id: 20, title: 'Album test', cover_medium: '', release_date: '2020-01-01'}]})")
    wait_top(page, "view-albums")
    page.wait_for_selector("#dz-albums-grid .card .card__title", timeout=6000)
    check(page.evaluate(TOP) == "view-albums", f"témoin : la page de l'artiste est au premier plan ({page.evaluate(TOP)})")
    page.click("#dz-albums-grid .card .card__title")
    page.wait_for_timeout(500)
    # Le message n'est pris en compte que si l'album est déjà « ouvert » : un clic lent le ferait ignorer (album périmé). On le renvoie donc jusqu'à ce que la liste apparaisse.
    for _ in range(15):
        page.evaluate("handleMessage({type: 'deezer.album.tracks.results', album_id: 20, tracks: [{id: 1, title: 'Morceau test', artist: {name: 'Artiste test'}, duration: 100}]})")
        page.wait_for_timeout(400)
        if page.evaluate("document.querySelectorAll('#dz-tracks-list .track-item').length") == 1:
            break
    wait_top(page, "view-tracks")
    check(page.evaluate("document.querySelectorAll('#dz-tracks-list .track-item').length") == 1, "témoin : les morceaux de l'album sont bien chargés dans le DOM")
    check(page.evaluate(TOP) == "view-tracks", f"la liste des morceaux de l'album devrait être AU PREMIER PLAN ; élément visible au centre : {page.evaluate(TOP)}")
    page.evaluate("document.getElementById('dz-back-btn-tracks').click()")
    page.wait_for_timeout(500)
    page.evaluate("document.getElementById('dz-back-btn-albums') && document.getElementById('dz-back-btn-albums').click()")
    page.wait_for_timeout(500)
    page.evaluate("Deezer.openAlbum(30, 'Album direct', '', 'Artiste')")
    page.wait_for_timeout(300)
    page.evaluate("handleMessage({type: 'deezer.album.tracks.results', album_id: 30, tracks: [{id: 2, title: 'Titre direct', artist: {name: 'A'}, duration: 50}]})")
    wait_top(page, "view-tracks")
    check(page.evaluate(TOP) == "view-tracks", "témoin : un album ouvert directement (recherche) affiche bien sa liste au premier plan")

    page.evaluate("document.getElementById('dz-back-btn-tracks').click()")      # la feuille plein écran recouvre le rail : on la ferme avant de changer d'onglet
    page.wait_for_timeout(600)
    print("\n— FUN-09 : onglet Fanatec")
    B.goto_tab(page, "fanatec", 6000)
    hdr = page.inner_text("#ws-status").strip()
    mirror = page.evaluate("[...document.querySelectorAll('#tab-fanatec [data-ws-status-mirror]')].map(e => e.textContent.trim())")
    check("Connect" in hdr and all(m.startswith("Connect") for m in mirror), f"le badge de l'onglet devrait refléter l'état réel ; en-tête « {hdr} », carte {mirror}")
    txt = page.inner_text("#tab-fanatec")
    check("Non implémenté" not in txt and "Endurance" in txt, "le texte de l'onglet affirme « Non implémenté volontairement » alors que l'intégration existe (Endurance > Fanatec)")

    print("\n— FUN-10 : échec de fermeture d'une application")
    B.goto_tab(page, "setup", 3500)
    SEL = "[...document.querySelectorAll('.toast, .app-toast')].filter(t => getComputedStyle(t).opacity !== '0' && t.textContent.trim()).map(t => t.textContent.trim())"
    page.evaluate("UI.showToast('toast témoin', 'error')")
    page.wait_for_timeout(500)
    check("toast témoin" in page.evaluate(SEL), "témoin : le sélecteur de toasts voit bien un toast d'erreur affiché par l'application")
    page.wait_for_timeout(3500)
    page.route(lambda u: urlparse(u).path.startswith("/setup/apps/close/"), lambda r: r.fulfill(status=403, content_type="application/json", body=json.dumps({"detail": "Accès refusé pour fermer le processus"})))
    page.click("#app-grid .app-card .close-badge")
    page.wait_for_timeout(400)
    page.click("#setup-modal-confirm-btn")
    page.wait_for_timeout(900)
    toasts = page.evaluate(SEL)
    check(len(toasts) >= 1 and any("refusé" in x or "Accès" in x or "fermer" in x for x in toasts), f"une réponse 403 du serveur devrait afficher une erreur à l'utilisateur ; messages visibles : {toasts}")
    page.unroute_all()

    print("\n— FUN-08 : fonctions Endurance de la spec")
    B.goto_tab(page, "automobile")
    page.click('#tab-automobile [data-launch="endurance"]')
    page.wait_for_timeout(1500)
    for _ in range(6):
        post_frame()
        page.wait_for_timeout(80)
    s1 = page.inner_text("#en-sector-1").strip()
    xfail("FUN-08", "28" in s1, f"les temps de secteur devraient être affichés (S1 = 28,412 s envoyé) ; « {s1} »")
    page.click('.en-tab[data-page="boutons"]')
    page.wait_for_timeout(500)
    inactive = page.evaluate("[...document.querySelectorAll('.en-page--boutons .en-bb')].filter(b => b.getAttribute('aria-disabled') === 'true').map(b => b.id)")
    xfail("FUN-08", inactive == [], f"{len(inactive)} boutons du button box sont inactifs (aria-disabled) : {inactive}")
    check(page.evaluate("!document.getElementById('en-bb-esc').hasAttribute('aria-disabled') && !document.getElementById('en-bb-quit').hasAttribute('aria-disabled')"), "témoin : Échap et Quitter sont actifs")
    page.click('.en-tab[data-page="course"]')
    page.wait_for_timeout(500)
    plus_minus = page.evaluate("[...document.querySelectorAll('.en-settings button')].length")
    xfail("FUN-08", plus_minus >= 8, f"les réglages électroniques devraient être modifiables (boutons + / −) ; {plus_minus} bouton(s) dans le panneau")
    B.clear_sent(page)
    page.evaluate("document.getElementById('en-led-lights').click()")
    page.wait_for_timeout(300)
    xfail("FUN-08", len(B.sent(page)) > 0, "un appui sur le voyant des phares devrait envoyer une commande (spec : « activation au toucher »)")
    check(B.sent(page, "game.action") == [], "garde-fou : aucune commande de jeu n'a été émise par ces appuis")
    print("\n— FUN-04 (interface) : audio et Bluetooth « indisponibles » sans valeurs inventées")
    txt = lambda sel: page.evaluate("(s) => { const e = document.querySelector(s); return e ? e.textContent : null; }", sel)
    page.evaluate("UI.updateAudioApps({type: 'audio.state', source: 'unavailable', unavailable: true, applications: [], error: \"Contrôle audio indisponible : le module pycaw n'est pas installé sur le PC\"})")
    audio_txt = txt("#audio-apps-list") or ""
    check("pycaw" in audio_txt and "Aucune application audio active" not in audio_txt, f"FUN-04 : le mixeur affiche l'indisponibilité et sa cause (« {audio_txt.strip()[:80]} »)")
    page.evaluate("UI.updateSetupBluetooth({bluetooth: {enabled: false, unavailable: true, devices: [], reason: 'Module winsdk non installé : état du Bluetooth inconnu'}})")
    card_txt = txt("#net-card-bluetooth") or ""
    check("Indisponible" in card_txt and "Désactivé" not in card_txt and not page.evaluate("document.getElementById('net-card-bluetooth').classList.contains('on')"),
          f"FUN-04 : la carte Bluetooth affiche « Indisponible » (ni « Désactivé » ni « Activé » inventé) : « {' '.join(card_txt.split())} »")
    check("winsdk" in (txt("#net-list-bluetooth") or ""), "FUN-04 : la liste Bluetooth explique la cause (winsdk absent)")
    page.evaluate("UI.updateSetupBluetooth({bluetooth: {enabled: true, devices: [{id: 'BTHENUM\\DEV_1', name: 'Casque réel', connected: true}]}})")
    check("1 appareil" in (txt("#net-card-bluetooth") or "") and "Casque réel" in (txt("#net-list-bluetooth") or ""), "témoin : un état Bluetooth réel s'affiche normalement après l'état « indisponible »")
    page.evaluate("UI.updateAudioApps({type: 'audio.state', source: 'windows', master_volume: 0.5, muted: false, applications: [{name: 'Deezer', pid: 7, volume: 0.4, muted: false, channel: 'musique'}]})")
    check("Deezer" in (txt("#audio-apps-list") or ""), "témoin : un état audio réel reconstruit le mixeur après l'état « indisponible »")
    note("erreurs JS de la page : " + str(page._errs or "aucune"))
    page.close(); ctx.close(); browser.close()

H.stop_server()
H.finish()
