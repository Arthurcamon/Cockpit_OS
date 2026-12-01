"""
Cockpit OS — Garde-fous d'accès communs (audit, lot B).

  • token_ok()                : comparaison du jeton en TEMPS CONSTANT (SEC-04) — une seule implémentation, utilisée
                                par les routes HTTP, `/` et les 3 WebSocket protégés ;
  • HostOriginGuardMiddleware : refuse les requêtes dont l'en-tête Host n'est pas une adresse/un nom de CE PC
                                (réassociation DNS, SEC-06) et les WebSocket dont l'Origin n'est pas l'un de ces hôtes ;
  • install_token_masking()   : masque `token=…` dans les journaux d'accès d'Uvicorn (SEC-05).

Hôtes acceptés : localhost, 127.0.0.1, ::1, le nom de la machine, toutes les adresses de ses interfaces (LAN, VPN…) et
ceux listés dans la variable d'environnement COCKPIT_ALLOWED_HOSTS (séparés par des virgules : nom DNS personnalisé,
reverse proxy…). Une requête sans en-tête Origin (application compagnon, plugin SimHub, curl) reste acceptée : seul le
navigateur d'une page tierce en envoie un.
"""

import logging
import os
import re
import secrets
import socket
import time
from urllib.parse import urlsplit

from config import settings

_HOSTS_TTL_S = 30.0
_hosts_cache: tuple[float, frozenset] = (0.0, frozenset())


def token_ok(provided) -> bool:
    """Vrai si `provided` est exactement le jeton d'accès, comparé en temps constant (pas de fuite par le temps de réponse)."""
    if not provided or not isinstance(provided, str):
        return False
    return secrets.compare_digest(provided.encode("utf-8"), str(settings.AUTH_TOKEN).encode("utf-8"))


def _host_only(value: str) -> str:
    """'192.168.3.139:8000' -> '192.168.3.139' ; '[::1]:8000' -> '::1' ; 'Pc.local' -> 'pc.local'."""
    value = (value or "").strip().lower()
    if value.startswith("["):
        end = value.find("]")
        return value[1:end] if end != -1 else value
    if value.count(":") == 1:
        return value.rsplit(":", 1)[0]
    return value


def allowed_hosts() -> frozenset:
    """Noms et adresses de CE PC (mis en cache 30 s : une interface VPN peut apparaître après le démarrage)."""
    global _hosts_cache
    now = time.monotonic()
    if now - _hosts_cache[0] < _HOSTS_TTL_S and _hosts_cache[1]:
        return _hosts_cache[1]
    hosts = {"localhost", "127.0.0.1", "::1"}
    try:
        hosts.add(socket.gethostname().lower())
        hosts.add(socket.getfqdn().lower())
    except OSError:
        pass
    try:
        import psutil
        for addrs in psutil.net_if_addrs().values():
            for a in addrs:
                if a.family in (socket.AF_INET, socket.AF_INET6) and a.address:
                    hosts.add(a.address.split("%")[0].lower())
    except Exception:                                           # noqa: BLE001 — repli sans psutil
        try:
            for info in socket.getaddrinfo(socket.gethostname(), None):
                hosts.add(info[4][0].split("%")[0].lower())
        except OSError:
            pass
    for extra in os.environ.get("COCKPIT_ALLOWED_HOSTS", "").split(","):
        if extra.strip():
            hosts.add(_host_only(extra))
    _hosts_cache = (now, frozenset(hosts))
    return _hosts_cache[1]


class HostOriginGuardMiddleware:
    """Middleware ASGI pur (couvre HTTP ET WebSocket, contrairement à BaseHTTPMiddleware)."""

    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] not in ("http", "websocket"):
            await self.app(scope, receive, send)
            return
        headers = {k.decode("latin-1").lower(): v.decode("latin-1") for k, v in scope.get("headers", [])}
        refus = None
        host = headers.get("host")
        if host and _host_only(host) not in allowed_hosts():
            refus = f"Host non autorisé : {host}"
        elif scope["type"] == "websocket" and headers.get("origin") is not None:
            origin_host = _host_only(urlsplit(headers["origin"]).netloc)
            if origin_host not in allowed_hosts():
                refus = f"Origin non autorisée : {headers['origin']}"
        if refus is None:
            await self.app(scope, receive, send)
            return
        logging.getLogger("core.security").warning(f"Requête refusée ({scope['type']}) : {refus}")
        if scope["type"] == "websocket":
            await receive()                                      # websocket.connect
            await send({"type": "websocket.close", "code": 1008})
            return
        body = b"Hote non autorise (Cockpit OS). Utilisez l'adresse de ce PC ; autres noms : variable COCKPIT_ALLOWED_HOSTS."
        await send({"type": "http.response.start", "status": 421, "headers": [(b"content-type", b"text/plain; charset=utf-8"), (b"content-length", str(len(body)).encode())]})
        await send({"type": "http.response.body", "body": body})


class _MaskToken(logging.Filter):
    """Remplace `token=<valeur>` par `token=***` dans le message ET ses arguments (Uvicorn formate l'URL à partir des arguments)."""
    _RE = re.compile(r"(token=)[^&\s\"']+")

    def filter(self, record: logging.LogRecord) -> bool:
        if isinstance(record.msg, str):
            record.msg = self._RE.sub(r"\1***", record.msg)
        if isinstance(record.args, tuple):
            record.args = tuple(self._RE.sub(r"\1***", a) if isinstance(a, str) else a for a in record.args)
        return True


def install_token_masking() -> None:
    for name in ("uvicorn.access", "uvicorn.error", "uvicorn"):
        lg = logging.getLogger(name)
        if not any(isinstance(f, _MaskToken) for f in lg.filters):
            lg.addFilter(_MaskToken())
