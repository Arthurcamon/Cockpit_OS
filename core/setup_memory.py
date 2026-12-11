"""Réglages électroniques mémorisés par voiture et circuit (dash simplifié, phase 5, amélioration n° 20, 2026-12-11).

L'ingénieur (core/engineer.py) écrit ici les réglages de votre meilleur tour propre de la séance, et les compare au début de la
séance suivante sur la même voiture et le même circuit : « Réglages différents de votre meilleur tour : TC 4 (5) ».
Fichier : data/engineer/reglages.json sur le PC (hors Git) ; variable COCKPIT_SETUP_MEMORY pour les tests.
Un fichier absent, vide ou abîmé est ignoré (jamais d'exception vers l'ingénieur).
"""
from __future__ import annotations

import datetime as _dt
import json
import os
from pathlib import Path
from typing import Optional

DEFAULT_PATH = Path(__file__).resolve().parent.parent / "data" / "engineer" / "reglages.json"


def _key(car: str, track: str) -> str:
    return f"{car.strip()}|{track.strip()}"


class SetupMemory:
    def __init__(self, path: Optional[os.PathLike] = None) -> None:
        self.path = Path(path or os.environ.get("COCKPIT_SETUP_MEMORY") or DEFAULT_PATH)
        self._data: Optional[dict] = None

    def _load(self) -> dict:
        if self._data is None:
            try:
                raw = json.loads(self.path.read_text(encoding="utf-8"))
                self._data = raw if isinstance(raw, dict) else {}
            except (OSError, ValueError):
                self._data = {}
        return self._data

    def get(self, car: str, track: str) -> Optional[dict]:
        """Réglages {nom: valeur} de cette voiture sur ce circuit, sinon None."""
        if not car or not track:
            return None
        row = self._load().get(_key(car, track))
        settings = row.get("settings") if isinstance(row, dict) else None
        if not isinstance(settings, dict):
            return None
        out = {k: v for k, v in settings.items() if isinstance(v, (int, float)) and not isinstance(v, bool)}
        return out or None

    def put(self, car: str, track: str, settings: dict, lap_time: Optional[float]) -> None:
        clean = {k: v for k, v in (settings or {}).items() if isinstance(v, (int, float)) and not isinstance(v, bool)}
        if not car or not track or not clean:
            return
        data = self._load()
        data[_key(car, track)] = {"car": car, "track": track, "settings": clean, "lapTime": lap_time,
                                  "updated": _dt.datetime.now().isoformat(timespec="seconds")}
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            tmp = self.path.with_suffix(".tmp")
            tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
            os.replace(tmp, self.path)
        except OSError:
            pass


setup_memory = SetupMemory()
