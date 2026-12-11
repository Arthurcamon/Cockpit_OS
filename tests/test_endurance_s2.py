"""S2 — Endurance page unique, écran d'attente animé, ouverture automatique (docs/ipad/TRANSITIONS.md : T-10, T-11, T-30 à T-35).

Vraie chaîne : des trames cohérentes sont postées sur /telemetry/ingest (comme le plugin), le serveur de test décide
LIVE / ATTENTE (core/race_state.py) et la page Samsung réagit à `race.state`. Les commandes vers le PC sont bloquées
(/shortcuts/**). Le réglage « bascules automatiques » du serveur de test est remis à « activé » à la fin.
"""
import copy
import json
import time
import urllib.request

from playwright.sync_api import sync_playwright

from _common import BASE, OUT, TOKEN, check, finish

GOOD = {"hypercarBatteryPercent": 58,
        "tires": {c: {"carcassTemp": 86.0, "wear": 94.0} for c in ("fl", "fr", "rl", "rr")},
        "session": {"type": "Race", "trackName": "Bahrain", "timeOfDay": "14:32", "timeLeftSeconds": 13272, "position": 9,
                    "totalCars": 24, "lap": 12, "flag": "Green"},
        "fuel": {"maxCapacity": 110, "liters": 46.2, "estimatedLaps": 17}}
errors, sent = [], []


def api(path, method="GET"):
    sep = "&" if "?" in path else "?"
    r = urllib.request.Request(f"{BASE}{path}{sep}token={TOKEN}", method=method)
    return json.loads(urllib.request.urlopen(r).read())


def post_frame(frame):
    f = copy.deepcopy(frame)
    f["timestamp"] = time.time()
    r = urllib.request.Request(BASE + "/telemetry/ingest", data=json.dumps(f).encode(), method="POST", headers={"Content-Type": "application/json"})
    urllib.request.urlopen(r).read()


