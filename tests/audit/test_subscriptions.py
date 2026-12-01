"""AUDIT — abonnements et tâches de fond (phase 3, test n°3) : les flux coûteux ne tournent qu'avec des abonnés.

En processus ; services remplacés par des compteurs ; `asyncio.sleep` accéléré (périodes réelles 0,5 à 3 s ramenées à 50 ms).
"""
import asyncio
import json
import types

import _hermetic as H
from _hermetic import check, xfail

H.use_sandbox()
H.quiet()
import core.app as A  # noqa: E402
import core.websocket as W  # noqa: E402
from core import shortcuts  # noqa: E402
from services import process_monitor, system_monitor, wifi_service, windows_audio, windows_media  # noqa: E402

REAL_SLEEP = asyncio.sleep
COUNT = {k: 0 for k in ("system", "apps", "wifi", "media", "audio", "game")}


def counter(key, ret):
    async def f(*a, **k):
        COUNT[key] += 1
        return ret
    return f


system_monitor.system_monitor_service.refresh_state = counter("system", {"type": "system.state"})
process_monitor.process_monitor_service.refresh_state = counter("apps", {"type": "apps.state"})
wifi_service.wifi_service.refresh_state = counter("wifi", {"type": "wifi.state", "n": 1})
windows_media.windows_media_service.get_current_state = counter("media", {"type": "media.state"})
windows_audio.windows_audio_service.get_full_state = counter("audio", {"type": "audio.state"})
shortcuts.refresh_game_state = counter("game", {"type": "game.state", "running": None})


class FakeWS:
    def __init__(self):
        self.client = types.SimpleNamespace(host="127.0.0.1")
        self.sent = []

    async def accept(self):
        pass

    async def send_text(self, t):
        self.sent.append(json.loads(t))

    async def close(self, code=1000):
        pass


async def window(seconds=0.6):
    before = dict(COUNT)
    await REAL_SLEEP(seconds)
    return {k: COUNT[k] - before[k] for k in COUNT}


async def main():
    real_sleep = asyncio.sleep

    async def fast(d, *a, **k):
        return await real_sleep(min(d, 0.05))
    asyncio.sleep = fast
    tasks = [asyncio.create_task(f()) for f in (A._media_polling_task, A._audio_polling_task, A._system_polling_task,
                                               A._apps_polling_task, A._wifi_polling_task, A._game_state_polling_task)]
    try:
        d = await window()
        check(all(v == 0 for v in d.values()), f"aucun client : AUCUN sondage ne s'exécute ({d})")
        ws = FakeWS()
        await W.ws_manager.connect(ws)
        d = await window()
        check(d["media"] > 3 and d["audio"] > 3 and d["game"] > 3, f"1 client sans abonnement : média, audio et jeu sondés ({d['media']}, {d['audio']}, {d['game']} ticks)")
        check(d["system"] == 0 and d["apps"] == 0 and d["wifi"] == 0, f"1 client sans abonnement : système, apps, Wi-Fi NON sondés ({d['system']}, {d['apps']}, {d['wifi']})")
        W.ws_manager.set_topics(ws, {"system"})
        d = await window()
        check(d["system"] > 3 and d["apps"] == 0 and d["wifi"] == 0, f"abonné « system » seul : seul le système est sondé ({d['system']}, {d['apps']}, {d['wifi']})")
        check(any(m.get("type") == "system.state" for m in ws.sent) and not any(m.get("type") == "apps.state" for m in ws.sent), "le client ne reçoit que les messages de ses sujets")
        W.ws_manager.set_topics(ws, {"system", "apps", "wifi"})
        d = await window()
        check(d["system"] > 3 and d["apps"] > 3 and d["wifi"] > 0, f"abonné aux 3 sujets : tous sondés ({d['system']}, {d['apps']}, {d['wifi']})")
        # le diff-check : un état inchangé n'est pas rediffusé (média, audio, Wi-Fi) — mesuré sur ws (≥ 40 ticks écoulés)
        media_msgs = [m for m in ws.sent if m.get("type") == "media.state"]
        audio_msgs = [m for m in ws.sent if m.get("type") == "audio.state"]
        wifi_msgs = [m for m in ws.sent if m.get("type") == "wifi.state"]
        sys_msgs = [m for m in ws.sent if m.get("type") == "system.state"]
        check(len(media_msgs) == 1 and len(audio_msgs) == 1 and len(wifi_msgs) == 1, f"état média/audio/Wi-Fi inchangé : diffusé UNE fois seulement ({len(media_msgs)}, {len(audio_msgs)}, {len(wifi_msgs)} messages pour des dizaines de ticks)")
        xfail("PERF-03", len(sys_msgs) <= 1, f"état système identique rediffusé à chaque tick ({len(sys_msgs)} messages) : pas de diff-check (voulu pour les sparklines, voir PERF-03)")
        W.ws_manager.set_topics(ws, set())
        await real_sleep(0.15)
        d = await window()
        check(d["system"] == 0 and d["apps"] == 0 and d["wifi"] == 0, f"désabonnement : les 3 sondages s'arrêtent ({d['system']}, {d['apps']}, {d['wifi']})")
        W.ws_manager.set_topics(ws, {"system", "apps", "wifi"})
        W.ws_manager.disconnect(ws)
        await real_sleep(0.15)
        d = await window()
        check(all(v == 0 for v in d.values()), f"client déconnecté : plus aucun sondage ({d})")
    finally:
        asyncio.sleep = real_sleep
        for t in tasks:
            t.cancel()
        await asyncio.gather(*tasks, return_exceptions=True)


async def survive():
    """ASY-09 (infirmé) : une exception dans un service n'arrête pas définitivement la tâche de fond."""
    state = {"n": 0}
    real_sleep = asyncio.sleep

    async def flaky(*a, **k):
        state["n"] += 1
        if state["n"] <= 3:
            raise RuntimeError("panne simulée")
        return {"type": "system.state"}
    system_monitor.system_monitor_service.refresh_state = flaky

    async def fast(d, *a, **k):
        return await real_sleep(min(d, 0.02))
    asyncio.sleep = fast
    ws = FakeWS()
    await W.ws_manager.connect(ws)
    W.ws_manager.set_topics(ws, {"system"})
    t = asyncio.create_task(A._system_polling_task())
    await real_sleep(0.5)
    asyncio.sleep = real_sleep
    t.cancel()
    await asyncio.gather(t, return_exceptions=True)
    W.ws_manager.disconnect(ws)
    return state["n"], any(m.get("type") == "system.state" for m in ws.sent)


asyncio.run(main())
n, delivered = asyncio.run(survive())
check(n > 3 and delivered, f"ASY-09 : après 3 pannes consécutives du service, la tâche de fond continue et diffuse à nouveau ({n} appels)")
H.finish()
