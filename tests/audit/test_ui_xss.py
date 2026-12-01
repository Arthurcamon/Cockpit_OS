"""AUDIT — XSS frontend (phase 3, test n°8) : charges hostiles injectées dans Deezer, noms de fenêtres, sessions audio, SSID,
appareils Bluetooth, télémétrie, média, et dans la configuration des tuiles Raccourcis. Un script qui s'exécute incrémente
`window.__pwn`. Navigateur : Edge émulé (voir _browser.py) ; aucune action réelle possible.
"""
import json
import re
from urllib.parse import urlparse

import _browser as B
import _hermetic as H
from _hermetic import check, note, xfail
from playwright.sync_api import sync_playwright

H.use_sandbox()
H.start_server()

INC = "window.__pwn=(window.__pwn||0)+1"
IMG = f"<img src=x onerror={INC}>"
ATTR = f'" onerror="{INC}" x="'
SQ = f"');{INC};//"
BS = f"\\');{INC};//"
ENT = f"&#39;);{INC};//"
SVG = f"<svg onload={INC}>"
SCRIPT = f"<script>{INC}</script>"
PAYLOADS = [IMG, ATTR, SQ, BS, SVG, SCRIPT, '"><' + IMG[1:]]

with sync_playwright() as p:
    browser, ctx, page = B.new_page(p)
    FZ_TABLE = [
        {"key": '"><img src=x onerror=' + INC + '>', "abbr": IMG, "name": IMG, "group": IMG, "kind": "toggle", "options": [IMG, ATTR]},
        {"key": "k2", "abbr": ATTR, "name": SVG, "group": SVG, "kind": "step", "min": 0, "max": 10, "unit": ""},
    ]

    def fz_mock(ws):                                          # faux serveur Fanatec : jamais le vrai module, jamais de HID
        ws.send(json.dumps({"type": "fanatec.state", "base": {"status": "absent", "name": "Podium"}, "table": FZ_TABLE, "values": None, "candidates": []}))
    page.route_web_socket(re.compile(r".*/ws/fanatec.*"), fz_mock)
    B.open_app(page)
    B.goto_tab(page, "deezer", 1500)
    B.goto_tab(page, "setup", 2500)

    print("\n— Sinks alimentés par le serveur / des tiers (doivent tous être inertes)")
    for i, pay in enumerate(PAYLOADS):
        page.evaluate("""(pay) => {
            State.allPlaylists = [{id: 1, title: pay, picture_medium: pay, picture: pay, nb_tracks: 3}];
            UI.renderPlaylists(State.allPlaylists);
            UI.renderSearchResults([{id: 1, title: pay, name: pay, picture_small: pay, cover_small: pay, album: {title: pay, cover_small: pay}, artist: {name: pay}, nb_album: 1, nb_tracks: 2, cover: pay}], 'track');
            UI.renderSearchResults([{id: 2, name: pay, picture_small: pay, picture: pay, nb_album: 1}], 'artist');
            UI.renderSearchResults([{id: 3, title: pay, cover_small: pay, artist: {name: pay}}], 'album');
            UI.renderSearchResults([{id: 4, title: pay, picture_small: pay, nb_tracks: 5}], 'playlist');
            UI.renderAlbums([{id: 5, title: pay, cover_medium: pay, release_date: pay}]);
            UI.renderTracks([{id: 6, title: pay, artist: {name: pay}, duration: 100}], {albumId: 5});
            UI.updateAppsGrid({type: 'apps.state', apps: [{pid: 1, name: pay, icon_url: pay, cpu_pct: 1, mem_mb: 10, disk_mb_s: 0, net_mb_s: null}]});
            UI.updateAudioApps({type: 'audio.state', master_volume: 0.5, muted: false, applications: [{pid: 2, name: pay, volume: 0.5, muted: false, icon_url: pay}], outputs: [], inputs: [], bluetooth: {enabled: true, devices: []}});
            UI.updateSetupWifi({type: 'wifi.state', enabled: true, connected: true, ssid: pay, networks: [{ssid: pay, signal_pct: 50}], error: null});
            UI.updateSetupBluetooth({bluetooth: {enabled: true, devices: [{id: pay, name: pay, connected: true}]}});
            UI.renderSessionPicker([{source_id: pay, player_name: pay, status: 'playing', is_selected: true}, {source_id: 'b', player_name: 'B', status: 'paused'}]);
            UI.updateSystemPanel({type: 'system.state', error: pay});
            handleMessage({type: 'media.state', title: pay, artist: pay, album: pay, status: 'playing', position: 1, duration: 10, player: pay, source: pay, cover_b64: null});
            ShortcutsController.applyGameState({id: 'x', name: pay});
        }""", pay)
        page.wait_for_timeout(250)
    n = B.pwn(page)
    check(n == 0, f"{len(PAYLOADS)} charges × 16 sinks (Deezer ×7, fenêtres, audio, Wi-Fi, Bluetooth, sessions, système, média, jeu) : aucun script exécuté (compteur = {n})")
    vis = page.evaluate("document.body.innerText")
    check("<img src=x" in vis, "la charge hostile apparaît comme TEXTE inerte dans la page (échappée, pas interprétée)")
    check(not [e for e in page._errs if "pwn" in e], "aucune erreur JavaScript liée aux charges")

    print("\n— Télémétrie (Endurance, textContent)")
    import datetime
    import urllib.request

    def post(frame):
        r = urllib.request.Request(H.BASE + "/telemetry/ingest", data=json.dumps(frame).encode(), headers={"Content-Type": "application/json"}, method="POST")
        urllib.request.urlopen(r, timeout=5).read()
    B.goto_tab(page, "automobile")
    page.click('#tab-automobile [data-launch="endurance"]')
    page.wait_for_timeout(1500)
    for pay in PAYLOADS:
        for _ in range(3):
            post({"timestamp": datetime.datetime.now().isoformat(), "game": pay, "vehicleName": pay, "gear": pay, "session": {"type": pay, "timeOfDay": pay},
                  "tires": {"fl": {"compound": pay}}, "standings": [{"position": 1, "name": pay, "teamName": pay, "vehicleClass": pay, "vehicleNumber": pay, "isPlayer": True}]})
            page.wait_for_timeout(60)
    page.click('.en-tab[data-page="classement"]')
    page.wait_for_timeout(600)
    check(B.pwn(page) == 0, f"télémétrie hostile (7 charges × 3 trames, 8 champs de texte) : aucun script exécuté (compteur = {B.pwn(page)})")
    page.evaluate("exitAutomobileFullscreen()")
    page.wait_for_timeout(600)

    print("\n— XSS-01 : nom / id / icône / jaquette de la configuration (tuiles Raccourcis)")
    B.goto_tab(page, "shortcuts")

    def serve(apps=None, macros=None):
        page.unroute_all()
        if apps is not None:
            page.route(lambda u: urlparse(u).path == "/shortcuts/apps", lambda r: r.fulfill(status=200, content_type="application/json", body=json.dumps(apps)))
        if macros is not None:
            page.route(lambda u: urlparse(u).path == "/shortcuts/scenes", lambda r: r.fulfill(status=200, content_type="application/json", body=json.dumps(macros)))

    results = {}
    for label, name in (("balise HTML dans le nom", IMG), ("apostrophe + backslash", BS), ("entité &#39;", ENT), ("apostrophe simple", SQ)):
        page.evaluate("window.__pwn = 0")
        app = {"id": "evil", "name": name, "type": "app", "command": "x", "icon_path": None, "order": 0, "process_names": []}
        game = {"id": "evilg", "name": name, "type": "game", "command": "x", "cover_path": None, "order": 0}
        serve(apps=[app, game], macros=[{"id": "evilm", "name": name, "icon_path": None, "order": 0, "steps": []}])
        page.evaluate("ShortcutsController.fetchApps(); ShortcutsController.fetchGames(); ShortcutsController.fetchScenes()")
        page.wait_for_timeout(800)
        at_render = B.pwn(page)
        for sel in ("#shortcuts-app-evil", "#game-card-evilg", "#scene-btn-evilm"):
            el = page.query_selector(sel)
            if el:
                try:
                    el.click(timeout=2000)
                except Exception:                                   # noqa: BLE001
                    pass
                page.wait_for_timeout(250)
        results[label] = (at_render, B.pwn(page))
    for label, (at_render, after_click) in results.items():
        msg = f"{label} : script exécuté {after_click} fois (dont {at_render} au rendu) via nom/id de tuile (apps, jeux, macros)"
        check(after_click == 0, "XSS-01 : " + msg)
    page.evaluate("window.__pwn = 0")
    serve(apps=[{"id": "ico", "name": "Icône", "type": "app", "command": "x", "icon_path": 'x" onerror="' + INC + '" y="', "order": 0, "process_names": []}])
    page.evaluate("ShortcutsController.fetchApps()")
    page.wait_for_timeout(900)
    check(B.pwn(page) == 0, f"XSS-01 : icon_path hostile (attribut src) : script exécuté {B.pwn(page)} fois")
    check(page.evaluate("!document.querySelector('#shortcuts-app-ico img')"), "XSS-01 : icon_path hors /assets/ refusé : repli sur l'icône intégrée, aucune balise <img> générée")
    serve(apps=[{"id": "ico2", "name": "Icône", "type": "app", "command": "x", "icon_path": "/assets/../../etc/x.png", "order": 0, "process_names": []},
                {"id": "ico3", "name": "Icône", "type": "app", "command": "x", "icon_path": "/assets/shortcut_icons/steam.png", "order": 1, "process_names": []}])
    page.evaluate("ShortcutsController.fetchApps()")
    page.wait_for_timeout(700)
    check(page.evaluate("!document.querySelector('#shortcuts-app-ico2 img') && !!document.querySelector('#shortcuts-app-ico3 img[src=\"/assets/shortcut_icons/steam.png\"]')"),
          "XSS-01 : « .. » refusé ; un chemin /assets/ valide donne bien son image")
    page.evaluate("window.__pwn = 0")
    serve(apps=[{"id": "cov", "name": "Jaquette", "type": "game", "command": "x", "cover_path": "x');}" + "body{background:red}/*", "order": 0}])
    page.evaluate("ShortcutsController.fetchGames()")
    page.wait_for_timeout(900)
    bg = page.evaluate("getComputedStyle(document.querySelector('#game-card-cov')).backgroundImage")
    check("url(" not in bg and page.evaluate("getComputedStyle(document.body).backgroundColor") != "rgb(255, 0, 0)", f"XSS-01 : cover_path hostile (url('…') + CSS) : refusé, dégradé de substitution ({bg[:40]})")
    serve(apps=[{"id": "cov2", "name": "Jaquette", "type": "game", "command": "x", "cover_path": "/assets/game_covers/le_mans_ultimate.jpg", "order": 0}])
    page.evaluate("ShortcutsController.fetchGames()")
    page.wait_for_timeout(700)
    bg2 = page.evaluate("getComputedStyle(document.querySelector('#game-card-cov2')).backgroundImage")
    check("url(" in bg2 and "le_mans_ultimate" in bg2, "XSS-01 : une jaquette /assets/game_covers/… valide est bien affichée")

    print("\n— XSS-01 : les noms légitimes (apostrophe, backslash, esperluette) restent affichés et lançables")
    reqs = []
    page.on("request", lambda r: reqs.append((r.method, urlparse(r.url).path)))
    legit = "Assassin's Creed \\ R&D"
    serve(apps=[{"id": "ac", "name": legit, "type": "app", "command": "x", "icon_path": None, "order": 0, "process_names": []},
                {"id": "gm", "name": legit, "type": "game", "command": "x", "cover_path": None, "order": 0}],
          macros=[{"id": "mc", "name": legit, "icon_path": None, "order": 0, "steps": []}])
    page.evaluate("ShortcutsController.fetchApps(); ShortcutsController.fetchGames(); ShortcutsController.fetchScenes()")
    page.wait_for_timeout(800)
    shown = page.evaluate("[document.querySelector('#shortcuts-app-ac .rc-app-tile__name').textContent, document.querySelector('#scene-btn-mc .rc-macro-tile__name').textContent, document.querySelector('#game-card-gm .name').textContent]")
    check(shown[0] == legit and shown[1] == legit and shown[2].startswith("Assassin's Creed"), f"XSS-01 : noms affichés tels quels (texte, pas de HTML) : {shown}")
    for sel in ("#shortcuts-app-ac", "#game-card-gm", "#scene-btn-mc"):
        page.click(sel)
        page.wait_for_timeout(250)
    posts = [p_ for m, p_ in reqs if m == "POST"]
    check("/shortcuts/launch/ac" in posts and "/shortcuts/launch/gm" in posts and "/shortcuts/scenes/mc/run" in posts,
          f"XSS-01 : clic sur la tuile Apps, Jeux et Macros → la bonne requête part même avec apostrophe et backslash ({posts})")

    print("\n— XSS-02 : pid inséré sans échappement dans le mixeur")
    B.goto_tab(page, "setup", 1500)
    page.evaluate("""UI.updateAudioApps({type: 'audio.state', master_volume: 0.5, muted: false, applications: [{pid: '1" data-x="y', name: 'App', volume: 0.5, muted: false}],
        outputs: [], inputs: [], bluetooth: {enabled: true, devices: []}})""")
    page.wait_for_timeout(400)
    injected = page.evaluate("!!document.querySelector('#audio-apps-list [data-x]')")
    check(not injected, "XSS-02 : un pid contenant un guillemet n'injecte aucun attribut HTML dans le mixeur")
    check(page.evaluate("document.querySelector('#audio-apps-list [data-pid]').getAttribute('data-pid')") == "1", "XSS-02 : le pid est ramené à un entier (« 1 »)")
    sel_err = None
    try:
        page.evaluate("""UI.updateAudioApps({type: 'audio.state', master_volume: 0.5, muted: false, applications: [{pid: '1" ]x[', name: 'App', volume: 0.7, muted: true}],
            outputs: [], inputs: [], bluetooth: {enabled: true, devices: []}})""")
    except Exception as e:  # noqa: BLE001
        sel_err = str(e)[:120]
    check(sel_err is None, f"XSS-02 : un pid hostile ne casse plus le sélecteur de mise à jour du mixeur ({sel_err})")

    print("\n— esc() : caractères échappés")
    out = page.evaluate("esc(`&<>\"'`)")
    check("'" not in out and "&#39;" in out, f"XSS-03 : esc() protège aussi l'apostrophe : {out!r}")
    check(page.evaluate("esc(null) === '' && esc(undefined) === '' && esc(5) === '5'"), "esc() : null / undefined → chaîne vide, nombre → texte")
    print("\n— XSS-04 : table Fanatec (faux serveur Fanatec) : noms, clés, options hostiles")
    page.evaluate("window.__pwn = 0")
    B.goto_tab(page, "automobile")
    page.click('#tab-automobile [data-launch="endurance"]')
    page.wait_for_timeout(1200)
    page.click('.en-tab[data-page="fanatec"]')
    page.wait_for_timeout(1200)
    built = page.evaluate("document.querySelectorAll('#en-fz-rows .en-fz-item').length")
    check(built >= 2, f"XSS-04 : la table hostile est bien construite ({built} réglages affichés)")
    check(B.pwn(page) == 0, f"XSS-04 : aucun script exécuté par la table Fanatec (compteur = {B.pwn(page)})")
    check("<img src=x" in page.evaluate("document.getElementById('en-fz-rows').innerText"), "XSS-04 : les charges apparaissent comme TEXTE inerte")
    check(not page.evaluate("!!document.querySelector('#en-fz-rows img, #en-fz-rows svg, #en-fz-rows [onerror]')"), "XSS-04 : aucun élément <img> / <svg> / onerror injecté dans la table")
    page.evaluate("exitAutomobileFullscreen()")
    page.close(); ctx.close(); browser.close()

H.stop_server()
H.finish()
