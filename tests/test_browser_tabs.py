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

    # --- Barre latérale ---
    # Pilule noire, onglets 124×104, pastille d'accent 112×96 sans décalage
    # latéral, libellé visible seulement sur l'onglet actif. Couleurs = palette
    def rail_state():
        return page.evaluate("""() => {
            const btns = [...document.querySelectorAll('.tab-nav__btn')];
            const cur = btns.filter(b => b.getAttribute('aria-current') === 'page');
            const ind = getComputedStyle(document.querySelector('.tab-nav__indicator'));
            const m = new DOMMatrix(ind.transform);
            const a = cur[0];
            return { current: cur.map(b => b.dataset.tab),
                     expectedY: a ? a.offsetTop - btns[0].offsetTop : null,
                     indX: m.m41, indY: m.m42, indW: ind.width, indH: ind.height, indBg: ind.backgroundColor, indVis: ind.visibility,
                     activeColor: a ? getComputedStyle(a).color : null,
                     activeWeight: a ? getComputedStyle(a.querySelector('.tab-nav__label')).fontWeight : null,
                     activeLabelW: a ? a.querySelector('.tab-nav__label').getBoundingClientRect().width : null,
                     idleLabelW: btns.find(b => b !== a).querySelector('.tab-nav__label').getBoundingClientRect().width,
                     idleColor: getComputedStyle(btns.find(b => b !== a)).color,
                     navW: getComputedStyle(document.querySelector('.tab-nav')).width }; }""")

    r = rail_state()
    check(r["current"] == ["shortcuts"], f"un seul onglet aria-current au démarrage ({r['current']})")
    check(r["navW"] == "156px" and r["indW"] == "112px" and r["indH"] == "96px", f"colonne 156px, pastille 112×96 ({r['navW']}, {r['indW']}×{r['indH']})")
    # Nothing : pastille rouge (--touch de la palette Nothing par défaut, décision N-Q1) .
    check(r["indBg"] == "rgb(237, 38, 48)", f"pastille rouge de l'accent ({r['indBg']})")
    check(r["activeColor"] == "rgb(11, 13, 18)" and r["activeWeight"] == "600", f"actif : texte foncé sur l'accent ({r['activeColor']}, {r['activeWeight']})")
    # Nothing (direction 8, docs/nothing/JOURNAL-portage-Nothing.md) : icônes inactives = --text-2,
    # dérivé de Principale 2 (réponse N-Q5 : blanc #F2F2F2 → #C7C7C7) ; libellé visible sur l'onglet
    # actif seulement (réponse N-Q1)
    check(r["idleColor"] == "rgb(199, 199, 199)", f"inactif #C7C7C7 ({r['idleColor']})")
    check(r["activeLabelW"] > 20 and r["idleLabelW"] <= 1, f"libellé visible sur l'actif seulement ({r['activeLabelW']:.0f} / {r['idleLabelW']:.0f})")
    page.click('.tab-nav__btn[data-tab="fanatec"]')
    page.wait_for_timeout(100)
    mid = rail_state()
    page.wait_for_timeout(600)
    r = rail_state()
    check(r["current"] == ["fanatec"], "aria-current suit l'onglet cliqué")
    check(0 < mid["indY"] < r["expectedY"] or mid["indH"] != "96px", f"la pastille glisse ou s'étire (en cours : y={mid['indY']:.0f}px, h={mid['indH']})")
    check(abs(r["indY"] - r["expectedY"]) < 0.5 and r["indX"] == 0 and r["indH"] == "96px",
          f"pastille arrivée sous l'onglet ({r['indY']:.1f} vs {r['expectedY']}, x={r['indX']}, h={r['indH']})")
    page.emulate_media(reduced_motion="reduce")
    page.click('.tab-nav__btn[data-tab="deezer"]')
    page.wait_for_timeout(50)
    r = rail_state()
    check(abs(r["indY"] - r["expectedY"]) < 0.5 and r["indH"] == "96px", f"animations réduites : déplacement immédiat, sans étirement ({r['indY']:.1f} vs {r['expectedY']})")
    page.emulate_media(reduced_motion="no-preference")
    page.click('.tab-nav__btn[data-tab="shortcuts"]')
    page.wait_for_timeout(600)
    page.screenshot(path=str(OUT / "rail.png"), clip={"x": 0, "y": 0, "width": 400, "height": 1200})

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
    for tab, sel in [("deezer", "#tab-deezer *"), ("remote", "#rt-touchpad"), ("fanatec", "#tab-fanatec .fp"), ("automobile", "#tab-automobile [data-launch]")]:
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
    page.wait_for_timeout(600)
    check(not page.evaluate("document.body.classList.contains('automobile-fullscreen')"), "sortie du plein écran")
    r = rail_state()
    check(r["current"] == ["automobile"] and abs(r["indY"] - r["expectedY"]) < 0.5 and r["indVis"] == "visible",
          f"retour du plein écran : pastille sous Automobile ({r['current']}, {r['indY']:.1f} vs {r['expectedY']})")

    # --- Changements d'onglet rapides ---
    page.evaluate("activateTab('setup'); activateTab('shortcuts');")
    page.wait_for_timeout(700)
    active = page.evaluate("[...document.querySelectorAll('.tab-panel--active')].map(e => e.id)")
    check(active == ["tab-shortcuts"], f"double tap rapide → dernier onglet gagne ({active})")
    check(subs()[-1] == ["apps"], "abonnements suivent le dernier onglet")
    browser.close()

check(not [e for e in errors if e.startswith("pageerror")], f"aucune exception JS {errors[:3]}")
finish()
