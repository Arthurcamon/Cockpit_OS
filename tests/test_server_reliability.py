"""Serveur : CORS, état du jeu, erreurs génériques, écho de la recherche Deezer.

La recherche Deezer nécessite une connexion Internet.
"""
import asyncio
import json
import time
import urllib.error
import urllib.request

import websockets

from _common import BASE, SERVER_LOG, TOKEN, WS_BASE, check, finish


def req(path, method="GET", headers=None):
    r = urllib.request.Request(BASE + path, method=method, headers=headers or {})
    try:
        resp = urllib.request.urlopen(r)
        return resp.status, {k.lower(): v for k, v in resp.headers.items()}
    except urllib.error.HTTPError as e:
        return e.code, {k.lower(): v for k, v in e.headers.items()}


# --- CORS ---
_, h = req("/api/health", headers={"Origin": "https://evil.example"})
check("access-control-allow-origin" not in h, "origine externe : pas d'en-tête CORS")
_, h = req("/api/health", headers={"Origin": "http://localhost:8888"})
check(h.get("access-control-allow-origin") == "http://localhost:8888", "origine localhost:8888 autorisée")
st, h = req("/telemetry/ingest", method="OPTIONS", headers={
    "Origin": "http://127.0.0.1:8888",
    "Access-Control-Request-Method": "POST",
    "Access-Control-Request-Headers": "content-type",
})
check(st == 200 and h.get("access-control-allow-origin") == "http://127.0.0.1:8888", f"préflight télémétrie depuis 127.0.0.1 ({st})")


async def drain(ws, seconds):
    out, end = [], time.time() + seconds
    while time.time() < end:
        try:
            out.append(json.loads(await asyncio.wait_for(ws.recv(), timeout=max(0.05, end - time.time()))))
        except asyncio.TimeoutError:
            break
    return out


async def main():
    async with websockets.connect(f"{WS_BASE}/ws?token={TOKEN}", max_size=None) as ws:
        await drain(ws, 0.5)
        await ws.send(json.dumps({"type": "game.state.request"}))
        msgs = await drain(ws, 2)
        gs = [m for m in msgs if m["type"] == "game.state"]
        check(gs and "running" in gs[0], f"game.state renvoyé à la demande ({gs[:1]})")

        await ws.send(json.dumps({"type": "subscribe", "topics": 5}))
        msgs = await drain(ws, 1)
        err = [m for m in msgs if m["type"] == "error"]
        check(err and "TypeError" not in err[0]["message"] and "iterable" not in err[0]["message"] and "topics" in err[0]["message"], f"refus explicite sans détail Python ({err[:1]})")

        await ws.send(json.dumps({"type": "deezer.search", "query": "daft punk", "filter": "track"}))
        msgs = await drain(ws, 8)
        res = [m for m in msgs if m["type"] == "deezer.search.results"]
        check(res and res[0].get("query") == "daft punk", "résultats de recherche renvoient la requête (Internet requis)")


asyncio.run(main())
log = SERVER_LOG.read_text(encoding="utf-8", errors="replace")
# Lot F (ASY-07) : « topics: 5 » est refusé par la validation, sans erreur interne ni trace (avant : TypeError + trace).
check("Traceback" not in log, "un message invalide est refusé sans erreur interne : aucune trace dans les logs du serveur")
check("jeu en cours" in log, "lifespan : tâches démarrées (log de démarrage)")
finish()
