"""Navigateur : chargement des onglets à la demande, abonnements, cartes Setup."""
import json

from playwright.sync_api import sync_playwright

from _common import BASE, OUT, TOKEN, check, finish

errors, sent, requests = [], [], []

with sync_playwright() as p:
    browser = p.chromium.launch(channel="msedge", headless=True)
    page = browser.new_page(viewport={"width": 1920, "height": 1200})
    page.on("pageerror", lambda e: errors.append("pageerror: " + str(e)))
    page.on("console", lambda m: errors.append("console.error: " + m.text) if m.type == "error" else None)
    page.on("request", lambda r: requests.append(r.url))

    def on_ws(ws):
        if ws.url.split("?")[0].endswith("/ws"):
            ws.on("framesent", lambda payload: sent.append(json.loads(payload)) if isinstance(payload, str) and payload.startswith("{") else None)
    page.on("websocket", on_ws)

    def subs():
        return [m["topics"] for m in sent if m.get("type") == "subscribe"]

    page.goto(f"{BASE}/?token={TOKEN}")
    page.wait_for_selector("#tab-shortcuts .rc-grid", timeout=10000)
    page.wait_for_timeout(2500)

    loaded = page.evaluate("""() => ['shortcuts','setup','deezer','dashboard','endurance','automobile','remote','fanatec']
        .reduce((o, t) => { const e = document.getElementById('tab-' + t); o[t] = !!(e && e.children.length); return o; }, {})""")
    check(loaded["shortcuts"] and loaded["dashboard"] and loaded["endurance"], "onglets eager chargés")
    check(not loaded["setup"] and not loaded["deezer"] and not loaded["remote"], "onglets lazy pas encore chargés")
    tab_reqs = [u for u in requests if "/tabs/" in u]
    check(len(tab_reqs) == 3, f"3 fragments demandés au démarrage ({len(tab_reqs)})")
    check(subs() and subs()[-1] == ["apps"], f"Raccourcis abonné à ['apps'] ({subs()})")
    check(not any(m.get("type", "").endswith(".state.request")
                  and m["type"] not in ("media.state.request", "audio.state.request", "game.state.request") for m in sent),
          "plus de system/apps/wifi.state.request")
    check(page.evaluate("!!(State.appsState && State.appsState.apps)"), "apps.state reçu sur Raccourcis")
    page.screenshot(path=str(OUT / "shortcuts.png"))

    # --- Setup (chargé à la demande) ---
    page.click('.tab-nav__btn[data-tab="setup"]')
    page.wait_for_selector("#tab-setup .setup-shell", timeout=10000)
    page.wait_for_selector("#app-grid .app-card[data-pid]", timeout=10000)
    page.wait_for_selector("#sys-list .sys-row", timeout=10000)
    check(page.evaluate("document.getElementById('tab-setup').classList.contains('tab-panel--active')"), "Setup affiché")
    check(subs()[-1] == ["system", "apps", "wifi"], f"Setup abonné à system/apps/wifi ({subs()[-1]})")
    page.evaluate("window._card0 = document.querySelector('#app-grid .app-card'); window._cpu0 = window._card0.querySelector('[data-k=cpu]')")
    page.wait_for_timeout(4500)
    check(page.evaluate("window._card0.isConnected && window._cpu0.isConnected"), "cartes Applications réutilisées entre deux ticks (pas de reconstruction)")
    check(page.evaluate("document.querySelectorAll('#app-grid .app-card').length") <= 6, "6 cartes max par page")
    page.click("#app-grid .app-card .close-badge")
    page.wait_for_timeout(300)
    check(page.evaluate("document.getElementById('setup-confirm-modal').classList.contains('is-open')"), "« Fermer l'app » ouvre bien la confirmation")
    page.evaluate("UI.closeSetupModal()")
    page.wait_for_timeout(1500)
    page.screenshot(path=str(OUT / "setup.png"))

    # --- Écran masqué ---
    page.evaluate("Object.defineProperty(document, 'hidden', {configurable: true, get: () => true}); document.dispatchEvent(new Event('visibilitychange'))")
    page.wait_for_timeout(300)
    check(subs()[-1] == [], "écran masqué → désabonnement")
    page.evaluate("Object.defineProperty(document, 'hidden', {configurable: true, get: () => false}); document.dispatchEvent(new Event('visibilitychange'))")
    page.wait_for_timeout(300)
    check(subs()[-1] == ["system", "apps", "wifi"], "écran ré-affiché → réabonnement")

    # --- Autres onglets chargés à la demande ---
    for tab, sel in [("deezer", "#tab-deezer *"), ("remote", "#rt-touchpad"), ("fanatec", "#tab-fanatec .fz-screen"), ("automobile", "#tab-automobile [data-launch]")]:
        page.click(f'.tab-nav__btn[data-tab="{tab}"]')
        page.wait_for_selector(sel, timeout=10000, state="attached")
        page.wait_for_timeout(400)
        check(page.evaluate(f"document.getElementById('tab-{tab}').classList.contains('tab-panel--active')"), f"{tab} chargé à la demande et affiché")
        check(subs()[-1] == [], f"{tab} : aucun flux coûteux ({subs()[-1]})")
    check(page.evaluate("!!document.querySelector('#dz-playlists-grid')"), "grille Deezer présente")

    # --- Plein écran Automobile ---
    page.click('#tab-automobile [data-launch="dashboard"]')
    page.wait_for_timeout(500)
    check(page.evaluate("document.body.classList.contains('automobile-fullscreen')"), "Cockpit en plein écran")
    check(page.evaluate("document.querySelector('.tab-nav__btn[data-tab=automobile]').classList.contains('tab-nav__btn--active')"), "bouton Automobile reste actif")
    page.evaluate("exitAutomobileFullscreen()")
    page.wait_for_timeout(400)
    check(not page.evaluate("document.body.classList.contains('automobile-fullscreen')"), "sortie du plein écran")

    # --- Changements d'onglet rapides ---
    page.evaluate("activateTab('setup'); activateTab('shortcuts');")
    page.wait_for_timeout(700)
    active = page.evaluate("[...document.querySelectorAll('.tab-panel--active')].map(e => e.id)")
    check(active == ["tab-shortcuts"], f"double tap rapide → dernier onglet gagne ({active})")
    check(subs()[-1] == ["apps"], "abonnements suivent le dernier onglet")
    browser.close()

check(not [e for e in errors if e.startswith("pageerror")], f"aucune exception JS {errors[:3]}")
finish()
