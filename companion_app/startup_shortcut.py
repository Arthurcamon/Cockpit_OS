"""
Cockpit OS — App compagnon : raccourci "Lancer avec Windows" (compagnon + serveur).

Un .lnk dans shell:startup (dossier Démarrage du menu Démarrer de
l'utilisateur courant) — PAS de clé de registre Run, comme demandé dans le
plan (plus facile à retirer/inspecter à la main pour l'utilisateur qu'une
entrée de registre). Le raccourci lance l'app COMPAGNON (pas main.py
directement) via pythonw.exe, sans console, avec l'argument `--startup` :
dans ce mode le compagnon DÉMARRE LE SERVEUR LUI-MÊME, tout de suite (avant
de charger l'interface, pour gagner ~2 s) et reste caché dans la zone de
notification (tray). Le raccourci est créé fenêtre réduite (WindowStyle 7).
Un lancement manuel du compagnon (sans `--startup`) ne démarre pas le serveur.
"""

import os
import sys
from pathlib import Path

import win32com.client

PROJECT_ROOT = Path(__file__).resolve().parent.parent
COMPANION_MAIN = PROJECT_ROOT / "companion_app" / "main.py"
STARTUP_ARG = "--startup"

STARTUP_DIR = Path(os.environ["APPDATA"]) / "Microsoft" / "Windows" / "Start Menu" / "Programs" / "Startup"
SHORTCUT_PATH = STARTUP_DIR / "Cockpit OS Compagnon.lnk"


def _pythonw_path() -> str:
    """pythonw.exe à côté de l'interpréteur courant (même venv/installation)
    — variante sans console de python.exe, toujours présente sur une
    installation Windows standard de CPython. Repli sur sys.executable
    (python.exe, montrerait une brève fenêtre console) si absente pour une
    raison quelconque, plutôt que d'échouer."""
    candidate = Path(sys.executable).with_name("pythonw.exe")
    return str(candidate) if candidate.exists() else sys.executable


def is_enabled() -> bool:
    return SHORTCUT_PATH.exists()


def is_outdated() -> bool:
    """Vrai si le raccourci existe mais date d'avant « compagnon + serveur » (sans `--startup`) :
    l'app le recrée alors toute seule à son prochain lancement."""
    if not SHORTCUT_PATH.exists():
        return False
    try:
        shell = win32com.client.Dispatch("WScript.Shell")
        return STARTUP_ARG not in (shell.CreateShortCut(str(SHORTCUT_PATH)).Arguments or "")
    except Exception:
        return False


def enable() -> None:
    """Crée (ou remplace) le raccourci. Lève OSError/com_error en cas
    d'échec — à l'appelant (UI) de l'afficher clairement plutôt que
    d'échouer silencieusement."""
    STARTUP_DIR.mkdir(parents=True, exist_ok=True)
    shell = win32com.client.Dispatch("WScript.Shell")
    shortcut = shell.CreateShortCut(str(SHORTCUT_PATH))
    shortcut.TargetPath = _pythonw_path()
    shortcut.Arguments = f'"{COMPANION_MAIN}" {STARTUP_ARG}'
    shortcut.WindowStyle = 7  # réduit : aucune fenêtre au démarrage de Windows
    shortcut.WorkingDirectory = str(PROJECT_ROOT)
    shortcut.Description = "Cockpit OS — Compagnon et serveur"
    shortcut.Save()


def disable() -> None:
    if SHORTCUT_PATH.exists():
        SHORTCUT_PATH.unlink()
