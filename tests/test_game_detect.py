"""Détection du jeu en cours (registre Steam + noms de processus), sans serveur."""
import importlib

def _sans_debut(running):
    """Phase 8 : le jeu détecté porte aussi `started_at` (durée de session) ; ces tests comparent id + nom."""
    if running is not None:
        assert isinstance(running.get("started_at"), (int, float)) or running.get("started_at") is None
        running = {k: v for k, v in running.items() if k != "started_at"}
    return running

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
    s._steam_install_dir = lambda a: None            # pas de dossier d'installation Steam dans ces scénarios
    s._process_exe_table = lambda: []
    return _sans_debut(s.detect_running_game_sync())


check(scenario(0, []) is None, "rien de lancé → None")
# RunningAppID n'est cru que si Steam tourne (audit FUN-05 : valeur périmée après une fermeture brutale de Steam).
check(scenario(730, ["steam.exe"]) == {"id": "cs2", "name": "Counter-Strike 2"}, "Steam RunningAppID=730 (Steam ouvert) → CS2")
check(scenario(2399420, ["steam.exe"]) == {"id": "lmu", "name": "Le Mans Ultimate"}, "Steam RunningAppID (Steam ouvert) → LMU")
check(scenario(2399420, []) is None, "RunningAppID périmé, Steam fermé → aucun jeu (FUN-05)")
check(scenario(999, []) is None, "jeu Steam non configuré → None")
check(scenario(0, ["ac2-win64-shipping.exe"]) == {"id": "acc", "name": "ACC"}, "process_names (casse ignorée) → ACC")
check(scenario(0, ["Deezer.exe"]) is None, "une app (pas un jeu) ne compte pas")

# ── Jeu Steam retrouvé par son dossier d'installation (sans RunningAppID ni process_names) ──
import asyncio, os  # noqa: E402

LMU_DIR = r"C:\Steam\steamapps\common\Le Mans Ultimate"


def exe(path):
    return os.path.normcase(os.path.normpath(path))


def by_install_dir(table):
    s._read_steam_running_appid = lambda: 0
    s._running_process_names = lambda: set()
    s._steam_install_dir = lambda appid: LMU_DIR if appid == 2399420 else None
    s._process_exe_table = lambda: table
    return _sans_debut(s.detect_running_game_sync())


check(by_install_dir([(1111, "lmu.exe", exe(LMU_DIR + r"\Bin64\LMU.exe"))]) == {"id": "lmu", "name": "Le Mans Ultimate"},
      "processus lancé depuis le dossier d'installation Steam → LMU détecté")
check(by_install_dir([(2222, "other.exe", exe(LMU_DIR + r" 2\other.exe"))]) is None,
      "un dossier voisin au nom proche (« … Ultimate 2 ») n'est pas confondu")
check(by_install_dir([(3333, "steam.exe", exe(r"C:\Steam\steam.exe"))]) is None, "Steam lui-même n'est pas un jeu")
lmu = s._SHORTCUTS_CONFIG["apps"][1]
s._process_exe_table = lambda: [(1111, "lmu.exe", exe(LMU_DIR + r"\Bin64\LMU.exe")), (4444, "x.exe", exe(r"C:\Windows\x.exe"))]
check(s._game_pids(lmu) == {1111}, "_game_pids : seuls les processus du dossier du jeu")

s._windows_for_pids = lambda pids: [(10, 120 * 120), (11, 1920 * 1080), (12, 300 * 200)]
check(s._find_game_window(lmu) == 11, "fenêtre du jeu = la plus grande des fenêtres de ses processus")
s._windows_for_pids = lambda pids: []
check(s._find_game_window(lmu) is None, "aucune fenêtre → None")

# ── Application à plusieurs fenêtres (SimHub : fenêtres-outils minuscules « topmost » + fenêtre principale) ──
seen = {}


def fake_windows(pids):
    seen["pids"] = set(pids)
    return [(132930, 20 * 39), (68506, 20 * 39), (134056, 1600 * 1000)]    # les 2 minuscules passent devant dans l'ordre Z


s._process_exe_table = lambda: [(10, "simhubwpf.exe", exe(r"C:\SimHub\SimHubWPF.exe")), (11, "other.exe", exe(r"C:\x\other.exe"))]
s._windows_for_pids = fake_windows
check(s._find_window_for_process_names(["SimHubWPF.exe"]) == 134056 and seen["pids"] == {10},
      "SimHub : la fenêtre principale (1600x1000), pas une fenêtre-outil de 20x39 devant elle")
s._windows_for_pids = lambda pids: []
check(s._find_window_for_process_names(["SimHubWPF.exe"]) is None, "application sans fenêtre visible → None (elle sera lancée)")
check(s._find_window_for_process_names([]) is None, "aucun nom de processus → None")


# ── Clic sur un jeu : mis au premier plan s'il tourne, jamais relancé deux fois ──
async def launch(window, focus_ok, running):
    launched = []
    s._SHORTCUTS_CONFIG = {"apps": [lmu]}
    s._find_game_window = lambda g: window
    s._find_window_for_process_names = lambda names: None
    s.focus_real_window = lambda h: focus_ok
    s.detect_running_game_sync = lambda: ({"id": "lmu", "name": "Le Mans Ultimate"} if running else None)
    s.platform.system = lambda: "Windows"
    s.subprocess.Popen = lambda *a, **k: launched.append(a)
    return await s._launch_app_by_id("lmu"), launched


r, launched = asyncio.run(launch(window=77, focus_ok=True, running=True))
check(r["action"] == "focused" and not launched, "jeu lancé avec fenêtre : mis au premier plan, pas relancé")
r, launched = asyncio.run(launch(window=77, focus_ok=False, running=True))
check(r["action"] == "focus_failed" and "Alt" in r["message"] and not launched,
      "Windows refuse le premier plan : message clair (Alt + Tab), pas relancé")
r, launched = asyncio.run(launch(window=None, focus_ok=True, running=True))
check(r["action"] == "running" and not launched, "jeu en démarrage (pas encore de fenêtre) : pas relancé une 2e fois")
r, launched = asyncio.run(launch(window=None, focus_ok=True, running=False))
check(r["action"] == "launched" and len(launched) == 1, "jeu pas lancé : lancé normalement")

# Lecture réelle du registre : Steam présent ou non, ne doit jamais lever
importlib.reload(s)
appid = s._read_steam_running_appid()
check(isinstance(appid, int), f"lecture réelle du registre Steam sans exception (RunningAppID={appid})")
finish()
