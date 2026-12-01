"""Chantier combiné iPad, phase 3 : rôles maître / esclave, présence du maître, scène relayée.

Deux connexions WebSocket simulées (une « Samsung » maître, un « iPad » esclave) contre le serveur de test.
Aucune commande réelle n'est envoyée au PC : la seule commande interdite essayée (wifi.command, nom inventé)
doit être refusée AVANT d'atteindre un service.
"""
import asyncio
import json
import time
import urllib.request

import websockets

from _common import BASE, TOKEN, WS_BASE, check, finish

URL = f"{WS_BASE}/ws?token={TOKEN}"


async def drain(ws, seconds=0.6):
    out, end = [], time.time() + seconds
    while time.time() < end:
        try:
            out.append(json.loads(await asyncio.wait_for(ws.recv(), timeout=max(0.05, end - time.time()))))
        except asyncio.TimeoutError:
            break
    return out


def of_type(msgs, t):
    return [m for m in msgs if m.get("type") == t]


def devices():
    r = urllib.request.Request(BASE + "/api/devices", headers={"Authorization": f"Bearer {TOKEN}"})
    try:
        return json.loads(urllib.request.urlopen(r).read())
    except Exception:
        r = urllib.request.Request(BASE + f"/api/devices?token={TOKEN}")
        return json.loads(urllib.request.urlopen(r).read())


async def main():
    # 1. Esclave seul : pas de maître, scène vide
    async with websockets.connect(URL) as ipad:
        await drain(ipad, 0.3)
        await ipad.send(json.dumps({"type": "device.hello", "role": "slave"}))
        msgs = await drain(ipad)
        w = of_type(msgs, "device.welcome")
        check(w and w[0]["role"] == "slave" and w[0]["master"] is False, f"esclave seul : maître absent ({w})")
        check(of_type(msgs, "buttonbox.config"), "esclave : reçoit la correspondance des touches à l'annonce")
        check(not of_type(msgs, "scene.state"), "plus de scène envoyée à l'esclave (synchro d'onglets retirée en S3)")

        # 2. Le maître arrive et s'annonce : l'esclave est prévenu
        async with websockets.connect(URL) as sam:
            await drain(sam, 0.3)
            await sam.send(json.dumps({"type": "device.hello", "role": "master"}))
            mw = of_type(await drain(sam), "device.welcome")
            check(mw and mw[0]["role"] == "master" and mw[0]["slaves"] == 1, f"maître : accueil avec 1 esclave ({mw})")
            p = of_type(await drain(ipad), "devices.presence")
            check(p and p[-1]["master"] is True, f"esclave prévenu de l'arrivée du maître ({p})")

            # 3. Synchronisation d'onglets retirée (S3) : ces messages ne sont plus reconnus
            await sam.send(json.dumps({"type": "scene.set", "scene": "endurance", "tab": "course"}))
            e = of_type(await drain(sam), "error")
            check(e and "non reconnu" in e[0]["message"] and not of_type(await drain(ipad, 0.2), "scene.state"), f"scene.set : plus géré, rien n'est relayé ({e[:1]})")
            await ipad.send(json.dumps({"type": "scene.request", "tab": "media"}))
            e = of_type(await drain(ipad), "error")
            check(e and "non reconnu" in e[0]["message"] and not of_type(await drain(sam, 0.2), "scene.goto"), f"scene.request : plus géré, rien n'est relayé ({e[:1]})")

            # 3 ter. Bouton « Touches » d'Endurance : relayé à l'iPad ; l'iPad ne peut pas le faire
            await sam.send(json.dumps({"type": "buttonbox.keys", "show": True}))
            k = of_type(await drain(ipad), "buttonbox.keys")
            check(k and k[0]["show"] is True, f"Touches (maître) relayé à l'iPad ({k})")
            await ipad.send(json.dumps({"type": "buttonbox.keys", "show": False}))
            e = of_type(await drain(ipad), "error")
            check(e and "maître" in e[0]["message"], "l'iPad ne peut pas changer l'état Touches")
            await sam.send(json.dumps({"type": "buttonbox.keys", "show": False}))
            await drain(ipad, 0.3); await drain(sam, 0.3)

            # 4. Ce que l'esclave n'a pas le droit de faire
            await ipad.send(json.dumps({"type": "wifi.command", "command": "essai_inexistant"}))
            e = of_type(await drain(ipad), "error")
            check(e and "interdite" in e[0]["message"], f"esclave : commande Wi-Fi refusée ({e})")
            await ipad.send(json.dumps({"type": "device.hello", "role": "chef"}))
            e = of_type(await drain(ipad), "error")
            check(e and "role" in e[0]["message"], "rôle inconnu refusé")

            # 5. Liste des appareils : rôle visible
            roles = sorted(d.get("role") for d in devices())
            check(roles == ["master", "slave"], f"/api/devices indique les rôles ({roles})")
            check(all(d.get("announced") for d in devices()), "/api/devices : les deux écrans se sont annoncés")

        # 6. Le maître part : l'esclave passe en attente
        p = of_type(await drain(ipad, 1.0), "devices.presence")
        check(p and p[-1]["master"] is False, f"esclave prévenu du départ du maître ({p})")

    # 7. Un nouvel esclave reçoit l'état « course » à la connexion (race.state) et la correspondance des touches
    async with websockets.connect(URL) as ipad2:
        first = await drain(ipad2, 0.5)
        check(of_type(first, "race.state"), "nouvelle connexion : instantané race.state reçu")
        await ipad2.send(json.dumps({"type": "device.hello", "role": "slave"}))
        check(of_type(await drain(ipad2), "buttonbox.config"), "nouvel esclave : correspondance des touches reçue")

    # 8. Client sans annonce = maître (l'app existante n'a rien à changer)
    async with websockets.connect(URL) as old:
        await drain(old, 0.3)
        check([d.get("role") for d in devices()] == ["master"], "client sans annonce compté comme maître")
        check([d.get("announced") for d in devices()] == [False], "client sans annonce signalé « non annoncé »")


asyncio.run(main())
finish()
