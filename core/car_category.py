"""Catégorie de la voiture du joueur (dash simplifié, 2026-12-11) : HY, LMP2, LMP3, GT3, GTE, ou None si inconnue.
L'affichage de l'iPad en dépend (docs/ipad/SPEC-dash-simplifie-LMU.md § 5.2)."""
from typing import Any, Optional


def car_category(raw: Any) -> Optional[str]:
    c = str(raw or "").strip().lower()
    if not c:
        return None
    if "hyper" in c or c in ("lmh", "lmdh"):
        return "HY"
    if "p2" in c:
        return "LMP2"
    if "p3" in c:
        return "LMP3"
    if "gte" in c:
        return "GTE"
    if "gt3" in c:
        return "GT3"
    return None
