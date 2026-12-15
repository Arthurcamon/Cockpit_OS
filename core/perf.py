"""Ménager le PC de jeu (2026-12-15) : sur un PC moyen, les tâches de fond gênaient le moteur physique de Le Mans Ultimate.

Ici, ce qui change quand une séance envoie ses données (état « live » de core/race_state.py)."""
import sys

import psutil

from core.logger import get_logger

logger = get_logger(__name__)
_applied = None


def in_session() -> bool:
    from core.race_state import race_state
    return race_state.diagnostic()["state"] == "live"


def audio_interval() -> float:
    """Le volume changé sur le PC apparaît sur les tablettes en 0,5 s, ou 2 s pendant une séance."""
    return 2.0 if in_session() else 0.5


def apply_priority(live: bool) -> None:
    """Priorité « inférieure à la normale » pendant une séance : Windows sert le jeu d'abord.

    Seulement pendant la séance : un programme lancé par un parent en priorité réduite en hérite, et un jeu lancé
    depuis Cockpit OS serait pénalisé."""
    global _applied
    if sys.platform != "win32" or live == _applied:
        return
    try:
        psutil.Process().nice(psutil.BELOW_NORMAL_PRIORITY_CLASS if live else psutil.NORMAL_PRIORITY_CLASS)
        _applied = live
    except psutil.Error as err:
        logger.warning(f"Priorité du serveur inchangée : {err}")
