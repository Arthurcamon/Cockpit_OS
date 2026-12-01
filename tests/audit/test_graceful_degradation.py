"""AUDIT — dégradation propre sans dépendances Windows (phase 3, test n°10) : le serveur démarre et répond avec winsdk /
pycaw / comtypes / pynput / hid ABSENTS (imports bloqués), puis avec les FAUX modules de tests/audit/fakes (qui
n'effectuent aucune action réelle). États explicites attendus, jamais de crash ni de données inventées (FUN-04).
"""
import asyncio
import json

import _hermetic as H
from _hermetic import check, note, xfail

H.use_sandbox()
import websockets  # noqa: E402


async def collect(path, sends=(), wait=2.0):
    msgs = []
    async with websockets.connect(H.WS_BASE + path, open_timeout=5) as w:
        for s in sends:
            await w.send(json.dumps(s))
        end = asyncio.get_event_loop().time() + wait
        while asyncio.get_event_loop().time() < end:
            try:
                msgs.append(json.loads(await asyncio.wait_for(w.recv(), 0.5)))
            except asyncio.TimeoutError:
                pass
            except Exception:                                  # noqa: BLE001
                break
    return msgs


def by_type(msgs, t):
    return [m for m in msgs if m.get("type") == t]


def scenario(label, fakes):
    print(f"\n══ {label} ══")
    H.start_server(fakes=fakes, log_level="info")
    tok = "?token=" + H.TOKEN
    check(H.http("GET", "/api/health")[0] == 200, "le serveur démarre et répond (/api/health)")
    msgs = asyncio.run(collect("/ws" + tok, [{"type": "media.state.request"}, {"type": "audio.state.request"}, {"type": "game.state.request"},
                                              {"type": "subscribe", "topics": ["system", "apps", "wifi"]}], wait=4.0))
    types = {m.get("type") for m in msgs}
    check({"system.connected", "media.state", "audio.state", "game.state", "system.state", "apps.state", "wifi.state"} <= types, f"tous les états attendus sont renvoyés ({sorted(types)})")
    media, audio, wifi = by_type(msgs, "media.state")[0], by_type(msgs, "audio.state")[0], by_type(msgs, "wifi.state")[0]
    rem = asyncio.run(collect("/ws/remote" + tok, wait=1.5))
    fz = asyncio.run(collect("/ws/fanatec" + tok, wait=1.5))
    check(rem and rem[0].get("type") == "remote.status", "canal Remote : état explicite « remote.status »")
    check(fz and fz[0].get("base", {}).get("status") in ("absent", "readonly", "connected"), f"canal Fanatec : état explicite de la base ({fz[0].get('base', {}).get('status') if fz else None})")
    log = H.server_log()
    check("Traceback" not in log, "aucune trace d'exception dans le journal du serveur au démarrage")
    return media, audio, wifi, rem[0], fz[0], log


# ── A. modules ABSENTS ───────────────────────────────────────────────────────
media, audio, wifi, rem, fz, log = scenario("modules Windows ABSENTS (imports bloqués)", fakes=())
check(rem["available"] is False, "Remote : available=false (pynput absent)")
check(fz["base"]["status"] == "absent", "Fanatec : base « absent » (hid absent)")
check("pycaw non installé" in log and "winsdk non installé" in log, "le journal annonce clairement les dépendances absentes")
check(media.get("source") == "simulation", f"média : source « simulation » explicite ({media.get('source')})")
sessions = audio.get("applications") or audio.get("apps") or []
check(not sessions and audio.get("unavailable") is True and audio.get("error"),
      f"FUN-04 : audio sans pycaw : {len(sessions)} session(s), état « indisponible » explicite envoyé ({audio.get('source')})")
bt = audio.get("bluetooth") or {}
check(bt.get("unavailable") is True and not bt.get("devices"), f"FUN-04 : Bluetooth sans winsdk : « indisponible », aucun appareil simulé ({[d.get('name') for d in (bt.get('devices') or [])][:3]})")
check(not (audio.get("output_devices") or []) and not (audio.get("input_devices") or []), "FUN-04 : aucun périphérique audio simulé envoyé sous Windows")
H.stop_server()

# ── B. FAUX modules présents ───────────────────────────────────────────────────
media, audio, wifi, rem, fz, log = scenario("FAUX modules pynput / pycaw / comtypes / winsdk / hid (aucune action réelle)", fakes=("pynput", "pycaw", "comtypes", "winsdk", "hid"))
check(rem["available"] is True, "Remote : available=true avec le faux pynput")
check("pycaw chargé" in log and "winsdk chargé" in log, "le journal annonce les dépendances chargées (fausses)")
check(media.get("source") == "windows" and media.get("status") == "stopped", f"média avec faux winsdk (aucune session) : état « windows / stopped » sans crash ({media.get('source')}/{media.get('status')})")
check(fz["base"]["status"] == "absent", "Fanatec avec faux hid sans périphérique : base « absent »")
check(not (audio.get("applications") or audio.get("apps")), "audio avec faux pycaw (aucune session) : liste vide, pas de session inventée")
H.stop_server()
H.finish()
