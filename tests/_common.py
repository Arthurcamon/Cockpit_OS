"""Outils partagés par les tests de bout en bout (voir tests/README.md).

Les tests tournent contre un vrai serveur lancé sur un port dédié
(COCKPIT_TEST_PORT, 8799 par défaut) pour ne jamais toucher au serveur
« de production » qui écoute sur le port habituel.
"""
import os
import subprocess
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT = Path(__file__).resolve().parent / ".output"
OUT.mkdir(exist_ok=True)
SERVER_LOG = OUT / "server.log"

if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from config import settings  # noqa: E402

PORT = int(os.environ.get("COCKPIT_TEST_PORT", "8799"))
BASE = f"http://127.0.0.1:{PORT}"
WS_BASE = f"ws://127.0.0.1:{PORT}"
TOKEN = settings.AUTH_TOKEN

_ok = True


def check(cond, msg):
    global _ok
    print(("OK   " if cond else "FAIL ") + msg)
    _ok = _ok and bool(cond)


def finish():
    """Affiche le résultat et sort avec un code d'erreur si un test a échoué."""
    print("RESULTAT:", "TOUT OK" if _ok else "ECHECS")
    sys.exit(0 if _ok else 1)


def start_server():
    """Lance le serveur de test en arrière-plan (sortie dans .output/server.log)."""
    log = open(SERVER_LOG, "a", encoding="utf-8")
    # COCKPIT_KEYS_DRY_RUN : la button box du combiné iPad ne tape AUCUNE touche réelle pendant les tests.
    # COCKPIT_RACE_SETTINGS : réglage « bascules automatiques » écrit dans un fichier de test, jamais dans data/.
    # COCKPIT_TRACKS_DIR : les tracés enregistrés par les tests vont dans tests/.output/tracks, jamais dans data/tracks.
    # COCKPIT_RECORD_DIR : les relevés de la boîte noire des tests vont dans tests/.output/recordings, jamais dans data/diag.
    # COCKPIT_FANATEC_FAVORITES : les favoris Fanatec des tests ne touchent pas ceux de l'utilisateur.
    # COCKPIT_BUTTONBOX_CONFIG : les tests ne modifient JAMAIS le vrai buttonbox_config.json.
    # COCKPIT_VOICE_DRY_RUN : le PC ne PARLE jamais pendant les tests (annonces notées) ; COCKPIT_VOICE_SETTINGS : réglage à part.
    # COCKPIT_SESSION_SUMMARY : bilan de la dernière séance (phase 6), dans tests/.output.
    # COCKPIT_SETUP_MEMORY : idem pour les réglages électroniques mémorisés (phase 5).
    # COCKPIT_FUEL_MEMORY : la consommation mémorisée par l'ingénieur des tests va dans tests/.output, jamais dans data/engineer.
    # COCKPIT_QUEUE_DRY_RUN : la file d'attente musicale n'envoie AUCUNE commande à Deezer pendant les tests (elle note les lancements).
    # COCKPIT_WIDGETS : sélection des widgets de la Samsung, jamais dans data/widgets.json.
    # COCKPIT_WHEEL_DRY_RUN : le serveur de test n'écoute aucun volant ; COCKPIT_WHEEL : réglage des molettes à part.
    env = dict(os.environ, PYTHONIOENCODING="utf-8", COCKPIT_KEYS_DRY_RUN="1", COCKPIT_QUEUE_DRY_RUN="1", COCKPIT_RACE_SETTINGS=str(OUT / "race_settings.json"),
               COCKPIT_TRACKS_DIR=str(OUT / "tracks"),
               COCKPIT_RECORD_DIR=str(OUT / "recordings"),
               COCKPIT_FUEL_MEMORY=str(OUT / "fuel_memory.json"),
               COCKPIT_WIDGETS=str(OUT / "widgets.json"),
               COCKPIT_WHEEL=str(OUT / "wheel.json"), COCKPIT_WHEEL_DRY_RUN="1",
               COCKPIT_SETUP_MEMORY=str(OUT / "setup_memory.json"),
               COCKPIT_SESSION_SUMMARY=str(OUT / "session_summary.json"),
               COCKPIT_VOICE_DRY_RUN="1", COCKPIT_VOICE_SETTINGS=str(OUT / "voice_settings.json"),
               COCKPIT_BUTTONBOX_CONFIG=str(OUT / "buttonbox_config.json"),
               COCKPIT_FANATEC_FAVORITES=str(OUT / "fanatec_favorites.json"))
    (OUT / "fanatec_favorites.json").unlink(missing_ok=True)
    (OUT / "buttonbox_config.json").unlink(missing_ok=True)      # touches par défaut à chaque démarrage
    (OUT / "widgets.json").unlink(missing_ok=True)
    (OUT / "wheel.json").unlink(missing_ok=True)
    code = (
        "import uvicorn; from core.app import create_app; "
        f"uvicorn.run(create_app(), host='127.0.0.1', port={PORT}, log_level='warning')"
    )
    return subprocess.Popen(
        [sys.executable, "-c", code], cwd=str(ROOT), stdout=log, stderr=log, env=env,
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
    )


def kill_server():
    """Arrête tout processus qui écoute sur le port de test."""
    out = subprocess.run("netstat -ano", capture_output=True, shell=True).stdout.decode("cp850", "replace")
    pids = {line.split()[-1] for line in out.splitlines() if f":{PORT} " in line and "LISTENING" in line}
    for pid in pids:
        subprocess.run(f"taskkill /PID {pid} /F", shell=True, capture_output=True)


def wait_until_up(timeout=30):
    end = time.time() + timeout
    while time.time() < end:
        try:
            urllib.request.urlopen(BASE + "/api/health", timeout=2)
            return True
        except (urllib.error.URLError, ConnectionError, OSError):
            time.sleep(0.5)
    return False
