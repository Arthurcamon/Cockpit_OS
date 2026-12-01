"""AUDIT — exécution et privilèges (phase 3, tests n°4-5) : injection PowerShell, tâche élevée, fermeture de PID,
WMI trop lent, jeu fantôme. Tout est en processus ; `subprocess.run` est remplacé par un enregistreur (aucune commande
PowerShell réelle n'est lancée) ; la fermeture de PID ne vise que des processus FILS créés par le test.
"""
import asyncio
import json
import os
import subprocess
import sys
import time
import types

import _hermetic as H
from _hermetic import check, note, xfail

H.use_sandbox()
H.quiet()
import psutil  # noqa: E402
from fastapi import HTTPException  # noqa: E402

from core import setup as setup_mod  # noqa: E402
from core import shortcuts  # noqa: E402
from services import system_monitor, wifi_service, windows_audio  # noqa: E402

CMDS = []


def fake_run(args, *a, **k):
    CMDS.append((list(args) if isinstance(args, (list, tuple)) else [args], k))
    return types.SimpleNamespace(returncode=0, stdout="", stderr="")


real_run = subprocess.run
subprocess.run = fake_run                      # `import subprocess` dans les services : même module
check(subprocess.run is fake_run, "garde-fou : subprocess.run est un enregistreur (aucune commande réelle)")

print("\n— EXE-01 : identifiant d'appareil audio inséré dans une commande PowerShell")
svc = windows_audio.WindowsAudioService()
hostile = "x'; Write-Output INJECTION; '"
LEGIT = "SWD\\MMDEVAPI\\{0.0.0.00000000}.{aaaa-bbbb}"
svc._cached_real_outputs = [{"id": LEGIT, "name": "Haut-parleurs", "active": False}]
svc._cached_real_inputs = []
CMDS.clear()
svc._set_active_device(hostile, "output")
check(CMDS == [], "EXE-01 : un identifiant hostile (absent de la liste énumérée) ne déclenche AUCUN appel PowerShell")
svc._set_active_device("inconnu-mais-sans-danger", "output")
check(CMDS == [], "EXE-01 : un identifiant inconnu ne déclenche aucun appel PowerShell")
CMDS.clear()
svc._set_active_device(LEGIT, "output")
joined = " ".join(" ".join(c[0]) for c in CMDS)
check(len(CMDS) == 1 and CMDS[0][0][0] == "powershell", "un appel PowerShell est construit pour un appareil énuméré (enregistré, non exécuté)")
check(LEGIT not in joined and (CMDS[0][1].get("env") or {}).get("COCKPIT_PNP_ID") == LEGIT, "EXE-01 : l'identifiant passe par une variable d'environnement, jamais dans le texte de la commande")

print("\n— EXE-03 : SSID Wi-Fi inséré dans une commande PowerShell")
CMDS.clear()
wifi_service.wifi_service._connect_sync("$(Start-Process calc)")
joined = " ".join(" ".join(c[0]) for c in CMDS)
check(len(CMDS) == 1 and CMDS[0][0][:3] == ["netsh", "wlan", "connect"] and "powershell" not in joined.lower(),
      "EXE-03 : le SSID « $(…) » est passé en argument de netsh (aucun interpréteur PowerShell) : " + joined[-70:])
check(CMDS[0][0][3:] == ["name=$(Start-Process calc)", "ssid=$(Start-Process calc)"], "EXE-03 : le SSID reste un texte, un seul argument par champ")
CMDS.clear()
for bad in ("", "   ", "x" * 33, "ab\ncd", "ab\x00cd", None, 42):
    ok, _ = wifi_service.wifi_service._connect_sync(bad)
    check(ok is False, f"EXE-03 : SSID invalide {bad!r} refusé")
check(CMDS == [], "EXE-03 : aucun appel netsh pour un SSID invalide")
CMDS.clear()
wifi_service.wifi_service._connect_sync("é" * 16)
check(len(CMDS) == 1, "EXE-03 : un SSID de 32 octets exactement (16 caractères accentués) reste accepté")
CMDS.clear()
wifi_service.wifi_service._connect_sync('Réseau "piégé"')
check(CMDS and '"piégé"' not in " ".join(CMDS[0][0]), "les guillemets doubles du SSID sont retirés (comportement actuel conservé)")

print("\n— EXE-11 : PowerShell sans -NoProfile, identifiants Deezer insérés dans le chemin de l'API")
CMDS.clear()
svc._set_active_device(LEGIT, "output")
check(CMDS and "-NoProfile" in CMDS[0][0], f"EXE-11 : PowerShell lancé avec -NoProfile (changement de sortie) : {CMDS[0][0][:3] if CMDS else None}")
CMDS.clear()
windows_audio._get_windows_audio_devices()
windows_audio._get_windows_bluetooth_devices()
check(len(CMDS) == 2 and all(c[0][:2] == ["powershell", "-NoProfile"] for c in CMDS), f"EXE-11 : les 2 énumérations PnP (audio, Bluetooth) utilisent -NoProfile ({len(CMDS)} appels)")
from services import deezer_api  # noqa: E402
paths = []


