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
    env = dict(os.environ, PYTHONIOENCODING="utf-8")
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
