"""Combiné iPad, phase 5 : button box (touches en codes de balayage).

AUCUNE TOUCHE RÉELLE n'est tapée : COCKPIT_KEYS_DRY_RUN=1 ici (partie 1, dans ce processus) et sur le serveur de
test (_common.start_server, partie 2) ; la partie 3 parle à un faux serveur /ws.
  1. Logique (dans ce processus, jeu / fenêtre au premier plan simulés) : appui simple, touche maintenue,
     relâchement de sécurité, refus, combinaison, fichier de correspondance.
  2. Serveur de test : correspondance envoyée à l'iPad, refus sans jeu au premier plan, refus pour le maître.
  3. Page /combine : lettres sur les boutons, appui long sur « Course », envoi dès le toucher, message de refus.
"""
import asyncio
import json
import os
import tempfile
import time
import urllib.request
from pathlib import Path

os.environ["COCKPIT_KEYS_DRY_RUN"] = "1"          # avant tout import du module d'envoi

import websockets                                  # noqa: E402
from playwright.sync_api import sync_playwright    # noqa: E402

from _common import BASE, OUT, TOKEN, WS_BASE, check, finish   # noqa: E402
from core import shortcuts                         # noqa: E402
from services import scancode_input as sci         # noqa: E402

# ── 1. Logique ────────────────────────────────────────────────────────────────
GAME = {"running": {"id": "lmu", "name": "Le Mans Ultimate"}, "pids": {4242}, "fg": 4242}
shortcuts.running_game_pids_sync = lambda: (GAME["running"], set(GAME["pids"]) if GAME["running"] else set())
shortcuts.foreground_pid_sync = lambda: GAME["fg"]


def log_since(n):
    return [(e["key"], "up" if e["up"] else "down") for e in sci.dry_log[n:]]


async def logic():
    box = sci.ButtonBox()
    n = len(sci.dry_log)
    ok, why = await box.press("headlights", "down")
    check(ok and log_since(n) == [("H", "down"), ("H", "up")], f"Phares : H enfoncée puis relâchée ({log_since(n)})")
    n = len(sci.dry_log)
    ok, _ = await box.press("headlights", "up")
    check(ok and log_since(n) == [], "Phares : le relâchement du doigt n'envoie rien de plus")

    n = len(sci.dry_log)
    await box.press("starter", "down")
    await asyncio.sleep(0.2)
    check(log_since(n) == [("S", "down")], f"Démarreur : S reste enfoncée tant que le doigt est posé ({log_since(n)})")
    await box.press("starter", "down")
    check(log_since(n) == [("S", "down")], "Démarreur : un second appui ne renfonce pas")
    await box.press("starter", "up")
    check(log_since(n) == [("S", "down"), ("S", "up")], "Démarreur : relâchée quand le doigt se lève")

    sci.HOLD_MAX_S, saved = 0.3, sci.HOLD_MAX_S
    n = len(sci.dry_log)
    await box.press("starter", "down")
    await asyncio.sleep(0.6)
    check(log_since(n) == [("S", "down"), ("S", "up")], f"Démarreur : relâché par sécurité si le doigt ne se lève pas ({log_since(n)})")
    sci.HOLD_MAX_S = saved

    # Dash simplifié : les six réglages du siège, sans touche au départ
    SEAT = ("seat_fov_down", "seat_fov_up", "seat_back", "seat_forward", "seat_down", "seat_up")
    check(all(sci.DEFAULT_BUTTONS.get(s) == {"key": ""} for s in SEAT), "six boutons du siège, sans touche par défaut")
    n = len(sci.dry_log)
    ok, why = await box.press("seat_up", "down")
    check(not ok and "aucune touche" in why.lower() and log_since(n) == [], f"siège sans touche : rien n'est tapé ({why})")
    box._buttons = dict(box._buttons, seat_up={"key": "U", "mode": "tap"})
    sci.CONFIG_PATH, saved_path = Path(tempfile.gettempdir()) / "cockpit-absent-buttonbox.json", sci.CONFIG_PATH
    ok, _ = await box.press("seat_up", "down")
    check(ok and log_since(n) == [("U", "down"), ("U", "up")], f"siège avec une touche : appui simple ({log_since(n)})")
    sci.CONFIG_PATH = saved_path

    n = len(sci.dry_log)
    await box.press("starter", "down")
    await box.release_all()
    check(log_since(n) == [("S", "down"), ("S", "up")], "iPad parti : toute touche maintenue est relâchée")

    GAME["fg"] = 1                                   # autre fenêtre au premier plan
    n = len(sci.dry_log)
    ok, why = await box.press("headlights", "down")
    check(not ok and "premier plan" in why and log_since(n) == [], f"jeu pas au premier plan : refusé, rien tapé ({why})")
    GAME["running"], GAME["fg"] = None, 4242
    box._game_cache = (0.0, None, set())
    ok, why = await box.press("headlights", "down")
    check(not ok and "Aucun jeu" in why, f"aucun jeu lancé : refusé ({why})")
    GAME["running"] = {"id": "lmu", "name": "Le Mans Ultimate"}
    ok, why = await box.press("night", "down")
    check(not ok and "aucune touche" in why.lower(), f"bouton sans touche : refusé ({why})")

    # Fichier de correspondance modifié : combinaison, touche inconnue
    tmp = Path(tempfile.mkdtemp()) / "buttonbox_config.json"
    tmp.write_text(json.dumps({"buttons": {"headlights": {"key": "ctrl+H"}, "wipers": {"key": "Zz"}, "escape": {"key": "F5"}}}), encoding="utf-8")
    sci.CONFIG_PATH, saved_path = tmp, sci.CONFIG_PATH
    box2 = sci.ButtonBox()
    box2._game_cache = (0.0, None, set())
    n = len(sci.dry_log)
    ok, _ = await box2.press("headlights", "down")
    check(ok and log_since(n) == [("ctrl+H", "down"), ("ctrl+H", "up")], f"combinaison ctrl+H ({log_since(n)})")
    ok, why = await box2.press("wipers", "down")
    check(not ok and "inconnue" in why, f"touche inconnue dans le fichier : refusée ({why})")
    check(set(box2.public_config()["buttons"]) == {"headlights", "wipers", "escape"}, "correspondance relue depuis le fichier")
    sci.CONFIG_PATH = saved_path

    codes = {k: sci.parse_combo(k) for k in ("Esc", "F5", "up", "ctrl+H")}
    check(codes["Esc"] == [(0x01, False)] and codes["F5"] == [(0x3F, False)] and codes["up"] == [(0x48, True)],
          f"codes des touches nommées (flèche = touche étendue) ({codes})")
    check(sci.parse_combo("") is None and sci.parse_combo("pomme") is None, "touche vide ou inconnue : None")


