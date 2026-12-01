"""AUDIT — protocole WebSocket /ws (phase 3, tests n°2 et 3) : EN PROCESSUS, services mockés, aucun effet sur le PC.

Chaque type de message de `core/websocket.py::_HANDLERS` est joué avec une charge valide, invalide et manquante.
Les services (média, audio, Wi-Fi, Deezer…) sont remplacés par des enregistreurs : rien n'est lancé, aucune commande
système n'est exécutée. `pyautogui` est le FAUX de tests/audit/fakes (il enregistre, n'envoie rien).
"""
import asyncio
import json
import sys
import time
import types

import _hermetic as H
from _hermetic import check, note, xfail

H.use_sandbox(fakes=("pyautogui",))
from fastapi import WebSocketDisconnect  # noqa: E402

H.quiet()

import core.websocket as W  # noqa: E402
import pyautogui as fake_pag  # noqa: E402
from core import shortcuts  # noqa: E402
from services import deezer_api, deezer_player, process_monitor, system_monitor, wifi_service, windows_audio, windows_media  # noqa: E402

GENERIC = "Erreur interne du serveur — voir les logs du PC"
CALLS = []


class FakeWS:
    def __init__(self):
        self.inbox = asyncio.Queue()
        self.sent = []
        self.client = types.SimpleNamespace(host="127.0.0.1")

    async def accept(self):
        pass

    async def receive_text(self):
        item = await self.inbox.get()
        if item is None:
            raise WebSocketDisconnect()
        return item

    async def send_text(self, text):
        self.sent.append(json.loads(text))

    async def close(self, code=1000):
        pass


def rec(name, ret=None, delay=0.0, raises=None):
    async def f(*a, **k):
        CALLS.append((name, a, k))
        if delay:
            await asyncio.sleep(delay)
        if raises:
            raise raises
        return ret(*a, **k) if callable(ret) else ret
    return f


def install_fakes():
    media, audio, wifi = windows_media.windows_media_service, windows_audio.windows_audio_service, wifi_service.wifi_service
    media.handle_command = rec("media.handle_command", {"type": "media.updated"})
    media.get_current_state = rec("media.get_current_state", {"type": "media.state", "title": "t", "status": "stopped"})
    audio.handle_command = rec("audio.handle_command", {"type": "audio.volume.updated", "value": 0.5})
    audio.get_full_state = rec("audio.get_full_state", {"type": "audio.state", "master_volume": 0.5})
    wifi.handle_command = rec("wifi.handle_command", {"type": "wifi.updated", "enabled": True})
    wifi.refresh_state = rec("wifi.refresh_state", {"type": "wifi.state", "enabled": True})
    wifi.get_current_state = rec("wifi.get_current_state", {"type": "wifi.state", "enabled": True})
    system_monitor.system_monitor_service.get_current_state = rec("system.get_current_state", {"type": "system.state", "components": []})
    process_monitor.process_monitor_service.get_current_state = rec("apps.get_current_state", {"type": "apps.state", "apps": []})
    shortcuts.refresh_game_state = rec("game.refresh", {"type": "game.state", "running": None})
    d = deezer_api.deezer_api_service
    d.search = rec("deezer.search", [{"id": 1}])
    d.get_user_playlists = rec("deezer.playlists", [{"id": 2}])
    d.get_playlist_tracks = rec("deezer.playlist_tracks", ([{"id": 3}], True))
    d.get_artist_albums = rec("deezer.artist_albums", [{"id": 4}])
    d.get_album_tracks = rec("deezer.album_tracks", [{"id": 5}])
    deezer_player.deezer_player_service.play_track = rec("deezer.play_track", {"type": "deezer.player.launched"})


async def session(messages, wait=0.4, ws=None):
    ws = ws or FakeWS()
    task = asyncio.create_task(W.handle_websocket(ws))
    await asyncio.sleep(0.05)
    for m in messages:
        await ws.inbox.put(m if isinstance(m, str) else json.dumps(m))
    await asyncio.sleep(wait)
    await ws.inbox.put(None)
    await asyncio.wait_for(task, 5)
    return ws


