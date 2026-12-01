"""AUDIT — actions système, lancement d'applications, macros, focus (phase 3, tests n°4 et partie du n°5).

TOUT est mocké : `ctypes` et `subprocess` du module `core.shortcuts` sont remplacés par des enregistreurs AVANT
tout appel. Aucune action réelle (verrouillage, veille, déconnexion, redémarrage, extinction, lancement) n'est
possible : on vérifie la commande CONSTRUITE et l'enchaînement, pas son exécution.
"""
import asyncio
import json
import subprocess as real_subprocess
import types

import _hermetic as H
from _hermetic import check, xfail

H.use_sandbox()
H.quiet()
from fastapi.testclient import TestClient  # noqa: E402

from core import shortcuts  # noqa: E402
from core.app import create_app  # noqa: E402

CALLS = []


def recorder(name, ret=None):
    def f(*a, **k):
        CALLS.append((name, a, k))
        if isinstance(ret, BaseException):
            raise ret
        return ret
    return f


class FakeProc:
    pid = 4242


fake_user32 = types.SimpleNamespace(LockWorkStation=recorder("LockWorkStation", 1), ExitWindowsEx=recorder("ExitWindowsEx", 1))
fake_powrprof = types.SimpleNamespace(SetSuspendState=recorder("SetSuspendState", 1))
fake_ctypes = types.SimpleNamespace(windll=types.SimpleNamespace(user32=fake_user32, powrprof=fake_powrprof, kernel32=types.SimpleNamespace()))
fake_subprocess = types.SimpleNamespace(run=recorder("subprocess.run", types.SimpleNamespace(returncode=0)), Popen=recorder("subprocess.Popen", FakeProc()),
                                        CalledProcessError=real_subprocess.CalledProcessError, CREATE_NO_WINDOW=0x08000000)
shortcuts.ctypes = fake_ctypes
shortcuts.subprocess = fake_subprocess
shortcuts._find_window_for_process_names = lambda names: None            # aucune fenêtre existante : on teste le LANCEMENT
shortcuts._find_game_window = lambda app: None
check(shortcuts.ctypes is fake_ctypes and shortcuts.subprocess is fake_subprocess, "garde-fou : ctypes et subprocess de core.shortcuts sont les FAUX (aucune action réelle possible)")

client = TestClient(create_app(), base_url="http://127.0.0.1")        # Host légitime (la garde Host/Origin refuse « testserver »)
HDR = H.bearer()

print("\n— Actions système : commande construite, rien d'exécuté")
expected = {
    "lock": ("LockWorkStation", (), None),
    "sleep": ("SetSuspendState", (False, True, False), None),
    "logoff": ("ExitWindowsEx", (0, 0), None),
    "restart": ("subprocess.run", (["shutdown", "/r", "/t", "10"],), {"check": True}),
    "shutdown": ("subprocess.run", (["shutdown", "/s", "/t", "10"],), {"check": True}),
}
for action, (name, args, kw) in expected.items():
    CALLS.clear()
    r = client.post(f"/shortcuts/system/{action}", headers=HDR)
    ok_call = len(CALLS) == 1 and CALLS[0][0] == name and CALLS[0][1] == args and (kw is None or all(CALLS[0][2].get(k) == v for k, v in kw.items()))
    check(r.status_code == 200 and ok_call, f"{action} → {name}{args} appelé une fois (mock), HTTP {r.status_code}")
CALLS.clear()
r = client.post("/shortcuts/system/formater", headers=HDR)
check(r.status_code == 400 and not CALLS, "action inconnue → 400, aucun appel")
r = client.post("/shortcuts/system/lock")
check(r.status_code == 401 and not CALLS, "sans token → 401, aucun appel")
fake_user32.LockWorkStation = recorder("LockWorkStation", 0)
r = client.post("/shortcuts/system/lock", headers=HDR)
check(r.status_code == 500 and "voir les logs" in r.text and "LockWorkStation" not in r.text, "échec de l'API Windows → 500 avec message générique (aucun détail interne)")

print("\n— Lancement d'une application (commande lue dans shortcuts_config.json, copie temporaire)")
cfg = json.loads((H.sandbox() / "shortcuts_config.json").read_text(encoding="utf-8"))
app = next(a for a in cfg["apps"] if a.get("command") and a.get("type", "app") == "app")
CALLS.clear()
r = client.post(f"/shortcuts/launch/{app['id']}", headers=HDR)
popen = [c for c in CALLS if c[0] == "subprocess.Popen"]
check(r.status_code == 200 and len(popen) == 1 and popen[0][1] == (app["command"],) and popen[0][2].get("shell") is True,
      f"« {app['id']} » → Popen(commande de la config, shell=True) une fois, jamais de texte venu du client (EXE-06 : documente shell=True)")
