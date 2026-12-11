"""Bilan de la dernière séance (dash simplifié, phase 6, amélioration n° 16, 2026-12-11).

L'ingénieur (core/engineer.py) le tient à jour à chaque tour bouclé ; le message `race.state` l'envoie aux tablettes et la Samsung
l'affiche sur son écran d'attente. Fichier : data/engineer/derniere-seance.json sur le PC (hors Git, garde le bilan après un
redémarrage du serveur) ; variable COCKPIT_SESSION_SUMMARY pour les tests. Un fichier absent ou abîmé est ignoré.
"""
from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Optional

DEFAULT_PATH = Path(__file__).resolve().parent.parent / "data" / "engineer" / "derniere-seance.json"


class SessionSummaryStore:
    def __init__(self, path: Optional[os.PathLike] = None) -> None:
        self.path = Path(path or os.environ.get("COCKPIT_SESSION_SUMMARY") or DEFAULT_PATH)

    def get(self) -> Optional[dict]:
        try:
            raw = json.loads(self.path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return None
        return raw if isinstance(raw, dict) and raw.get("session") and raw.get("laps") else None

    def put(self, summary: dict) -> None:
        if not isinstance(summary, dict) or not summary.get("laps"):
            return
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            tmp = self.path.with_suffix(".tmp")
            tmp.write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
            os.replace(tmp, self.path)
        except OSError:
            pass


session_summary_store = SessionSummaryStore()
