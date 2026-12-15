"""Appels de l'app compagnon à son serveur (http://127.0.0.1 uniquement).

Une seule connexion réutilisée : un appel `httpx.get` isolé recharge tous les certificats (≈ 400 ms de processeur),
et l'app en faisait plusieurs par seconde pendant les séances de jeu (2026-12-15)."""
import time

import httpx

from config import settings

# verify=False : adresse locale en http, aucun certificat à vérifier ; trust_env=False : jamais de proxy.
_client = httpx.Client(verify=False, trust_env=False)


def request(method: str, path: str, timeout: float = 3.0, **params) -> httpx.Response:
    return _client.request(method, f"http://127.0.0.1:{settings.PORT}{path}",
                           params=dict(params, token=settings.AUTH_TOKEN), timeout=timeout)


def poll_while_visible(widget, period_ms: int, tick) -> None:
    """Appelle tick() toutes les `period_ms` tant que `widget` est à l'écran (onglet affiché, fenêtre non cachée ni
    réduite), et tout de suite quand il réapparaît. Rien n'est demandé au serveur pour un écran que personne ne voit."""
    last = 0.0

    def loop():
        nonlocal last
        if not widget.winfo_exists():
            return
        if not widget.winfo_viewable():
            last = 0.0
        elif time.monotonic() - last >= period_ms / 1000 - 0.02:
            last = time.monotonic()
            tick()
        widget.after(min(period_ms, 500), loop)

    widget.after(50, loop)
