"""Aides navigateur des tests d'audit : émulation Galaxy Tab A8 dans Edge (1920×1200, tactile, UA Android/Chrome).

Garde-fous : les requêtes d'actions PC (lancement, action système, macro, focus, fermeture de PID, éjection) sont
INTERCEPTÉES par le navigateur (le serveur ne les reçoit jamais) ; les messages WebSocket dangereux (wifi.command,
bluetooth.command, game.action, deezer.play, audio.device.set_default) et tout le canal /ws/remote sont enregistrés
dans `window.__sent` mais NON envoyés.
"""
import json
import re

import _hermetic as H

UA = ("Mozilla/5.0 (Linux; Android 13; SM-X200) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/130.0.0.0 Safari/537.36")
GUARD_JS = """
(function () {
  window.__sent = []; window.__blocked = []; window.__pwn = 0;
  var BLOCK = {'wifi.command': 1, 'bluetooth.command': 1, 'game.action': 1, 'deezer.play': 1};
  var orig = WebSocket.prototype.send;
  WebSocket.prototype.send = function (d) {
    try {
      var m = JSON.parse(d);
      var path = this.url.split('?')[0].replace(/^wss?:\\/\\/[^/]+/, '');
      window.__sent.push({path: path, m: m});
      if (path === '/ws/remote') { window.__blocked.push('remote:' + m.type); return; }
      if (BLOCK[m.type] || (m.type === 'audio.command' && m.command === 'audio.device.set_default')) {
        window.__blocked.push(m.type + (m.command ? ':' + m.command : '')); return;
      }
    } catch (e) {}
    return orig.call(this, d);
  };
})();
"""
ROUTE_RE = re.compile(r".*/(shortcuts/(launch/[^/?]+|system/[^/?]+|scenes/[^/?]+/run|windows/focus/[^/?]+)|"
                      r"setup/apps/close/[^/?]+|api/devices/[^/?]+/kick)(\?.*)?$")
INTERCEPTED = []


def _route(route):
    req = route.request
    INTERCEPTED.append((req.method, re.sub(r"\?token=[^&]+", "?token=<T>", req.url.replace(H.BASE, ""))))
    route.fulfill(status=200, content_type="application/json", body=json.dumps({"status": "ok", "message": "simulé (audit)"}))


def new_page(p, w=1920, h=1200, browser=None):
    browser = browser or p.chromium.launch(channel="msedge", headless=True)
    ctx = browser.new_context(viewport={"width": w, "height": h}, device_scale_factor=1, has_touch=True, is_mobile=True,
                              user_agent=UA, locale="fr-FR", timezone_id="Europe/Paris")
    ctx.add_init_script(GUARD_JS)
    ctx.route(ROUTE_RE, _route)
    page = ctx.new_page()
    page._errs = []
    page.on("pageerror", lambda e: page._errs.append("pageerror: " + str(e)))
    return browser, ctx, page


def open_app(page, wait=2500):
    page.goto(f"{H.BASE}/?token={H.TOKEN}")
    page.wait_for_selector("#tab-shortcuts [id^=shortcuts-]", timeout=15000)
    page.wait_for_timeout(wait)


def goto_tab(page, tab, wait=700):
    page.click(f'.tab-nav__btn[data-tab="{tab}"]')
    page.wait_for_timeout(wait)


def sent(page, typ=None, path=None):
    out = page.evaluate("window.__sent")
    if typ:
        out = [x for x in out if x["m"].get("type") == typ]
    if path:
        out = [x for x in out if x["path"] == path]
    return out


def clear_sent(page):
    page.evaluate("window.__sent.length = 0; window.__blocked.length = 0")


def pwn(page):
    return page.evaluate("window.__pwn")


def swipe(ctx, page, x0, x1, y, steps=8):
    cdp = ctx.new_cdp_session(page)
    cdp.send("Input.dispatchTouchEvent", {"type": "touchStart", "touchPoints": [{"x": x0, "y": y}]})
    for k in range(1, steps + 1):
        cdp.send("Input.dispatchTouchEvent", {"type": "touchMove", "touchPoints": [{"x": x0 + (x1 - x0) * k / steps, "y": y}]})
        page.wait_for_timeout(15)
    cdp.send("Input.dispatchTouchEvent", {"type": "touchEnd", "touchPoints": []})
    page.wait_for_timeout(700)
