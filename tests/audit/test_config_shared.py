"""AUDIT — configuration partagée `shortcuts_config.json` (phase 3, test n°6) : écriture atomique, rechargement par mtime,
JSON corrompu, types inattendus, deux écrivains concurrents. Fichier TEMPORAIRE uniquement (jamais le vrai).
"""
import json
import os
import random
import subprocess
import sys
import tempfile
import time
from pathlib import Path

import _hermetic as H
from _hermetic import check, note, xfail

H.use_sandbox()
H.quiet()
from companion_app import config_writer as cw  # noqa: E402
from core import shortcuts  # noqa: E402
from services import steam_covers  # noqa: E402

TMP = Path(tempfile.mkdtemp(prefix="cfg_audit_"))
import atexit  # noqa: E402
import shutil  # noqa: E402
atexit.register(shutil.rmtree, str(TMP), True)    # aucun dossier temporaire laissé derrière le test
CFG = TMP / "shortcuts_config.json"
GOOD = {"apps": [{"id": f"g{i}", "name": f"Jeu {i}", "type": "game", "command": "steam://rungameid/%d" % i, "cover_path": None, "order": i} for i in range(5)] +
                [{"id": "a0", "name": "App", "type": "app", "command": "echo", "order": 0}], "macros": []}


def write(obj):
    CFG.write_text(obj if isinstance(obj, str) else json.dumps(obj, ensure_ascii=False, indent=2), encoding="utf-8")


def point_all_at_temp():
    shortcuts.CONFIG_PATH = CFG
    cw.CONFIG_PATH = CFG
    steam_covers.CONFIG_PATH = CFG


point_all_at_temp()
check(shortcuts.CONFIG_PATH != H.REAL_ROOT / "shortcuts_config.json" and str(CFG).startswith(tempfile.gettempdir()), "garde-fou : les trois modules pointent sur un fichier TEMPORAIRE")

print("\n— Écriture atomique (compagnon et serveur)")
write(GOOD)
replaced = []
real_replace = os.replace
os.replace = lambda s, d: (replaced.append((str(s), str(d))), real_replace(s, d))[1]
d = cw._read_raw()
d["apps"][0]["name"] = "Renommé"
cw._write_raw(d)
steam_covers._write_cover_path_sync("g1", "/assets/game_covers/g1.jpg")
os.replace = real_replace
check(len(replaced) == 2 and all(dst == str(CFG) for _, dst in replaced), "les deux écrivains passent par os.replace (écriture atomique)")
data = json.loads(CFG.read_text(encoding="utf-8"))
check(data["apps"][0]["name"] == "Renommé" and data["apps"][1]["cover_path"] == "/assets/game_covers/g1.jpg" and not list(TMP.glob("*.tmp")), "fichier valide, 2 modifications conservées, aucun .tmp résiduel")
check(len({src for src, _ in replaced}) == 2, f"CFG-01 : les deux écrivains utilisent des fichiers temporaires DISTINCTS ({sorted({Path(s).name for s, _ in replaced})})")

print("\n— Rechargement par mtime")
write(GOOD)
shortcuts._config_mtime = None
shortcuts._SHORTCUTS_CONFIG = shortcuts._load_shortcuts_config()
shortcuts._config_mtime = CFG.stat().st_mtime
check(shortcuts.reload_shortcuts_config_if_changed() is False, "fichier inchangé → pas de rechargement")
time.sleep(0.05)
g2 = json.loads(json.dumps(GOOD))
g2["apps"].append({"id": "nouvelle", "name": "Nouvelle", "type": "app", "command": "echo", "order": 1})
write(g2)
os.utime(CFG, (time.time() + 2, time.time() + 2))
check(shortcuts.reload_shortcuts_config_if_changed() is True and any(a["id"] == "nouvelle" for a in shortcuts._SHORTCUTS_CONFIG["apps"]), "fichier modifié → rechargé, nouvelle app visible")
check(shortcuts.reload_shortcuts_config_if_changed() is False, "second appel sans changement → False")