check(client.post("/shortcuts/launch/inexistante", headers=HDR).status_code == 404, "identifiant inconnu → 404")
check(client.post("/shortcuts/launch/%27%3Bcalc%3B%27", headers=HDR).status_code == 404 and len([c for c in CALLS if c[0] == "subprocess.Popen"]) == 1, "identifiant hostile → 404, aucun lancement supplémentaire")
shortcuts._SHORTCUTS_CONFIG["apps"].append({"id": "sans_cmd", "name": "Sans commande", "type": "app", "command": ""})
check(client.post("/shortcuts/launch/sans_cmd", headers=HDR).status_code == 400, "commande absente → 400")
shortcuts._find_window_for_process_names = lambda names: 777
shortcuts.focus_real_window = lambda hwnd: True
CALLS.clear()
r = client.post(f"/shortcuts/launch/{app['id']}", headers=HDR)
check(r.json().get("action") == "focused" and not [c for c in CALLS if c[0] == "subprocess.Popen"], "application déjà ouverte → mise au premier plan, pas de nouveau lancement")
shortcuts.focus_real_window = lambda hwnd: False
r = client.post(f"/shortcuts/launch/{app['id']}", headers=HDR)
check(r.json().get("action") == "focus_failed", "Windows refuse le premier plan → action « focus_failed » signalée")
shortcuts._find_window_for_process_names = lambda names: None

print("\n— Macros")
shortcuts._SHORTCUTS_CONFIG["macros"] = [
    {"id": "m_ok", "name": "OK", "steps": [{"type": "launch_app", "app_id": app["id"]}, {"type": "launch_app", "app_id": "inconnue"}, {"type": "wait", "seconds": 0}, {"type": "launch_app", "app_id": app["id"]}]},
    {"id": "m_wait_str", "name": "Attente texte", "steps": [{"type": "wait", "seconds": "abc"}]},
    {"id": "m_type", "name": "Type inconnu", "steps": [{"type": "formater_disque"}]},
]
CALLS.clear()
r = client.post("/shortcuts/scenes/m_ok/run", headers=HDR)
check(r.status_code == 200 and len([c for c in CALLS if c[0] == "subprocess.Popen"]) == 2, "macro : 2 lancements ; l'étape en erreur (app inconnue) n'interrompt pas la suite")
check(client.post("/shortcuts/scenes/inconnue/run", headers=HDR).status_code == 404, "macro inconnue → 404")
CALLS.clear()
r = client.post("/shortcuts/scenes/m_type/run", headers=HDR)
check(r.status_code == 200 and not CALLS, "type d'étape inconnu : ignoré, aucune commande exécutée")
try:
    r = client.post("/shortcuts/scenes/m_wait_str/run", headers=HDR)
    code = r.status_code
except Exception as e:                                     # noqa: BLE001
    code = f"exception {type(e).__name__}"
check(code == 200 or code == 400, f"EXE-09 : étape « wait » avec une durée non numérique : réponse {code} (plus de TypeError)")
shortcuts._SHORTCUTS_CONFIG["macros"] = [{"id": "m_long", "name": "Longue", "steps": [{"type": "wait", "seconds": 10 ** 6}]}]
slept = []
real_sleep = asyncio.sleep


async def spy(d, *a, **k):
    slept.append(d)
    return None
shortcuts.asyncio.sleep = spy
client.post("/shortcuts/scenes/m_long/run", headers=HDR)
shortcuts.asyncio.sleep = real_sleep
check(slept == [60.0], f"EXE-09 : une attente d'un million de secondes est bornée à 60 s ({slept})")

print("\n— Focus de fenêtre")
focus_calls = []
shortcuts.focus_real_window = lambda hwnd: (focus_calls.append(hwnd), False)[1]
r = client.post("/shortcuts/windows/focus/123456", headers=HDR)
check(r.status_code == 404 and not focus_calls, f"EXE-07 : handle inconnu → 404 et aucun appel Windows ({r.status_code}, appels {focus_calls})")
shortcuts.get_real_windows = lambda: [{"hwnd": 4242, "title": "Fenêtre test", "icon_url": "window"}]
r = client.post("/shortcuts/windows/focus/4242", headers=HDR)
check(r.status_code == 409 and focus_calls == [4242], f"EXE-07 : fenêtre connue mais Windows refuse le premier plan → 409 explicite ({r.status_code})")
shortcuts.focus_real_window = lambda hwnd: True
r = client.post("/shortcuts/windows/focus/4242", headers=HDR)
check(r.status_code == 200 and r.json()["status"] == "ok", "EXE-07 : fenêtre connue et premier plan obtenu → 200")

H.finish()
