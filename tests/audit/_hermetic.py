"""Socle HERMÉTIQUE des tests d'audit (phase 3) — ajouts uniquement, aucun code applicatif modifié.

Principe : à chaque exécution, l'application (core/, services/, fanatec/, web/, companion_app/, assets/, config.py,
main.py) est COPIÉE dans un dossier temporaire avec :
  • un token temporaire (variable COCKPIT_TOKEN, jamais le vrai .cockpit_token) ;
  • une COPIE de shortcuts_config.json (les tests peuvent la modifier) ;
  • des profils .pws, sauvegardes et fichiers d'échange dans des dossiers temporaires.
Les tests importent le code depuis cette copie : le dépôt réel n'est jamais lu en écriture.

Aucune action réelle sur le PC : les modules dangereux (winsdk, pycaw, comtypes, pynput, hid, pyautogui) sont soit
ABSENTS (imports bloqués), soit remplacés par les FAUX de tests/audit/fakes/ qui enregistrent sans rien envoyer.
Un test refuse de démarrer si un de ces modules RÉEL est importable et n'a pas été explicitement masqué.

Résultats : OK / FAIL / XFAIL (défaut confirmé, référence du constat, ne fait PAS échouer la suite) / XPASS
(le défaut a disparu : le test est à activer en `check` lors de la phase 4).
"""
import atexit
import importlib.util
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request
from pathlib import Path

AUDIT_DIR = Path(__file__).resolve().parent
REAL_ROOT = AUDIT_DIR.parent.parent
FAKES = AUDIT_DIR / "fakes"
TOKEN = "TOKEN_AUDIT_TEMPORAIRE_0123456789abcdef"
PORT = int(os.environ.get("COCKPIT_TEST_PORT", "8799"))
BASE = f"http://127.0.0.1:{PORT}"
WS_BASE = f"ws://127.0.0.1:{PORT}"
DANGEROUS = ("winsdk", "pycaw", "comtypes", "pynput", "hid", "pyautogui")

_counts = {"OK": 0, "FAIL": 0, "XFAIL": 0, "XPASS": 0}
_xpass = []
_sandbox_path = None


# ── Bac à sable ─────────────────────────────────────────────────────────────
def make_sandbox() -> Path:
    dest = Path(tempfile.mkdtemp(prefix="cockpit_audit_"))
    ignore = shutil.ignore_patterns("__pycache__", "*.pyc", ".output")
    for d in ("core", "services", "fanatec", "web", "companion_app", "scripts", "assets"):
        if (REAL_ROOT / d).exists():
            shutil.copytree(REAL_ROOT / d, dest / d, ignore=ignore)
    for f in ("config.py", "main.py", "requirements.txt", "shortcuts_config.json"):
        if (REAL_ROOT / f).exists():
            shutil.copy2(REAL_ROOT / f, dest / f)
    (dest / "tests").mkdir()
    shutil.copy2(REAL_ROOT / "tests" / "_fanatec_fakes.py", dest / "tests" / "_fanatec_fakes.py")
    (dest / ".cockpit_token").write_text(TOKEN, encoding="utf-8")
    overlay = os.environ.get("AUDIT_OVERLAY")
    if overlay:
        # Preuve « le test échoue AVANT la correction » (phase 4) : les fichiers sauvegardés d'avant le lot
        # recouvrent la copie de travail ; le dépôt réel, lui, n'est jamais touché.
        for src in Path(overlay).rglob("*"):
            if src.is_file() and not str(src.relative_to(overlay)).startswith("tests"):
                target = dest / src.relative_to(overlay)
                target.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(src, target)
    return dest


def sandbox() -> Path:
    """Dossier du bac à sable (créé une fois par exécution ; partagé par le lanceur via AUDIT_SANDBOX)."""
    global _sandbox_path
    if _sandbox_path is None:
        env = os.environ.get("AUDIT_SANDBOX")
        if env and Path(env).is_dir():
            _sandbox_path = Path(env)
        else:
            _sandbox_path = make_sandbox()
            atexit.register(shutil.rmtree, str(_sandbox_path), True)
    assert _sandbox_path.resolve() != REAL_ROOT.resolve(), "le bac à sable ne doit jamais être le dépôt réel"
    return _sandbox_path


def fakes_dir(names=()) -> str:
    """Dossier temporaire contenant uniquement les faux modules demandés (les autres restent absents)."""
    d = Path(tempfile.mkdtemp(prefix="cockpit_fakes_"))
    atexit.register(shutil.rmtree, str(d), True)
    for n in names:
        shutil.copytree(FAKES / n, d / n)
    return str(d)


def use_sandbox(fakes=()):
    """Prépare `sys.path` : code de l'application = copie du bac à sable ; faux modules choisis ; modules
    dangereux non faux = imports BLOQUÉS (et refus de démarrer s'ils sont installés pour de vrai ET non masqués
    — ils sont masqués ici, donc inoffensifs, mais on le signale)."""
    sb = sandbox()
    os.environ["COCKPIT_TOKEN"] = TOKEN
    sys.path.insert(0, str(sb))
    sys.path.insert(0, str(sb / "tests"))
    if fakes:
        sys.path.insert(0, fakes_dir(fakes))
    provided = set()
    for f in fakes:
        provided.add(f)
        if f == "winsdk":
            provided.add("winsdk")
    for name in DANGEROUS:
        if name in fakes:
            continue
        sys.modules[name] = None            # `import name` lève ImportError : module réel inutilisable
        for sub in list(sys.modules):
            if sub.startswith(name + "."):
                sys.modules[sub] = None
    return sb


