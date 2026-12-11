"""Dash simplifié, phase 1 : page de séance (core/dash_page.py), automatique ou choisie au bouton « Séance »."""
import asyncio
import json
import time
import urllib.request

import websockets

from _common import BASE, TOKEN, WS_BASE, check, finish
from core.dash_page import DashPage

p = DashPage()
check(p.state() == {"type": "dash.page", "page": "race", "manual": False}, "départ : course, automatique")
check(p.on_session("practice")["page"] == "practice", "séance d'essais : page essais")
s = p.next()
check(s["page"] == "qualifying" and s["manual"] is True, "Séance : page suivante, choisie")
check(p.on_session("practice") is None and p.state()["page"] == "qualifying", "même séance : la page choisie tient")
s = p.on_session("race")
check(s == {"type": "dash.page", "page": "race", "manual": False}, "nouvelle séance : retour à l'automatique")
check(p.next()["page"] == "practice", "cycle : course → essais")
check(p.on_session(None) is None, "menus : rien ne change")
p2 = DashPage()
check(p2.next()["page"] == "practice" and p2.on_session("race") is None, "choix manuel avant toute séance : gardé jusqu'à un changement")


async def drain(ws, seconds=0.6):
    out, end = [], time.time() + seconds
    while time.time() < end:
        try:
            out.append(json.loads(await asyncio.wait_for(ws.recv(), timeout=max(0.05, end - time.time()))))
        except asyncio.TimeoutError:
            break
    return [m for m in out if m.get("type") == "dash.page"]


def post(frame):
    req = urllib.request.Request(BASE + "/telemetry/ingest", data=json.dumps(dict(frame, timestamp=time.time())).encode(), method="POST",
                                 headers={"Content-Type": "application/json"})
    urllib.request.urlopen(req, timeout=5).read()


async def main():
    url = f"{WS_BASE}/ws?token={TOKEN}"
    async with websockets.connect(url) as sam, websockets.connect(url) as pad:
        await sam.send(json.dumps({"type": "device.hello", "role": "master"}))
        await pad.send(json.dumps({"type": "device.hello", "role": "slave"}))
        a, b = await drain(sam), await drain(pad)
        check(a and b and "page" in b[-1], f"état de la page envoyé à la connexion ({b[-1:]})")
        post({"session": {"type": "Practice", "trackName": "Essai-page", "lap": 1, "timeLeftSeconds": 600}})
        a, b = await drain(sam), await drain(pad)
        check(b and b[-1]["page"] == "practice" and a and a[-1]["page"] == "practice", f"séance d'essais : les deux tablettes passent à essais ({b[-1:]})")
        await pad.send(json.dumps({"type": "dash.page.next"}))
        a, b = await drain(sam), await drain(pad)
        check(a and a[-1] == {"type": "dash.page", "page": "qualifying", "manual": True} and b and b[-1]["page"] == "qualifying", "Séance depuis l'iPad : les deux suivent")
        await sam.send(json.dumps({"type": "dash.page.next"}))
        b = await drain(pad)
        check(b and b[-1]["page"] == "race", "Séance depuis la Samsung aussi")
        post({"session": {"type": "Race", "trackName": "Essai-page", "lap": 1, "timeLeftSeconds": 600}})
        b = await drain(pad)
        check(b and b[-1] == {"type": "dash.page", "page": "race", "manual": False}, f"nouvelle séance du jeu : automatique ({b[-1:]})")


asyncio.run(main())
finish()
