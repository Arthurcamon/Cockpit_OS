"""Widgets de la Samsung, phase 1 : sélection et widget affiché de chaque côté (core/widgets.py).
Spec : docs/ipad/SPEC-widgets-samsung.md § 4 ; plan : docs/ipad/PLAN-widgets-samsung.md, tâche 1."""
import asyncio
import json
import time

import websockets

from _common import OUT, TOKEN, WS_BASE, check, finish
from core.widgets import AVAILABLE, Widgets

PATH = OUT / "widgets_unit.json"
PATH.unlink(missing_ok=True)


def fresh():
    PATH.unlink(missing_ok=True)
    return Widgets(PATH)


def side(w, name):
    return w.state()["sides"][name]


check(AVAILABLE == ("classement", "chrono", "energie", "carte", "duel", "meteo", "voiture"), "phase 3 : sept widgets")
w = fresh()
st = w.state()
check(st["type"] == "widgets.state" and st["available"] == list(AVAILABLE), "forme de l'état")
check(side(w, "left") == {"active": list(AVAILABLE), "start": "chrono", "quick": None, "shown": "chrono"}, f"départ à gauche ({side(w, 'left')})")
check(side(w, "right") == {"active": list(AVAILABLE), "start": "classement", "quick": None, "shown": "classement"}, f"départ à droite ({side(w, 'right')})")

# ── Défilement : le widget de l'autre côté est sauté ──
check(w.next("left")["sides"]["left"]["shown"] == "energie", "gauche : chrono → énergie")
check(w.next("left")["sides"]["left"]["shown"] == "carte", "gauche : énergie → carte")
check([w.next("left")["sides"]["left"]["shown"] for _ in range(4)] == ["duel", "meteo", "voiture", "chrono"], "gauche : devant/derrière, météo, voiture, puis chrono (classement, à droite, est sauté)")
check(w.next("right")["sides"]["right"]["shown"] == "energie", "droite : classement → énergie (chrono, à gauche, est sauté)")

# Molette tournée dans l'autre sens : widget précédent
w = fresh()
check([w.next("left", -1)["sides"]["left"]["shown"] for _ in range(3)] == ["voiture", "meteo", "duel"], "gauche en arrière : voiture, météo, devant/derrière (classement, à droite, est sauté)")

# ── Actif ──
w = fresh()
w.choose("left", "chrono", "active", False)
check(side(w, "left")["shown"] == "energie" and side(w, "left")["start"] == "energie" and side(w, "left")["active"] == ["classement", "energie", "carte", "duel", "meteo", "voiture"],
      f"décocher le widget affiché et « au départ » : passe à l'actif suivant ({side(w, 'left')})")
w.choose("left", "classement", "active", False)
w.choose("left", "carte", "active", False)
for other in ("duel", "meteo", "voiture"):
    w.choose("left", other, "active", False)
w.choose("left", "energie", "active", False)
check(side(w, "left")["active"] == ["energie"], "le dernier actif d'un côté ne se décoche pas")
check(w.next("left")["sides"]["left"]["shown"] == "energie", "un seul actif : le toucher ne change rien")

w = fresh()
for name in ("left", "right"):
    for other in ("classement", "energie", "carte", "duel", "meteo", "voiture"):
        w.choose(name, other, "active", False)
check(side(w, "left")["shown"] == "chrono" and side(w, "right")["shown"] not in (None, "chrono"),
      f"même widget seul actif des deux côtés : jamais deux fois, jamais vide ({side(w, 'left')['shown']}, {side(w, 'right')['shown']})")

# ── Au départ ──
w = fresh()
w.choose("left", "energie", "active", False)
w.choose("left", "energie", "start", True)
check(side(w, "left")["start"] == "energie" and "energie" in side(w, "left")["active"], "« au départ » active le widget")
check(side(w, "left")["shown"] == "chrono", "« au départ » ne change pas l'affichage en cours")
w.choose("left", "classement", "start", True)
check(side(w, "left")["start"] == "energie", "refusé : déjà « au départ » de l'autre côté")

# ── Coup d'œil ──
w = fresh()
w.choose("left", "energie", "active", False)
w.choose("left", "energie", "quick", True)
check(side(w, "left")["quick"] == "energie" and "energie" not in side(w, "left")["active"], "coup d'œil sans être actif")
w.choose("left", "classement", "quick", True)
check(side(w, "left")["quick"] == "classement", "un seul coup d'œil par côté")
w.choose("left", "energie", "quick", False)
check(side(w, "left")["quick"] == "classement", "retirer un autre widget ne change rien")
w.choose("left", "classement", "quick", False)
check(side(w, "left")["quick"] is None, "coup d'œil retiré")