class FakeClient:
    async def get(self, path, params=None):
        paths.append(path)
        return {"data": [], "tracks": {"data": []}}


deezer_api.deezer_api_service._client = FakeClient()
for call, arg in ((deezer_api.deezer_api_service.get_artist_albums, "../user/me"), (deezer_api.deezer_api_service.get_album_tracks, "1/../../x")):
    try:
        asyncio.run(call(arg))
    except Exception:                                          # noqa: BLE001
        pass
check(paths == [], f"EXE-11 : identifiants Deezer non numériques refusés, aucune requête émise ({paths})")
for call, arg in ((deezer_api.deezer_api_service.get_artist_albums, "42"), (deezer_api.deezer_api_service.get_album_tracks, 7), (deezer_api.deezer_api_service.get_artist, " 5 ")):
    asyncio.run(call(arg))
check(paths == ["/artist/42/albums", "/album/7/tracks", "/artist/5"], f"EXE-11 : identifiants numériques normalisés dans le chemin ({paths})")
paths.clear()
for arg in ("-3", "0", "1.5", "1e3", "abc", "1/2", None, ""):
    asyncio.run(deezer_api.deezer_api_service.get_album(arg))
    asyncio.run(deezer_api.deezer_api_service.get_playlist_tracks(arg))
check(paths == [], f"EXE-11 : négatifs, décimaux, notation scientifique, texte et vide refusés ({paths})")
from services import steam_covers  # noqa: E402
dls = []


async def _fake_search(name):
    return 1


async def _fake_dl(appid, dest):
    dls.append(dest.name)
    return False


steam_covers._search_appid, steam_covers._download_cover = _fake_search, _fake_dl
asyncio.run(steam_covers.fetch_missing_covers([{"id": "../../evil", "name": "A"}, {"id": "a/b", "name": "B"}, {"id": "forza_horizon_5", "name": "C"}]))
check(dls == ["forza_horizon_5.jpg"], f"EXE-11 : un identifiant de jeu avec « / » ou « .. » n'écrit jamais hors du dossier des jaquettes ({dls})")

print("\n— EXE-05 : bascule d'un périphérique PnP via la tâche élevée")
calls = []
windows_audio._run_elevated_pnp_action = lambda instance_id, enable: (calls.append((instance_id, enable)) or (True, ""))
svc2 = windows_audio.WindowsAudioService()
svc2._cached_real_bt = [{"id": "BTHENUM\\DEV_AABBCC", "name": "WH-1000XM4", "connected": True}]
svc2._set_bluetooth_connected("BTHENUM\\DEV_AABBCC", False)
check(calls == [("BTHENUM\\DEV_AABBCC", False)], "un appareil Bluetooth connu est transmis à la tâche élevée (mock)")
calls.clear()
svc2._set_bluetooth_connected("PCI\\VEN_8086&DEV_1234\\CARTE_RESEAU", False)
r = svc2._set_bluetooth_connected("PCI\\VEN_8086&DEV_1234\\CARTE_RESEAU", False)
check(calls == [] and r[0] is False, f"EXE-05 : un identifiant inconnu (carte réseau) est refusé avant la tâche élevée ; transmis : {calls}")
svc2._cached_real_bt.append({"id": "PCI\\VEN_8086&DEV_1234\\CARTE_RESEAU", "name": "piège", "connected": True})
svc2._set_bluetooth_connected("PCI\\VEN_8086&DEV_1234\\CARTE_RESEAU", False)
check(calls == [], "EXE-05 : même présent dans la liste en cache, un identifiant qui n'est pas BTHENUM/BTHLE\\DEV_ est refusé")
svc2._set_bluetooth_connected("BTHENUM\\DEV_FFFFFF", False)
check(calls == [], "EXE-05 : un identifiant BTHENUM bien formé mais jamais énuméré est refusé")
svc2._cached_real_bt = []
svc2._set_bluetooth_connected("BTHENUM\\DEV_AABBCC", False)
check(calls == [], "EXE-05 : liste Bluetooth vide (avant la 1re énumération) : rien n'est transmis à la tâche élevée")

print("\n— EXE-04 : fermeture de processus (processus FILS du test uniquement)")


def child():
    return subprocess.Popen([sys.executable, "-c", "import time; time.sleep(120)"]) if False else real_popen([sys.executable, "-c", "import time; time.sleep(120)"])


real_popen = subprocess.Popen
from services import process_monitor  # noqa: E402


