"""
Cockpit OS — Lecture/écriture sûres du fichier partagé shortcuts_config.json.

Deux processus écrivent ce fichier : l'app compagnon (config_writer.py) et le serveur
(services/steam_covers.py, pour les jaquettes). Ce module (bibliothèque standard seule,
importable par les deux) leur fournit :
  - config_lock    : verrou inter-processus autour d'un cycle lecture → modification → écriture
                     (sans lui, la dernière écriture efface celle de l'autre) ;
  - atomic_write_json : écriture dans un fichier temporaire PROPRE à chaque appel, puis os.replace
                     (jamais de .tmp partagé entre deux écrivains), avec nouvel essai si Windows
                     refuse le remplacement parce qu'un lecteur tient le fichier ouvert.
"""

import contextlib
import json
import os
import tempfile
import threading
import time
from pathlib import Path

try:  # Windows
    import msvcrt

    def _lock_file(fh) -> None:
        fh.seek(0)
        msvcrt.locking(fh.fileno(), msvcrt.LK_NBLCK, 1)

    def _unlock_file(fh) -> None:
        fh.seek(0)
        msvcrt.locking(fh.fileno(), msvcrt.LK_UNLCK, 1)
except ImportError:  # POSIX (tests hors Windows)
    import fcntl

    def _lock_file(fh) -> None:
        fcntl.flock(fh.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)

    def _unlock_file(fh) -> None:
        fcntl.flock(fh.fileno(), fcntl.LOCK_UN)


_thread_lock = threading.RLock()
_local = threading.local()

LOCK_TIMEOUT_S = 5.0
REPLACE_ATTEMPTS = 10
REPLACE_PAUSE_S = 0.03


@contextlib.contextmanager
def config_lock(path, timeout: float = LOCK_TIMEOUT_S):
    """Verrou exclusif (entre processus ET entre threads), réentrant dans un même thread.
    Lève TimeoutError (sous-classe d'OSError) si le verrou reste pris plus de `timeout` secondes."""
    path = Path(path)
    lock_path = path.with_name(path.name + ".lock")
    with _thread_lock:
        depth = getattr(_local, "depth", 0)
        if depth:
            _local.depth = depth + 1
            try:
                yield
            finally:
                _local.depth -= 1
            return
        with open(lock_path, "a+b") as fh:
            deadline = time.monotonic() + timeout
            while True:
                try:
                    _lock_file(fh)
                    break
                except OSError:
                    if time.monotonic() >= deadline:
                        raise TimeoutError(f"verrou de {path.name} occupé depuis plus de {timeout:g} s") from None
                    time.sleep(0.02)
            _local.depth = 1
            try:
                yield
            finally:
                _local.depth = 0
                try:
                    _unlock_file(fh)
                except OSError:
                    pass


def atomic_write_json(path, data) -> None:
    """Écrit `data` en JSON dans `path` de façon atomique, via un fichier temporaire unique du même dossier."""
    path = Path(path)
    fd, tmp_name = tempfile.mkstemp(dir=str(path.parent), prefix=path.stem + ".", suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
            f.write("\n")
            f.flush()
            os.fsync(f.fileno())
        for attempt in range(REPLACE_ATTEMPTS):
            try:
                os.replace(tmp_name, path)
                return
            except PermissionError:
                if attempt == REPLACE_ATTEMPTS - 1:
                    raise
                time.sleep(REPLACE_PAUSE_S)
    except BaseException:
        with contextlib.suppress(OSError):
            os.remove(tmp_name)
        raise
