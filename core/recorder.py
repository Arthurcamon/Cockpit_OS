"""Boîte noire (2026-12-04) : enregistre une séance pour le diagnostic.

Un dossier par séance dans `data/diag/` (COCKPIT_RECORD_DIR pour les tests), jamais envoyé nulle part (les trames
contiennent les noms des pilotes ; `data/` est ignoré par Git) :
- `telemetrie.jsonl.gz` : le corps BRUT de chaque envoi du plugin (y compris refusé par le serveur), 5 par seconde au plus ;
- `evenements.jsonl`    : état de course, refus, avertissements du serveur ;
- `ecrans.jsonl`        : ce que les tablettes affichent, leurs erreurs et leurs textes coupés (web/js/diag-probe.js).

Par défaut le relevé démarre seul quand le jeu est en direct et se ferme après 2 minutes sans course.
Aucune méthode appelée pendant le jeu ne lève d'exception : un disque plein arrête le relevé, pas la télémétrie.
"""
import gzip
import json
import logging
import os
import re
import shutil
import threading
import time
from pathlib import Path
from typing import Any, Callable, Optional

ROOT = Path(__file__).resolve().parent.parent
SESSION_NAME = re.compile(r"^\d{4}-\d{2}-\d{2}_\d{2}h\d{2}m\d{2}(_\d+)?$")
FLUSH_SECONDS = 2.0


def record_dir() -> Path:
    custom = os.environ.get("COCKPIT_RECORD_DIR")
    return Path(custom) if custom else ROOT / "data" / "diag"


def _size(folder: Path) -> int:
    try:
        return sum(f.stat().st_size for f in folder.iterdir() if f.is_file())
    except OSError:
        return 0


