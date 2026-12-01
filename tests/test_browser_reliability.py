"""Navigateur : état du jeu dans le notch, réponses Deezer tardives, mode hors ligne.

Ce test coupe puis relance le serveur de test : run_all.py le lance en dernier.
"""
import json
import time

from playwright.sync_api import sync_playwright

from _common import BASE, OUT, TOKEN, check, finish, kill_server, start_server, wait_until_up

errors = []
with sync_playwright() as p:
    browser = p.chromium.launch(channel="msedge", headless=True)
    page = browser.new_page(viewport={"width": 1920, "height": 1200})
    page.on("pageerror", lambda e: errors.append(str(e)))
    launch_status = {"code": 200}
    # Les lancements sont simulés : aucun jeu n'est réellement démarré.
    close_calls = []
    # Phase 8 : la fermeture du jeu est simulée aussi (aucun jeu réel n'est fermé).
    page.route("**/shortcuts/game/close", lambda route: (close_calls.append(route.request.method), route.fulfill(
        status=200, content_type="application/json", body=json.dumps({"status": "ok", "message": "Fermeture simulée"}))))
    page.route("**/shortcuts/launch/**", lambda route: route.fulfill(
        status=launch_status["code"], content_type="application/json", body=json.dumps({"message": "lancement simulé"})))

    page.goto(f"{BASE}/?token={TOKEN}")
    page.wait_for_selector("#tab-shortcuts .rc-game-card", timeout=10000)
    page.wait_for_timeout(1500)

    def notch():
        return page.evaluate("[document.getElementById('notch-game').getAttribute('data-state'), document.querySelector('#notch-game .notch__title').textContent.trim()]")

    def game_state(game):
        page.evaluate(f"ShortcutsController.applyGameState({json.dumps(game)})")
        page.wait_for_timeout(200)

    LMU = {"id": "le_mans_ultimate", "name": "Le Mans Ultimate"}
    CITIES = {"id": "cities_skylines_ii", "name": "Cities Skylines II"}

    # --- Jeu réellement détecté ---
    check(notch()[0] == "idle", f"au démarrage, aucun jeu détecté → notch idle ({notch()})")
    game_state(LMU)
    check(notch() == ["running", "Le Mans Ultimate"], f"game.state running → notch 'en cours' ({notch()})")
    check(page.evaluate("document.getElementById('game-card-le_mans_ultimate').classList.contains('is-running')"), "vignette Jeux marquée en cours")
    game_state(None)
    check(notch()[0] == "idle" and not page.evaluate("State.steamRunning"), "jeu fermé sur le PC → notch idle")

    page.evaluate("ShortcutsController.launchGame('cities_skylines_ii', 'Cities Skylines II')")
    page.wait_for_timeout(300)
    check(notch() == ["launching", "Cities Skylines II"], f"lancement → 'lancement en cours' ({notch()})")
    game_state(None)
    check(notch()[0] == "launching", "toujours en lancement tant que le jeu n'est pas détecté")
    game_state(LMU)
    check(notch()[0] == "launching", "un AUTRE jeu détecté ne masque pas le lancement en cours")
    game_state(CITIES)
    check(notch() == ["running", "Cities Skylines II"], "jeu lancé détecté → 'en cours'")
    game_state(None)

    launch_status["code"] = 500
    page.evaluate("ShortcutsController.launchGame('cities_skylines_ii', 'Cities Skylines II')")
    page.wait_for_timeout(800)
    check(notch()[0] == "idle", f"échec du lancement → retour idle ({notch()})")

    game_state(LMU)
    page.evaluate("document.getElementById('notchmenu-quit-btn').click()")
    page.wait_for_timeout(400)
    check(page.evaluate("document.getElementById('ox-confirm-modal').classList.contains('is-open')"), "« Fermer le jeu » demande une confirmation")
    check(close_calls == [], "rien n'est envoyé avant la confirmation")
    page.click('#ox-confirm-btn')
    page.wait_for_timeout(400)
    check(close_calls == ["POST"], f"confirmation → POST /shortcuts/game/close ({close_calls})")
    check(notch()[0] == "running", "l'indicateur reste sur l'état réel")
    game_state(None)

    # --- Réponses Deezer tardives ---
    page.click('.tab-nav__btn[data-tab="deezer"]')
    page.wait_for_selector("#dz-tracks-list", state="attached", timeout=10000)
    tracks_text = "document.getElementById('dz-tracks-list').textContent"
    page.evaluate("""() => {
        State.currentView = 'tracks';
        State.tracksContext = { albumId: 222 };
        handleMessage({type: 'deezer.album.tracks.results', album_id: 111, tracks: [{id: 9001, title: 'ZZ-ALBUM-PERIME', artist: {name: 'x'}, duration: 1}]});
    }""")
    page.wait_for_timeout(300)
    check("ZZ-ALBUM-PERIME" not in page.evaluate(tracks_text), "album périmé ignoré")
    page.evaluate("handleMessage({type: 'deezer.album.tracks.results', album_id: 222, tracks: [{id: 9002, title: 'ZZ-ALBUM-BON', artist: {name: 'x'}, duration: 1}]})")
    page.wait_for_timeout(500)
    check("ZZ-ALBUM-BON" in page.evaluate(tracks_text), "album courant affiché")
    page.evaluate("handleMessage({type: 'deezer.playlist.tracks.results', playlist_id: 333, is_partial: false, tracks: [{id: 9003, title: 'ZZ-PLAYLIST-PERIMEE', artist: {name: 'x'}, duration: 1}]})")
    page.wait_for_timeout(300)
    check("ZZ-PLAYLIST-PERIMEE" not in page.evaluate(tracks_text), "playlist tardive ne remplace pas l'album ouvert")
    page.evaluate("""() => { State.lastSearch = {query: 'nouvelle', filter: 'track'};
        handleMessage({type: 'deezer.search.results', query: 'ancienne', filter: 'track', results: [{id: 1, title: 'ZZ-RECHERCHE-PERIMEE', type: 'track', artist: {name: 'x'}}]}); }""")
    page.wait_for_timeout(300)
    check("ZZ-RECHERCHE-PERIMEE" not in page.evaluate("document.body.textContent"), "résultat de recherche périmé ignoré")
    page.click('.tab-nav__btn[data-tab="shortcuts"]')
    page.wait_for_timeout(500)

    # --- Hors ligne & reconnexion ---
    kill_server()
    page.wait_for_timeout(1000)
    check(not page.evaluate("document.body.classList.contains('is-offline')"), "micro-coupure (<2,5s) : pas de bandeau")
    page.wait_for_timeout(3000)
    check(page.evaluate("document.body.classList.contains('is-offline')"), "coupure prolongée : mode hors ligne")
    check(page.evaluate("getComputedStyle(document.querySelector('.offline-banner')).display") == "flex", "bandeau « PC injoignable » visible")
    pe = page.evaluate("getComputedStyle(document.getElementById('tab-shortcuts')).pointerEvents")
    op = page.evaluate("getComputedStyle(document.getElementById('tab-shortcuts')).opacity")
    check(pe == "none" and float(op) < 0.5, f"contenu atténué et non cliquable (opacity {op}, pointer-events {pe})")
    check(page.evaluate("getComputedStyle(document.querySelector('.tab-nav')).pointerEvents") != "none", "rail de navigation toujours utilisable")
    page.click('.tab-nav__btn[data-tab="deezer"]')
    page.wait_for_timeout(500)
    nav = page.evaluate("[document.querySelector('.tab-nav__btn[aria-current=page]').dataset.tab, document.getElementById('tab-deezer').classList.contains('tab-panel--active')]")
    check(nav == ["deezer", True], f"hors ligne : changement d'onglet possible depuis le bandeau ({nav})")
    page.click('.tab-nav__btn[data-tab="shortcuts"]')
    page.wait_for_timeout(500)
    page.screenshot(path=str(OUT / "offline.png"))

    page.evaluate("State.reconnectCount = 50; scheduleReconnect()")
    status = page.evaluate("document.getElementById('ws-status').textContent")
    check("impossible" not in status.lower() and "Reconnexion dans" in status, f"jamais d'abandon après 50 échecs ({status.strip()})")

    start_server()
    wait_until_up()
    t0 = time.time()
    page.click(".offline-banner__retry")
    page.wait_for_function("!document.body.classList.contains('is-offline')", timeout=10000)
    check(True, f"« Réessayer » → reconnecté en {time.time() - t0:.1f}s")
    check("Connecté" in page.evaluate("document.getElementById('ws-status').textContent"), "statut « Connecté au PC »")
    page.wait_for_timeout(800)
    check(page.evaluate("document.getElementById('notch-game').getAttribute('data-state')") == "idle", "état du jeu redemandé à la reconnexion")

    # Réveil de l'écran pendant une coupure → reconnexion immédiate
    kill_server()
    page.wait_for_timeout(3500)
    start_server()
    wait_until_up()
    page.evaluate("State.reconnectCount = 50; scheduleReconnect()")  # prochain essai automatique dans ~30s
    t0 = time.time()
    page.evaluate("document.dispatchEvent(new Event('visibilitychange'))")
    page.wait_for_function("!document.body.classList.contains('is-offline')", timeout=10000)
    check(time.time() - t0 < 5, f"écran rallumé → reconnexion immédiate ({time.time() - t0:.1f}s au lieu de ~30s)")
    page.evaluate("connectWS(); connectWS();")
    page.wait_for_timeout(1500)
    browser.close()

check(not errors, f"aucune exception JS {errors[:3]}")
finish()