def types_of(ws):
    return [m.get("type") for m in ws.sent]


async def main():
    install_fakes()
    base_tasks = len(asyncio.all_tasks())

    print("\n— Charges valides : chaque type de message atteint son service")
    valid = [
        ({"type": "media.command", "command": "toggle"}, "media.handle_command", "media.updated"),
        ({"type": "audio.command", "command": "audio.volume.set", "value": 0.5}, "audio.handle_command", "audio.volume.updated"),
        ({"type": "bluetooth.command", "command": "bluetooth.scan"}, "audio.handle_command", "audio.volume.updated"),
        ({"type": "wifi.command", "command": "wifi.toggle", "enabled": True}, "wifi.handle_command", "wifi.updated"),
        ({"type": "media.state.request"}, "media.get_current_state", "media.state"),
        ({"type": "audio.state.request"}, "audio.get_full_state", "audio.state"),
        ({"type": "game.state.request"}, "game.refresh", "game.state"),
        ({"type": "deezer.search", "query": "daft", "filter": "track"}, "deezer.search", "deezer.search.results"),
        ({"type": "deezer.playlists"}, "deezer.playlists", "deezer.playlists.results"),
        ({"type": "deezer.playlist.tracks", "playlist_id": 7}, "deezer.playlist_tracks", "deezer.playlist.tracks.results"),
        ({"type": "deezer.artist.albums", "artist_id": 8}, "deezer.artist_albums", "deezer.artist.albums.results"),
        ({"type": "deezer.album.tracks", "album_id": 9}, "deezer.album_tracks", "deezer.album.tracks.results"),
        ({"type": "deezer.play", "track_id": 3, "title": "t", "source": "search"}, "deezer.play_track", "deezer.player.launched"),
    ]
    for msg, svc, reply in valid:
        CALLS.clear()
        ws = await session([msg])
        check(any(c[0] == svc for c in CALLS) and reply in types_of(ws), f"{msg['type']} valide → service « {svc} » appelé, réponse « {reply} »")
    CALLS.clear()
    ws = await session([{"type": "subscribe", "topics": ["system", "apps", "wifi", "bidon"]}])
    check({"system.state", "apps.state", "wifi.state"} <= set(types_of(ws)), "subscribe valide → état initial des 3 sujets envoyé, sujet inconnu « bidon » ignoré")

    print("\n— Charges invalides ou manquantes : la connexion survit, erreur générique sans détail interne")
    bad = [{"type": t} for t in ("media.command", "audio.command", "bluetooth.command", "wifi.command", "deezer.search", "deezer.playlist.tracks",
                                  "deezer.artist.albums", "deezer.album.tracks", "deezer.play", "subscribe")]
    bad += [{"type": "audio.command", "command": "audio.volume.set", "value": "abc"}, {"type": "deezer.search", "query": 123, "filter": None},
            {"type": "subscribe", "topics": 5}, {"type": "subscribe", "topics": "system"}, {"type": "deezer.play", "track_id": "1; alert(1)"}]
    windows_audio.windows_audio_service.handle_command = rec("audio.handle_command", raises=ValueError("could not convert string to float: 'abc' DETAIL_SECRET"))
    ws = await session(bad + [{"type": "media.state.request"}], wait=0.8)
    msgs = ws.sent
    errs = [m for m in msgs if m.get("type") == "error"]
    check("media.state" in types_of(ws), f"après {len(bad)} messages invalides, la connexion répond encore (media.state.request)")
    check(all(e["message"] in (GENERIC, "Format JSON invalide") or e["message"].startswith(("Type de message", "Message « ")) for e in errs), f"toutes les erreurs sont génériques ou de validation ({len(errs)} erreur(s))")
    check("DETAIL_SECRET" not in json.dumps(msgs) and "Traceback" not in json.dumps(msgs), "aucun détail interne ni trace dans les réponses")
    install_fakes()
    check(sum(e["message"] == GENERIC for e in errs) == 0,
          f"ASY-07 : un message invalide est rejeté par une validation claire, pas par une erreur interne ({sum(e['message'] == GENERIC for e in errs)} erreur(s) interne(s) génériques sur {len(bad)} messages)")
    check(sum(e["message"].startswith("Message « ") for e in errs) >= 8, f"ASY-07 : les messages invalides reçoivent un refus explicite ({sum(e['message'].startswith('Message « ') for e in errs)} refus « Message … invalide »)")
    CALLS.clear()
    install_fakes()
    ws = await session([{"type": "audio.command", "command": "audio.volume.set", "value": 0.4}, {"type": "audio.command", "command": "audio.volume.set", "value": float("nan")},
                        {"type": "subscribe", "topics": [["x"]]}, {"type": "x", "command": ["liste"]}, {"type": ["liste"]}, {"type": "media.state.request"}])
    check(any(c[0] == "audio.handle_command" for c in CALLS) and "media.state" in types_of(ws), "ASY-07 : un volume valide passe, la connexion survit à NaN, à une liste imbriquée et à un type non hachable")

    print("\n— Messages mal formés")
    ws = await session(["pas du json", json.dumps([1, 2]), json.dumps({"x": 1}), json.dumps({"type": "inconnu.type"}), json.dumps({"type": "media.state.request"})])
    check("Format JSON invalide" in [m.get("message") for m in ws.sent], "JSON invalide → « Format JSON invalide »")
    check(any((m.get("message") or "").startswith("Type de message non reconnu") for m in ws.sent), "type inconnu ou absent → « Type de message non reconnu »")
    check("media.state" in types_of(ws), "la connexion reste utilisable après des messages mal formés")

    print("\n— Ordre dans une même file (lane) et parallélisme entre files")
    order = []

    async def slow_volume(data):
        await asyncio.sleep({1: 0.25, 2: 0.05, 3: 0.01}[data["n"]])
        order.append(data["n"])
        return {"type": "audio.volume.updated", "value": data["n"]}
    windows_audio.windows_audio_service.handle_command = slow_volume
    ws = await session([{"type": "audio.command", "command": "audio.mute.toggle", "n": n} for n in (1, 2, 3)], wait=0.7)
    check(order == [1, 2, 3], f"3 commandes successives d'une même file sont exécutées dans l'ordre d'envoi malgré des durées inverses ({order})")
    order.clear()
    ws = await session([{"type": "audio.command", "command": "audio.volume.set", "value": 0.1, "n": n} for n in (1, 2, 3)], wait=0.7)
    check(order == [1, 3], f"3 réglages de volume en rafale : le premier est exécuté, le 2e (périmé) est écarté, le DERNIER est appliqué en dernier ({order})")
    t0 = time.perf_counter()
    done = {}

    async def slow_search(q, f):
        await asyncio.sleep(0.5)
        done["search"] = time.perf_counter() - t0
        return []

    async def fast_media(c, d):
        done["media"] = time.perf_counter() - t0
        return {"type": "media.updated"}
    deezer_api.deezer_api_service.search = slow_search
    windows_media.windows_media_service.handle_command = fast_media
    await session([{"type": "deezer.search", "query": "a", "filter": "track"}, {"type": "media.command", "command": "toggle"}], wait=0.8)
    check(done.get("media", 9) < 0.2 and done.get("search", 0) >= 0.45, f"une recherche lente (0,5 s) ne retarde pas une commande média ({done.get('media', 0):.2f} s)")
    install_fakes()

    print("\n— Déconnexion brutale : aucune connexion ni tâche résiduelle")
    ws = FakeWS()
    windows_audio.windows_audio_service.handle_command = rec("audio.handle_command", {"type": "audio.volume.updated"}, delay=2.0)
    task = asyncio.create_task(W.handle_websocket(ws))
    await asyncio.sleep(0.05)
    await ws.inbox.put(json.dumps({"type": "subscribe", "topics": ["system"]}))
    await ws.inbox.put(json.dumps({"type": "audio.command", "command": "audio.volume.set"}))
    await asyncio.sleep(0.15)
    check(W.ws_manager.client_count == 1 and W.ws_manager.has_subscribers("system"), "client connecté et abonné à « system »")
    await ws.inbox.put(None)
    await asyncio.wait_for(task, 3)
    await asyncio.sleep(0.2)
    check(W.ws_manager.client_count == 0 and not W.ws_manager.has_subscribers("system"), "après la coupure : 0 client, abonnement supprimé")
    left = [t for t in asyncio.all_tasks() if t is not asyncio.current_task() and not t.done()]
    check(len(left) <= base_tasks, f"aucune tâche de traitement restante après la coupure ({len(left)} tâche(s) vivante(s))")
    install_fakes()

    print("\n— ASY-01 : la tâche de chargement complet d'une playlist n'est pas annulée au départ du client")
    state = {"full_done": False}

    async def gpt(pid, limit=100):
        if limit >= 2000:
            await asyncio.sleep(0.5)
            state["full_done"] = True
        return ([{"id": 1}], True)
    deezer_api.deezer_api_service.get_playlist_tracks = gpt
    ws = FakeWS()
    task = asyncio.create_task(W.handle_websocket(ws))
    await asyncio.sleep(0.05)
    await ws.inbox.put(json.dumps({"type": "deezer.playlist.tracks", "playlist_id": 1}))
    await asyncio.sleep(0.15)
    await ws.inbox.put(None)
    await asyncio.wait_for(task, 3)
    await asyncio.sleep(0.8)
    check(not state["full_done"], "ASY-01 : la tâche « chargement complet » est annulée avec le client (full_done=" + str(state["full_done"]) + ")")
    check(not [t for t in asyncio.all_tasks() if t.get_name() == "deezer-playlist-full" and not t.done()], "ASY-01 : aucune tâche de chargement de playlist ne survit au client")
    from core import background as _bg  # noqa: E402
    done_flag = []

    async def _bg_job():
        await asyncio.sleep(0.05)
        done_flag.append(1)
    job = _bg.spawn(_bg_job(), name="essai")
    import gc  # noqa: E402
    gc.collect()
    await asyncio.sleep(0.15)
    check(done_flag == [1] and job not in _bg._tasks, "ASY-01 : spawn() garde la tâche jusqu'à sa fin (même après un passage du ramasse-miettes), puis l'oublie")
    install_fakes()

    print("\n— ASY-02 : file d'une même lane sans plafond")
    windows_audio.windows_audio_service.handle_command = rec("audio.handle_command", {"type": "audio.volume.updated"}, delay=0.02)
    ws = FakeWS()
    task = asyncio.create_task(W.handle_websocket(ws))
    await asyncio.sleep(0.05)
    CALLS.clear()
    for i in range(300):
        await ws.inbox.put(json.dumps({"type": "audio.command", "command": "audio.volume.set", "value": i / 300}))
    await asyncio.sleep(0.4)
    pending = len([t for t in asyncio.all_tasks() if not t.done()]) - base_tasks
    await ws.inbox.put(None)
    await asyncio.wait_for(task, 3)
    await asyncio.sleep(0.3)
    applied = [c[1][0]["value"] for c in CALLS if c[0] == "audio.handle_command"]
    check(pending <= 20, f"ASY-02 : {pending} tâche(s) en attente pour 300 réglages de volume envoyés en rafale (coalescence « le dernier gagne »)")
    check(len(applied) <= 30 and applied and abs(applied[-1] - 299 / 300) < 1e-9, f"ASY-02 : {len(applied)} réglage(s) appliqué(s) sur 300, le DERNIER est bien celui qui compte (valeur finale {applied[-1] if applied else None:.3f})")
    install_fakes()
    CALLS.clear()
    media_slow = rec("media.handle_command", {"type": "media.updated"}, delay=0.05)
    windows_media.windows_media_service.handle_command = lambda c, d: media_slow(c, d)
    ws = FakeWS()
    task = asyncio.create_task(W.handle_websocket(ws))
    await asyncio.sleep(0.05)
    for i in range(300):
        await ws.inbox.put(json.dumps({"type": "media.command", "command": "next", "n": i}))
    await asyncio.sleep(0.4)
    pending2 = len([t for t in asyncio.all_tasks() if not t.done()]) - base_tasks
    check(pending2 <= getattr(W, "_MAX_PENDING_PER_CLIENT", 64) + 5, f"ASY-02 : plafond de {getattr(W, "_MAX_PENDING_PER_CLIENT", 64)} messages en attente par client sur une file non coalescée ({pending2} tâche(s) pour 300 messages)")
    check(any((m.get("message") or "").startswith("Trop de commandes") for m in ws.sent), "ASY-02 : le client est prévenu (« Trop de commandes en attente ») quand le plafond est atteint")
    await ws.inbox.put(None)
    await asyncio.wait_for(task, 3)
    install_fakes()
    CALLS.clear()
    ws = await session([{"type": "audio.command", "command": "audio.app.volume.set", "pid": 1, "name": "A", "value": 0.1},
                        {"type": "audio.command", "command": "audio.app.volume.set", "pid": 2, "name": "B", "value": 0.2}], wait=0.3)
    check(sorted(c[1][0]["name"] for c in CALLS if c[0] == "audio.handle_command") == ["A", "B"], "ASY-02 : deux applications différentes ne s'écrasent pas (une file par application)")
    install_fakes()

    print("\n— EXE-08 / ASY-03 : game.action via le service pynput (factice), refus si le jeu n'est pas au premier plan")
    from services import remote_input  # noqa: E402
    fake_pag.RECORD.clear()
    sent_keys = []
    real_run_shortcut, real_avail, real_fg = remote_input.remote_input_service.run_shortcut, remote_input.PYNPUT_AVAILABLE, getattr(shortcuts, "game_is_foreground_sync", None)
    remote_input.remote_input_service.run_shortcut = lambda name: sent_keys.append(name)
    remote_input.PYNPUT_AVAILABLE = True
    shortcuts.game_is_foreground_sync = lambda: (True, "")
    ws = await session([{"type": "game.action", "action": "escape", "key": "Escape"}, {"type": "game.action", "action": "exit"}])
    ack = [m for m in ws.sent if m.get("type") == "game.action.ack"]
    check(sent_keys == ["escape", "close_window"], f"escape → touche Échap ; exit → Alt+F4 : transmis au service pynput (FAUX) : {sent_keys}")
    check(len(ack) == 2 and all(a["status"] == "ok" for a in ack), "acquittement « ok » pour les deux actions")
    check(fake_pag.RECORD == [], "EXE-08 : pyautogui n'est plus jamais appelé")

    sent_keys.clear()
    shortcuts.game_is_foreground_sync = lambda: (False, "« Le Mans Ultimate » n'est pas la fenêtre au premier plan : fermeture refusée")
    ws = await session([{"type": "game.action", "action": "exit"}])
    errs8 = [m for m in ws.sent if m.get("type") == "error"]
    check(sent_keys == [] and errs8 and "premier plan" in errs8[0]["message"] and not [m for m in ws.sent if m.get("type") == "game.action.ack"],
          f"EXE-08 : « exit » refusé tant que le jeu n'est pas au premier plan (aucune touche envoyée, erreur explicite : {errs8[0]['message'] if errs8 else None})")
    ws = await session([{"type": "game.action", "action": "escape"}])
    check(sent_keys == ["escape"], "EXE-08 : « escape » n'est pas soumis à la règle du premier plan")

    sent_keys.clear()
    remote_input.PYNPUT_AVAILABLE = False
    ws = await session([{"type": "game.action", "action": "escape"}, {"type": "game.action", "action": "exit"}])
    errs8 = [m for m in ws.sent if m.get("type") == "error"]
    check(sent_keys == [] and len(errs8) == 2 and all("pynput" in e["message"] for e in errs8) and not [m for m in ws.sent if m.get("type") == "game.action.ack"],
          "EXE-08 : sans pynput, plus de faux « ok » : une erreur explicite par action")
    remote_input.PYNPUT_AVAILABLE = True
    ws = await session([{"type": "game.action", "action": "format_c"}, {"type": "game.action"}])
    errs8 = [m for m in ws.sent if m.get("type") == "error"]
    check(sent_keys == [] and len(errs8) == 2, "EXE-08 : action inconnue ou absente → erreur, aucune touche")

    remote_input.remote_input_service.run_shortcut = lambda name: (time.sleep(0.3), sent_keys.append(name))
    shortcuts.game_is_foreground_sync = lambda: (time.sleep(0.2), (True, ""))[1]
    gaps = []

    async def ticker():
        last = time.perf_counter()
        for _ in range(40):
            await asyncio.sleep(0.01)
            now = time.perf_counter()
            gaps.append(now - last)
            last = now
    tk = asyncio.create_task(ticker())
    await session([{"type": "game.action", "action": "exit"}], wait=0.8)
    await tk
    check(max(gaps) < 0.1 and sent_keys == ["close_window"], f"ASY-03 : pendant un « exit » (0,2 s de vérification + 0,3 s d'envoi bloquants) la boucle asyncio n'est pas gelée (pire retard {max(gaps) * 1000:.0f} ms)")
    remote_input.remote_input_service.run_shortcut, remote_input.PYNPUT_AVAILABLE, shortcuts.game_is_foreground_sync = real_run_shortcut, real_avail, real_fg

    print("\n— EXE-08 : game_is_foreground_sync (vraie fonction, lecture seule de la fenêtre au premier plan)")
    import ctypes  # noqa: E402
    u32 = ctypes.windll.user32
    fg_pid = ctypes.c_ulong()
    u32.GetWindowThreadProcessId(u32.GetForegroundWindow(), ctypes.byref(fg_pid))
    gdef = {"id": "gx", "name": "Jeu de test", "type": "game"}
    saved_cfg, saved_detect, saved_pids = shortcuts._SHORTCUTS_CONFIG, shortcuts.detect_running_game_sync, shortcuts._game_pids
    shortcuts._SHORTCUTS_CONFIG = {"apps": [gdef], "macros": []}
    shortcuts.detect_running_game_sync = lambda: None
    if real_fg is None:
        check(False, "EXE-08 : core.shortcuts.game_is_foreground_sync n'existe pas (aucune vérification du premier plan)")
        real_fg = lambda: (True, "")      # noqa: E731 — la suite du bloc n'a alors rien à vérifier
    ok0, why0 = real_fg()
    check(not ok0 and "Aucun jeu" in why0, f"aucun jeu lancé → refus ({why0})")
    shortcuts.detect_running_game_sync = lambda: {"id": "gx", "name": "Jeu de test"}
    shortcuts._game_pids = lambda g: {fg_pid.value} if fg_pid.value else {-1}
    ok1, why1 = real_fg()
    check(ok1 or not fg_pid.value, f"jeu lancé dont un processus possède la fenêtre au premier plan → autorisé ({why1 or 'ok'})")
    shortcuts._game_pids = lambda g: {-12345}
    ok2, why2 = real_fg()
    check(not ok2 and "premier plan" in why2, f"jeu lancé mais une AUTRE fenêtre est au premier plan → refus ({why2})")
    shortcuts._SHORTCUTS_CONFIG, shortcuts.detect_running_game_sync, shortcuts._game_pids = saved_cfg, saved_detect, saved_pids

    print("\n— ASY-07 : core/remote.py : valeurs absurdes (NaN, Infinity) et exceptions de thread")
    import logging  # noqa: E402
    import core.remote as remote_mod  # noqa: E402
    check(all(remote_mod._num(v) == 0.0 for v in (float("nan"), float("inf"), float("-inf"), True, None, "x", [1])) and remote_mod._num(5) == 5.0 and remote_mod._num(10 ** 9) == remote_mod._MAX_STEP,
          "_num : NaN, ±Infinity, booléen, texte → 0 ; nombre normal conservé ; valeur énorme bornée")
    moves = []
    real_move, real_scroll = remote_input.remote_input_service.move, remote_input.remote_input_service.scroll
    remote_input.remote_input_service.move = lambda dx, dy: moves.append((dx, dy))
    remote_input.remote_input_service.scroll = lambda dy: moves.append(("s", dy))
    try:
        for bad_v in (float("nan"), float("inf"), float("-inf"), 1e999):
            remote_mod._dispatch({"type": "mouse.move", "dx": bad_v, "dy": bad_v})
            remote_mod._dispatch({"type": "mouse.scroll", "dy": bad_v})
        ok_dispatch = True
    except Exception as e:  # noqa: BLE001
        ok_dispatch = False
        note(f"exception : {e!r}")
    check(ok_dispatch and all(m in ((0.0, 0.0), ("s", 0)) for m in moves), f"ASY-07 : mouvement et molette avec NaN / Infinity : aucune exception, déplacement nul ({len(moves)} appels)")
    remote_input.remote_input_service.move, remote_input.remote_input_service.scroll = real_move, real_scroll
    logging.disable(logging.NOTSET)
    seen = []

    class _Cap(logging.Handler):
        def emit(self, r):
            seen.append(r.getMessage())
    cap = _Cap()
    logging.getLogger("core.remote").addHandler(cap)
    real_click = remote_input.remote_input_service.click

    def boom(button):
        raise RuntimeError("clic impossible DEMO")
    remote_input.remote_input_service.click = boom
    remote_mod._dispatch({"type": "mouse.click", "button": "left"})
    await asyncio.sleep(0.2)
    remote_input.remote_input_service.click = real_click
    logging.getLogger("core.remote").removeHandler(cap)
    H.quiet()
    check(any("clic impossible DEMO" in s for s in seen), "ASY-07 : l'exception d'un clic exécuté en thread est journalisée (elle n'était jamais lue)")

    print("\n— EXE-12 (infirmé) : aucun texte libre n'atteint le JavaScript envoyé à Deezer")
    player = deezer_player.DeezerCDPPlayer()
    sent_js = []

    async def fake_targets(force_refresh=False):
        return [{"type": "page", "url": "https://www.deezer.com/fr/", "title": "Deezer", "webSocketDebuggerUrl": "ws://x"}]

    async def fake_eval(target, js):
        sent_js.append(js)
        return True, None
    player._list_cdp_targets = fake_targets
    player._find_deezer_target = lambda targets: targets[0]
    player._cdp_eval = fake_eval
    hostile = "1');alert(1);//"
    cases = [dict(track_id=hostile, source="search"), dict(track_id=5, source="playlist", playlist_id=hostile, index=hostile),
             dict(track_id=5, source="album", album_id=hostile), dict(track_id=5, source="queue_isolated", queue_track_ids=[1, hostile, "2", None])]
    results = [await player.play_track(auto_launch=False, **c) for c in cases]
    joined = "\n".join(sent_js)
    check("alert(1)" not in joined and hostile not in joined, f"aucune des 4 charges hostiles n'apparaît dans les {len(sent_js)} script(s) JS injecté(s)")
    check(results[0]["type"] == "deezer.player.error", "track_id hostile → erreur « ID de piste invalide »")


