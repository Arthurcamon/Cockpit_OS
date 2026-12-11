"""Consommation mémorisée par voiture et circuit (dash simplifié, phase 3, amélioration n° 1, 2026-12-11).

L'ingénieur (core/engineer.py) écrit ici la consommation moyenne de ses tours propres à la fin d'un relais ou d'une séance,
et la relit au début de la séance suivante sur la même voiture et le même circuit : le plan d'arrêt est juste dès le premier tour.
Fichier : data/engineer/consommation.json sur le PC (hors Git) ; variable COCKPIT_FUEL_MEMORY pour les tests.
Un fichier absent, vide ou abîmé est ignoré (jamais d'exception vers l'ingénieur).
"""
from __future__ import annotations

import datetime as _dt
import json
import os
from pathlib import Path
from typing import Optional

DEFAULT_PATH = Path(__file__).resolve().parent.parent / "data" / "engineer" / "consommation.json"
MAX_LAPS = 30           # poids maximal de l'historique : les nouvelles séances comptent toujours


def _key(car: str, track: str) -> str:
    return f"{car.strip()}|{track.strip()}"


class FuelMemory:
    def __init__(self, path: Optional[os.PathLike] = None) -> None:
        self.path = Path(path or os.environ.get("COCKPIT_FUEL_MEMORY") or DEFAULT_PATH)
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
        """{"fuel": L/tour ou None, "ve": %/tour ou None, "laps": n} pour cette voiture sur ce circuit, sinon None."""
        if not car or not track:
            return None
        row = self._load().get(_key(car, track))
        if not isinstance(row, dict) or not isinstance(row.get("laps"), (int, float)) or row["laps"] <= 0:
            return None
        def ok(v):
            return v if isinstance(v, (int, float)) and v > 0 else None
        fuel, ve = ok(row.get("fuel")), ok(row.get("ve"))
        return {"fuel": fuel, "ve": ve, "laps": row["laps"]} if fuel or ve else None

    def add(self, car: str, track: str, fuel: Optional[float], ve: Optional[float], laps: int) -> None:
        """Ajoute `laps` tours de moyenne `fuel` (L/tour) et `ve` (%/tour) ; moyenne pondérée par le nombre de tours."""
        if not car or not track or laps <= 0 or not (fuel or ve):
            return
        data = self._load()
        old = self.get(car, track) or {"fuel": None, "ve": None, "laps": 0}
        n_old = min(old["laps"], MAX_LAPS)

        def mix(a, b):
            if not b:
                return a
            if not a:
                return b
            return round((a * n_old + b * laps) / (n_old + laps), 4)

        data[_key(car, track)] = {"car": car, "track": track, "fuel": mix(old["fuel"], fuel), "ve": mix(old["ve"], ve),
                                  "laps": n_old + laps, "updated": _dt.datetime.now().isoformat(timespec="seconds")}
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            tmp = self.path.with_suffix(".tmp")
            tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
            os.replace(tmp, self.path)
        except OSError:
            pass


fuel_memory = FuelMemory()