print("\n— CFG-03 : JSON tronqué")
write(GOOD)
shortcuts._SHORTCUTS_CONFIG = shortcuts._load_shortcuts_config()
good_count = len(shortcuts._SHORTCUTS_CONFIG["apps"])
write('{"apps": [{"id": "g0", "name": "Jeu 0"')
os.utime(CFG, (time.time() + 4, time.time() + 4))
shortcuts.reload_shortcuts_config_if_changed()
check(len(shortcuts._SHORTCUTS_CONFIG["apps"]) == good_count, f"CFG-03 : un JSON tronqué conserve la dernière configuration valide ({good_count} apps ; après rechargement : {len(shortcuts._SHORTCUTS_CONFIG['apps'])})")
check(getattr(shortcuts, "_config_error", None) is not None, "CFG-03 : l'erreur est mémorisée (message disponible pour l'interface)")
check(shortcuts.reload_shortcuts_config_if_changed() is False, "CFG-03 : fichier toujours illisible et inchangé → pas de nouvelle tentative ni de nouvelle alerte")
write(GOOD)
os.utime(CFG, (time.time() + 5, time.time() + 5))
check(shortcuts.reload_shortcuts_config_if_changed() is True and getattr(shortcuts, "_config_error", "absent") is None, "CFG-03 : fichier réparé → rechargé, erreur effacée")

print("\n— CFG-04 : types inattendus (aucune exception attendue)")
bad = {"apps contient un entier": '{"apps": [1], "macros": []}', "apps n'est pas une liste": '{"apps": {"id": "a"}, "macros": []}',
       "order de types mixtes": '{"apps": [{"id":"a","order":1},{"id":"b","order":"2"}], "macros": []}', "racine = liste": "[]"}
raised = []
for name, content in bad.items():
    write(content)
    try:
        shortcuts._load_shortcuts_config()
    except Exception as e:                                         # noqa: BLE001
        raised.append(f"{name}: {type(e).__name__}")
check(not raised, f"CFG-04 : {len(raised)}/4 contenus de type inattendu lèvent une exception (démarrage impossible si c'est au chargement) : {raised}")
write(bad["order de types mixtes"])
try:
    mixed = shortcuts._load_shortcuts_config()
except Exception:                                                  # noqa: BLE001
    mixed = {"apps": []}
check([a["id"] for a in mixed["apps"]] == ["a", "b"] and all(isinstance(a["order"], int) for a in mixed["apps"]), "CFG-04 : « order » de types mixtes → entiers coercés, tri possible (a, b)")
if not hasattr(shortcuts, "validate_config"):
    check(False, "CFG-04 : validate_config absent")
else:
    for name, content, attendu in (("id en double", '{"apps": [{"id":"a"},{"id":"a"}], "macros": []}', "en double"),
                                   ("id manquant", '{"apps": [{"name":"x"}], "macros": []}', "id"),
                                   ("macros pas une liste", '{"apps": [], "macros": 3}', "liste"),
                                   ("racine = liste", "[]", "objet")):
        try:
            shortcuts.validate_config(json.loads(content))
            check(False, f"CFG-04 : validate_config doit refuser « {name} »")
        except shortcuts.ConfigError as e:
            check(attendu in str(e), f"CFG-04 : « {name} » refusé avec un message explicite : {e}")
write('')
check(shortcuts._load_shortcuts_config() == {"apps": [], "macros": []}, "fichier vide → configuration vide sans exception")

print("\n— CFG-02 : lecture refusée un instant (verrou Windows pendant os.replace)")
write(GOOD)
shortcuts._SHORTCUTS_CONFIG = shortcuts._load_shortcuts_config()
shortcuts._config_mtime = CFG.stat().st_mtime
os.utime(CFG, (time.time() + 6, time.time() + 6))
state = {"n": 0}
real_open = open


def flaky_open(*a, **k):
    state["n"] += 1
    if state["n"] == 1:
        raise PermissionError("fichier verrouillé par un autre processus")
    return real_open(*a, **k)


shortcuts.open = flaky_open
shortcuts.reload_shortcuts_config_if_changed()
del shortcuts.open
retry = shortcuts.reload_shortcuts_config_if_changed()
check(len(shortcuts._SHORTCUTS_CONFIG["apps"]) == len(GOOD["apps"]) and retry is True,
      f"CFG-02 : après une lecture refusée, l'ancienne configuration est gardée ({len(shortcuts._SHORTCUTS_CONFIG['apps'])} apps) ET le mtime n'est pas mémorisé : le nouvel essai réussit ({retry})")

