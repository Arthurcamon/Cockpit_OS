"""AUDIT lot K (modernisation JavaScript, MNT-01), étape K1 : plus de polyfills ni de XMLHttpRequest pour le chargement des onglets.
Edge émulé tablette (voir _browser.py) ; aucune action réelle. Avec AUDIT_OVERLAY, les sources sont lues dans la sauvegarde « avant ».
"""
import os
import re
from pathlib import Path
from urllib.parse import urlparse

import _browser as B
import _hermetic as H
from _hermetic import check
from playwright.sync_api import sync_playwright

H.use_sandbox()
H.start_server()
OVERLAY = os.environ.get("AUDIT_OVERLAY")
SRC = (Path(OVERLAY) if OVERLAY else H.REAL_ROOT) / "web" / "js"


def src(name):
    p = SRC / name
    return p.read_text(encoding="utf-8") if p.exists() else ""


print("\n— K1 : sources")
core, app = src("app-core.js"), src("app.js")
check("NodeList.prototype.forEach =" not in core and "Element.prototype.matches =" not in core and "Element.prototype.closest =" not in core,
      "K1 : les polyfills NodeList.forEach / Element.matches / Element.closest ont disparu de app-core.js")
check("XMLHttpRequest" not in app, "K1 : app.js n'utilise plus XMLHttpRequest")
check("fetch(" in app, "K1 : le chargement des onglets passe par fetch")

with sync_playwright() as p:
    browser, ctx, page = B.new_page(p)
    page.add_init_script("window.__xhr = []; (function(){ var o = XMLHttpRequest.prototype.open; XMLHttpRequest.prototype.open = function(m, u){ window.__xhr.push(String(u)); return o.apply(this, arguments); }; })();")
    reqs = []
    page.on("request", lambda r: reqs.append((r.resource_type, urlparse(r.url).path)))
    B.open_app(page)
    B.goto_tab(page, "deezer", 1500)

    print("\n— K1 : chargement des onglets")
    tabs = [x for x in reqs if x[1].startswith("/tabs/")]
    check({"/tabs/shortcuts.html", "/tabs/deezer.html"} <= {t[1] for t in tabs}, f"K1 : les fragments d'onglets sont chargés ({sorted({t[1] for t in tabs})})")
    check(all(t[0] == "fetch" for t in tabs), f"K1 : par fetch, pas par XHR ({sorted({t[0] for t in tabs})})")
    check(not [u for u in page.evaluate("window.__xhr") if "/tabs/" in u], "K1 : aucune requête XHR vers /tabs/")
    check(page.evaluate("document.querySelectorAll('#tab-deezer .deezer-view').length") > 0, "K1 : le contenu de l'onglet Deezer est bien injecté")
    check(page.evaluate("typeof NodeList.prototype.forEach === 'function' && typeof Element.prototype.closest === 'function' && typeof Element.prototype.matches === 'function'"),
          "K1 : forEach, matches et closest sont fournis par le navigateur")

    print("\n— K1 : échec de chargement puis nouvelle tentative")
    page.route(lambda u: urlparse(u).path == "/tabs/remote.html", lambda r: r.fulfill(status=500, body="x"))
    B.goto_tab(page, "remote", 1200)
    check(page.evaluate("document.querySelectorAll('#tab-remote *').length") == 0, "K1 : fragment en erreur 500 : onglet vide, pas de contenu inventé")
    page.unroute_all()
    B.goto_tab(page, "setup", 800)
    B.goto_tab(page, "remote", 1500)
    check(page.evaluate("document.querySelectorAll('#tab-remote *').length") > 0, "K1 : à la réouverture, l'onglet est rechargé (nouvelle tentative)")
    errs = [e for e in page._errs if "Error" in e and "500" not in e]
    check(not errs, f"K1 : aucune exception JavaScript inattendue ({errs[:2]})")
    page.close(); ctx.close(); browser.close()

H.finish()