with sync_playwright() as p:
    browser = p.chromium.launch(channel="msedge", headless=True)
    page = browser.new_page(viewport={"width": 1920, "height": 1200})
    page.on("pageerror", lambda e: errors.append("pageerror: " + str(e)))
    page.on("console", lambda m: errors.append("console: " + m.text) if (m.type == "warning" and "[Endurance]" in m.text) else None)

    def on_ws(ws):
        if ws.url.split("?")[0].endswith("/ws"):
            ws.on("framesent", lambda f: sent.append(json.loads(f)) if isinstance(f, str) and f.startswith("{") else None)
    page.on("websocket", on_ws)
    page.route("**/shortcuts/**", lambda r: r.fulfill(status=200, body="{}"))
    ev = page.evaluate

    def stream(seconds, frame=GOOD):
        end = time.time() + seconds
        while time.time() < end:
            post_frame(frame)
            page.wait_for_timeout(80)

    def tab():
        return ev("State.activeTab")

    api("/api/race-state/force?state=auto", "POST")
    api("/api/race-state/auto-switch?enabled=true", "POST")
    page.wait_for_timeout(1300)                                  # les tests précédents ont pu laisser LIVE : retombe en ATTENTE
    page.goto(f"{BASE}/?token={TOKEN}")
    page.wait_for_selector('.tab-nav__btn[data-tab=automobile]', timeout=15000)
    page.wait_for_timeout(1500)

    # ── Page unique, ATTENTE ──
    ev("enterAutomobileFullscreen('endurance')"); page.wait_for_timeout(500)
    check(tab() == "endurance", "Endurance ouverte à la main (T-30)")
    check(not ev("!!document.querySelector('.en-tab, .en-page--medias, .en-page--fanatec, .en-page--classement, .en-page--boutons, .en-bottom, .en-band')"),
          "page unique : plus d'onglets, de pages Média / Fanatec / Classement / Button box, de bas d'écran")
    check(ev("Endurance.isLive()") is False, "ATTENTE au départ (aucune donnée cohérente)")
    check(ev("getComputedStyle(document.querySelector('.en-wait')).display") == "flex", "écran d'attente affiché")
    info = ev("['en-wait-game','en-wait-since','en-wait-track'].map(i => document.getElementById(i).textContent)")
    check(info[0] == "Aucun jeu détecté" and info[1] != "--" and info[2] in ("--", "Bahrain"), f"écran d'attente : jeu / durée / circuit ({info})")
    anim = ev("[getComputedStyle(document.querySelector('.en-wait__ring')).animationName, getComputedStyle(document.querySelector('.en-wait__core i')).animationName]")
    check(anim == ["en-wait-spin", "en-wait-pulse"], f"écran d'attente animé (anneau + points) ({anim})")
    heavy = ev("(() => { const bad = []; document.querySelectorAll('.en-wait, .en-wait *').forEach(e => { const c = getComputedStyle(e); if (c.filter !== 'none' || c.boxShadow !== 'none' || c.backdropFilter !== 'none') bad.push(e.className); }); return bad; })()")
    check(not heavy, f"animation légère : ni flou ni ombre ({heavy})")
    check(ev("!document.getElementById('en-keys') && document.getElementById('en-back').getAttribute('aria-label').indexOf('Quitter') === 0"),
          "bouton Quitter présent ; « Touches » retiré de l'en-tête (dash simplifié, phase 2)")
    font = ev("getComputedStyle(document.getElementById('en-root')).fontFamily")
    check("Outfit" in font, f"style Nothing (police {font})")
    page.screenshot(path=str(OUT / "endurance-s2-attente.png"))

    # Quitter : toujours possible, même en ATTENTE (T-31)
    page.click("#en-back"); page.wait_for_timeout(500)
    check(tab() == "automobile", f"« Quitter » en ATTENTE : retour Automobile ({tab()})")
    ev("activateTab('shortcuts')"); page.wait_for_timeout(300)

    # ── T-10 : données cohérentes → LIVE → ouverture auto depuis n'importe où ; la veille de Réglages ne couvre pas la course ──
    ev("CockpitSettings.showIdle()")
    check(ev("document.getElementById('ox-idle').classList.contains('is-on')"), "écran de veille de Réglages affiché (avant la course)")
    stream(0.9)
    m = ev("""({tab: State.activeTab, full: document.body.classList.contains('automobile-fullscreen'), live: Endurance.isLive(),
        wait: getComputedStyle(document.querySelector('.en-wait')).display, idle: document.getElementById('ox-idle').classList.contains('is-on'),
        pos: document.getElementById('en-s-pos').textContent, track: document.getElementById('en-wait-track').textContent})""")
    check(m["tab"] == "endurance" and m["full"], f"LIVE : Endurance s'ouvre toute seule depuis Raccourcis ({m['tab']})")
    check(not m["idle"], "l'écran de veille de Réglages ne couvre pas la course")
    check(m["live"] is True and m["wait"] == "none", "LIVE : l'écran d'attente disparaît")
    check(m["pos"].startswith("P9"), f"LIVE : la page affiche les données (P9) ({m['pos']})")

    # ── T-32 : quitter pendant LIVE → ne se rouvre pas ──
    page.click("#en-back")
    stream(0.8)
    check(tab() == "automobile", f"quitté pendant LIVE : Endurance ne se rouvre pas ({tab()})")

    # ── T-11 : silence → ATTENTE (Endurance reste où elle est) ; puis nouveau front montant → rouvre ──
    page.wait_for_timeout(1300)
    check(api("/api/race-state")["state"] == "standby", "silence : le serveur repasse en ATTENTE")
    stream(0.9)
    check(tab() == "endurance", f"nouveau LIVE après une ATTENTE : Endurance s'ouvre de nouveau ({tab()})")
    page.wait_for_timeout(1300)          # silence, la page est ouverte
    check(ev("Endurance.isLive()") is False and tab() == "endurance", "ATTENTE : on reste sur Endurance, écran d'attente")
    check(ev("getComputedStyle(document.querySelector('.en-wait')).display") == "flex", "ATTENTE : écran d'attente à nouveau affiché")
    check(ev("document.getElementById('en-s-pos').textContent") == "--", "ATTENTE : valeurs remises à « -- » (pas de donnée périmée)")
    check(ev("document.getElementById('en-wait-track').textContent") == "Bahrain", "ATTENTE : l'écran rappelle le dernier circuit connu")
    page.click("#en-back"); page.wait_for_timeout(300)

    # ── T-35 : réglage « bascules automatiques » dans Réglages ──
    ev("CockpitSettings.open()"); page.wait_for_timeout(600)
    page.click('#settings-root [data-go="layout"]'); page.wait_for_timeout(300)
    on = ev("document.getElementById('rgx-autoswitch').getAttribute('aria-checked')")
    check(on == "true", "Réglages : case « Ouvrir la course automatiquement » cochée")
    page.click("#rgx-autoswitch"); page.wait_for_timeout(500)
    check(api("/api/race-state")["auto_switch"] is False, "décocher : le serveur enregistre auto_switch = false")
    check(ev("document.getElementById('rgx-autoswitch').getAttribute('aria-checked')") == "false", "la case suit la réponse du serveur")
    stream(0.9)
    check(api("/api/race-state")["state"] == "live" and tab() == "settings", f"bascules désactivées : LIVE sans ouverture d'Endurance ({tab()})")
    page.wait_for_timeout(700)
    page.click("#rgx-autoswitch"); page.wait_for_timeout(500)
    check(api("/api/race-state")["auto_switch"] is True, "recocher : auto_switch = true (remis comme avant)")
    # Phase 6 du dash simplifié : interrupteur « Annonces vocales » (réglage du serveur, renvoyé dans race.state)
    voice_on = lambda: ev("document.getElementById('rgx-voice').getAttribute('aria-checked')")
    check(voice_on() == "true", "Réglages : annonces vocales activées par défaut")
    page.click("#rgx-voice"); page.wait_for_timeout(500)
    check(ev("State.raceState.voice") is False and voice_on() == "false", "désactiver les annonces : le serveur répond, la case suit")
    page.click("#rgx-voice"); page.wait_for_timeout(500)
    check(ev("State.raceState.voice") is True and voice_on() == "true", "réactiver les annonces (remis comme avant)")

    # ── Capture de la page LIVE (état forcé : pas de dépendance au flux de trames pendant la capture) ──
    api("/api/race-state/force?state=live", "POST"); post_frame(GOOD); page.wait_for_timeout(500)
    check(tab() == "endurance" and ev("Endurance.isLive()") is True, "forcer LIVE (diagnostic) : Endurance s'ouvre, état LIVE")
    page.screenshot(path=str(OUT / "endurance-s2-live.png"))
    api("/api/race-state/force?state=auto", "POST"); page.wait_for_timeout(500)

    # ── Bouton « Touches » retiré (dash simplifié, phase 2, 2026-12-11) : l'appui long sur l'onglet Course de l'iPad reste ──
    ev("enterAutomobileFullscreen('endurance')"); page.wait_for_timeout(500)
    page.click("#en-back"); page.wait_for_timeout(300)

    # ── Plus de synchronisation d'onglets avec l'iPad ──
    n = len(sent)
    ev("activateTab('shortcuts')"); page.wait_for_timeout(300)
    ev("activateTab('setup')"); page.wait_for_timeout(300)
    check(not [m for m in sent[n:] if m.get("type") in ("scene.set", "scene.request")], "changer d'onglet n'envoie plus de scène (synchro d'onglets retirée)")

    # ── iPad en vertical sur l'app complète : proposition d'ouvrir /combine ──
    ctx = browser.new_context(viewport={"width": 768, "height": 921}, has_touch=True,
                              user_agent="Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/15.6.7 Safari/605.1.15")
    ip = ctx.new_page()
    ip.route("**/shortcuts/**", lambda r: r.fulfill(status=200, body="{}"))
    ip.goto(f"{BASE}/?token={TOKEN}"); ip.wait_for_timeout(1500)
    href = ip.evaluate("(document.getElementById('combine-suggest-go') || {}).href || null")
    check(href and "/combine?token=" in href, f"iPad en vertical sur l'app complète : proposition d'ouvrir /combine ({href and href.split('?')[0]})")
    ctx.close()
    browser.close()

api("/api/race-state/auto-switch?enabled=true", "POST")
api("/api/race-state/force?state=auto", "POST")
check(not errors, f"aucune erreur JS ni avertissement Endurance ({errors})")
finish()
