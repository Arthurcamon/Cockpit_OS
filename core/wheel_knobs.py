"""Molettes du volant → widgets de la Samsung (multilink du PE F499, demande du 2026-12-13).

Le multilink a 12 couches ; à chaque couche les deux molettes latérales envoient quatre boutons, en impulsions brèves.
Mesuré par l'utilisateur en couche 3 (2026-12-13) : molette de droite 73 (monte) / 74 (descend), gauche 75 / 76. Les couches se
suivent de quatre en quatre et la couche 1 vient après la 12 (essai du même jour : 113 quand la molette centrale est sur 68).
Seule la couche choisie (3 par défaut) change les widgets ; côtés et sens restent inversables dans Réglages › Widgets.
Réglage écrit dans data/wheel.json (variable COCKPIT_WHEEL pour les tests).

`watch` écoute le volant sur son propre fil (core/wheel.py : écoute passive, rien n'est envoyé au volant).
"""
import json
import os
import sys
import threading
from pathlib import Path
from typing import Any, Callable, Optional

from core import wheel
from core.logger import get_logger

logger = get_logger(__name__)

DEVICE = "0483:CB14"              # volant PE F499
LAYERS = 12
FIRST_BUTTON = 69                 # première molette de la couche 2
DEFAULTS = {"device": DEVICE, "layer": 3, "swap": False, "invert": False}
POLL_SECONDS = 0.01


def config_path() -> Path:
    custom = os.environ.get("COCKPIT_WHEEL")
    return Path(custom) if custom else Path(__file__).resolve().parent.parent / "data" / "wheel.json"


def _valid(field: str, value: Any) -> bool:
    if field == "layer":
        return type(value) is int and 1 <= value <= LAYERS
    return field in ("swap", "invert") and isinstance(value, bool)


class Knobs:
    def __init__(self, path: Optional[Path] = None) -> None:
        self.path = Path(path) if path else config_path()
        self.prefs = dict(DEFAULTS)
        try:
            saved = json.loads(self.path.read_text(encoding="utf-8"))
        except FileNotFoundError:
            return
        except (OSError, ValueError) as err:
            logger.warning(f"volant : réglage illisible, valeurs par défaut ({err})")
            return
        if not isinstance(saved, dict):
            return
        for field in ("layer", "swap", "invert"):
            if _valid(field, saved.get(field)):
                self.prefs[field] = saved[field]
        if isinstance(saved.get("device"), str):          # un autre volant : à écrire à la main dans le fichier
            self.prefs["device"] = saved["device"].upper()

    @property
    def device(self) -> str:
        return self.prefs["device"]

    def action(self, ident: str, button: int) -> Optional[tuple]:
        """(côté, pas) pour un bouton qui vient d'être enfoncé ; pas = 1 (suivant) ou -1 (précédent). None : pas pour nous."""
        offset = button - (FIRST_BUTTON + 4 * ((self.prefs["layer"] - 2) % LAYERS))
        if ident != self.device or not 0 <= offset < 4:
            return None
        side = "right" if (offset < 2) != self.prefs["swap"] else "left"
        step = 1 if (offset % 2 == 0) != self.prefs["invert"] else -1
        return side, step

    def choose(self, field: str, value: Any) -> dict:
        if _valid(field, value):
            self.prefs[field] = value
            try:
                self.path.parent.mkdir(parents=True, exist_ok=True)
                self.path.write_text(json.dumps(self.prefs, indent=2), encoding="utf-8")
            except OSError as err:
                logger.warning(f"volant : réglage non enregistré ({err})")
        return self.state()

    def state(self) -> dict:
        return {"type": "wheel.state", "layer": self.prefs["layer"], "swap": self.prefs["swap"], "invert": self.prefs["invert"]}


def watch(knobs: Knobs, on_action: Callable[[str, int], None], stop: threading.Event) -> None:
    """À lancer sur un fil à part : appelle on_action(côté, pas) à chaque cran de molette, jusqu'à `stop`."""
    if sys.platform != "win32":
        return
    reader, buttons = wheel.Reader(), wheel.Buttons()
    reader.only = knobs.device                    # les autres périphériques (base, pédalier) ne sont même pas décodés
    try:
        reader.open()
        seen = False
        while not stop.wait(POLL_SECONDS):
            for device, report_id, pressed in reader.poll():
                if not seen:
                    seen = True
                    logger.info(f"volant : {device.label} écouté, molettes de la couche {knobs.prefs['layer']}")
                for number, down in buttons.update(device.handle, report_id, pressed):
                    found = knobs.action(device.ident, number) if down else None
                    if found:
                        on_action(*found)
    except Exception as err:                      # le volant ne doit jamais gêner le reste de l'application
        logger.warning(f"volant : écoute arrêtée ({err})")
    finally:
        reader.close()


knobs = Knobs()
