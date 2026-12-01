"""Deezer CDP — sondage rapide du port et lancement automatique — tests SANS Deezer ni serveur.

Un port local libre joue le rôle du port de débogage ; le lancement de Deezer est simulé
(subprocess.Popen et la détection du processus sont remplacés) : rien n'est lancé pour de vrai.

Lancer :  python tests/test_deezer_cdp.py
"""
import asyncio
import socket
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from services import deezer_player as dzmod                      # noqa: E402
from services.deezer_player import DeezerCDPPlayer               # noqa: E402

failures = []


def check(cond, label):
    print(("  OK   " if cond else "  ÉCHEC ") + label)
    if not cond:
        failures.append(label)


def free_port():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


class FakePopen:
    calls = []

    def __init__(self, args, **kw):
        FakePopen.calls.append((list(args), kw))


async def main():
    port = free_port()
    dz = DeezerCDPPlayer(cdp_port=port)

    print("\nSondage du port CDP fermé : rapide et retenu")
    t0 = time.monotonic()
    first = await dz.is_cdp_reachable()
    d1 = time.monotonic() - t0
    t0 = time.monotonic()
    second = await dz.is_cdp_reachable()
    d2 = time.monotonic() - t0
    check(first is False and d1 < 1.0, f"port fermé : False en {d1:.2f} s (avant : ~2,4 s)")
    check(second is False and d2 < 0.05, f"2e appel : instantané ({d2 * 1000:.0f} ms, échec retenu)")

    print("\nstart_with_cdp : jamais de lancement par-dessus un Deezer déjà ouvert")
    real = (dzmod._deezer_running, dzmod._find_deezer_exe, dzmod.subprocess.Popen)
    try:
        dzmod.subprocess.Popen = FakePopen
        dzmod._find_deezer_exe = lambda: r"C:\Fake\Deezer.exe"

        dzmod._deezer_running = lambda: True
        check(await dz.start_with_cdp() == "running_without_cdp" and not FakePopen.calls,
              "Deezer ouvert sans le port : rien n'est lancé (« running_without_cdp »)")

        dzmod._deezer_running = lambda: False
        dzmod._find_deezer_exe = lambda: None
        check(await dz.start_with_cdp() == "not_found" and not FakePopen.calls, "Deezer .exe introuvable : « not_found »")

        dzmod._find_deezer_exe = lambda: r"C:\Fake\Deezer.exe"
        check(await dz.start_with_cdp() == "launched" and len(FakePopen.calls) == 1, "Deezer fermé : lancé (« launched »)")
        args = FakePopen.calls[0][0]
        check(args == [r"C:\Fake\Deezer.exe", f"--remote-debugging-port={port}"], f"avec le bon drapeau : {args[1]}")
        dzmod._deezer_running = lambda: True            # il démarre : le processus existe maintenant
        check(await dz.start_with_cdp() == "launched" and len(FakePopen.calls) == 1,
              "2e demande pendant le démarrage : pas de second lancement")

        srv = await asyncio.start_server(lambda r, w: w.close(), "127.0.0.1", port)
        try:
            check(await dz.start_with_cdp() == "ready", "port qui répond : « ready »")
        finally:
            srv.close()
            await srv.wait_closed()

        print("\nplay_track : Deezer fermé -> lancé, le morceau part tout seul une fois prêt")
        dz2 = DeezerCDPPlayer(cdp_port=free_port())
        FakePopen.calls.clear()
        dzmod._deezer_running = lambda: False
        res = await dz2.play_track(track_id=123, title="Test", source="playlist", playlist_id=9, index=4)
        check(res["type"] == "deezer.player.error" and res.get("launching") and "se lancera tout seul" in res["message"],
              "réponse immédiate : « il démarre... le morceau se lancera tout seul » (la connexion n'est pas bloquée)")
        check(len(FakePopen.calls) == 1, "Deezer lancé une seule fois")
        played = []

        async def fake_wait(timeout=0):
            return True

        async def fake_play(**kw):
            played.append(kw)
            return {"type": "deezer.player.launched"}

        dz2._wait_ready = fake_wait
        dz2.play_track = fake_play                      # remplace la vraie lecture pour la relance automatique
        await asyncio.wait_for(dz2._autoplay_task, 5)
        check(len(played) == 1 and played[0]["track_id"] == 123 and played[0]["playlist_id"] == 9 and played[0]["index"] == 4
              and played[0]["auto_launch"] is False, "le morceau demandé est relancé automatiquement (sans re-lancer Deezer)")

        print("\nplay_track : Deezer ouvert sans le port -> message clair, aucun lancement")
        dz3 = DeezerCDPPlayer(cdp_port=free_port())
        FakePopen.calls.clear()
        dzmod._deezer_running = lambda: True
        res = await dz3.play_track(track_id=1, title="x", source="search")
        check(res["type"] == "deezer.player.error" and "déjà ouvert" in res["message"] and not FakePopen.calls,
              "message : fermer Deezer, il sera relancé au prochain morceau ; rien n'est lancé ni fermé")
    finally:
        dzmod._deezer_running, dzmod._find_deezer_exe, dzmod.subprocess.Popen = real


asyncio.run(main())
print()
if failures:
    print(f"{len(failures)} ÉCHEC(S) :")
    for f in failures:
        print("  -", f)
    sys.exit(1)
print("TOUS LES TESTS PASSENT")