# ── Demandes inconnues, fichier ──
w = fresh()
before = w.state()
for args in (("middle", "chrono", "active", False), ("left", "radar", "active", False), ("left", "chrono", "nimporte", True), ("left", "chrono", "active", "non")):
    w.choose(*args)
w.next("middle")
check(w.state() == before, "côté, widget, champ ou valeur inconnus : rien ne change")

w = fresh()
w.choose("left", "energie", "start", True)
w.choose("right", "chrono", "active", False)
w.choose("right", "energie", "quick", True)
w.next("left")
again = Widgets(PATH)
check(side(again, "left")["start"] == "energie" and side(again, "left")["shown"] == "energie" and side(again, "right")["active"] == ["classement", "energie", "carte", "duel", "meteo", "voiture"]
      and side(again, "right")["quick"] == "energie", f"relecture : même sélection, affiché = au départ ({again.state()['sides']})")
PATH.write_text("{abîmé", encoding="utf-8")
check(Widgets(PATH).state() == before, "fichier abîmé : valeurs par défaut")
PATH.write_text(json.dumps({"left": {"off": list(AVAILABLE), "start": "radar", "quick": 3}}), encoding="utf-8")
check(Widgets(PATH).state() == before, "tout décoché, widget inconnu : valeurs par défaut")


for bad in ({"left": {"off": 5}}, {"left": {"off": "chrono"}, "right": []}, {"left": {"start": ["x"], "quick": {}}}, [1, 2]):
    PATH.write_text(json.dumps(bad), encoding="utf-8")
    try:
        got = Widgets(PATH).state()
    except Exception as err:
        got = repr(err)
    check(got == before, f"fichier mal typé {bad} : valeurs par défaut ({got if got != before else 'ok'})")

# un refus passager (dossier synchronisé) : nouvel essai
import core.widgets as module
w = fresh()
real, fails = module.os.replace, [2]


def flaky(a, b):
    if fails[0]:
        fails[0] -= 1
        raise PermissionError(5, "Accès refusé")
    real(a, b)


module.os.replace = flaky
w.choose("left", "energie", "start", True)
module.os.replace = real
check(PATH.exists() and Widgets(PATH).state()["sides"]["left"]["start"] == "energie", "enregistrement réessayé après un refus passager")


# ── Serveur ──
async def drain(ws, seconds=0.6):
    return [m for m in await drain_all(ws, seconds) if m.get("type") == "widgets.state"]


async def drain_all(ws, seconds=0.6):
    out, end = [], time.time() + seconds
    while time.time() < end:
        try:
            out.append(json.loads(await asyncio.wait_for(ws.recv(), timeout=max(0.05, end - time.time()))))
        except asyncio.TimeoutError:
            break
    return out


async def main():
    url = f"{WS_BASE}/ws?token={TOKEN}"
    async with websockets.connect(url) as sam, websockets.connect(url) as pad:
        await sam.send(json.dumps({"type": "device.hello", "role": "master"}))
        await pad.send(json.dumps({"type": "device.hello", "role": "slave"}))
        a, b = await drain(sam), await drain(pad)
        check(bool(a and b), "état des widgets envoyé à la connexion")
        before = a[-1]["sides"]["left"]["shown"] if a else None
        await pad.send(json.dumps({"type": "widgets.next", "side": "left"}))
        a, b = await drain(sam), await drain(pad)
        check(a and b and a[-1] == b[-1] and a[-1]["sides"]["left"]["shown"] != before, "widgets.next de l'iPad : la Samsung suit")
        await sam.send(json.dumps({"type": "widgets.set", "side": "left", "widget": "energie", "field": "quick", "value": True}))
        b = await drain(pad)
        check(b and b[-1]["sides"]["left"]["quick"] == "energie", "widgets.set diffusé aux deux")
        await sam.send(json.dumps({"type": "widgets.set", "side": "left", "widget": "energie", "field": "quick", "value": False}))
        await drain(sam)
        # Réglage des molettes du volant : envoyé à la connexion et à chaque changement
        await sam.send(json.dumps({"type": "wheel.set", "field": "layer", "value": 5}))
        got = [m for m in await drain_all(sam) if m.get("type") == "wheel.state"]
        check(got and got[-1]["layer"] == 5, f"wheel.set : nouvelle couche diffusée ({got[-1:]})")
        async with websockets.connect(url) as late:
            await late.send(json.dumps({"type": "device.hello", "role": "master"}))
            got = [m for m in await drain_all(late) if m.get("type") == "wheel.state"]
            check(got and got[-1]["layer"] == 5, "réglage des molettes envoyé à la connexion")
        await sam.send(json.dumps({"type": "wheel.set", "field": "layer", "value": 3}))
        await drain_all(sam)


asyncio.run(main())
finish()
