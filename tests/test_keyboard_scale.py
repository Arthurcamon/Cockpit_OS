"""C3 — Samsung : à l'ouverture du clavier à l'écran, l'app ne rétrécit plus.

Le clavier d'une tablette « kiosque » réduit la hauteur de la fenêtre : on le simule en réduisant la fenêtre du navigateur de test
pendant qu'un champ de saisie a le focus. (La validation réelle se fait sur la tablette.)
"""
from playwright.sync_api import sync_playwright

from _common import BASE, OUT, TOKEN, check, finish

errors = []

with sync_playwright() as p:
    browser = p.chromium.launch(channel="msedge", headless=True)
    pg = browser.new_page(viewport={"width": 1920, "height": 1200})
    pg.on("pageerror", lambda e: errors.append("pageerror: " + str(e)))
    pg.route("**/shortcuts/**", lambda r: r.fulfill(status=200, body="{}"))
    pg.goto(f"{BASE}/?token={TOKEN}")
    pg.wait_for_selector('.tab-nav__btn[data-tab=deezer]', timeout=15000)
    pg.click('.tab-nav__btn[data-tab=deezer]')
    pg.wait_for_selector("#dz-search-input", state="visible", timeout=15000)
    pg.wait_for_timeout(600)
    ev = pg.evaluate

    def shell():
        """[échelle, haut, largeur affichée, hauteur affichée] du canevas."""
        return ev("""(() => { const s = document.getElementById('app-shell'), r = s.getBoundingClientRect(),
            m = new DOMMatrix(getComputedStyle(s).transform); return [Math.round(m.a * 1000) / 1000, Math.round(r.top), Math.round(r.width), Math.round(r.height)]; })()""")

    def size(w, h):
        pg.set_viewport_size({"width": w, "height": h}); pg.wait_for_timeout(450)

    kb = lambda: ev("document.documentElement.classList.contains('kb-open')")
    check(shell()[0] == 1.0, f"sans clavier : échelle 1 ({shell()})")

    # Clavier ouvert sur la recherche Deezer
    pg.focus("#dz-search-input"); pg.wait_for_timeout(150)
    size(1920, 700)
    s = shell()
    check(s[0] == 1.0 and s[2] == 1920 and s[3] == 1200, f"clavier ouvert : l'app garde sa taille ({s})")
    check(kb(), "clavier reconnu")
    box = ev("(() => { const r = document.getElementById('dz-search-input').getBoundingClientRect(); return [Math.round(r.top), Math.round(r.bottom)]; })()")
    check(box[0] >= 0 and box[1] <= 700, f"le champ de recherche reste visible au-dessus du clavier ({box})")
    pg.screenshot(path=str(OUT / "samsung_clavier.png"))
    pg.keyboard.type("daft"); pg.wait_for_timeout(300)
    check(shell()[0] == 1.0, "en tapant : toujours la même taille")
    size(1920, 1200)
    check(shell() == [1.0, 0, 1920, 1200] and not kb(), f"clavier fermé : tout revient en place ({shell()})")

    # Un champ en bas de l'écran est remonté au-dessus du clavier
    ev("""(() => { const i = document.createElement('input'); i.type = 'text'; i.id = 'kb-test';
        i.style.cssText = 'position:absolute;left:600px;top:1080px;width:600px;height:60px;z-index:99999'; document.getElementById('app-shell').appendChild(i); })()""")
    pg.focus("#kb-test"); pg.wait_for_timeout(150)
    size(1920, 700)
    box = ev("(() => { const r = document.getElementById('kb-test').getBoundingClientRect(); return [Math.round(r.top), Math.round(r.bottom)]; })()")
    check(shell()[0] == 1.0 and box[0] >= 0 and box[1] <= 700, f"champ en bas : l'app est remontée, sans rétrécir ({box}, haut du canevas {shell()[1]})")
    pg.focus("#dz-search-input"); pg.wait_for_timeout(300)
    check(shell()[1] == 0, f"on passe à un champ du haut, clavier ouvert : l'app redescend ({shell()[1]})")
    ev("document.activeElement.blur()"); size(1920, 1200)
    ev("document.getElementById('kb-test').remove()")

    # Ce qui n'est PAS un clavier : comportement inchangé
    size(1920, 700)
    check(shell()[0] < 0.6 and not kb(), f"fenêtre réduite sans champ actif : l'app s'adapte comme avant ({shell()[0]})")
    size(1920, 1200)
    pg.focus("#dz-search-input"); pg.wait_for_timeout(150)
    size(1920, 1130)
    check(shell()[0] < 1.0 and not kb(), f"petite variation de hauteur (< 120 px) : adaptation normale ({shell()[0]})")
    size(1920, 1200)
    size(1200, 1920)
    check(shell()[0] == 0.625 and not kb(), f"rotation (la largeur change) : recalculé même avec un champ actif ({shell()[0]})")
    size(1920, 1200)
    ev("""(() => { const i = document.createElement('input'); i.type = 'text'; i.id = 'kb-none'; i.setAttribute('inputmode', 'none');
        document.getElementById('app-shell').appendChild(i); i.focus(); })()""")
    size(1920, 700)
    check(not kb(), "champ sans clavier (inputmode=none) : ignoré")
    browser.close()

check(not errors, f"aucune erreur JS ({errors})")
finish()