class Recorder:
    def __init__(self, directory: Optional[Path] = None, clock: Callable[[], float] = time.monotonic, min_interval: float = 0.2,
                 max_seconds: float = 4 * 3600, max_bytes: int = 1_000_000_000, standby_grace: float = 120,
                 keep_sessions: int = 30, keep_bytes: int = 3_000_000_000) -> None:
        self._directory = Path(directory) if directory else None
        self.clock, self.min_interval, self.max_seconds, self.max_bytes = clock, min_interval, max_seconds, max_bytes
        self.standby_grace, self.keep_sessions, self.keep_bytes = standby_grace, keep_sessions, keep_bytes
        self._lock = threading.RLock()
        self._tel = None
        self.folder: Optional[Path] = None
        self.source = ""
        self.frames = self.rejected = 0
        self.error: Optional[str] = None
        self._started = self._last_frame = self._last_flush = 0.0
        self._ended_seconds = 0.0
        self._standby_since: Optional[float] = None
        self._blocked = False                 # arrêt de sécurité ou manuel : pas de redémarrage avant la fin de la course
        self._state: Optional[str] = None

    # ── Réglage ──
    @property
    def directory(self) -> Path:
        return self._directory or record_dir()

    @property
    def auto(self) -> bool:
        try:
            return bool(json.loads((self.directory / "reglages.json").read_text(encoding="utf-8")).get("auto", True))
        except (OSError, ValueError):
            return True

    def set_auto(self, on: bool) -> dict:
        try:
            self.directory.mkdir(parents=True, exist_ok=True)
            (self.directory / "reglages.json").write_text(json.dumps({"auto": bool(on)}), encoding="utf-8")
        except OSError as e:
            self.error = f"réglage non enregistré : {e}"
        self._blocked = False
        return self.status()

    @property
    def recording(self) -> bool:
        return self._tel is not None

    def status(self) -> dict:
        with self._lock:
            return {"recording": self.recording, "file": self.folder.name if self.folder else None, "frames": self.frames,
                    "seconds": round(self.clock() - self._started, 1) if self.recording else self._ended_seconds,
                    "bytes": _size(self.folder) if self.folder else 0, "error": self.error, "folder": str(self.directory),
                    "auto": self.auto, "source": self.source, "rejected": self.rejected}

    # ── Cycle de vie ──
    def start(self, source: str = "manuel") -> dict:
        with self._lock:
            if self.recording:
                return self.status()
            try:
                self.directory.mkdir(parents=True, exist_ok=True)
                base = time.strftime("%Y-%m-%d_%Hh%Mm%S")
                folder, n = self.directory / base, 1
                while folder.exists():
                    n += 1
                    folder = self.directory / f"{base}_{n}"
                folder.mkdir()
                self._tel = gzip.open(folder / "telemetrie.jsonl.gz", "wb", compresslevel=5)
            except OSError as e:
                self.error = f"écriture impossible : {e}"
                return self.status()
            self.folder, self.source, self.error = folder, source, None
            self.frames = self.rejected = 0
            self._started = self._last_flush = self.clock()
            self._last_frame = -1e9
            self._standby_since = None
            self._blocked = False
            self.event("debut", source=source, heure=time.strftime("%Y-%m-%d %H:%M:%S"), etat=self._state)
            self._prune()
            return self.status()

    def stop(self, reason: str = "", manual: bool = True) -> dict:
        with self._lock:
            if not self.recording:
                return self.status()
            self.event("fin", raison=reason or "arrêt demandé", trames=self.frames, refus=self.rejected)
            self._ended_seconds = round(self.clock() - self._started, 1)
            tel, self._tel = self._tel, None
            try:
                tel.close()
            except OSError:
                pass
            if manual:
                self._blocked = True
            return self.status()

    def _fail(self, message: str) -> None:
        self.error = message
        self.stop(message)

    def _prune(self) -> None:
        """Retire les plus vieux relevés (seulement les dossiers au nom d'un relevé) au-delà du nombre ou de la taille gardés."""
        old = sorted(p for p in self.directory.iterdir() if p.is_dir() and SESSION_NAME.match(p.name) and p != self.folder)
        total = sum(_size(p) for p in old)
        while old and (len(old) + 1 > self.keep_sessions or total > self.keep_bytes):
            victim = old.pop(0)
            total -= _size(victim)
            shutil.rmtree(victim, ignore_errors=True)

    def tick(self, state: str) -> None:
        """Appelé chaque seconde avec l'état de course du serveur ('live' ou 'standby')."""
        with self._lock:
            if state != self._state:
                self._state = state
                self.event("etat_course", etat=state)
            live = state == "live"
            if not live:
                if self._standby_since is None:
                    self._standby_since = self.clock()
                waited = self.clock() - self._standby_since
                if waited >= self.standby_grace:
                    self._blocked = False
                    if self.recording and self.source == "auto":
                        self.stop("deux minutes sans course", manual=False)
                return
            self._standby_since = None
            if not self.recording and not self._blocked and self.auto:
                self.start("auto")

    # ── Écriture ──
    def ingest_raw(self, body: bytes) -> None:
        with self._lock:
            if not self.recording:
                return
            now = self.clock()
            if now - self._started > self.max_seconds:
                self._fail("arrêt automatique : durée maximale")
                return
            if now - self._last_frame < self.min_interval:
                return
            try:
                line = json.dumps({"t": round(now - self._started, 3), "raw": body.decode("utf-8", "replace")}, ensure_ascii=False)
                self._tel.write((line + "\n").encode("utf-8"))
                self._last_frame = now
                self.frames += 1
                if now - self._last_flush >= FLUSH_SECONDS:
                    self._tel.flush()
                    self._last_flush = now
                    if _size(self.folder) > self.max_bytes:
                        self._fail("arrêt automatique : taille maximale")
            except (OSError, ValueError) as e:
                self._fail(f"écriture impossible : {e}")

    def _append(self, name: str, obj: dict) -> None:
        if not self.recording:
            return
        try:
            obj = dict(obj, t=round(self.clock() - self._started, 3))
            with open(self.folder / name, "a", encoding="utf-8") as f:
                f.write(json.dumps(obj, ensure_ascii=False, default=str) + "\n")
        except (OSError, ValueError, TypeError) as e:
            self.error = f"écriture impossible : {e}"

    def event(self, kind: str, **data: Any) -> None:
        with self._lock:
            self._append("evenements.jsonl", dict(data, kind=kind))

    def client(self, report: dict) -> None:
        with self._lock:
            self._append("ecrans.jsonl", report)

    def note_rejected(self, message: str) -> None:
        """Une trame refusée suffit à ouvrir un relevé : sans cela, un plugin refusé en bloc ne serait jamais « en direct »."""
        with self._lock:
            if not self.recording and not self._blocked and self.auto:
                self.start("auto")
            if self.recording:
                self.rejected += 1
                if self.rejected <= 50:
                    self.event("refus", message=message[:600])


class RecorderLogHandler(logging.Handler):
    """Copie les avertissements et erreurs du serveur dans le relevé en cours."""

    def __init__(self, target: "Recorder") -> None:
        super().__init__(level=logging.WARNING)
        self.target = target

    def emit(self, record: logging.LogRecord) -> None:
        if record.name == __name__ or not self.target.recording:
            return
        try:
            self.target.event("journal", niveau=record.levelname, source=record.name, message=record.getMessage()[:600])
        except Exception:
            pass


recorder = Recorder()
