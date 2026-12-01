"""AUDIT lot I — hygiène et documentation : SEC-09 (identifiant Deezer), SEC-10 (adresse d'écoute configurable),
MNT-05 (README), MNT-06 (dépendances), MNT-08 (fichiers de travail), FUN-12 (spécification).
Lecture seule des fichiers du dépôt ; `config.py` est essayé dans un dossier temporaire avec un environnement contrôlé.
Avec AUDIT_OVERLAY, les fichiers de documentation sont lus dans la sauvegarde « avant » (un fichier absent = test en échec).
"""
import asyncio
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

import _hermetic as H
from _hermetic import check

H.use_sandbox()
OVERLAY = os.environ.get("AUDIT_OVERLAY")
DOC_ROOT = Path(OVERLAY) if OVERLAY else H.REAL_ROOT


def doc(name):
    p = DOC_ROOT / name
    return p.read_text(encoding="utf-8") if p.exists() else ""


def run_config(env_extra, file_content=None):
    """Importe la config.py de la COPIE dans un dossier vide, avec un environnement sans variable Deezer/hôte héritée."""
    d = Path(tempfile.mkdtemp(prefix="cfg_lot_i_"))
    try:
        shutil.copy2(H.sandbox() / "config.py", d / "config.py")
        if file_content is not None:
            (d / ".deezer_user_id").write_text(file_content, encoding="utf-8")
        env = {k: v for k, v in os.environ.items() if k not in ("DEEZER_USER_ID", "COCKPIT_HOST", "COCKPIT_TOKEN")}
        env.update(env_extra)
        env["COCKPIT_TOKEN"] = "t"
        out = subprocess.run([sys.executable, "-I", "-c", "import sys; sys.path.insert(0, %r); from config import settings; print(repr(settings.DEEZER_USER_ID), repr(settings.HOST))" % str(d)],
                             capture_output=True, text=True, env=env, timeout=60)
        return out.stdout.strip() or out.stderr.strip()[-200:]
    finally:
        shutil.rmtree(d, True)


print("\n— SEC-09 : identifiant Deezer")
check(run_config({}).startswith("'' "), f"SEC-09 : sans variable ni fichier, l'identifiant est vide ({run_config({})})")
check(run_config({"DEEZER_USER_ID": "42"}).startswith("'42' "), "SEC-09 : la variable d'environnement DEEZER_USER_ID est prise en compte")
check(run_config({}, "777\n").startswith("'777' "), "SEC-09 : à défaut, le fichier local .deezer_user_id est lu (espaces et fin de ligne retirés)")
check(run_config({"DEEZER_USER_ID": "42"}, "777").startswith("'42' "), "SEC-09 : la variable d'environnement a priorité sur le fichier")

from services.deezer_api import DeezerAPIService  # noqa: E402
svc = DeezerAPIService()
svc._user_id = ""
res = asyncio.run(svc.get_user_playlists())
check(res == [], "SEC-09 : sans identifiant, les playlists personnelles sont vides (aucun appel réseau, aucune exception)")

print("\n— SEC-10 : adresse d'écoute configurable")
check(run_config({}).endswith("'0.0.0.0'"), "SEC-10 : par défaut le serveur écoute toujours sur 0.0.0.0 (la tablette reste joignable)")
check(run_config({"COCKPIT_HOST": "192.168.3.139"}).endswith("'192.168.3.139'"), "SEC-10 : COCKPIT_HOST limite l'écoute à l'interface indiquée")

print("\n— MNT-05 : README")
readme = doc("README.md")
check("?token=" in readme and "403" in readme, "MNT-05 : le README explique le jeton obligatoire (adresse avec ?token=, 403 sinon)")
tabs = ["Raccourcis", "Setup", "Deezer", "Automobile", "Remote", "Fanatec"]
check(all(t in readme for t in tabs), f"MNT-05 : les 6 onglets sont décrits ({[t for t in tabs if t not in readme]} manquants)")
check("companion_app" in readme and "Lancer Cockpit OS.bat" in readme and "requirements-windows.txt" in readme, "MNT-05 : application compagnon, lanceur et dépendances Windows mentionnés")
check("cd cockpit-os\n" not in readme and "http://localhost:8000\n" not in readme, "MNT-05 : l'ancienne consigne de lancement (dossier inexistant, adresse sans jeton) a disparu")

print("\n— MNT-06 : dépendances")
lock = [l for l in doc("requirements.lock").splitlines() if l.strip() and not l.startswith("#")]
check(len(lock) > 20 and all("==" in l for l in lock), f"MNT-06 : requirements.lock existe et toutes ses lignes sont figées ({len(lock)} paquets)")
names = {l.split("==")[0].lower() for l in lock}
check({"fastapi", "uvicorn", "starlette", "psutil", "httpx"} <= names, "MNT-06 : les paquets du serveur y figurent")
win = {l.split("#")[0].strip().lower() for l in doc("requirements-windows.txt").splitlines() if l.strip() and not l.startswith("#")}
check(win == {"winsdk", "pycaw", "comtypes", "pynput", "hidapi"}, f"MNT-06 : requirements-windows.txt déclare les 5 paquets Windows ({sorted(win)})")

print("\n— MNT-08 : fichiers de travail ignorés")
gi = doc(".gitignore")
check(all(x in gi for x in (".deezer_user_id", "shortcuts_config.json.lock", "config_profiles/test_*.json", "fanatec_spike/logs/")), "MNT-08 : .gitignore couvre l'identifiant local, le verrou de configuration, les profils de test et les journaux du spike")

print("\n— FUN-12 : spécification fonctionnelle")
spec = doc("Note/Fonctionnalites_par_onglet.txt")
check("Endurance >\n  Fanatec" in spec or "Endurance > Fanatec" in spec or "page « Fanatec »" in spec, "FUN-12 : la spécification mentionne l'intégration Fanatec dans Endurance")
check("affichage seulement" in spec and "pycaw" in spec and "carte Wi-Fi" in spec, "FUN-12 : réglages électroniques (affichage seulement), mixeur simulé sans pycaw et ligne Wi-Fi conditionnelle documentés")

H.finish()