def liste_affichee(*pids):
    """Simule la liste « applications ouvertes » du serveur (état en cache du moniteur de processus)."""
    process_monitor.process_monitor_service._cached_state = {"type": "apps.state", "apps": [{"pid": p, "name": f"app{p}"} for p in pids]}


c1 = child()
liste_affichee(c1.pid)
try:
    asyncio.run(setup_mod.close_app(c1.pid))
    time.sleep(1.0)
    check(c1.poll() is not None, "PID d'un processus fils → terminé (comportement attendu)")
except Exception as e:                                       # noqa: BLE001
    check(False, f"fermeture du fils : exception {e!r}")
finally:
    if c1.poll() is None:
        c1.kill()
liste_affichee(999999)
try:
    asyncio.run(setup_mod.close_app(999999))
    check(False, "PID affiché mais déjà disparu → 404")
except HTTPException as e:
    check(e.status_code == 404, f"PID affiché mais déjà disparu → {e.status_code}")
real_process = psutil.Process
psutil.Process = lambda pid=None: (_ for _ in ()).throw(psutil.AccessDenied(pid))
liste_affichee(4)
try:
    asyncio.run(setup_mod.close_app(4))
    check(False, "processus protégé → 403")
except HTTPException as e:
    check(e.status_code == 403, f"processus protégé (AccessDenied simulé) → {e.status_code}")
psutil.Process = real_process
closed = []
setup_mod._close_process_sync = lambda pid: closed.append(pid)
try:
    asyncio.run(setup_mod.close_app(os.getpid()))
except HTTPException:
    pass
liste_affichee(os.getpid(), os.getppid())          # même s'ils figuraient dans la liste affichée, ils restent protégés
check(os.getpid() not in closed, "EXE-04 : fermer le PID du serveur lui-même est refusé (même présent dans la liste)")
closed.clear()
try:
    asyncio.run(setup_mod.close_app(os.getppid()))
except HTTPException:
    pass
check(os.getppid() not in closed, "EXE-04 : fermer le processus parent (compagnon / console) est refusé")
closed.clear()
try:
    asyncio.run(setup_mod.close_app(1234567))
except HTTPException:
    pass
check(closed == [], "EXE-04 : un PID absent de la liste des applications affichées est refusé (403)")
try:
    asyncio.run(setup_mod.close_app(1234567))
except HTTPException as e:
    check(e.status_code == 403, f"EXE-04 : refus = HTTP {e.status_code} avec explication « {e.detail[:60]} »")

print("\n— FUN-01 : la commande WMI dure 3,5 s, le délai du code est de 3 s")
SAMPLE = json.dumps({"PercentProcessorTime": 9, "PercentProcessorPerformance": 106, "MaxClockSpeed": 3600, "CpuName": "CPU test", "NumberOfCores": 6,
                     "NumberOfLogicalProcessors": 12, "L2CacheSize": 3072, "L3CacheSize": 16384, "VirtualizationFirmwareEnabled": False,
                     "Processes": 224, "Threads": 3048, "Disks": []})


def slow_wmi(args, *a, **k):
    if k.get("timeout") is not None and k["timeout"] < 3.5:
        raise subprocess.TimeoutExpired(args, k["timeout"])
    return types.SimpleNamespace(returncode=0, stdout=SAMPLE, stderr="")


system_monitor.subprocess = types.SimpleNamespace(run=slow_wmi, CREATE_NO_WINDOW=0, TimeoutExpired=subprocess.TimeoutExpired, DEVNULL=subprocess.DEVNULL, PIPE=subprocess.PIPE)


async def wmi():
    s = system_monitor.SystemMonitorService() if hasattr(system_monitor, "SystemMonitorService") else system_monitor.system_monitor_service
    s._last_wmi_check_at = 0.0
    s._maybe_refresh_wmi_stats()
    await asyncio.sleep(0.8)
    return s
s = asyncio.run(wmi())
check(getattr(s, "_cpu_physical_cores", None) == 6 and getattr(s, "_wmi_thread_count", None) == 3048,
      f"FUN-01 : commande WMI de 3,5 s (mesure réelle 3,2-4,1 s) : cœurs={getattr(s, '_cpu_physical_cores', None)} threads={getattr(s, '_wmi_thread_count', None)} renseignés")
check(getattr(system_monitor, "_WMI_TIMEOUT_S", 3) >= 8, f"FUN-01 : délai WMI = {getattr(system_monitor, '_WMI_TIMEOUT_S', 3)} s (≥ 2 × le pire cas mesuré de 4,1 s)")
import logging as _lg  # noqa: E402
_recs = []


class _H(_lg.Handler):
    def emit(self, r):
        _recs.append(r)


system_monitor.logger.addHandler(_H())
system_monitor.logger.setLevel(_lg.DEBUG)
system_monitor.subprocess.run = lambda args, *a, **k: (_ for _ in ()).throw(subprocess.TimeoutExpired(args, 10))
s_fail = system_monitor.SystemMonitorService()