def quiet():
    """Coupe les journaux de l'application pendant les tests en processus (la sortie reste lisible)."""
    import logging
    logging.disable(logging.CRITICAL)


# ── Verdicts ──────────────────────────────────────────────────────────────────
def check(cond, msg):
    ok = bool(cond)
    _counts["OK" if ok else "FAIL"] += 1
    print(("OK    " if ok else "FAIL  ") + msg, flush=True)
    return ok


def xfail(ref, cond, msg):
    """Défaut CONFIRMÉ par l'audit (référence du constat) : `cond` est la propriété SOUHAITÉE.
    Fausse → XFAIL (attendu, la suite ne casse pas). Vraie → XPASS (corrigé : passer en `check`)."""
    if cond:
        _counts["XPASS"] += 1
        _xpass.append(ref)
        print(f"XPASS {ref} : {msg}  <-- le défaut semble corrigé : activer ce test (check)", flush=True)
    else:
        _counts["XFAIL"] += 1
        print(f"XFAIL {ref} : {msg}", flush=True)
    return bool(cond)


def note(msg):
    print("INFO  " + msg, flush=True)


def finish():
    c = _counts
    print(f"RESULTAT: {'TOUT OK' if c['FAIL'] == 0 else 'ECHECS'} — {c['OK']} ok, {c['FAIL']} échec(s), {c['XFAIL']} xfail, {c['XPASS']} xpass", flush=True)
    sys.exit(0 if c["FAIL"] == 0 else 1)


# ── Serveur de test (processus séparé, copie du code) ───────────────────────────────
def kill_port():
    out = subprocess.run("netstat -ano", capture_output=True, shell=True).stdout.decode("cp850", "replace")
    pids = {line.split()[-1] for line in out.splitlines() if f":{PORT} " in line and "LISTENING" in line}
    for pid in pids:
        subprocess.run(f"taskkill /PID {pid} /F /T", shell=True, capture_output=True)


_server = None


def start_server(fakes=(), extra_env=None, log_level="warning", via_main=False):
    """Lance le serveur de test du bac à sable sur 127.0.0.1:PORT (jamais le port de production).
    `via_main=True` : utilise la configuration d'Uvicorn de main.py (pings WebSocket, lot F) au lieu de la configuration neutre."""
    global _server
    sb = sandbox()
    kill_port()
    env = dict(os.environ, PYTHONIOENCODING="utf-8", COCKPIT_TOKEN=TOKEN)
    if extra_env:
        env.update(extra_env)
    pre = ""
    if fakes:
        env["PYTHONPATH"] = fakes_dir(fakes)
    blocked = [n for n in DANGEROUS if n not in fakes]
    pre = "import sys\n" + "".join(f"sys.modules[{n!r}] = None\n" for n in blocked)
    if via_main:
        # Configuration réelle de main.py. Avant le lot F, main.py n'avait pas build_config() : on reproduit alors
        # l'ancienne configuration (pings désactivés) pour pouvoir rejouer le test contre les fichiers d'avant.
        code = (pre + "import uvicorn, main\nfrom core.app import create_app\n"
                "app = create_app()\n"
                "cfg = main.build_config(app) if hasattr(main, 'build_config') else uvicorn.Config(app=app, ws_ping_interval=None, ws_ping_timeout=None)\n"
                f"cfg.host, cfg.port, cfg.log_level = '127.0.0.1', {PORT}, {log_level!r}\n"
                "uvicorn.Server(cfg).run()")
    else:
        code = (pre + "import uvicorn\nfrom core.app import create_app\n"
                f"uvicorn.run(create_app(), host='127.0.0.1', port={PORT}, log_level={log_level!r}, ws_ping_interval=None)")
    logf = open(sb / "server.log", "w", encoding="utf-8")
    _server = subprocess.Popen([sys.executable, "-c", code], cwd=str(sb), stdout=logf, stderr=logf, env=env,
                               creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    atexit.register(stop_server)
    for _ in range(80):
        try:
            urllib.request.urlopen(BASE + "/api/health", timeout=1)
            return _server
        except Exception:
            time.sleep(0.4)
    raise RuntimeError("le serveur de test ne démarre pas : voir " + str(sb / "server.log"))


def stop_server():
    global _server
    kill_port()
    _server = None


def server_log() -> str:
    p = sandbox() / "server.log"
    return p.read_text(encoding="utf-8", errors="replace") if p.exists() else ""


def http(method, path, headers=None, data=None, timeout=8):
    req = urllib.request.Request(BASE + path, method=method, headers=headers or {}, data=data)
    try:
        r = urllib.request.urlopen(req, timeout=timeout)
        return r.status, r.read().decode("utf-8", "replace")
    except urllib.error.HTTPError as e:
        return e.code, e.read().decode("utf-8", "replace")
    except Exception as e:                                   # noqa: BLE001
        return "ERR", str(e)


def bearer():
    return {"Authorization": "Bearer " + TOKEN}