print("\n— ASY-08 : disconnect appelé deux fois")
w = FakeWS()
asyncio.run(W.ws_manager.connect(w))
W.ws_manager.disconnect(w)
try:
    W.ws_manager.disconnect(w)
    ok = True
except Exception:                                              # noqa: BLE001
    ok = False
check(ok and W.ws_manager.client_count == 0, "un second disconnect ne lève pas d'exception et ne corrompt pas le compteur")

print("\n— ASY-04 / ASY-05 / ASY-06 : configuration d'Uvicorn et boucles (analyse statique du bac à sable)")
main_src = (H.sandbox() / "main.py").read_text(encoding="utf-8")
import config as _cfg  # noqa: E402
sys.path.insert(0, str(H.sandbox()))
import main as _main  # noqa: E402
_uv = _main.build_config(object()) if hasattr(_main, "build_config") else None
check(_uv is not None and _uv.ws_ping_interval == _cfg.settings.WS_PING_INTERVAL and _uv.ws_ping_timeout == _cfg.settings.WS_PING_TIMEOUT and (_uv.ws_ping_interval or 0) > 0,
      f"ASY-04 : Uvicorn est configuré avec les pings WebSocket de config (intervalle {getattr(_uv, 'ws_ping_interval', None)} s, délai {getattr(_uv, 'ws_ping_timeout', None)} s ; WS_PING_* enfin utilisés)")