async def _fail_three_times():
    for _ in range(3):
        s_fail._last_wmi_check_at = 0.0
        s_fail._maybe_refresh_wmi_stats()
        await asyncio.sleep(0.4)
_lg.disable(_lg.NOTSET)                                      # H.quiet() coupe les journaux : on les rouvre le temps de ce contrôle
try:
    asyncio.run(_fail_three_times())
finally:
    _lg.disable(_lg.CRITICAL)
warns = [r for r in _recs if r.levelno == _lg.WARNING and "WMI" in r.getMessage()]
check(len(warns) == 1, f"FUN-01 : 3 échecs WMI consécutifs → une seule alerte visible (warning), pas de répétition ({len(warns)})")

system_monitor.subprocess.run = lambda args, *a, **k: types.SimpleNamespace(returncode=0, stdout=SAMPLE, stderr="")
s_fast = asyncio.run(wmi())
check(getattr(s_fast, "_cpu_physical_cores", None) == 6 and getattr(s_fast, "_wmi_thread_count", None) == 3048,
      "témoin : avec une commande WMI rapide, cœurs et threads sont bien renseignés (le défaut vient bien du délai)")

print("\n— FUN-05 : « jeu en cours » fantôme avec une clé de registre Steam périmée")
shortcuts._SHORTCUTS_CONFIG = {"apps": [{"id": "lmu", "name": "Le Mans Ultimate", "type": "game", "command": "steam://rungameid/2399420", "process_names": []}], "macros": []}
shortcuts._read_steam_running_appid = lambda: 2399420
shortcuts._pids_in_dir = lambda d: set()
shortcuts._running_process_names = lambda: {"explorer.exe", "python.exe"}
res_closed = shortcuts.detect_running_game_sync()
check(res_closed is None, f"FUN-05 : Steam fermé (aucun steam.exe), RunningAppID=2399420 périmé → aucun jeu annoncé (obtenu : {res_closed})")
shortcuts._running_process_names = lambda: {"explorer.exe", "steam.exe"}
check((shortcuts.detect_running_game_sync() or {}).get("id") == "lmu", "Steam ouvert + RunningAppID : le jeu est bien détecté (cas nominal conservé)")
shortcuts._read_steam_running_appid = lambda: 0
check(shortcuts.detect_running_game_sync() is None, "RunningAppID = 0 → aucun jeu")

print("\n— FUN-04 : Windows sans pycaw ni winsdk : aucune donnée simulée, états explicites, commandes refusées")
import time as _t  # noqa: E402
check(windows_audio.IS_WINDOWS and not windows_audio.PYCAW_AVAILABLE and not windows_audio.WINSDK_RADIO_AVAILABLE, "contexte : Windows, pycaw et winsdk absents")
svc4 = windows_audio.WindowsAudioService()
svc4._last_pnp_fetch_time = _t.time()                    # pas d'énumération PnP réelle pendant ce test
st = asyncio.run(svc4.get_full_state())
check(st.get("unavailable") is True and st.get("source") == "unavailable" and st.get("error") and st.get("applications") == [], f"FUN-04 : audio.state « indisponible » explicite, zéro session ({st.get('source')}, {len(st.get('applications') or [])} session)")
check("master_volume" not in st, "FUN-04 : aucun volume général inventé")
check(st["output_devices"] == [] and st["input_devices"] == [], "FUN-04 : aucun périphérique audio inventé (listes vides tant que l'énumération réelle n'a pas abouti)")
bt4 = st["bluetooth"]
check(bt4.get("unavailable") is True and bt4["devices"] == [] and not bt4["enabled"], f"FUN-04 : Bluetooth « indisponible » explicite, aucun appareil inventé ({bt4})")
svc4._cached_real_bt = [{"id": "BTHENUM\\DEV_AABBCC", "name": "Casque réel", "connected": True}]
check([d["name"] for d in asyncio.run(svc4.get_full_state())["bluetooth"]["devices"]] == ["Casque réel"], "FUN-04 : les appareils Bluetooth réellement énumérés restent affichés")
for cmd in ("audio.volume.set", "audio.mute.toggle", "audio.app.volume.set", "audio.app.mute.toggle"):
    r4 = asyncio.run(svc4.handle_command({"command": cmd, "value": 0.2, "pid": 1234, "name": "Deezer"}))
    check(r4.get("type") == "error" and "pycaw" in r4.get("message", ""), f"FUN-04 : « {cmd} » refusée avec un message clair (au lieu d'un faux succès) : {r4.get('type')}")
check(svc4._sim_volume == 0.65 and svc4._sim_apps[0]["volume"] == 1.0, "FUN-04 : l'état simulé n'a pas été modifié par ces commandes")

subprocess.run = real_run
H.finish()
