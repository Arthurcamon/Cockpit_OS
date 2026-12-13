"""Widgets de la Samsung, phase 1 : la page Réglages › Widgets du dash (web/js/settings-widgets.js).
Spec : docs/ipad/SPEC-widgets-samsung.md § 4. Capture : tests/.output/samsung_widgets.png."""
from playwright.sync_api import sync_playwright

from _common import BASE, OUT, TOKEN, check, finish

errors = []
with sync_playwright() as p:
    browser = p.chromium.launch(channel="msedge", headless=True)
    page = browser.new_page(viewport={"width": 1920, "height": 1200})
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.route("**/shortcuts/**", lambda r: r.fulfill(status=200, body="{}"))
    page.goto(f"{BASE}/?token={TOKEN}")
    page.wait_for_selector("#header-settings-btn", timeout=15000)
    page.click("#header-settings-btn")
    page.wait_for_selector("[data-go=widgets]", state="visible", timeout=10000)
    page.click("[data-go=widgets]")
    page.wait_for_selector("#rgx-w-list [data-w]", timeout=8000)

    # état connu au départ (le serveur de test est partagé entre les suites)
    for side, start in (("left", "chrono"), ("right", "classement")):
        for w in ("classement", "chrono", "energie", "carte", "duel", "meteo", "voiture"):
            page.evaluate("([s, w]) => { send({type: 'widgets.set', side: s, widget: w, field: 'active', value: true}); send({type: 'widgets.set', side: s, widget: w, field: 'quick', value: false}); }", [side, w])
        page.evaluate("([s, w]) => send({type: 'widgets.set', side: s, widget: w, field: 'start', value: true})", [side, start])
    page.wait_for_timeout(500)

    def btn(widget, side, field):
        return f'#rgx-w-list [data-w="{widget}"] [data-side="{side}"][data-field="{field}"]'

    def on(widget, side, field):
        return page.get_attribute(btn(widget, side, field), "aria-pressed") == "true"

    def tap(widget, side, field):
        page.click(btn(widget, side, field), force=True)
        page.wait_for_timeout(350)

    rows = page.evaluate("[...document.querySelectorAll('#rgx-w-list [data-w] b')].map(b => b.textContent)")
    check(rows == ["Classement", "Chrono", "Énergie", "Carte", "Devant / derrière", "Météo", "Voiture"], f"une ligne par widget disponible ({rows})")
    check(all(on(w, s, "active") for w in ("classement", "chrono", "energie", "carte", "duel", "meteo", "voiture") for s in ("left", "right")), "tout est actif")
    check(on("chrono", "left", "start") and on("classement", "right", "start") and not on("energie", "left", "start"), "« au départ » : chrono à gauche, classement à droite")
    check(page.is_disabled(btn("classement", "left", "start")) and page.is_disabled(btn("chrono", "right", "start")), "celui pris par l'autre côté est grisé")

    tap("energie", "left", "active")
    check(not on("energie", "left", "active") and on("energie", "right", "active"), "décocher « actif » d'un seul côté")
    tap("energie", "left", "quick")
    check(on("energie", "left", "quick") and not on("energie", "left", "active"), "coup d'œil sans être actif")
    tap("energie", "left", "quick")
    check(not on("energie", "left", "quick"), "retoucher le rond le retire")
    tap("energie", "left", "start")
    check(on("energie", "left", "start") and on("energie", "left", "active"), "« au départ » l'active")
    broken = page.evaluate("[...document.querySelectorAll('#rgx-w-list img')].filter(i => !i.complete || !i.naturalWidth).length")
    check(broken == 0, "vignettes chargées")
    small = page.evaluate("[...document.querySelectorAll('#rgx-w-list button')].filter(b => b.getBoundingClientRect().height < 48 || b.getBoundingClientRect().width < 48).length")
    check(small == 0, "cibles d'au moins 48 px")
    over = page.evaluate("[...document.querySelectorAll('.rgx-page[data-page=widgets] *')].filter(e => e.getClientRects().length && e.getBoundingClientRect().right > innerWidth + 1).length")
    check(over == 0, "rien ne sort de l'écran")
    low = page.evaluate("Math.max(...[...document.querySelectorAll('#rgx-w-list [data-w]')].map(e => e.getBoundingClientRect().bottom))")
    check(low <= 1200, f"les sept lignes tiennent sans défiler ({low:.0f})")
    # Molettes du volant : couche (− / +), côtés et sens inversés
    def wheel():
        return page.evaluate("[document.getElementById('rgx-wh-layer').textContent, document.getElementById('rgx-wh-swap').getAttribute('aria-pressed'), document.getElementById('rgx-wh-invert').getAttribute('aria-pressed')]")

    def press(i):
        page.click("#" + i, force=True)
        page.wait_for_timeout(350)

    for field, value in (("layer", 3), ("swap", False), ("invert", False)):
        page.evaluate("([f, v]) => send({type: 'wheel.set', field: f, value: v})", [field, value])
    page.wait_for_timeout(400)
    check(wheel() == ["3", "false", "false"], f"molettes : couche 3, rien d'inversé ({wheel()})")
    press("rgx-wh-plus"); press("rgx-wh-swap"); press("rgx-wh-invert")
    check(wheel() == ["4", "true", "true"], f"couche suivante, côtés et sens inversés ({wheel()})")
    press("rgx-wh-minus"); press("rgx-wh-swap"); press("rgx-wh-invert")
    check(wheel() == ["3", "false", "false"], f"retour ({wheel()})")
    page.evaluate("send({type: 'wheel.set', field: 'layer', value: 1})"); page.wait_for_timeout(400)
    press("rgx-wh-minus")
    check(wheel()[0] == "12", f"avant la couche 1 : la 12 ({wheel()[0]})")
    press("rgx-wh-plus")
    check(wheel()[0] == "1", "après la 12 : la 1")
    press("rgx-wh-plus"); press("rgx-wh-plus")
    bottom = page.evaluate("document.querySelector('.rgx-wh').getBoundingClientRect().bottom")
    small = page.evaluate("[...document.querySelectorAll('.rgx-wh button')].filter(b => b.getBoundingClientRect().height < 48 || b.getBoundingClientRect().width < 48).length")
    check(bottom <= 1200 and small == 0, f"molettes : visible sans défiler, cibles d'au moins 48 px ({bottom:.0f})")
    page.screenshot(path=str(OUT / "samsung_widgets.png"))
    page.click(".rgx-page[data-page=widgets] .rgx-back")
    page.wait_for_timeout(200)
    check(page.is_visible("[data-go=widgets]"), "retour à l'accueil des Réglages")
    browser.close()

check(not errors, f"aucune erreur JS ({errors})")
finish()
