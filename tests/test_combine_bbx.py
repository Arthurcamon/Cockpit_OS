"""Dash simplifié, phase 1 : button box 3 × 4 de l'iPad, mode siège, Widgets, Repère, onglets au premier contact.
Serveur de test (touches en essai à blanc). Spec : docs/ipad/SPEC-dash-simplifie-LMU.md § 5.3 et 5.5."""
import json
import urllib.request

from playwright.sync_api import sync_playwright

from _common import BASE, OUT, TOKEN, check, finish

NORMAL = [["[data-b=pit_limiter]", "[data-b=headlights]", "[data-act=widgets]"],
          ["[data-b=pit_request]", "[data-b=ffb_reset]", "[data-act=seat]"],
          ["[data-b=ignition]", "[data-b=starter]", "[data-b=escape]"],
          ["[data-b=wipers]", "[data-b=night]", "[data-act=marker]"]]
SEAT = [["[data-b=seat_fov_down]", "[data-b=seat_fov_up]", "[data-act=widgets]"],
        ["[data-b=seat_back]", "[data-b=seat_forward]", "[data-act=back]"],
        ["[data-b=seat_down]", "[data-b=seat_up]", "[data-b=escape]"]]

sent, received, errors = [], [], []
with sync_playwright() as p:
    browser = p.chromium.launch(channel="msedge", headless=True)
    page = browser.new_page(viewport={"width": 768, "height": 1024}, has_touch=True)
    page.on("pageerror", lambda e: errors.append(str(e)))

    def on_ws(ws):
        if ws.url.split("?")[0].endswith("/ws"):
            ws.on("framesent", lambda f: sent.append(json.loads(f)) if isinstance(f, str) and f.startswith("{") else None)
            ws.on("framereceived", lambda f: received.append(json.loads(f)) if isinstance(f, str) and f.startswith("{") else None)
    page.on("websocket", on_ws)
    page.goto(f"{BASE}/combine?token={TOKEN}")
    page.wait_for_function("window.CombineCourse && window.Combine")
    master = browser.new_page()
    master.goto(f"{BASE}/?token={TOKEN}")
    urllib.request.urlopen(urllib.request.Request(f"{BASE}/api/race-state/force?state=live&token={TOKEN}", method="POST"), timeout=5).read()
    page.wait_for_function("getComputedStyle(document.getElementById('app')).display === 'flex'", timeout=15000)
    page.evaluate("Combine.selectTab('course')")
    page.wait_for_function("!document.getElementById('tab-course').classList.contains('standby')", timeout=15000)
    page.wait_for_timeout(600)
    ev = page.evaluate

    def grid(rows):
        """Ligne et colonne de chaque bouton, d'après sa position à l'écran."""
        rects = {s: ev("(s) => { const e = document.querySelector('#bbx ' + s); if (!e || !e.getClientRects().length) return null; const r = e.getBoundingClientRect(); return [Math.round(r.left), Math.round(r.top)]; }", s)
                 for row in rows for s in row}
        if None in rects.values():
            return [s for s, r in rects.items() if r is None]
        xs, ys = sorted({r[0] for r in rects.values()}), sorted({r[1] for r in rects.values()})
        out = [[None] * len(xs) for _ in ys]
        for sel, (x, y) in rects.items():
            out[ys.index(y)][xs.index(x)] = sel
        return out

    check(grid(NORMAL) == NORMAL, f"12 boutons à leur place ({grid(NORMAL)})")
    sizes = ev("""[...document.querySelectorAll('#bbx .btn')].filter(e => e.getClientRects().length).map(e => { const r = e.getBoundingClientRect(); return [Math.round(r.width), Math.round(r.height)]; })""")
    check(len(sizes) == 12 and all(w >= 230 and h >= 110 for w, h in sizes), f"boutons ≥ 230 × 110 à 1024 de haut ({sizes[:3]})")
    tabs = ev("[...document.querySelectorAll('#nav .tab')].map(e => { const r = e.getBoundingClientRect(); return [e.textContent.trim(), Math.round(r.width), Math.round(r.height)]; })")
    check([t[0] for t in tabs] == ["Média", "Course", "Fanatec"] and all(w >= 230 and h >= 84 for _, w, h in tabs), f"onglets avec leur nom, ≥ 230 × 84 ({tabs})")
    small = ev("""[...document.querySelectorAll('#bbx .btn, #bbx small, #nav em')].filter(e => e.getClientRects().length && e.textContent.trim() && parseFloat(getComputedStyle(e).fontSize) < 17).map(e => e.textContent.trim())""")
    check(not small, f"libellés d'au moins 17 px ({small})")
    subs = ev("[...document.querySelectorAll('#bbx .btn')].filter(e => e.getClientRects().length && e.querySelector('small') && e.querySelector('small').textContent.trim()).map(e => e.dataset.b || e.dataset.act)")
    check(set(subs) <= {"wipers", "pit_limiter", "night"}, f"sous-libellés seulement pour un état ({subs})")
    page.screenshot(path=str(OUT / "combine-bbx-normal.png"))

    # Widgets : appui bref = widget suivant à gauche, appui long = à droite (une seule fois)
    def widgets_sent(ms):
        n = len(sent)
        box = ev("(() => { const r = document.querySelector('#bbx [data-act=widgets]').getBoundingClientRect(); return [r.left + r.width / 2, r.top + r.height / 2]; })()")
        page.mouse.move(*box); page.mouse.down(); page.wait_for_timeout(ms); page.mouse.up(); page.wait_for_timeout(400)
        return [m for m in sent[n:] if m.get("type") == "widgets.next"]
    check(ev("document.querySelector('#bbx [data-act=widgets]').textContent.trim()") == "Widgets", "le bouton s'appelle « Widgets »")
    got = widgets_sent(80)
    check(got == [{"type": "widgets.next", "side": "left"}], f"appui bref : widget suivant à gauche ({got})")
    got = widgets_sent(900)
    check(got == [{"type": "widgets.next", "side": "right"}], f"appui long : à droite, une seule fois ({got})")
    # un autre doigt relevé pendant l'appui ne compte pas
    n = len(sent)
    ev("""() => { const b = document.querySelector('#bbx [data-act=widgets]');
        b.dispatchEvent(new PointerEvent('pointerdown', {bubbles: true, pointerId: 11}));
        window.dispatchEvent(new PointerEvent('pointerup', {pointerId: 22}));
        window.dispatchEvent(new PointerEvent('pointercancel', {pointerId: 22})); }""")
    page.wait_for_timeout(800)
    ev("() => window.dispatchEvent(new PointerEvent('pointerup', {pointerId: 11}))"); page.wait_for_timeout(300)
    got = [m for m in sent[n:] if m.get("type") == "widgets.next"]
    check(got == [{"type": "widgets.next", "side": "right"}], f"autre doigt ignoré : l'appui long va à droite ({got})")
    check(any(m.get("type") == "widgets.state" for m in received), "l'iPad reçoit l'état des widgets")

    # Repère
    page.tap("#bbx [data-act=marker]"); page.wait_for_timeout(500)
    check({"type": "diag.marker"} in sent and any(m.get("type") == "diag.marker.ack" for m in received), "Repère : envoyé, réponse du PC")

    # Mode siège
    seat_rect = ev("JSON.stringify(document.querySelector('#bbx [data-act=seat]').getBoundingClientRect())")
    esc_rect = ev("JSON.stringify(document.querySelector('#bbx [data-b=escape]').getBoundingClientRect())")
    page.tap("#bbx [data-act=seat]"); page.wait_for_timeout(200)
    check(grid(SEAT) == SEAT, f"mode siège : réglages à leur place ({grid(SEAT)})")
    check(ev("JSON.stringify(document.querySelector('#bbx [data-act=back]').getBoundingClientRect())") == seat_rect
          and ev("JSON.stringify(document.querySelector('#bbx [data-b=escape]').getBoundingClientRect())") == esc_rect, "Retour à la place de Siège, Échap immobile")
    check(ev("!!document.querySelector('#bbx .seatbar').getClientRects().length && !document.querySelector('#bbx [data-b=wipers]').getClientRects().length"), "rappel « Siège » sur la dernière ligne")
    page.screenshot(path=str(OUT / "combine-bbx-siege.png"))
    n = len(sent)
    page.tap("#bbx [data-b=seat_up]"); page.wait_for_timeout(700)
    check({"type": "buttonbox.press", "button": "seat_up", "action": "down"} in sent[n:], "réglage du siège : touche envoyée au PC")
    check("Réglages" in ev("document.querySelector('#bbx [data-b=seat_up] small').textContent"), "sans touche choisie : « à choisir dans les Réglages » sur le bouton")
    page.tap("#bbx [data-act=back]"); page.wait_for_timeout(200)
    check(grid(NORMAL) == NORMAL, "Retour : button box normale")

    # Onglets et Nuit au premier contact (pointerdown, sans clic)
    ev("document.querySelector('#nav [data-tab=fanatec]').dispatchEvent(new PointerEvent('pointerdown', {bubbles: true}))")
    check(ev("Combine.state.tab") == "fanatec", "onglet choisi dès le contact du doigt")
    ev("document.querySelector('#nav [data-tab=course]').dispatchEvent(new PointerEvent('pointerdown', {bubbles: true}))")
    page.wait_for_timeout(200)
    night = ev("document.body.classList.contains('night')")
    ev("document.querySelector('#bbx [data-b=night]').dispatchEvent(new PointerEvent('pointerdown', {bubbles: true}))")
    check(ev("document.body.classList.contains('night')") != night, "Nuit dès le contact du doigt")
    ev("document.querySelector('#bbx [data-b=night]').dispatchEvent(new PointerEvent('pointerdown', {bubbles: true}))")

    # Hauteurs réduites (Kiosk sans plein écran)
    for h in (954, 921):
        page.set_viewport_size({"width": 768, "height": h}); page.wait_for_timeout(300)
        box = ev("""(() => { const nav = document.getElementById('nav').getBoundingClientRect();
            const hs = [...document.querySelectorAll('#bbx .btn')].filter(e => e.getClientRects().length).map(e => Math.round(e.getBoundingClientRect().height));
            const cut = [...document.querySelectorAll('#bbx .btn > *, #zone .num, #elec .num')].filter(e => { if (!e.getClientRects().length) return false;
              const b = e.closest('.btn, .ty, .mid, [data-e]').getBoundingClientRect(), r = e.getBoundingClientRect();
              return r.bottom > b.bottom + .5 || r.top < b.top - .5 || r.right > b.right + .5; }).map(e => e.textContent.trim().slice(0, 16));
            return [Math.round(nav.bottom), Math.min(...hs), cut]; })()""")
        check(box[0] <= h and box[1] >= 80 and not box[2], f"{h} px de haut : tout tient, boutons ≥ 80 ({box})")
        page.screenshot(path=str(OUT / f"combine-bbx-{h}.png"))
    page.close(); master.close(); browser.close()

check(not errors, f"aucune erreur JS ({errors})")
finish()
