"""Détection du jeu en cours (registre Steam + noms de processus), sans serveur."""
import importlib

from _common import check, finish
from core import shortcuts as s

s._SHORTCUTS_CONFIG = {"apps": [
    {"id": "deezer", "type": "app", "command": "Deezer.exe", "process_names": ["Deezer.exe"]},
    {"id": "lmu", "name": "Le Mans Ultimate", "type": "game", "command": 'start "" "steam://rungameid/2399420"', "process_names": []},
    {"id": "cs2", "name": "Counter-Strike 2", "type": "game", "command": 'start "" "steam://rungameid/730"', "process_names": []},
    {"id": "acc", "name": "ACC", "type": "game", "command": "acc.exe", "process_names": ["AC2-Win64-Shipping.exe"]},
]}


def scenario(appid, procs):
    s._read_steam_running_appid = lambda: appid
    s._running_process_names = lambda: {p.lower() for p in procs}
    return s.detect_running_game_sync()


check(scenario(0, []) is None, "rien de lancé → None")
check(scenario(730, []) == {"id": "cs2", "name": "Counter-Strike 2"}, "Steam RunningAppID=730 → CS2")
check(scenario(2399420, []) == {"id": "lmu", "name": "Le Mans Ultimate"}, "Steam RunningAppID → LMU")
check(scenario(999, []) is None, "jeu Steam non configuré → None")
check(scenario(0, ["ac2-win64-shipping.exe"]) == {"id": "acc", "name": "ACC"}, "process_names (casse ignorée) → ACC")
check(scenario(0, ["Deezer.exe"]) is None, "une app (pas un jeu) ne compte pas")

# Lecture réelle du registre : Steam présent ou non, ne doit jamais lever
importlib.reload(s)
appid = s._read_steam_running_appid()
check(isinstance(appid, int), f"lecture réelle du registre Steam sans exception (RunningAppID={appid})")
finish()