check("ws_ping_interval=None" not in main_src and _cfg.settings.WS_PING_TIMEOUT >= 15, "ASY-04 : pings non désactivés dans main.py ; délai de réponse large (≥ 15 s) pour tolérer un appel Windows qui occupe la boucle")
check(_uv is not None and not _uv.reload and "reload=" not in main_src and "signal.signal" not in main_src, "ASY-05 : plus de reload= inopérant ni de handlers de signaux écrasés par Uvicorn")
import re  # noqa: E402
n_loops = sum(len(re.findall(r"asyncio\.get_event_loop\(\)", p.read_text(encoding="utf-8", errors="replace"))) for d in ("core", "services") for p in (H.sandbox() / d).glob("*.py"))
check(n_loops == 0, f"ASY-06 : {n_loops} appel(s) à asyncio.get_event_loop() dans core/ et services/ (remplacés par get_running_loop)")
n_create = sum(len(re.findall(r"(?<![\w.])asyncio\.create_task\(", p.read_text(encoding="utf-8", errors="replace"))) for p in (H.sandbox() / "core" / "websocket.py",))
check(n_create == 2, f"ASY-01 : core/websocket.py ne garde que les 2 create_task référencées des files ({n_create}) ; les autres passent par spawn_for")

asyncio.run(main())

