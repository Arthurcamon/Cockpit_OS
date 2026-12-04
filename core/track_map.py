"""
Cockpit OS — Tracé des circuits pour la carte de la page Endurance (R3b, 2026-11-25).

SimHub ne fournit pas le dessin d'un circuit. Le tracé est donc ENREGISTRÉ UNE FOIS par circuit à partir de ce que le jeu
envoie du joueur : sa position sur la piste (0 à 1, `trackMap.playerPct`) et ses coordonnées dans le monde (X et Z,
`trackMap.playerX` / `playerZ`). La piste est découpée en N_BINS tranches ; chaque tranche garde le premier point reçu
(hors passage aux stands). Dès que COVERAGE_MIN des tranches sont remplies (sans grand trou), le tracé est écrit dans
`data/tracks/<circuit>.json` (variable COCKPIT_TRACKS_DIR pour les tests) et ne change plus.

Les autres voitures n'ont pas besoin de coordonnées : leur position sur la piste (0 à 1) suffit pour les placer sur le tracé.
Aucune valeur inventée : sans tracé enregistré, l'état est « recording » et la page n'affiche aucune carte.
"""

import json
import os
import re
import unicodedata
from pathlib import Path
from typing import Any, Dict, List, Optional

from core.logger import get_logger

logger = get_logger(__name__)

N_BINS = 400
COVERAGE_MIN = 0.85           # part des tranches à remplir avant d'enregistrer (0,95 n'était pas atteint en 3 tours, 2026-12-04)
MAX_GAP = 12                  # … à condition qu'aucun trou ne dépasse 3 % du tour (les trous sont interpolés)
MIN_STEP = 0.0005             # progression minimale (0-1) entre deux échantillons pris en compte (évite de remplir à l'arrêt)


def tracks_dir() -> Path:
    custom = os.environ.get("COCKPIT_TRACKS_DIR")
    return Path(custom) if custom else Path(__file__).resolve().parent.parent / "data" / "tracks"


def slug(name: str) -> str:
    s = unicodedata.normalize("NFKD", str(name or "")).encode("ascii", "ignore").decode()
    s = re.sub(r"[^a-zA-Z0-9]+", "-", s).strip("-").lower()
    return s[:80]


def _num(v: Any) -> Optional[float]:
    return float(v) if isinstance(v, (int, float)) and not isinstance(v, bool) and v == v and abs(v) != float("inf") else None


class TrackMapService:
    def __init__(self) -> None:
        self.track: str = ""                     # circuit en cours (slug)
        self.bins: List[Optional[tuple]] = [None] * N_BINS
        self.filled = 0
        self.last_pct: Optional[float] = None
        self.saved = False                       # tracé du circuit en cours déjà enregistré

    def _reset(self, track: str) -> None:
        self.track = track
        self.bins = [None] * N_BINS
        self.filled = 0
        self.last_pct = None
        self.saved = self.path(track).exists() if track else False

    @staticmethod
    def path(track: str) -> Path:
        return tracks_dir() / f"{track}.json"

    # ── Enregistrement ──
    def ingest(self, frame: Any) -> None:
        """Une trame de télémétrie (dict). Ne lève jamais d'exception."""
        try:
            self._ingest(frame)
        except Exception as e:                      # le tracé ne doit jamais gêner la télémétrie
            logger.warning(f"Tracé : trame ignorée ({e})")

    def _ingest(self, frame: Any) -> None:
        if not isinstance(frame, dict):
            return
        session = frame.get("session") if isinstance(frame.get("session"), dict) else {}
        track = slug(session.get("trackName"))
        if track != self.track:
            self._reset(track)
        if not track or self.saved:
            return
        m = frame.get("trackMap") if isinstance(frame.get("trackMap"), dict) else {}
        pct, x, z = _num(m.get("playerPct")), _num(m.get("playerX")), _num(m.get("playerZ"))
        if pct is None or x is None or z is None or not 0 <= pct < 1 or frame.get("isInPit"):
            return
        if self.last_pct is not None and abs(pct - self.last_pct) < MIN_STEP:
            return                                  # voiture à l'arrêt
        self.last_pct = pct
        i = int(pct * N_BINS)
        if self.bins[i] is None:
            self.bins[i] = (round(x, 2), round(z, 2))
            self.filled += 1
            if self.filled >= COVERAGE_MIN * N_BINS and self._widest_gap() <= MAX_GAP:
                self._save()

    def _widest_gap(self) -> int:
        known = [i for i, b in enumerate(self.bins) if b is not None]
        return max(((known[(k + 1) % len(known)] - i) % N_BINS - 1 for k, i in enumerate(known)), default=N_BINS)

    def _filled(self) -> list:
        """N_BINS points : les tranches manquantes sont interpolées entre leurs voisines (circuit bouclé), l'indice = position sur la piste."""
        known = [i for i, b in enumerate(self.bins) if b is not None]
        out = [list(b) if b is not None else None for b in self.bins]
        n = len(out)
        for k, i in enumerate(known):
            j = known[(k + 1) % len(known)]
            gap = (j - i) % n or n
            for step in range(1, gap):
                a, b = self.bins[i], self.bins[j]
                t = step / gap
                out[(i + step) % n] = [round(a[0] + (b[0] - a[0]) * t, 2), round(a[1] + (b[1] - a[1]) * t, 2)]
        return out

    def _save(self) -> None:
        pts = self._filled()
        d = tracks_dir()
        try:
            d.mkdir(parents=True, exist_ok=True)
            tmp = self.path(self.track).with_suffix(".tmp")
            tmp.write_text(json.dumps({"track": self.track, "bins": N_BINS, "points": pts}), encoding="utf-8")
            tmp.replace(self.path(self.track))
            self.saved = True
            logger.info(f"Tracé enregistré : {self.track} ({len(pts)} points)")
        except OSError as e:
            logger.warning(f"Tracé non enregistré : {e}")

    # ── Lecture ──
    def get(self, track_name: str) -> Dict[str, Any]:
        t = slug(track_name)
        if not t:
            return {"status": "unknown", "track": "", "points": []}
        p = self.path(t)
        if p.exists():
            try:
                d = json.loads(p.read_text(encoding="utf-8"))
                return {"status": "ready", "track": t, "points": d.get("points", [])}
            except (OSError, ValueError):
                pass
        progress = round(self.filled / N_BINS, 2) if t == self.track else 0.0
        return {"status": "recording", "track": t, "progress": progress, "points": []}


track_map = TrackMapService()
