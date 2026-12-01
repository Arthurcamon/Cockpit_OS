"""Serveur : politique de cache HTTP et abonnements WebSocket par sujet."""
import asyncio
import json
import re
import time
import urllib.error
import urllib.request

import websockets

from _common import BASE, TOKEN, WS_BASE, check, finish


def get(path):
    try:
        r = urllib.request.urlopen(BASE + path)
        return r.status, {k.title(): v for k, v in r.headers.items()}, r.read().decode("utf-8", "replace")
    except urllib.error.HTTPError as e:
        return e.code, {k.title(): v for k, v in e.headers.items()}, ""


# --- Cache ---
st, h, html = get("/?token=" + TOKEN)
check(st == 200, "index servi avec token")
check("no-store" in h.get("Cache-Control", ""), "index jamais en cache")
ver = re.search(r"/css/nothing\.css\?v=(\d+)", html).group(1)
st, h, _ = get(f"/css/nothing.css?v={ver}")
check("immutable" in h.get("Cache-Control", ""), f"css versionné immuable ({h.get('Cache-Control')})")
st, h, _ = get(f"/tabs/setup.html?v={ver}")
check("immutable" in h.get("Cache-Control", ""), "fragment d'onglet versionné immuable")
st, h, _ = get("/css/nothing.css")
check("no-store" in h.get("Cache-Control", ""), "css non versionné jamais en cache")
st, h, _ = get("/assets/shortcut_icons/firefox.png")
check(st == 200 and "max-age=300" in h.get("Cache-Control", ""), f"asset cache court ({st}, {h.get('Cache-Control')})")
st, _, _ = get("/shortcuts/apps/status")
check(st in (401, 403, 404, 405), f"/shortcuts/apps/status retiré ({st})")


# --- Abonnements ---
async def drain(ws, seconds):
    out, end = [], time.time() + seconds
    while time.time() < end:
        try:
            out.append(json.loads(await asyncio.wait_for(ws.recv(), timeout=max(0.05, end - time.time()))))
        except asyncio.TimeoutError:
            break
    return out


async def main():
    url = f"{WS_BASE}/ws?token={TOKEN}"
    async with websockets.connect(url, max_size=None) as a, websockets.connect(url, max_size=None) as b:
        await drain(a, 0.5)
        await drain(b, 0.5)

        msgs = await drain(a, 3.5)
        kinds = {m["type"] for m in msgs}
        check(not kinds & {"system.state", "apps.state", "wifi.state"}, f"sans abonnement : aucun flux coûteux reçu ({sorted(kinds)})")

        await a.send(json.dumps({"type": "subscribe", "topics": ["system", "apps", "bogus"]}))
        msgs_a, msgs_b = await asyncio.gather(drain(a, 3.5), drain(b, 3.5))
        sys_msgs = [m for m in msgs_a if m["type"] == "system.state"]
        app_msgs = [m for m in msgs_a if m["type"] == "apps.state"]
        check(len(sys_msgs) >= 3, f"abonné 'system' : {len(sys_msgs)} system.state en 3,5s")
        check(len(app_msgs) >= 2, f"abonné 'apps' : {len(app_msgs)} apps.state en 3,5s")
        apps = app_msgs[0].get("apps", []) if app_msgs else []
        check(bool(apps) and all("exe" in x for x in apps), f"apps.state contient 'exe' ({[x.get('exe') for x in apps[:4]]})")
        check(not any(m["type"] in ("system.state", "apps.state") for m in msgs_b), "client non abonné : rien reçu")
        check(not any(m["type"] == "wifi.state" for m in msgs_a), "sujet non demandé (wifi) : rien reçu")

        await a.send(json.dumps({"type": "subscribe", "topics": []}))
        await drain(a, 1.2)
        msgs = await drain(a, 3)
        check(not any(m["type"] in ("system.state", "apps.state") for m in msgs), "après désabonnement : plus rien")

        await a.send(json.dumps({"type": "subscribe", "topics": ["wifi"]}))
        msgs = await drain(a, 8)
        check(any(m["type"] == "wifi.state" for m in msgs), "abonnement wifi : état envoyé immédiatement")

    # Un client fermé brutalement ne doit pas casser la diffusion aux autres
    async with websockets.connect(url, max_size=None) as c:
        dead = await websockets.connect(url, max_size=None)
        await dead.send(json.dumps({"type": "subscribe", "topics": ["system"]}))
        await c.send(json.dumps({"type": "subscribe", "topics": ["system"]}))
        await drain(c, 1)
        dead.transport.abort()
        msgs = await drain(c, 3)
        check(sum(m["type"] == "system.state" for m in msgs) >= 2, "client mort retiré, les autres reçoivent toujours")


asyncio.run(main())
st, _, body = get("/api/health")
check(st == 200, f"serveur toujours sain : {body}")
finish()