print("\n— ASY-04 : un client qui ne répond plus aux pings est retiré (serveur réel, configuration de main.py, pings 1 s / 1 s)")
import base64  # noqa: E402
import os  # noqa: E402
import socket  # noqa: E402

H.start_server(via_main=True, extra_env={"COCKPIT_WS_PING_INTERVAL": "1", "COCKPIT_WS_PING_TIMEOUT": "1", "PORT": str(H.PORT)})


def device_count():
    code, body = H.http("GET", "/api/devices", headers=H.bearer())
    return len(json.loads(body)) if code == 200 else -1


check(device_count() == 0, "serveur de test démarré, aucun appareil connecté")
silent = socket.create_connection(("127.0.0.1", H.PORT), timeout=5)
silent.sendall((f"GET /ws?token={H.TOKEN} HTTP/1.1\r\nHost: 127.0.0.1:{H.PORT}\r\nUpgrade: websocket\r\nConnection: Upgrade\r\n"
                f"Sec-WebSocket-Key: {base64.b64encode(os.urandom(16)).decode()}\r\nSec-WebSocket-Version: 13\r\n\r\n").encode())
resp = silent.recv(4096)
check(b" 101 " in resp.split(b"\r\n")[0], "client « fantôme » connecté (poignée de main 101) : il ne répondra à aucun ping")
from websockets.sync.client import connect as ws_connect  # noqa: E402
alive = ws_connect(f"{H.WS_BASE}/ws?token={H.TOKEN}", open_timeout=5)
time.sleep(0.5)
check(device_count() == 2, f"2 clients comptés au départ (fantôme + client normal) : {device_count()}")
deadline = time.time() + 12
while time.time() < deadline and device_count() != 1:
    time.sleep(0.5)
check(device_count() == 1, f"ASY-04 : le client fantôme est retiré en quelques secondes ; le client qui répond aux pings reste ({device_count()} client(s))")
try:
    alive.send(json.dumps({"type": "media.state.request"}))
    check(True, "ASY-04 : le client normal fonctionne toujours")
except Exception as e:  # noqa: BLE001
    check(False, f"ASY-04 : le client normal fonctionne toujours ({e!r})")
silent.close()
alive.close()
H.stop_server()
H.finish()
