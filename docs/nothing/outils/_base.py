"""Base commune des outils de vérification du design Nothing (recréée le 2026-11-17).

Lance un serveur de TEST (port 8799, jamais le serveur habituel) et pilote Edge avec Playwright.
Actions dangereuses interceptées : `**/shortcuts/system/**` (alimentation du PC), `**/shortcuts/launch/**`
(lancement d'apps / jeux), `**/shortcuts/game/close` et le WebSocket `/ws/remote` (souris / clavier du PC : pynput agit
pour de vrai) ne partent jamais vers le PC (règle n° 8 du journal ; s.remote_sent consigne les messages Remote).

Utilisation depuis un outil :
    from _base import *
    with session() as s:          # s.page = page Playwright (1920×1200), s.errors = erreurs JS
        s.goto_tab("deezer")
        s.shot("nom")             # captures dans docs/nothing/outils/shots/
Sortie Windows redirigée : lancer avec PYTHONUTF8=1.
"""
import contextlib
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
SHOTS = HERE / "shots"
SHOTS.mkdir(exist_ok=True)
sys.path.insert(0, str(HERE.parent.parent.parent / "tests"))

from playwright.sync_api import sync_playwright  # noqa: E402

from _common import BASE, TOKEN, check, finish, kill_server, start_server, wait_until_up  # noqa: E402,F401

__all__ = ["session", "check", "finish", "SHOTS", "BASE", "TOKEN", "json"]


class Session:
    def __init__(self, page, errors, blocked):
        self.page, self.errors, self.blocked = page, errors, blocked

    def goto_tab(self, name, wait=700):
        self.page.click(f'.tab-nav__btn[data-tab="{name}"]')
        self.page.wait_for_timeout(wait)

    def theme(self, light):
        """Change le thème comme l'utilisateur (Réglages > Thème) : l'app recalcule alors texte et palette."""
        self.page.click("#header-settings-btn")
        self.page.wait_for_selector(f'.rgx-seg__b[data-th="{"light" if light else "dark"}"]', state="visible")
        self.page.click(f'.rgx-seg__b[data-th="{"light" if light else "dark"}"]')
        self.page.wait_for_timeout(300)
        self.page.click('.tab-nav__btn[data-tab="shortcuts"]')
        self.page.wait_for_timeout(500)

    def msg(self, payload):
        """Injecte un message serveur (comme si le PC l'avait envoyé)."""
        self.page.evaluate("d => handleMessage(d)", payload)
        self.page.wait_for_timeout(250)

    def shot(self, name):
        self.page.screenshot(path=str(SHOTS / f"{name}.png"))


@contextlib.contextmanager
def session(theme_light=False):
    kill_server()
    proc = start_server()
    try:
        wait_until_up()
        with sync_playwright() as p:
            browser = p.chromium.launch(channel="msedge", headless=True)
            page = browser.new_page(viewport={"width": 1920, "height": 1200})
            errors, blocked = [], []
            page.on("pageerror", lambda e: errors.append(str(e)))

            def block(route):
                blocked.append(route.request.url)
                route.fulfill(status=200, content_type="application/json", body=json.dumps({"status": "ok", "message": "simulé"}))

            for pat in ("**/shortcuts/system/**", "**/shortcuts/launch/**", "**/shortcuts/game/close"):
                page.route(pat, block)

            # Le canal Remote (souris / clavier du PC) ne doit JAMAIS atteindre le serveur : pynput agirait
            # réellement sur le PC (clics, Alt+F4, Win+Maj+S...). Les messages sont consignés dans s.remote_sent.
            remote_sent = []

            def remote_ws(ws):
                ws.on_message(lambda m: remote_sent.append(json.loads(m) if isinstance(m, str) and m[:1] == "{" else m))
                # volontairement : pas de ws.connect_to_server() -> rien n'est transmis au PC

            page.route_web_socket("**/ws/remote**", remote_ws)
            page.goto(f"{BASE}/?token={TOKEN}")
            page.wait_for_selector("#tab-shortcuts .rc-game-card", timeout=15000)
            page.wait_for_timeout(1200)
            s = Session(page, errors, blocked)
            s.remote_sent = remote_sent
            if theme_light:
                s.theme(True)
            yield s
            browser.close()
    finally:
        proc.kill()
        kill_server()
