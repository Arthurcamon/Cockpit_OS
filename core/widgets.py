"""Widgets de la Samsung (dash Le Mans Ultimate, 2026-12-12 ; docs/ipad/SPEC-widgets-samsung.md § 4).

Deux emplacements (gauche, droit). Pour chacun : les widgets actifs (ceux qui défilent), celui « au départ », celui du
« coup d'œil » (affiché tant qu'on maintient) et celui affiché en ce moment. Le PC tient cet état et diffuse
{"type": "widgets.state", ...} aux deux tablettes. Jamais deux fois le même widget à l'écran.

La sélection est écrite dans data/widgets.json (variable COCKPIT_WIDGETS pour les tests). On y note les widgets DÉCOCHÉS :
un widget ajouté par une version suivante est ainsi actif d'office.
"""
import json
import os
import time
from pathlib import Path
from typing import Any, Optional

from core.logger import get_logger

logger = get_logger(__name__)

AVAILABLE = ("classement", "chrono", "energie", "carte", "duel", "meteo", "voiture")       # dans l'ordre du défilement
SIDES = ("left", "right")
DEFAULT_START = {"left": "chrono", "right": "classement"}
FIELDS = ("active", "start", "quick")


def config_path() -> Path:
    custom = os.environ.get("COCKPIT_WIDGETS")
    return Path(custom) if custom else Path(__file__).resolve().parent.parent / "data" / "widgets.json"


def _other(side: str) -> str:
    return SIDES[1 - SIDES.index(side)]


class Widgets:
    def __init__(self, path: Optional[Path] = None) -> None:
        self.path = Path(path) if path else config_path()
        self.sides = {s: {"off": set(), "start": DEFAULT_START[s], "quick": None} for s in SIDES}
        self._load()
        for s in SIDES:
            self.sides[s]["shown"] = self.sides[s]["start"]
        self._settle()

    # ── Lecture / écriture ──
    def _load(self) -> None:
        try:
            saved = json.loads(self.path.read_text(encoding="utf-8"))
        except FileNotFoundError:
            return
        except (OSError, ValueError) as err:
            logger.warning(f"widgets : fichier illisible, valeurs par défaut ({err})")
            return
        for s in SIDES:
            v = saved.get(s) if isinstance(saved, dict) else None
            if not isinstance(v, dict):
                continue
            off = v.get("off")
            off = {w for w in off if w in AVAILABLE} if isinstance(off, list) else set()
            mine = self.sides[s]
            mine["off"] = off if len(off) < len(AVAILABLE) else set()
            if v.get("start") in AVAILABLE:
                mine["start"] = v["start"]
            if v.get("quick") in AVAILABLE:
                mine["quick"] = v["quick"]

    def _save(self) -> None:
        data = {s: {"off": sorted(v["off"]), "start": v["start"], "quick": v["quick"]} for s, v in self.sides.items()}
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            tmp = self.path.with_suffix(".tmp")
            tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
            for attempt in range(3):
                try:
                    os.replace(tmp, self.path)
                    break
                except PermissionError:                            # dossier synchronisé (OneDrive) : fichier occupé un instant
                    if attempt == 2:
                        raise
                    time.sleep(0.05)
        except OSError as err:                                     # la sélection reste en mémoire
            logger.warning(f"widgets : sélection non enregistrée ({err})")

    # ── Règles ──
    def _active(self, side: str) -> list:
        return [w for w in AVAILABLE if w not in self.sides[side]["off"]]

    def _settle(self) -> None:
        """Chaque côté montre un widget actif ; le droit ne montre jamais celui de gauche (quitte à en montrer un décoché)."""
        left, right = self.sides["left"], self.sides["right"]
        active = self._active("left")
        if left["shown"] not in active:
            left["shown"] = next((w for w in active if w != right["shown"]), active[0])
        active = self._active("right")
        if right["shown"] not in active or right["shown"] == left["shown"]:
            right["shown"] = next((w for w in active + list(AVAILABLE) if w != left["shown"]), None)

    def _after(self, side: str, widget: str, taken: Optional[str], step: int = 1) -> Optional[str]:
        """Le widget actif qui suit (ou précède, step = -1) `widget` de ce côté, en sautant `taken`."""
        i = AVAILABLE.index(widget) if widget in AVAILABLE else -1
        active = self._active(side)
        order = AVAILABLE[i + 1:] + AVAILABLE[:i + 1]
        if step < 0:
            order = tuple(reversed(order[:-1])) + order[-1:]
        return next((w for w in order if w in active and w != taken), None)

    # ── Actions ──
    def next(self, side: str, step: int = 1) -> dict:
        if side in SIDES:
            found = self._after(side, self.sides[side]["shown"], self.sides[_other(side)]["shown"], step)
            if found:
                self.sides[side]["shown"] = found
                self._settle()
        return self.state()

    def choose(self, side: str, widget: str, field: str, value: Any) -> dict:
        if side not in SIDES or widget not in AVAILABLE or field not in FIELDS or not isinstance(value, bool):
            return self.state()
        mine, other = self.sides[side], self.sides[_other(side)]
        if field == "quick":
            if value:
                mine["quick"] = widget
            elif mine["quick"] == widget:
                mine["quick"] = None
        elif field == "start":
            if not value or other["start"] == widget:              # un « au départ » par côté, jamais le même des deux
                return self.state()
            mine["start"] = widget
            mine["off"].discard(widget)
        elif value:
            mine["off"].discard(widget)
        else:
            if self._active(side) == [widget]:                     # au moins un actif par côté
                return self.state()
            mine["off"].add(widget)
            if mine["start"] == widget:
                mine["start"] = self._after(side, widget, other["start"]) or self._after(side, widget, None)
            if mine["shown"] == widget:
                mine["shown"] = self._after(side, widget, other["shown"])
        self._settle()
        self._save()
        return self.state()

    def state(self) -> dict:
        return {"type": "widgets.state", "available": list(AVAILABLE),
                "sides": {s: {"active": self._active(s), "start": v["start"], "quick": v["quick"], "shown": v["shown"]} for s, v in self.sides.items()}}


widgets = Widgets()