asyncio.run(logic())


# ── 2. Serveur de test (essai à blanc) ───────────────────────────────────────
async def drain(ws, seconds=0.6):
    out, end = [], time.time() + seconds
    while time.time() < end:
        try:
            out.append(json.loads(await asyncio.wait_for(ws.recv(), timeout=max(0.05, end - time.time()))))
        except asyncio.TimeoutError:
            break
    return out


async def server():
    url = f"{WS_BASE}/ws?token={TOKEN}"
    async with websockets.connect(url) as ipad, websockets.connect(url) as sam:
        await drain(ipad, 0.3); await drain(sam, 0.3)
        await sam.send(json.dumps({"type": "device.hello", "role": "master"}))
        await ipad.send(json.dumps({"type": "device.hello", "role": "slave"}))
        cfg = [m for m in await drain(ipad) if m.get("type") == "buttonbox.config"]
        check(cfg and cfg[0]["buttons"].get("starter", {}).get("mode") == "hold" and cfg[0]["buttons"]["headlights"]["key"] == "H",
              f"l'iPad reçoit la correspondance à l'annonce ({cfg[0]['buttons'] if cfg else cfg})")
        await ipad.send(json.dumps({"type": "buttonbox.press", "button": "headlights", "action": "down"}))
        ack = [m for m in await drain(ipad, 4.0) if m.get("type") == "buttonbox.ack"]
        # Sur le PC de test, le jeu n'est normalement pas au premier plan → refus ; et rien n'est tapé (essai à blanc)
        check(ack and (ack[0]["ok"] is False and ack[0]["reason"]) or (ack and ack[0]["ok"]),
              f"appui reçu et traité, réponse à l'iPad ({ack})")
        await sam.send(json.dumps({"type": "buttonbox.press", "button": "headlights", "action": "down"}))
        ack = [m for m in await drain(sam) if m.get("type") == "buttonbox.ack"]
        check(ack and ack[0]["ok"] is False and "iPad" in ack[0]["reason"], f"le maître ne peut pas utiliser la button box ({ack})")
        await ipad.send(json.dumps({"type": "buttonbox.press", "button": "headlights", "action": "maintenant"}))
        err = [m for m in await drain(ipad) if m.get("type") == "error"]
        check(err and "action" in err[0]["message"], "action inconnue refusée")

        # Repère (boîte noire) : hors relevé puis pendant un relevé
        await ipad.send(json.dumps({"type": "diag.marker"}))
        ack = [m for m in await drain(ipad) if m.get("type") == "diag.marker.ack"]
        # Hors relevé (seulement si aucune suite précédente n'a laissé un relevé ouvert sur le serveur partagé)
        check(ack and isinstance(ack[0]["recording"], bool), f"Repère : réponse du PC ({ack})")
        tyre = {"carcassTemp": 80}
        live = {"speedKmh": 120, "tires": {c: tyre for c in ("fl", "fr", "rl", "rr")}, "fuel": {"maxCapacity": 100},
                "session": {"type": "Race", "trackName": "Bahrain", "timeOfDay": "12:00", "lap": 2, "timeLeftSeconds": 900}}
        for i in range(30):
            req = urllib.request.Request(BASE + "/telemetry/ingest", method="POST", headers={"Content-Type": "application/json"},
                                         data=json.dumps(dict(live, timestamp=time.time())).encode())
            urllib.request.urlopen(req, timeout=5).read()
            await asyncio.sleep(0.1)
        await ipad.send(json.dumps({"type": "diag.marker"}))
        ack = [m for m in await drain(ipad) if m.get("type") == "diag.marker.ack"]
        folders = sorted((OUT / "recordings").glob("2*"))
        events = (folders[-1] / "evenements.jsonl").read_text(encoding="utf-8") if folders and (folders[-1] / "evenements.jsonl").exists() else ""
        check(ack and ack[0]["recording"] is True and '"repere"' in events and '"slave"' in events, f"Repère pendant un relevé : noté avec l'appareil ({ack})")