print("\n— CFG-01 (mesure) : deux processus, vraies fonctions, fichier temporaire")
write(GOOD)
RACER = r'''
import json, os, random, sys, time, pathlib
sys.path.insert(0, sys.argv[1]); os.environ["COCKPIT_TOKEN"] = "x"
import logging; logging.disable(logging.CRITICAL)
cfg = pathlib.Path(sys.argv[2]); who = sys.argv[3]; n = int(sys.argv[4])
errs = 0
if who == "compagnon":
    from companion_app import config_writer as m; m.CONFIG_PATH = cfg
else:
    from services import steam_covers as m; m.CONFIG_PATH = cfg
for i in range(n):
    try:
        if who == "compagnon":
            m.update_app("g0", name="N%d" % i)
        else:
            m._write_cover_path_sync("g1", "/assets/game_covers/%d.jpg" % i)
    except Exception:
        errs += 1
    time.sleep(random.uniform(0, 0.01))
print(json.dumps({"who": who, "errors": errs}))
'''
(TMP / "racer.py").write_text(RACER, encoding="utf-8")
write(GOOD)
procs = [subprocess.Popen([sys.executable, str(TMP / "racer.py"), str(H.sandbox()), str(CFG), who, "400"], stdout=subprocess.PIPE, text=True) for who in ("compagnon", "serveur")]
outs = [json.loads(p.communicate(timeout=120)[0].strip().splitlines()[-1]) for p in procs]
errors = sum(o["errors"] for o in outs)
try:
    json.loads(CFG.read_text(encoding="utf-8"))
    valid = True
except Exception:                                                  # noqa: BLE001
    valid = False
note(f"course sur 400 écritures chacun (pauses ≤ 10 ms) : erreurs d'écriture {outs} ; fichier final valide = {valid} (probabiliste)")
final = json.loads(CFG.read_text(encoding="utf-8")) if valid else {"apps": []}
g0 = next((a for a in final["apps"] if a["id"] == "g0"), {})
g1 = next((a for a in final["apps"] if a["id"] == "g1"), {})
check(valid and errors == 0, f"CFG-01 : course de 800 écritures sur 2 processus : {errors} échec(s) d'écriture, fichier final valide = {valid}")
check(g0.get("name") == "N399" and g1.get("cover_path") == "/assets/game_covers/399.jpg",
      f"CFG-01 : aucune mise à jour perdue (dernier nom du compagnon {g0.get('name')!r}, dernière jaquette du serveur {g1.get('cover_path')!r})")
check(not list(TMP.glob("*.tmp")), "CFG-01 : aucun fichier .tmp résiduel après la course")

print("\n— Verrou inter-processus")
from core import config_io  # noqa: E402
HOLD = ("import sys, time; sys.path.insert(0, sys.argv[1]); from core import config_io\n"
        "with config_io.config_lock(sys.argv[2]):\n    print('pris', flush=True); time.sleep(float(sys.argv[3]))")
holder = subprocess.Popen([sys.executable, "-c", HOLD, str(H.sandbox()), str(CFG), "1.5"], stdout=subprocess.PIPE, text=True)
check(holder.stdout.readline().strip() == "pris", "un autre processus tient le verrou")
t0 = time.monotonic()
try:
    with config_io.config_lock(CFG, timeout=0.3):
        check(False, "le verrou ne devrait pas être obtenu pendant que l'autre processus le tient")
except TimeoutError:
    check(0.25 <= time.monotonic() - t0 < 1.2, f"verrou occupé → TimeoutError après ≈ 0,3 s ({time.monotonic() - t0:.2f} s), pas d'attente infinie")
holder.wait(timeout=10)
with config_io.config_lock(CFG, timeout=2):
    with config_io.config_lock(CFG, timeout=0.1):
        check(True, "verrou réentrant dans un même thread (une transaction peut en appeler une autre)")
with config_io.config_lock(CFG, timeout=2):
    check(True, "verrou libéré par l'autre processus → obtenu")

print("\n— Validation de schéma")
check(hasattr(shortcuts, "validate_config") and hasattr(shortcuts, "ConfigError"), "CFG-04 : validation de schéma présente (racine, listes, objets, id non vide et unique, order entier)")
write(GOOD)
check(hasattr(shortcuts, "validate_config") and len(shortcuts.validate_config(json.loads(CFG.read_text(encoding="utf-8")))["apps"]) == len(GOOD["apps"]), "la configuration valide de référence est acceptée sans perte")
real = json.loads((H.REAL_ROOT / "shortcuts_config.json").read_text(encoding="utf-8"))
check(hasattr(shortcuts, "validate_config") and len(shortcuts.validate_config(real)["apps"]) == len(real["apps"]), "le vrai shortcuts_config.json (lu seulement, jamais écrit) est accepté par la validation")

H.finish()
