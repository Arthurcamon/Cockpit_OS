"""
Réglages Fanatec FAVORIS (D2a, 2026-12-01) : une seule liste, enregistrée sur le PC, partagée par les écrans.

Ce n'est qu'une préférence d'affichage : rien n'est écrit sur la base ni dans les profils .pws.
Fichier : data/fanatec_favorites.json (variable COCKPIT_FANATEC_FAVORITES pour les tests). La liste est toujours rendue dans
l'ordre de la table des réglages. Un fichier illisible n'est pas écrasé.
"""

import json
import os
import threading
from pathlib import Path
from typing import Optional

from core.logger import get_logger
from fanatec.settings import BY_KEY, SETTINGS

logger = get_logger(__name__)

_lock = threading.Lock()


def path() -> Path:
    custom = os.environ.get("COCKPIT_FANATEC_FAVORITES")
    return Path(custom) if custom else Path(__file__).resolve().parent.parent / "data" / "fanatec_favorites.json"


def _read() -> Optional[list]:
    """Liste enregistrée ; [] si le fichier n'existe pas ; None s'il est illisible."""
    p = path()
    if not p.exists():
        return []
    try:
        keys = json.loads(p.read_text(encoding="utf-8")).get("keys")
        if not isinstance(keys, list):
            raise ValueError("« keys » n'est pas une liste")
    except (OSError, ValueError, AttributeError) as e:
        logger.warning(f"Favoris Fanatec illisibles ({p.name}) : {e}")
        return None
    wanted = {k for k in keys if isinstance(k, str) and k in BY_KEY}
    return [s.key for s in SETTINGS if s.key in wanted]


def load() -> list:
    return _read() or []


def set_favorite(key, on) -> Optional[list]:
    """Ajoute ou retire UN réglage (deux écrans ne s'écrasent pas l'un l'autre). Retourne la nouvelle liste,
    None si la demande est refusée (réglage inconnu, fichier illisible, écriture impossible)."""
    if not isinstance(key, str) or key not in BY_KEY or not isinstance(on, bool):
        return None
    with _lock:
        current = _read()
        if current is None:
            return None
        wanted = set(current)
        wanted.add(key) if on else wanted.discard(key)
        keys = [s.key for s in SETTINGS if s.key in wanted]
        p = path()
        try:
            p.parent.mkdir(parents=True, exist_ok=True)
            tmp = p.with_name(p.name + ".tmp")
            tmp.write_text(json.dumps({"keys": keys}), encoding="utf-8")
            tmp.replace(p)
        except OSError as e:
            logger.warning(f"Favoris Fanatec non enregistrés : {e}")
            return None
        return keys


def message(keys: Optional[list] = None) -> dict:
    return {"type": "fanatec.favorites", "keys": load() if keys is None else keys}
