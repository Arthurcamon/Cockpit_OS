"""Consommation du PC pendant le jeu (2026-12-15) : listes Bluetooth / audio à la demande, lecture du volume allégée,
priorité réduite pendant une séance. Sans matériel : faux périphériques, aucun PowerShell lancé."""
import asyncio
import sys

import psutil

from _common import check, finish

import core.app as app
from core import perf
from services import windows_audio as wa

# ── Listes d'appareils (deux PowerShell) : seulement quand une page les affiche ──
svc = wa.WindowsAudioService()
calls = []
svc._refresh_pnp_devices_sync = lambda: calls.append(1)
svc._read_windows_state_sync = lambda: {"type": "audio.state"}


async def devices():
    for _ in range(3):
        await svc.get_full_state()
    await asyncio.sleep(0.2)
    check(calls == [], f"lecture ordinaire : aucune énumération PowerShell ({len(calls)})")
    await svc.get_full_state(devices=True)
    await svc.get_full_state(devices=True)
    await asyncio.sleep(0.2)
    check(len(calls) == 1, f"page Réglages du PC ouverte : une énumération, pas plus d'une toutes les 30 s ({len(calls)})")


asyncio.run(devices())


# ── La tâche de fond ne demande les listes que si l'onglet Setup est ouvert (abonnement « wifi ») ──
class Clients:
    client_count, open = 1, False

    def has_subscribers(self, topic):
        return topic == "wifi" and self.open

    async def broadcast(self, *args, **kw):
        pass


async def polling():
    asked = []

    async def fake_state(devices=False):
        asked.append(devices)
        return {"type": "audio.state", "n": len(asked)}

    real_ws, real_state, real_interval = app.ws_manager, wa.windows_audio_service.get_full_state, perf.audio_interval
    app.ws_manager, wa.windows_audio_service.get_full_state, perf.audio_interval = Clients(), fake_state, lambda: 0.05
    task = asyncio.create_task(app._audio_polling_task())
    await asyncio.sleep(0.2)
    closed = list(asked)
    app.ws_manager.open = True
    asked.clear()
    await asyncio.sleep(0.2)
    task.cancel()
    app.ws_manager, wa.windows_audio_service.get_full_state, perf.audio_interval = real_ws, real_state, real_interval
    check(closed and not any(closed) and asked and asked[-1] is True, f"listes demandées seulement onglet ouvert ({closed[:3]} {asked[-3:]})")


asyncio.run(polling())

# ── Rythme du volume : 2 s pendant une séance, 0,5 s sinon ──
real = perf.in_session
perf.in_session = lambda: False
check(perf.audio_interval() == 0.5, f"hors séance ({perf.audio_interval()})")
perf.in_session = lambda: True
check(perf.audio_interval() == 2.0, f"en séance ({perf.audio_interval()})")
perf.in_session = real

# ── Priorité du serveur (Windows) : réduite pendant une séance, normale sinon (sinon un jeu lancé d'ici en hériterait) ──
if sys.platform == "win32":
    me = psutil.Process()
    perf.apply_priority(True)
    check(me.nice() == psutil.BELOW_NORMAL_PRIORITY_CLASS, f"en séance : priorité inférieure à la normale ({me.nice()})")
    perf.apply_priority(False)
    check(me.nice() == psutil.NORMAL_PRIORITY_CLASS, f"séance finie : priorité normale ({me.nice()})")


# ── Sessions audio : sans reconstruire la fiche complète du périphérique (80 ms par lecture) ──
class Manager:
    def GetSessionEnumerator(self):
        return self

    def GetCount(self):
        return 2

    def GetSession(self, i):
        return type("Ctl", (), {"QueryInterface": lambda self, iid: f"session {i}"})()


class Iface:
    def QueryInterface(self, iid):
        return Manager()


class Device:
    def Activate(self, *args):
        return Iface()


class NoFullDevice:
    @staticmethod
    def GetAllSessions():
        raise AssertionError("GetAllSessions de pycaw reconstruit tout le périphérique")


if wa.PYCAW_AVAILABLE:
    real_utils, real_session = wa.AudioUtilities, wa.AudioSession
    wa.AudioUtilities, wa.AudioSession = NoFullDevice, lambda ctl: ctl
    one = wa.WindowsAudioService()
    one._default_render_endpoint = lambda: Device()
    got = one._sessions()
    check(got == ["session 0", "session 1"], f"sessions lues directement sur la sortie par défaut ({got})")
    wa.AudioUtilities = type("Fallback", (), {"GetAllSessions": staticmethod(lambda: ["repli"])})
    one._default_render_endpoint = lambda: (_ for _ in ()).throw(OSError("sortie illisible"))
    check(one._sessions() == ["repli"], "sortie illisible : lecture habituelle de pycaw")
    wa.AudioUtilities, wa.AudioSession = real_utils, real_session

# ── App compagnon : une connexion réutilisée (≈ 400 ms de processeur par requête auparavant) ──
import logging
import time

from _common import PORT, start_server, wait_until_up
from companion_app import api
from config import settings

settings.PORT = PORT

server = start_server()
try:
    wait_until_up()
    api.request("GET", "/api/race-state")
    t0 = time.process_time()
    answers = [api.request("GET", "/api/race-state").status_code for _ in range(10)]
    spent = time.process_time() - t0
    check(answers == [200] * 10 and spent < 1.0, f"10 requêtes de l'app compagnon : {spent:.2f} s de processeur (avant : ≈ 4 s)")
finally:
    server.kill()

# ── App compagnon : on n'interroge que ce qui est à l'écran ──
import tkinter as tk

root = tk.Tk()
root.geometry("200x100+3000+3000")
frame = tk.Frame(root, width=50, height=50)
frame.pack()
ticks = []
api.poll_while_visible(frame, 100, lambda: ticks.append(time.monotonic()))


def spin(seconds):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        root.update()
        time.sleep(0.01)


spin(0.7)
check(len(ticks) >= 4, f"à l'écran : rafraîchi régulièrement ({len(ticks)})")
root.withdraw()
spin(0.3)
ticks.clear()
spin(0.7)
check(ticks == [], f"fenêtre cachée : plus aucun appel ({len(ticks)})")
root.deiconify()
spin(0.7)
check(len(ticks) >= 2, f"fenêtre rouverte : reprise ({len(ticks)})")
root.destroy()

# ── Journal du serveur : pas de ligne pour les requêtes répétées qui réussissent ──
import main

main.build_config(lambda *a: None)


def kept(method, path, status):
    record = logging.LogRecord("uvicorn.access", logging.INFO, "", 0, '%s - "%s %s HTTP/%s" %d', ("127.0.0.1:1", method, path, "1.1", status), None)
    return all(f(record) for f in logging.getLogger("uvicorn.access").filters)


check(logging.getLogger("uvicorn.access").filters, "un filtre est posé sur le journal des requêtes")
for path in ("/telemetry/ingest", "/api/race-state?token=x", "/api/recorder?token=x", "/api/devices?token=x"):
    check(not kept("GET", path, 200), f"non journalisée : {path.split('?')[0]}")
check(kept("POST", "/telemetry/ingest", 403), "une trame refusée reste visible")
check(kept("POST", "/api/race-state/force?token=x&state=live", 200) and kept("GET", "/api/devices/abc/kick?token=x", 200), "les actions restent visibles")

finish()