asyncio.run(server())


# ── 3. Page /combine (faux serveur /ws) ──────────────────────────────────────
sent, errors = [], []
CONFIG = {"type": "buttonbox.config", "buttons": {"pit_limiter": {"key": "L", "mode": "tap"}, "headlights": {"key": "H", "mode": "tap"},
          "starter": {"key": "S", "mode": "hold"}, "escape": {"key": "Esc", "mode": "tap"}}}


def fake_ws(route):
    def on_msg(raw):
        m = json.loads(raw); sent.append(m)
        if m.get("type") == "device.hello":
            # comme le vrai serveur : l'instantané race.state précède l'accueil (il part dès la connexion)
            route.send(json.dumps({"type": "race.state", "state": "live", "age": 5, "event": None, "forced": None, "auto_switch": True, "switch": False}))
            route.send(json.dumps({"type": "device.welcome", "role": "slave", "master": True, "masters": 1, "slaves": 1}))
            route.send(json.dumps(CONFIG))
        elif m.get("type") == "buttonbox.press" and m["action"] == "down":
            ok = m["button"] != "escape"
            route.send(json.dumps({"type": "buttonbox.ack", "button": m["button"], "action": "down", "ok": ok,
                                   "reason": "" if ok else "Le Mans Ultimate n'est pas au premier plan"}))
    route.on_message(on_msg)


with sync_playwright() as p:
    browser = p.chromium.launch(channel="msedge", headless=True)
    pg = browser.new_page(viewport={"width": 768, "height": 921}, device_scale_factor=2, has_touch=True)
    pg.on("pageerror", lambda e: errors.append(str(e)))
    pg.route_web_socket("**/ws?**", fake_ws)
    pg.goto(f"{BASE}/combine?token={TOKEN}")
    pg.wait_for_timeout(1200)
    ev = pg.evaluate
    check(ev("Combine.state.mode") == "active" and ev("Combine.state.tab") == "course", "course en cours à la connexion : onglet Course")
    keys = ev("Object.fromEntries([...document.querySelectorAll('.bbx .btn[data-b]')].map(b => [b.dataset.b, (b.querySelector('.key') || {}).textContent || null]))")
    check(keys["headlights"] == "H" and keys["escape"] == "Échap" and keys["wipers"] is None and keys["night"] is None,
          f"lettres des touches posées sur les boutons ({keys})")
    check(not ev("document.body.classList.contains('keys-on')"), "lettres masquées par défaut")
    tab = pg.locator("#nav [data-tab=course]").bounding_box()
    pg.mouse.move(tab["x"] + 50, tab["y"] + 30); pg.mouse.down(); pg.wait_for_timeout(750); pg.mouse.up()
    check(ev("document.body.classList.contains('keys-on')"), "appui long sur « Course » : lettres affichées")
    check(ev("Combine.state.tab") == "course", "l'appui long ne change pas d'onglet")
    pg.screenshot(path=str(OUT / "combine_keys.png"))

    n = len(sent)
    b = pg.locator("[data-b=headlights]").bounding_box()
    pg.mouse.move(b["x"] + 60, b["y"] + 40); pg.mouse.down(); pg.wait_for_timeout(120)
    presses = [m for m in sent[n:] if m.get("type") == "buttonbox.press"]
    check(presses == [{"type": "buttonbox.press", "button": "headlights", "action": "down"}], f"envoi dès que le doigt touche ({presses})")
    check(ev("document.querySelector('[data-b=headlights]').classList.contains('press')"), "retour visuel pendant l'appui")
    pg.mouse.up(); pg.wait_for_timeout(120)
    presses = [m["action"] for m in sent[n:] if m.get("type") == "buttonbox.press"]
    check(presses == ["down", "up"], f"relâchement envoyé quand le doigt se lève ({presses})")
    check(not ev("document.querySelector('#toast').classList.contains('show')"), "appui accepté : pas de message")

    pg.tap("[data-b=escape]"); pg.wait_for_timeout(250)
    check(ev("document.querySelector('#toast').classList.contains('show')") and "premier plan" in ev("document.querySelector('#toast').textContent"),
          "appui refusé : message affiché sur l'iPad")
    pg.screenshot(path=str(OUT / "combine_refus.png"))
    n = len(sent)
    pg.tap("[data-b=night]"); pg.wait_for_timeout(150)
    check(not [m for m in sent[n:] if m.get("type") == "buttonbox.press"], "Mode nuit : aucune touche envoyée au PC")
    browser.close()

check(not errors, f"aucune erreur JS ({errors})")
finish()
