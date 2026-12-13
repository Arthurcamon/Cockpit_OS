"""L'ingénieur de course (phase 4, 2026-12-04 ; docs/ipad/SPEC-ingenieur-LMU.md § 5).

Il vit sur le PC : il lit chaque trame, retient les tours et le relais, et choisit UN message prioritaire avec sa raison.
Rien n'est affiché à cette phase (`GET /api/engineer`, événements de la boîte noire). Il ne conseille jamais sur une donnée absente.

Unités relevées en jeu (2026-12-04) : dégâts `aero` / `susp*` de 0 à 1 ; `trackWetness` en % ; prévisions `n0..n4Rain` en %,
aux 0 / 25 / 50 / 75 / 100 % de `weather.sessionMinutes` ; durées d'arrêt `pit.*` en secondes ; usure des pneus = gomme RESTANTE (%).
"""
import bisect
import datetime as _dt
import json
import math
import re
from typing import Any, List, Optional

from core.car_category import car_category

RESERVE_LAPS = 0.5          # marge de carburant / énergie
MAX_STOPS = 99              # plan d'arrêts : garde-fou
SECTOR_HOLD = 5.0           # s : les trois secteurs restent affichés après la ligne
TYRE_CHANGE_BELOW = 50.0    # gomme restante projetée à l'arrivée (%)
AVERAGE_LAPS = 5            # tours propres pris en compte
MIN_CLEAN_LAPS = 2
HOLD_SECONDS = 8.0          # un message reste au moins ce temps, sauf plus urgent
RAIN_ALERT = 30             # % de risque à partir duquel la pluie est annoncée
WET_TRACK = 15.0            # % de mouillage à partir duquel les pneus pluie sont conseillés (2026-12-04 : 5 % était trop tôt)
DRY_TRACK = 5.0             # % en dessous duquel on repasse en slicks (marge : pas d'aller-retour entre les deux)
DAMAGE_MIN = 0.02
SUSP_SERIOUS = 0.30
STEPS_PER_POINT = 4         # limites de piste : 1 unité = 0,25 point (vérifié en jeu le 2026-12-04)
LIMIT_WARNING = 1.5         # avertissement persistant quand il reste au plus ce nombre de points
LIMIT_NOTICE_SECONDS = 10.0
CORNERS = (("FL", "AVG"), ("FR", "AVD"), ("RL", "ARG"), ("RR", "ARD"))
# Dash simplifié (2026-12-11, docs/ipad/SPEC-dash-simplifie-LMU.md § 4.3 et 4.4) : situations du bloc gauche de la Samsung et bandeaux
SITUATION_HOLD = 3.0        # une situation reste au moins ce temps (pas d'aller-retour), sauf plus urgente
AERO_CRITICAL = 0.30        # [choix par défaut] aéro à partir duquel les dégâts sont « critiques »
RAIN_SOON_SECONDS = 600     # pluie annoncée dans le bloc gauche : dans les 10 minutes
SITUATION_ORDER = ("start", "pit", "damage", "rain", "stint")  # phase 6 : départ en premier ; phase 5 : bilan de relais en dernier
LIMITER_SPEED = 5.0         # km/h : au-dessus, dans la voie des stands sans limiteur = limiteur oublié
# Dash simplifié, phase 3 (2026-12-11, docs/ipad/PLAN-dash-simplifie-phase3.md) : carburant
MEMORY_MIN_LAPS = 3         # tours propres au moins pour mémoriser une consommation (core/fuel_memory.py)
SAVE_MAX = 0.10             # [choix par défaut, à régler en phase 7] économie proposée au plus 10 % de la consommation
PIT_MENU_LAPS = 2           # le menu des stands est vérifié à partir de 2 tours avant l'arrêt
# Dash simplifié, phase 4 (2026-12-11, docs/ipad/PLAN-dash-simplifie-phase4.md) : delta en direct calculé ici (celui du plugin est inutilisable)
TRACE_BACK = 0.05           # recul de la position (fraction du tour) au-delà duquel le tour n'est plus une référence
TRACE_JUMP = 0.20           # saut de la position entre deux trames au-delà duquel le tour n'est plus une référence
TRACE_MIN_POINTS = 20
CLOCK_STEP_MAX = 0.5        # sans chrono du jeu : écart maximal compté entre deux trames (secondes)
# Dash simplifié, phase 5 (2026-12-11, docs/ipad/PLAN-dash-simplifie-phase5.md) : course. Seuils [choix par défaut, à régler en phase 7]
TRAFFIC_MIN_GAIN = 1.0      # s/tour : plus lente que vous d'au moins ce temps
TRAFFIC_WINDOW = (5.0, 30.0)  # rejointe dans ce délai (s)
TRAFFIC_GROUP = 5.0         # voitures rejointes dans les 5 s qui suivent la première : comptées ensemble
UNDERCUT_LAPS = 3.0         # arrêt prévu dans au plus ce nombre de tours
UNDERCUT_MIN_GAIN = 0.3     # gain des pneus neufs (s) au moins
UNDERCUT_MIN_LAPS = 6       # tours propres du relais au moins
STINT_SHOW = 45.0           # bilan de relais affiché au plus ce temps après la sortie des stands
BRAKE_LIMITS = {"carbon": (850.0, 250.0), "steel": (750.0, 200.0)}   # (trop chauds, trop froids) en °C
CARBON_BRAKES = ("HY", "LMP2")
BRAKE_HOT_SECONDS = 3.0
SETUP_KEYS = (("tc", "TC"), ("tcSlip", "TC slip"), ("tcCut", "TC cut"), ("abs", "ABS"), ("brakeBias", "répartition"),
              ("brakeMigration", "migration"), ("engineMap", "carte moteur"), ("frontAntiSway", "antiroulis av."),
              ("rearAntiSway", "antiroulis ar."), ("regenSetting", "regen"), ("deploySetting", "deploy"))
SETUP_LISTED = 3
# Dash simplifié, phase 6 (2026-12-11, docs/ipad/PLAN-dash-simplifie-phase6.md) : procédure de départ (mGamePhase du jeu)
PHASE_FORMATION, PHASE_LIGHTS = 3, 4
TYRE_COLD = 70.0            # °C : pneus froids pendant le tour de formation [choix par défaut]
DUEL_LAPS = 3               # widget Devant / derrière : tendance moyennée sur ce nombre de tours au plus


def _num(v: Any) -> Optional[float]:
    return float(v) if isinstance(v, (int, float)) and not isinstance(v, bool) and v == v and abs(v) != float("inf") else None


def _fr(v: float, digits: int = 2) -> str:
    return f"{v:.{digits}f}".replace(".", ",")


def _short(v: float) -> str:
    """1,25 · 3,5 · 5 — sans zéros inutiles."""
    return f"{v:.2f}".rstrip("0").rstrip(".").replace(".", ",")


def _mean(values: list) -> Optional[float]:
    return sum(values) / len(values) if values else None


def _stamp(v: Any) -> Optional[float]:
    if isinstance(v, str):
        try:
            return _dt.datetime.fromisoformat(v[:26]).timestamp()
        except ValueError:
            return None
    return _num(v)


def _kind(session_type: Any) -> Optional[str]:
    t = str(session_type or "").lower()
    if "race" in t:
        return "race"
    if "qualif" in t:
        return "qualifying"
    if "practice" in t or "warm" in t:
        return "practice"
    return None                       # menus (« Test day » : valeurs sans sens), inconnu


class Engineer:
    def __init__(self, memory: Any = None, setups: Any = None, summaries: Any = None) -> None:
        # memory : core.fuel_memory.FuelMemory ; setups : core.setup_memory.SetupMemory (le serveur).
        # Sans mémoire (outils de rejeu, tests), rien n'est lu ni écrit.
        self.memory = memory
        self.setups = setups
        self.summaries = summaries                 # core.session_summary.SessionSummaryStore (phase 6) : bilan de la dernière séance
        self.car = ""
        self.reset()

    def reset(self, kind: Optional[str] = None, track: str = "") -> None:
        self.kind, self.track = kind, track
        self.laps: List[dict] = []
        self._sectors = [{"gap": None, "cls": None} for _ in range(3)]
        self.stint = 1
        self._current: Optional[dict] = None      # tour en cours
        self._pending: Optional[dict] = None      # tour bouclé dont le temps n'est pas encore arrivé
        self._was_pit = False
        self._message: Optional[dict] = None
        self._since = 0.0
        self._values = self._empty_values()
        self._saved = 0                            # tours déjà passés à la mémoire de consommation
        self._save_from: Optional[int] = None      # premier tour roulé avec l'objectif d'économie
        self._ref: Optional[dict] = None           # trace du meilleur tour propre : {"time", "pct": [...], "t": [...]}
        self._live: Optional[dict] = None          # delta en direct contre cette référence
        self._clock_at: Optional[float] = None     # heure de la dernière trame comptée (chrono de secours)
        self._bounds: dict = {}                    # phase 5 : position où commence chaque secteur (apprise)
        self._sector_idx: Optional[float] = None
        self._stint_summary: Optional[dict] = None # bilan du relais qui vient de finir
        self._stint_until = 0.0
        self._stint_lap: Optional[int] = None
        self._hot_since: dict = {"avant": None, "arrière": None}
        self._setup_ref: Optional[dict] = None     # réglages mémorisés (lus une fois par séance)
        self._setup_loaded = False
        self._setup_best: Optional[float] = None
        self._me: dict = {}                        # phase 6 : ma place au classement (bilan de séance)
        self._duel: Optional[dict] = None          # widgets : voisins de la catégorie
        self._gaps: dict = {}                      # nom -> {"stops": n, "at": [(mon tour, écart), …]} : un point par tour bouclé
        self._rain: Optional[dict] = None          # widgets : pluie à venir
        self._left: Optional[float] = None
        self._points: Optional[float] = None
        self._points_at: Optional[float] = None
        self._now = 0.0
        self._situation: Optional[dict] = None
        self._situation_since = 0.0
        self._banner: Optional[dict] = None

    @staticmethod
    def _empty_values() -> dict:
        return {k: None for k in ("fuelPerLap", "vePerLap", "paceSeconds", "paceEstimated", "regularitySeconds", "trendSecondsPerLap", "lapsRemaining", "autonomyLaps",
                                  "limiter", "pitLap", "stops", "refuelLiters", "refuelVePercent", "refuelVeTarget", "wearPerLap", "tyresAtFinish", "tyresAdvice",
                                  "trackLimitPoints", "trackLimitAllowed", "lapInvalid", "plan", "finishLap",
                                  "fuelSource", "saveTarget", "saveUnit", "saveRate", "lastLapVsTarget", "idealLap", "idealVsPole")}

    # ── Entrée ──
    def ingest(self, frame: Any) -> None:
        if not isinstance(frame, dict):
            return
        session = frame.get("session") if isinstance(frame.get("session"), dict) else {}
        kind = _kind(session.get("type"))
        if kind is None or frame.get("gamePaused"):
            self._clock_at = None                  # la pause ne compte pas dans le chrono de secours du tour
            return
        track = str(session.get("trackName") or "")
        left, lap = _num(session.get("timeLeftSeconds")), _num(session.get("lap"))
        restarted = (self._current is not None and lap is not None and lap < self._current["n"]) or \
                    (left is not None and self._left is not None and left > self._left + 30)
        car = frame.get("car") if isinstance(frame.get("car"), dict) else {}
        car = str(car.get("name") or car.get("model") or "").strip() or self.car
        if kind != self.kind or track != self.track or restarted or car != self.car:
            self._flush_memory()                   # fin de séance : la consommation mesurée est mémorisée
            self.car = car
            self.reset(kind, track)
        self._left = left
        now = _stamp(frame.get("timestamp")) or 0.0
        self._now = now
        self._follow_laps(frame, session, now)
        self._follow_trace(frame, session, now)
        self._follow_sectors(frame, session)
        self._follow_me(frame)
        self._follow_duel(frame, session)
        self._follow_brakes(frame, now)
        self._compute(frame, session)
        coming = self._rain_coming(frame, session)
        self._rain = {"seconds": round(coming[0]), "chance": round(coming[1])} if coming else None
        self._follow_limits(frame, now)
        self._choose(self._candidates(frame, session), now)
        self._follow_situation(frame, session, now)
        self._sectors = self._sector_view(session, now)

    # ── Mémoire des tours ──
    def _follow_laps(self, frame: dict, session: dict, now: float) -> None:
        lap = _num(session.get("lap"))
        if lap is None:
            return
        fuel = frame.get("fuel") or {}
        liters, ve = _num(fuel.get("liters")), _num(fuel.get("ersPercent"))
        wear = {c: _num(((frame.get("tires") or {}).get(c) or {}).get("wear")) for c in ("fl", "fr", "rl", "rr")}
        in_pit = bool(frame.get("isInPit"))
        if in_pit and not self._was_pit:
            self._flush_memory()                   # fin de relais
        if self._was_pit and not in_pit:
            if self.kind == "race":                # phase 5 : bilan du relais qui vient de finir
                self._stint_summary = self._stint_report(self.stint)
                self._stint_until, self._stint_lap = now + STINT_SHOW, int(lap)
            self.stint += 1
        self._was_pit = in_pit
        cur = self._current
        if cur is not None and liters is not None and cur["lastFuel"] is not None and liters > cur["lastFuel"] + 1:
            cur["pit"] = True                                   # ravitaillement

        if cur is None or lap != cur["n"]:
            if cur is not None and lap == cur["n"] + 1:
                end = _num(session.get("timeLeftSeconds"))
                # durée mesurée avec l'horloge de la séance (arrêtée en pause) : sert quand le jeu ne chronomètre pas le tour
                spent = cur["left"] - end if cur["left"] is not None and end is not None else None
                done = dict(cur, endFuel=liters, endVe=ve, endWear=wear, crossed=now, duration=spent if spent and spent > 20 else None)
                self._pending = done
            first = cur is None
            left = _num(session.get("timeLeftSeconds"))
            self._current = cur = {"brakes": [None, None], "setup": {}, "trace": [], "started": False, "broken": False, "clock": 0.0, "road": 0.0, "n": int(lap), "fuel": liters, "ve": ve, "wear": wear, "pit": in_pit, "invalid": False, "yellow": False,
                                   "out": in_pit, "partial": first, "stint": self.stint, "sectors": [None, None, None],
                                   "previousLast": _num(session.get("lastLapTimeSeconds")), "lastFuel": liters, "left": left}
        cur["lastFuel"] = liters
        br = frame.get("brakes") if isinstance(frame.get("brakes"), dict) else {}
        for i, pair in enumerate((("fl", "fr"), ("rl", "rr"))):           # température maximale du tour, avant / arrière
            hot = max((t for t in (_num(br.get(c)) for c in pair) if t is not None), default=None)
            if hot is not None and (cur["brakes"][i] is None or hot > cur["brakes"][i]):
                cur["brakes"][i] = hot
        el = frame.get("electronics") if isinstance(frame.get("electronics"), dict) else {}
        cur["setup"] = {k: _num(el.get(k)) for k, _ in SETUP_KEYS if _num(el.get(k)) is not None}
        cur["pit"] = cur["pit"] or in_pit
        # un tour n'est annulé que s'il a pris un point (essais du 2026-12-12) : countLapFlag s'allume aussi à 0 point
        steps = _num((frame.get("penalties") or {}).get("trackLimitSteps"))
        cut = steps is not None and self._points is not None and steps / STEPS_PER_POINT > self._points     # _points : trame précédente
        cur["invalid"] = cur["invalid"] or bool(session.get("lapInvalidated")) or cut
        cur["yellow"] = cur["yellow"] or str(session.get("flag") or "").lower() == "yellow"
        idx = _num(session.get("currentSectorIndex"))
        if idx == 1:
            cur["seen1"] = True
        for i in (0, 1):
            value = _num(session.get(f"sector{i + 1}Seconds"))
            # à la ligne, le jeu montre encore les secteurs du tour d'avant : n'accepter qu'un secteur fini dans CE tour
            if value and (idx is None or (idx > i + 1 and (cur.get("seen1") or cur["partial"]))):
                cur["sectors"][i] = value
        self._close_pending(session, now)

    def _close_pending(self, session: dict, now: float) -> None:
        p = self._pending
        if p is None:
            return
        last = _num(session.get("lastLapTimeSeconds"))
        changed = last is not None and last != p["previousLast"]
        if not changed and now - p["crossed"] < 3:
            return
        self._pending = None
        sectors = [p["sectors"][0], p["sectors"][1], None]
        if last and last > 0 and sectors[0] and sectors[1]:     # le S3 du jeu arrive parfois après le temps du tour (2026-12-13)
            sectors[2] = round(last - sectors[0] - sectors[1], 3)
        else:
            sectors[2] = _num(session.get("sector3Seconds"))

        def used(a, b):
            return a - b if a is not None and b is not None and a - b > 0 else None

        wear = [used(p["wear"][c], p["endWear"][c]) for c in p["wear"]]
        lap = {"n": p["n"], "time": last, "sectors": sectors, "stint": p["stint"], "fuel": used(p["fuel"], p["endFuel"]), "ve": used(p["ve"], p["endVe"]),
               "wear": max((w for w in wear if w is not None), default=None), "invalid": p["invalid"]}
        lap["clean"] = bool(last) and not (p["pit"] or p["out"] or p["invalid"] or p["yellow"] or p["partial"] or (self.kind == "race" and p["n"] == 1))
        lap["duration"] = p["duration"]
        lap["crossed"] = p["crossed"]
        lap["road"] = p["road"]
        lap["brakes"] = p.get("brakes")
        if lap["clean"] and (self._setup_best is None or last < self._setup_best):     # phase 5 : réglages du meilleur tour
            self._setup_best = last
            if self.setups is not None and self.car and self.track and p.get("setup"):
                try:
                    self.setups.put(self.car, self.track, p["setup"], last)
                except Exception:
                    pass
        lap["usable"] = not (p["pit"] or p["partial"])          # consommation exploitable même si le chrono ne compte pas
        trace = p.get("trace") or []
        if lap["clean"] and not p.get("broken") and len(trace) >= TRACE_MIN_POINTS and trace[0][0] < 0.05 and trace[-1][0] > 0.95                 and (self._ref is None or last < self._ref["time"]):
            self._ref = {"time": last, "pct": [x[0] for x in trace], "t": [x[1] for x in trace]}
        self.laps.append(lap)
        del self.laps[:-200]
        if self.summaries is not None:             # phase 6 : bilan de séance à jour à chaque tour
            try:
                self.summaries.put(self._summary_now())
            except Exception:
                pass

    # ── Delta en direct (phase 4, n° 2) ──
    def _follow_trace(self, frame: dict, session: dict, now: float) -> None:
        """Trace du tour en cours (position 0-1, temps dans le tour) et delta contre la trace du meilleur tour propre."""
        cur, self._live = self._current, None
        step = 0.0 if self._clock_at is None else min(max(now - self._clock_at, 0.0), CLOCK_STEP_MAX)
        self._clock_at = now
        if cur is None:
            return
        cur["clock"] += step
        if not frame.get("isInPit"):
            cur["road"] += step                    # temps roulé hors des stands
        timer = _num(session.get("currentLapTimeSeconds"))
        elapsed = timer if timer is not None and timer >= 0 else cur["clock"]
        pct = _num((frame.get("trackMap") or {}).get("playerPct"))
        if pct is None or not 0 <= pct <= 1:
            return
        trace = cur["trace"]
        if not cur["started"]:
            if pct >= 0.5:                         # dernière position du tour précédent, pas encore passée à zéro
                return
            cur["started"] = True
        prev = trace[-1][0] if trace else None
        if prev is not None:
            if pct < prev - 0.5:                   # ligne franchie avant que le numéro du tour change : ignoré
                return
            if pct < prev - TRACE_BACK or pct - prev > TRACE_JUMP:
                cur["broken"] = True
        if prev is None or pct >= prev:
            trace.append((pct, elapsed))
        ref = self._ref
        if ref is None or pct < ref["pct"][0] or pct > ref["pct"][-1]:
            return
        i = bisect.bisect_left(ref["pct"], pct)
        if i == 0:
            at = ref["t"][0]
        else:
            p0, p1, t0, t1 = ref["pct"][i - 1], ref["pct"][i], ref["t"][i - 1], ref["t"][i]
            at = t0 if p1 <= p0 else t0 + (t1 - t0) * (pct - p0) / (p1 - p0)
        if not frame.get("isInPit"):                       # au stand, le delta n'a pas de sens (essais du 2026-12-12)
            self._live = {"delta": round(elapsed - at, 3), "valid": not (cur["invalid"] or cur["out"] or cur["pit"] or cur["broken"])}

    # ── Phase 5 : secteurs appris, freins, bilan de relais ──
    def _follow_sectors(self, frame: dict, session: dict) -> None:
        """Position où commence chaque secteur : là où le numéro de secteur augmente."""
        idx, pct = _num(session.get("currentSectorIndex")), _num((frame.get("trackMap") or {}).get("playerPct"))
        if idx is not None and self._sector_idx is not None and idx == self._sector_idx + 1 and pct is not None and 0 < pct < 1:
            self._bounds[int(idx)] = pct
        if idx is not None:
            self._sector_idx = idx

    def _sector_of(self, pct: float) -> Optional[int]:
        bounds = sorted(self._bounds.values())
        return 1 + sum(1 for b in bounds if pct >= b) if len(bounds) == 2 else None

    def _brake_limits(self, frame: dict):
        car = frame.get("car") if isinstance(frame.get("car"), dict) else {}
        me = next((e for e in (frame.get("standings") or []) if isinstance(e, dict) and e.get("isPlayer")), {})
        cat = car_category(car.get("class") or car.get("class_") or me.get("vehicleClass"))
        return BRAKE_LIMITS["carbon" if cat in CARBON_BRAKES else "steel"]

    def _follow_brakes(self, frame: dict, now: float) -> None:
        br = frame.get("brakes") if isinstance(frame.get("brakes"), dict) else {}
        hot = self._brake_limits(frame)[0]
        for axle, pair in (("avant", ("fl", "fr")), ("arrière", ("rl", "rr"))):
            t = max((x for x in (_num(br.get(c)) for c in pair) if x is not None), default=None)
            if t is None or t <= hot or frame.get("isInPit"):
                self._hot_since[axle] = None
            elif self._hot_since[axle] is None:
                self._hot_since[axle] = now

    # ── Phase 6 : bilan de séance (écran d'attente de la Samsung) ──
    def _follow_me(self, frame: dict) -> None:
        rows = [e for e in (frame.get("standings") or []) if isinstance(e, dict)]
        me = next((e for e in rows if e.get("isPlayer")), None)
        if not me or not me.get("position"):
            return
        mates = [e for e in rows if me.get("vehicleClass") and e.get("vehicleClass") == me["vehicleClass"] and e.get("position")]
        self._me = {"position": int(me["position"]), "className": me.get("vehicleClass"),
                    "classPosition": 1 + sum(1 for e in mates if e["position"] < me["position"]) if mates else None}

    def _follow_duel(self, frame: dict, session: dict) -> None:
        """Widget « Devant / derrière » : la voiture de ma catégorie juste devant et juste derrière moi.
        Course : écart en piste et tendance par tour (`closing` positif = l'écart se réduit), mesurée à chaque tour bouclé ;
        qualif et essais : leurs meilleurs tours face au mien (`diff` positif = je suis plus lent)."""
        race = self.kind == "race"
        duel: dict = {"mode": "gap" if race else "best", "pos": None, "ahead": None, "behind": None}
        self._duel = duel
        rows = [e for e in (frame.get("standings") or []) if isinstance(e, dict)]
        me = next((e for e in rows if e.get("isPlayer")), None)
        if me is None:
            return
        cat = car_category(me.get("vehicleClass"))
        mates = sorted((e for e in rows if car_category(e.get("vehicleClass")) == cat), key=lambda e: _num(e.get("position")) or 1e9)
        at = next(i for i, e in enumerate(mates) if e is me)
        duel["pos"] = at + 1
        lap = _num(session.get("lap"))
        forming = _num(session.get("gamePhase")) in (PHASE_FORMATION, PHASE_LIGHTS)
        for side, i in (("ahead", at - 1), ("behind", at + 1)):
            if not 0 <= i < len(mates):
                continue
            other = mates[i]
            name = str(other.get("name") or other.get("teamName") or "--")
            item: dict = {"pos": i + 1, "name": name, "inPits": bool(other.get("inPits"))}
            duel[side] = item
            if not race:
                best, mine = _num(other.get("bestLapTime")), _num(me.get("bestLapTime"))
                item["best"] = best if best and best > 0 else None
                item["diff"] = round(mine - best, 3) if item["best"] and mine and mine > 0 else None
                continue
            front, back = (other, me) if side == "ahead" else (me, other)
            driven = _num(front.get("lapsDriven")), _num(back.get("lapsDriven"))
            if None not in driven:                  # les retards sur le leader, tronqués un à un, donnent un faux tour d'écart
                laps = int(driven[0] - driven[1])
            else:
                laps = int((_num(back.get("lapsBehindLeader")) or 0) - (_num(front.get("lapsBehindLeader")) or 0))
            a, b = _num(front.get("gapLeader")), _num(back.get("gapLeader"))
            if a is None and front.get("position") == 1:
                a = 0.0
            gap = None if forming or laps > 0 or a is None or b is None else round(b - a, 3)
            if gap is not None and gap < 0:      # dépassement en cours : 0 ; franchement négatif : classement et écarts incohérents
                gap = 0.0 if gap > -1.0 else None
            item.update(gap=gap, laps=max(laps, 0), closing=self._closing(side, name, other, me, lap, gap))

    def _closing(self, side: str, name: str, other: dict, me: dict, lap: Optional[float], gap: Optional[float]) -> Optional[float]:
        """Réduction de l'écart par tour, sur les derniers tours entiers (un point à chaque passage de ma ligne). Un arrêt (le
        sien ou le mien) ou un dépassement entre nous efface l'historique."""
        if other.get("inPits") or me.get("inPits"):
            self._gaps.pop(name, None)
            return None
        if gap is None or lap is None:
            return None
        key = (side, other.get("pitstops"), me.get("pitstops"))
        seen = self._gaps.get(name)
        if seen is None or seen["key"] != key:
            seen = self._gaps[name] = {"key": key, "lap": lap, "at": []}
        points = seen["at"]
        if lap != seen["lap"]:
            if lap != seen["lap"] + 1:             # trou (voisin changé entre-temps) : on repart
                points.clear()
            else:
                points.append((lap, gap))
                del points[:-(DUEL_LAPS + 1)]
            seen["lap"] = lap
        if len(points) < 2:
            return None
        return round((points[0][1] - points[-1][1]) / (points[-1][0] - points[0][0]), 3)

    def _summary_now(self) -> Optional[dict]:
        if not self.laps or not self.kind:
            return None
        clean = [x["time"] for x in self.laps if x["clean"] and x["time"]]
        ve = [x["ve"] for x in self.laps if x["clean"] and x["ve"] is not None]
        fuel = [x["fuel"] for x in self.laps if x["clean"] and x["fuel"] is not None]
        return {"session": self.kind, "track": self.track or None, "car": self.car or None, "laps": len(self.laps),
                "best": min(clean) if clean else None, "average": round(_mean(clean), 3) if clean else None,
                "position": self._me.get("position"), "classPosition": self._me.get("classPosition"), "className": self._me.get("className"),
                "stops": self.stint - 1, "perLap": round(_mean(ve), 2) if ve else (round(_mean(fuel), 2) if fuel else None), "unit": "%" if ve else "L",
                "trackLimitPoints": self._values.get("trackLimitPoints"), "date": _dt.datetime.now().isoformat(timespec="seconds")}

    def summary(self) -> Optional[dict]:
        """Bilan de la séance en cours, sinon celui de la dernière séance mémorisée (écran d'attente)."""
        now = self._summary_now()
        if now is not None or self.summaries is None:
            return now
        try:
            return self.summaries.get()
        except Exception:
            return None

    def _stint_report(self, stint: int) -> Optional[dict]:
        laps = [x for x in self.laps if x["stint"] == stint]
        clean = [x for x in laps if x["clean"] and x["time"]]
        if not any(x is not None and x["stint"] == stint and x["road"] > 30 for x in (*laps, self._pending, self._current)):
            return None                      # rien roulé hors des stands : pas de relais à résumer
        count = len(laps) + sum(1 for x in (self._pending, self._current) if x is not None and x["stint"] == stint)
        ve = [x["ve"] for x in clean if x["ve"] is not None]
        fuel = [x["fuel"] for x in clean if x["fuel"] is not None]
        avg = _mean([x["time"] for x in clean])
        prev = [x["time"] for x in self.laps if x["stint"] == stint - 1 and x["clean"] and x["time"]]
        return {"kind": "stint", "stint": stint, "laps": count, "average": round(avg, 3) if clean else None,
                "best": min((x["time"] for x in clean), default=None),
                "perLap": round(_mean(ve), 2) if ve else (round(_mean(fuel), 2) if fuel else None), "unit": "%" if ve else "L",
                "vsPrevious": round(avg - _mean(prev), 3) if prev and clean else None}

    def _stint_now(self) -> Optional[dict]:
        s = self._stint_summary
        if s is None:
            return None
        if self._now > self._stint_until:            # essais du 2026-12-12 : la ligne passée après la sortie ne l'efface plus
            self._stint_summary = None
            return None
        return s

    def _follow_limits(self, frame: dict, now: float) -> None:
        p = frame.get("penalties") or {}
        steps = _num(p.get("trackLimitSteps"))
        points = None if steps is None else steps / STEPS_PER_POINT
        if points is not None and self._points is not None and points > self._points:
            self._points_at = now
        self._points = points
        self._values["trackLimitPoints"] = points
        self._values["trackLimitAllowed"] = _num(p.get("pointsAllowed"))
        self._values["lapInvalid"] = self._current["invalid"] if self._current else None

    # ── Mémoire de consommation (phase 3, n° 1) ──
    def _flush_memory(self) -> None:
        if self.memory is None or not self.car or not self.track:
            return
        laps = [x for x in self.laps[self._saved:] if x["clean"]]
        if len(laps) < MEMORY_MIN_LAPS:
            return
        fuel = _mean([x["fuel"] for x in laps if x["fuel"] is not None])
        ve = _mean([x["ve"] for x in laps if x["ve"] is not None])
        try:
            self.memory.add(self.car, self.track, fuel, ve, len(laps))
        except Exception:                          # la mémoire ne doit jamais arrêter l'ingénieur
            pass
        self._saved = len(self.laps)

    def _remembered(self) -> Optional[dict]:
        if self.memory is None or not self.car or not self.track:
            return None
        try:
            return self.memory.get(self.car, self.track)
        except Exception:
            return None

    # ── Calculs ──
    def _average(self, key: str) -> Optional[float]:
        clean = [x[key] for x in self.laps if x["clean"] and x[key] is not None]
        if len(clean) < MIN_CLEAN_LAPS:
            clean = [x[key] for x in self.laps if x["usable"] and x[key] is not None]
        return _mean(clean[-AVERAGE_LAPS:]) if len(clean) >= MIN_CLEAN_LAPS else None

    @staticmethod
    def _class_best(frame: dict) -> Optional[float]:
        """Meilleur tour de ma catégorie au classement (la pole), moi compris."""
        rows = [e for e in (frame.get("standings") or []) if isinstance(e, dict)]
        me = next((e for e in rows if e.get("isPlayer")), None)
        if me is None or not me.get("vehicleClass"):
            return None
        return min((t for t in (_num(e.get("bestLapTime")) for e in rows if e.get("vehicleClass") == me["vehicleClass"]) if t and t > 0), default=None)

    @staticmethod
    def _class_pace(frame: dict) -> Optional[float]:
        """Médiane des meilleurs tours des voitures de ma catégorie (classement)."""
        rows = [e for e in (frame.get("standings") or []) if isinstance(e, dict)]
        me = next((e for e in rows if e.get("isPlayer")), None)
        if me is None or not me.get("vehicleClass"):
            return None
        times = sorted(t for t in (_num(e.get("bestLapTime")) for e in rows if e.get("vehicleClass") == me["vehicleClass"]) if t and t > 0)
        if not times:
            return None
        n = len(times)
        return times[n // 2] if n % 2 else (times[n // 2 - 1] + times[n // 2]) / 2

    def _compute(self, frame: dict, session: dict) -> None:
        v = self._empty_values()
        fuel = frame.get("fuel") or {}
        v["wearPerLap"] = self._average("wear")
        best = self._best_sectors() or [None, None, None]     # essais du 2026-12-12 : même référence que les barres, plus le plugin
        if all(b and b > 0 for b in best):                    # tour idéal (phase 4, n° 14) et écart à la pole de ma catégorie
            fastest = _num(session.get("bestLapTimeSeconds"))       # un bon secteur perdu ne doit pas le rendre plus lent (2026-12-13)
            v["idealLap"] = round(min(sum(best), fastest) if fastest and fastest > 0 else sum(best), 3)
            pole = self._class_best(frame)
            v["idealVsPole"] = round(v["idealLap"] - pole, 3) if pole else None
        # Consommation : vos mesures de la séance, sinon la mémoire (même voiture, même circuit), sinon le plugin (spec § 7).
        capacity = _num(fuel.get("maxCapacity"))
        plug_f = _num(fuel.get("avgConsumptionPerLap"))
        plug_f = plug_f if plug_f is not None and 0 < plug_f <= (capacity or 100) else None       # valeur incohérente ignorée
        plug_v = _num(fuel.get("vePerLapPlugin"))
        plug_v = plug_v if plug_v is not None and 0 < plug_v <= 100 else None
        mem = self._remembered() or {}
        chains = {"fuelPerLap": [(self._average("fuel"), "mesure"), (mem.get("fuel"), "memoire"), (plug_f, "plugin")],
                  "vePerLap": [(self._average("ve"), "mesure"), (mem.get("ve"), "memoire"), (plug_v, "plugin")]}
        for name, chain in chains.items():
            value, source = next(((x, s) for x, s in chain if x), (None, None))
            v[name] = value
            if v["fuelSource"] is None:
                v["fuelSource"] = source
        stint = [x["time"] for x in self.laps if x["clean"] and x["stint"] == self.stint]
        pace = _mean([x["time"] for x in self.laps if x["clean"]][-AVERAGE_LAPS:])
        v["paceSeconds"] = pace or _num(session.get("bestLapTimeSeconds")) or _num(session.get("lastLapTimeSeconds"))
        v["paceEstimated"] = False
        if v["paceSeconds"] is None:                   # aucun de mes tours n'a de temps (invalidés) : durée mesurée, sinon ma catégorie
            measured = sorted(x["duration"] for x in self.laps if x["usable"] and x["duration"])
            v["paceSeconds"] = measured[len(measured) // 2] if measured else self._class_pace(frame)
            v["paceEstimated"] = v["paceSeconds"] is not None
        if len(stint) >= 3:
            m = _mean(stint)
            v["regularitySeconds"] = round(math.sqrt(_mean([(t - m) ** 2 for t in stint])), 3)
            n, xm = len(stint), (len(stint) - 1) / 2
            v["trendSecondsPerLap"] = round(sum((i - xm) * (t - m) for i, t in enumerate(stint)) / sum((i - xm) ** 2 for i in range(n)), 3)

        frac = _num((frame.get("trackMap") or {}).get("playerPct"))
        frac = frac if frac is not None and 0 <= frac < 1 else 0.0
        total, lap, left = _num(session.get("totalLaps")), _num(session.get("lap")), _num(session.get("timeLeftSeconds"))
        to_line = 1 - frac
        if total and lap:
            v["lapsRemaining"] = max(0.0, total - lap + to_line)
        elif left is not None and v["paceSeconds"]:
            after = max(0, math.ceil((left - to_line * v["paceSeconds"]) / v["paceSeconds"])) if left > 0 else 0
            v["lapsRemaining"] = to_line + after
        if v["lapsRemaining"] is not None and lap:                      # dernier tour de la séance (barre de stratégie)
            v["finishLap"] = int(lap) + max(int(round(v["lapsRemaining"] - to_line)), 0)

        liters, ve = _num(fuel.get("liters")), _num(fuel.get("ersPercent"))
        options = []
        if liters is not None and v["fuelPerLap"]:
            options.append((liters / v["fuelPerLap"], "carburant"))
        if ve is not None and v["vePerLap"]:
            options.append((ve / v["vePerLap"], "énergie"))
        if options:
            v["autonomyLaps"], v["limiter"] = min(options)

        remaining, autonomy = v["lapsRemaining"], v["autonomyLaps"]
        if self.kind == "race" and remaining is not None and autonomy is not None and lap:
            if autonomy >= remaining + min(RESERVE_LAPS, remaining):
                v["stops"] = 0
            else:
                further = math.floor(autonomy - RESERVE_LAPS - to_line)
                v["pitLap"] = int(lap + max(further, 0))
                driven = to_line + max(further, 0)
                need = max(0.0, remaining - driven + RESERVE_LAPS - max(autonomy - driven, 0))      # en tours
                capacity = _num(fuel.get("maxCapacity"))
                full = [x for x in (capacity / v["fuelPerLap"] if capacity and v["fuelPerLap"] else None, 100 / v["vePerLap"] if v["vePerLap"] else None) if x]
                v["stops"] = 1 + (max(0, math.ceil((remaining - driven + RESERVE_LAPS) / min(full)) - 1) if full else 0)
                if v["fuelPerLap"]:
                    v["refuelLiters"] = round(min(need * v["fuelPerLap"], capacity or 1e9), 1)
                if v["vePerLap"]:
                    v["refuelVePercent"] = round(min(need * v["vePerLap"], 100.0))
                    # niveau à atteindre à l'arrêt (le menu des stands parle en niveau, pas en quantité ajoutée)
                    v["refuelVeTarget"] = min(100, math.ceil((need + max(autonomy - driven, 0)) * v["vePerLap"]))
        elif self.kind != "race" and remaining is not None and autonomy is not None and autonomy < 1 + RESERVE_LAPS and autonomy < remaining:
            # Essais en jeu du 2026-12-11 : en essais et en qualif aussi, carburant bas → combien remettre pour FINIR LA SÉANCE
            # (plafonné à ce que le réservoir peut recevoir ; le plein pour une séance plus longue qu'un réservoir)
            need = max(0.0, remaining + RESERVE_LAPS - autonomy)
            capacity = _num(fuel.get("maxCapacity"))
            if v["fuelPerLap"]:
                room = capacity - liters if capacity and liters is not None else None
                v["refuelLiters"] = round(min(need * v["fuelPerLap"], room if room is not None else 1e9), 1)
            if v["vePerLap"]:
                v["refuelVePercent"] = round(min(need * v["vePerLap"], 100.0 - (ve or 0.0)))
                v["refuelVeTarget"] = min(100, math.ceil((remaining + RESERVE_LAPS) * v["vePerLap"]))
        v["plan"] = self._stop_plan(v, _num(fuel.get("maxCapacity")), to_line, lap)
        if self.kind == "race" and v["plan"] is not None:      # le compte d'arrêts des messages reste réservé à la course
            v["stops"] = len(v["plan"])
        self._compute_saving(v, liters, ve)

        worst = min((w for w in (_num(((frame.get("tires") or {}).get(c) or {}).get("wear")) for c in ("fl", "fr", "rl", "rr")) if w is not None), default=None)
        if self.kind == "race" and worst is not None and v["wearPerLap"] and remaining is not None:
            v["tyresAtFinish"] = round(max(0.0, worst - v["wearPerLap"] * remaining), 1)
            v["tyresAdvice"] = "changer" if v["tyresAtFinish"] < TYRE_CHANGE_BELOW else "garder"
        for k in ("fuelPerLap", "vePerLap", "wearPerLap", "paceSeconds", "lapsRemaining", "autonomyLaps"):
            if v[k] is not None:
                v[k] = round(v[k], 3)
        self._values = v

    @staticmethod
    def _stop_plan(v: dict, capacity: Optional[float], to_line: float, lap: Optional[float]) -> Optional[list]:
        """Plan pour finir la séance, quel que soit son type (2026-12-13) : [] = sans arrêt, None = on ne sait pas encore.

        Chaque arrêt est placé au plus tard (à la fin du tour `lap`), avec la réserve ; `ve` = niveau à atteindre (%),
        `liters` = litres à ajouter. Seul le dernier arrêt ne remet que le nécessaire."""
        remaining, autonomy = v["lapsRemaining"], v["autonomyLaps"]
        if remaining is None or autonomy is None or not lap:
            return None
        if autonomy >= remaining + min(RESERVE_LAPS, remaining):
            return []
        per_ve, per_fuel = v["vePerLap"], v["fuelPerLap"]
        tanks = [x for x in (capacity / per_fuel if capacity and per_fuel else None, 100 / per_ve if per_ve else None) if x]
        if not tanks:
            return None
        full = min(tanks)                                    # tours tenus avec le plein
        further = max(math.floor(autonomy - RESERVE_LAPS - to_line), 0)
        at, driven = int(lap) + further, to_line + further
        left, carry = remaining - driven, max(autonomy - driven, 0.0)
        plan: list = []
        while len(plan) < MAX_STOPS:
            last = left + RESERVE_LAPS <= full
            level = max(left + RESERVE_LAPS if last else full, carry)
            plan.append({"lap": at, "ve": min(100, math.ceil(level * per_ve - 1e-6)) if per_ve else None,
                         "liters": round(min((level - carry) * per_fuel, capacity or 1e9), 1) if per_fuel else None, "last": last})
            if last:
                break
            stint = max(1, math.floor(full - RESERVE_LAPS))
            at, left, carry = at + stint, left - stint, max(full - stint, 0.0)
        return plan

    def _compute_saving(self, v: dict, liters: Optional[float], ve: Optional[float]) -> None:
        """Objectif d'économie (phase 3, n° 11) : un arrêt prévu, mais finir sans arrêt en économisant au plus SAVE_MAX par tour."""
        remaining = v["lapsRemaining"]
        if self.kind != "race" or v["stops"] != 1 or not remaining or remaining <= 1:
            self._save_from = None
            return
        short = []
        for have, per, unit, key in ((liters, v["fuelPerLap"], "L", "fuel"), (ve, v["vePerLap"], "%", "ve")):
            if have is None or not per:
                continue
            rate = have / (remaining + RESERVE_LAPS)          # consommation par tour qui permet de finir avec la réserve
            if rate < per:
                short.append(((per - rate) / per, per - rate, rate, unit, key))
        if not short or any(x[0] > SAVE_MAX for x in short):
            self._save_from = None
            return
        if self._save_from is None:                # seuls les tours commencés après la proposition sont jugés
            self._save_from = (self._current["n"] + 1) if self._current else 0
        _, save, rate, unit, key = max(short)
        v["saveTarget"], v["saveUnit"], v["saveRate"] = round(save, 2 if unit == "L" else 1), unit, round(rate, 3)
        last = self.laps[-1] if self.laps else None
        if last and last["usable"] and last[key] is not None and last["stint"] == self.stint and last["n"] >= self._save_from:
            v["lastLapVsTarget"] = round(last[key] - rate, 3)

    # ── Messages ──
    @staticmethod
    def _msg(priority: int, key: str, level: str, title: str, reason: str = "") -> dict:
        return {"priority": priority, "key": key, "level": level, "title": title, "reason": reason}

    def _candidates(self, frame: dict, session: dict) -> list:
        out = []
        for rule in (self._rule_fuel_critical, self._rule_damage, self._rule_penalty, self._rule_limits, self._rule_weather, self._rule_last_lap,
                     self._rule_pit_menu, self._rule_save, self._rule_plan, self._rule_session,
                     self._rule_traffic, self._rule_undercut, self._rule_brakes, self._rule_setup, self._rule_start):
            found = rule(frame, session)
            if found:
                out.append(found)
        return out

    def _rule_fuel_critical(self, frame: dict, session: dict):
        v = self._values
        a, r = v["autonomyLaps"], v["lapsRemaining"]
        if a is None or frame.get("isInPit") or a >= 1.2 or (r is not None and a >= r):
            return None
        what = "Carburant" if v["limiter"] == "carburant" else "Énergie"
        # Essais en jeu du 2026-12-11 : la quantité à remettre dans le message (et donc dans l'annonce vocale)
        target = self._ve_target(frame)
        if what == "Énergie" and target is not None:
            amount, order = f"à {target} %", f"remplissez à {target} %"
        elif v["refuelLiters"] is not None:
            amount = f"+{round(v['refuelLiters'])} L"
            order = f"remettez {amount}"
        else:
            amount = order = None
        title = f"Rentrez maintenant : {what.lower()} pour {_fr(a, 1)} tour" + (f", {order}" if order else "")
        reason = f"{what} limitant." + (f" {amount[0].upper() + amount[1:]} pour finir la séance." if amount and self.kind != "race" else "")
        return self._msg(10, "carburant", "red", title, reason)

    def _rule_damage(self, frame: dict, session: dict):
        d = frame.get("damage") or {}
        flats = [fr for code, fr in CORNERS if d.get("flat" + code) or d.get("wheelOff" + code)]
        if flats:
            which = f"Pneu {flats[0]} crevé" if len(flats) == 1 else f"Pneus {', '.join(flats[:-1])} et {flats[-1]} crevés"
            return self._msg(15, "crevaison", "red", f"{which} : rentrez au stand", "Roulez doucement jusqu'à l'arrêt.")
        aero = _num(d.get("aero")) or 0.0
        susp = [(fr, _num(d.get("susp" + code)) or 0.0) for code, fr in CORNERS]
        hurt = [(fr, x) for fr, x in susp if x >= DAMAGE_MIN]
        if aero < DAMAGE_MIN and not hurt:
            return None
        parts = ([f"aéro {round(aero * 100)} %"] if aero >= DAMAGE_MIN else []) + [f"suspension {fr} {round(x * 100)} %" for fr, x in hurt]
        repair = _num((frame.get("pit") or {}).get("damageSeconds"))
        cost = f" Réparation ≈ {round(repair)} s." if repair else ""
        serious = any(x >= SUSP_SERIOUS for _, x in hurt)
        detail = "Dégâts : " + ", ".join(parts) + "."
        if serious:
            return self._msg(20, "degats", "red", "Suspension abîmée : réparez à ce tour", detail + cost)
        pit_lap = self._values["pitLap"]
        advice = f"Dégâts légers : réparez à l'arrêt du tour {pit_lap}" if pit_lap else "Dégâts légers : vous pouvez continuer"
        return self._msg(25, "degats", "amber", advice, detail + cost)

    def _rule_penalty(self, frame: dict, session: dict):
        p = frame.get("penalties") or {}
        if _num(p.get("stopGo")):
            return self._msg(30, "penalite", "amber", "Stop & go à purger", "Passez par votre stand avant la limite.")
        if _num(p.get("driveThrough")):
            return self._msg(30, "penalite", "amber", "Drive-through à purger", "Traversez la voie des stands sans vous arrêter.")
        return None

    def _rule_limits(self, frame: dict, session: dict):
        v = self._values
        points, allowed = v["trackLimitPoints"], v["trackLimitAllowed"]
        fresh = self._points_at is not None and self._now - self._points_at < LIMIT_NOTICE_SECONDS
        if points and allowed:
            text = f"Limites de piste : {_short(points)} sur {_short(allowed)}"
            if allowed - points <= LIMIT_WARNING:
                left = f"Encore {_short(allowed - points)} point avant la drive-through."
                return self._msg(32 if fresh else 58, "limites", "amber", text, left)
            if fresh:
                return self._msg(48, "limites", "white", text, f"Il reste {_short(allowed - points)} points.")
        if v["lapInvalid"] and self.kind != "race" and not frame.get("isInPit"):
            return self._msg(46, "tour_annule", "amber", "Tour annulé", "Limites de piste : préparez le tour suivant.")
        return None

    def _rule_last_lap(self, frame: dict, session: dict):
        r = self._values["lapsRemaining"]
        if self.kind == "race" and r is not None and 0 < r <= 1:
            return self._msg(42, "dernier_tour", "white", "Dernier tour", "")
        return None

    def _rain_coming(self, frame: dict, session: dict):
        """(secondes avant la pluie, risque %) au premier point de prévision ≥ RAIN_ALERT, sinon None."""
        w = frame.get("weather") or {}
        minutes, left = _num(w.get("sessionMinutes")), _num(session.get("timeLeftSeconds"))
        if not (minutes and left is not None and 0 <= minutes * 60 - left):
            return None
        elapsed = minutes * 60 - left
        for i in range(5):
            chance, at = _num(w.get(f"n{i}Rain")), minutes * 60 * i / 4
            if at > elapsed and chance is not None and chance >= RAIN_ALERT:
                return at - elapsed, chance
        return None

    def _rule_weather(self, frame: dict, session: dict):
        w = frame.get("weather") or {}
        wet = _num(w.get("trackWetness"))
        if wet is None:
            return None
        compound = str((((frame.get("tires") or {}).get("fl") or {}).get("compound")) or "").upper()
        rain = _num(w.get("rainIntensity")) or 0.0
        coming = self._rain_coming(frame, session)
        if compound and compound != "W" and wet >= WET_TRACK:
            return self._msg(35, "meteo", "amber", "Piste mouillée : passez en pneus pluie", f"Piste à {_fr(wet, 0)} % de mouillage.")
        if compound == "W" and wet < DRY_TRACK and rain <= 0 and (coming is None or coming[0] > 300):
            return self._msg(35, "meteo", "amber", "Piste sèche : repassez en slicks", "Plus de pluie annoncée dans les 5 prochaines minutes.")
        # Hors course, une pluie lointaine cachait les autres conseils (relevés du 2026-12-13) : 10 minutes au plus, sans arrêt carburant
        if coming and compound != "W" and wet < WET_TRACK and (self.kind == "race" or coming[0] <= RAIN_SOON_SECONDS):
            when = max(1, round(coming[0] / 60))
            pit_lap = self._values["pitLap"]
            plan = "" if self.kind != "race" else f"Votre arrêt prévu est au tour {pit_lap}." if pit_lap else "Aucun arrêt carburant prévu."
            return self._msg(40, "meteo", "amber", f"Pluie dans {when} min ({round(coming[1])} %)", plan)
        return None

    def _rule_plan(self, frame: dict, session: dict):
        v = self._values
        if self.kind == "practice":
            return None
        if v["autonomyLaps"] is None or v["lapsRemaining"] is None:
            return None
        if self.kind == "qualifying":
            possible = math.floor(v["autonomyLaps"])
            wanted = math.floor(v["lapsRemaining"])
            if v["autonomyLaps"] >= v["lapsRemaining"] + min(RESERVE_LAPS, v["lapsRemaining"]):
                return self._msg(50, "qualif", "green", f"Carburant suffisant : {wanted} tours possibles", "Inutile de rentrer.")
            return self._msg(50, "qualif", "amber", f"Carburant juste : {possible} tours sur {wanted}", "Choisissez le moment de vos tours lancés.")
        tyres = ""
        if v["tyresAdvice"]:
            tyres = f" Pneus : {'à changer' if v['tyresAdvice'] == 'changer' else 'à garder'} ({round(v['tyresAtFinish'])} % à l'arrivée)."
        if v["paceEstimated"]:
            tyres += " Rythme estimé (aucun tour chronométré)."
        if v["stops"] == 0:
            return self._msg(60, "plan", "green", "Vous finissez sans arrêt", f"Autonomie {_fr(v['autonomyLaps'], 1)} tours.{tyres}")
        amount = []
        if v["limiter"] == "énergie" and self._ve_target(frame) is not None:
            amount.append(f"énergie à {self._ve_target(frame)} %")
        if v["refuelLiters"] is not None:
            amount.append(f"{_fr(v['refuelLiters'], 0)} L")
        lap = _num(session.get("lap")) or 0
        in_laps = int(v["pitLap"] - lap)
        title = "Rentrez à la fin de ce tour" if in_laps <= 0 else f"Rentrez dans {in_laps} tour{'s' if in_laps > 1 else ''}, à la fin du tour {v['pitLap']}"
        reason = f"{v['limiter'].capitalize()} limitant. À remettre : {' · '.join(amount) or '—'}. {v['stops']} arrêt{'s' if v['stops'] > 1 else ''}.{tyres}"
        return self._msg(45 if in_laps <= 1 else 55, "arret", "amber" if in_laps <= 1 else "white", title, reason)

    def _amount(self, value: float, unit: str) -> str:
        return f"{_fr(value, 2)} L" if unit == "L" else f"{_fr(value, 1)} % de VE"

    def _rule_save(self, frame: dict, session: dict):
        v = self._values
        if v["saveTarget"] is None:
            return None
        goal = f"Économisez {self._amount(v['saveTarget'], v['saveUnit'])} / tour pour finir sans arrêt"
        diff = v["lastLapVsTarget"]
        if diff is None:
            return self._msg(52, "economie", "white", goal, "Sinon : un arrêt.")
        if diff <= 0:
            return self._msg(52, "economie", "green", "Objectif tenu : vous pouvez finir sans arrêt", goal + ".")
        return self._msg(52, "economie", "amber", f"{self._amount(diff, v['saveUnit'])} de trop ce tour", goal + ".")

    # ── Phase 5 : course ──
    @staticmethod
    def _json_list(v: Any) -> list:
        if isinstance(v, list):
            return v
        try:
            out = json.loads(v) if isinstance(v, str) and v else []
        except ValueError:
            return []
        return out if isinstance(out, list) else []

    def _rule_traffic(self, frame: dict, session: dict):
        """Trafic à doubler (n° 6) : voitures plus lentes devant vous sur la piste, rejointes bientôt."""
        if self.kind not in ("race", "qualifying") or frame.get("isInPit"):
            return None
        tm = frame.get("trackMap") or {}
        me_pct = _num(tm.get("playerPct"))
        mine = self._values["paceSeconds"] or _num(session.get("bestLapTimeSeconds")) or _num(session.get("lastLapTimeSeconds"))
        if me_pct is None or not mine:
            return None
        rows = [e for e in (frame.get("standings") or []) if isinstance(e, dict)]
        by_name = {e.get("name"): e for e in rows if e.get("name")}
        me_name = next((e.get("name") for e in rows if e.get("isPlayer")), None)
        pcts, classes, names = (self._json_list(tm.get(k)) for k in ("oppPct", "oppClass", "oppName"))
        found = []
        for i, pct in enumerate(pcts):
            pct = _num(pct)
            name = names[i] if i < len(names) else None
            if pct is None or (me_name and name == me_name) or (not me_name and abs(pct - me_pct) < 1e-9):
                continue
            row = by_name.get(name) or {}
            if row.get("inPits"):
                continue
            theirs = _num(row.get("lastLapTime")) or _num(row.get("bestLapTime"))
            ahead = (pct - me_pct) % 1.0
            if not theirs or ahead <= 0 or ahead > 0.5 or theirs - mine < TRAFFIC_MIN_GAIN:
                continue
            t = ahead / (1 / mine - 1 / theirs)
            if TRAFFIC_WINDOW[0] <= t <= TRAFFIC_WINDOW[1]:
                found.append((t, str(classes[i] if i < len(classes) else row.get("vehicleClass") or "Voiture")))
        if not found:
            return None
        found.sort()
        first = found[0][0]
        group = [x for x in found if x[0] <= first + TRAFFIC_GROUP]
        what = f"{group[0][1]} lente" if len(group) == 1 else f"{len(group)} voitures lentes"
        sector = self._sector_of((me_pct + first / mine) % 1.0)
        return self._msg(38, "trafic", "white", f"{what} dans {round(first)} s" + (f" · secteur {sector}" if sector else ""))

    def _rule_undercut(self, frame: dict, session: dict):
        """Undercut (n° 7) : rentrer avant la voiture juste devant (même catégorie) vous ferait passer devant elle."""
        v = self._values
        a = v["autonomyLaps"]
        if self.kind != "race" or not v["stops"] or a is None or a > UNDERCUT_LAPS or frame.get("isInPit"):
            return None
        clean = [x["time"] for x in self.laps if x["clean"] and x["time"] and x["stint"] == self.stint]
        if len(clean) < UNDERCUT_MIN_LAPS:
            return None
        gain = _mean(clean[-3:]) - _mean(sorted(clean[:5])[:3])
        if gain < UNDERCUT_MIN_GAIN:
            return None
        rows = [e for e in (frame.get("standings") or []) if isinstance(e, dict)]
        me = next((e for e in rows if e.get("isPlayer")), None)
        if not me or not me.get("vehicleClass") or not me.get("position"):
            return None
        mates = [e for e in rows if e.get("vehicleClass") == me["vehicleClass"] and not e.get("isPlayer") and e.get("position") and e["position"] < me["position"]]
        if not mates:
            return None
        rival = max(mates, key=lambda e: e["position"])
        if rival.get("inPits") or rival.get("pitstops") != me.get("pitstops") or rival.get("lapsCompleted") != me.get("lapsCompleted"):
            return None
        mg, rg = _num(me.get("gapLeader")), _num(rival.get("gapLeader"))
        if mg is None or rg is None or not 0 < mg - rg < gain:
            return None
        return self._msg(47, "undercut", "white", f"Undercut possible sur {rival.get('name') or 'la voiture devant'} : {_fr(mg - rg, 1)} s devant, pneus neufs ≈ {_fr(gain, 1)} s",
                         "Rentrez avant elle.")

    def _rule_brakes(self, frame: dict, session: dict):
        """Freins (n° 9) : trop chauds pendant plus de BRAKE_HOT_SECONDS, ou trop froids sur tout le dernier tour propre."""
        br = frame.get("brakes") if isinstance(frame.get("brakes"), dict) else {}
        hot, cold = self._brake_limits(frame)
        for axle, pair in (("avant", ("fl", "fr")), ("arrière", ("rl", "rr"))):
            since = self._hot_since[axle]
            if since is not None and self._now - since >= BRAKE_HOT_SECONDS:
                t = max(x for x in (_num(br.get(c)) for c in pair) if x is not None)
                return self._msg(41, "freins", "amber", f"Freins {axle} trop chauds ({round(t)} °C)", "Reculez la répartition ou ouvrez les écopes.")
        last = self.laps[-1] if self.laps else None
        if not last or not last["clean"] or not last.get("brakes") or frame.get("isInPit"):
            return None
        for i, axle in enumerate(("avant", "arrière")):
            t = last["brakes"][i]
            if t is not None and t < cold:
                return self._msg(41, "freins", "white", f"Freins {axle} froids ({round(t)} °C au plus)", "Freinez plus fort ou fermez les écopes.")
        return None

    def _rule_setup(self, frame: dict, session: dict):
        """Réglages mémorisés (n° 20) : jusqu'au premier tour propre, signale ce qui diffère de votre meilleur tour sur ce circuit."""
        if self.setups is None or not self.car or not self.track or any(x["clean"] for x in self.laps):
            return None
        if not self._setup_loaded:
            self._setup_loaded = True
            try:
                self._setup_ref = self.setups.get(self.car, self.track)
            except Exception:
                self._setup_ref = None
        ref = self._setup_ref
        el = frame.get("electronics") if isinstance(frame.get("electronics"), dict) else {}
        if not ref:
            return None

        def show(k, x):
            return _fr(x, 1) if k == "brakeBias" else (str(int(x)) if float(x).is_integer() else _short(x))

        diff = []
        for k, label in SETUP_KEYS:
            now, before = _num(el.get(k)), _num(ref.get(k))
            if now is not None and before is not None and abs(now - before) > 1e-6:
                diff.append(f"{label} {show(k, now)} ({show(k, before)})")
        if not diff:
            return None
        text = ", ".join(diff[:SETUP_LISTED]) + (" …" if len(diff) > SETUP_LISTED else "")
        return self._msg(30, "reglages", "white", f"Réglages différents de votre meilleur tour : {text}")

    def _rule_start(self, frame: dict, session: dict):
        """Procédure de départ (phase 6, n° 15)."""
        phase = _num(session.get("gamePhase"))
        if self.kind != "race":
            return None
        if phase == PHASE_FORMATION:
            return self._msg(20, "depart", "white", "Tour de formation : chauffez pneus et freins, gardez votre place")
        if phase == PHASE_LIGHTS:
            return self._msg(20, "depart", "white", "Feux : préparez le départ")
        return None

    def _rule_pit_menu(self, frame: dict, session: dict):
        """Vérification du menu des stands (phase 3, n° 3), à partir de PIT_MENU_LAPS tours avant l'arrêt."""
        v, lap = self._values, _num(session.get("lap"))
        if self.kind != "race" or not v["stops"] or v["pitLap"] is None or lap is None or not frame.get("pitMenu"):
            return None
        if not 0 <= v["pitLap"] - lap <= PIT_MENU_LAPS:
            return None
        text, need, over = self._menu_energy(frame)
        if over and need:
            return self._msg(44, "menu", "amber", f"Menu des stands : {'réglez' if need.endswith('%') else 'remettez'} au moins {need}", f"Le menu prévoit {text}." if text else "")
        if self._menu_tyres(frame)[1]:
            return self._msg(44, "menu", "amber", "Menu des stands : pneus non changés", "Pneus à changer d'après l'usure.")
        return None

    def _sector_view(self, session: dict, now: float) -> list:
        """Les trois secteurs du widget Chrono (2026-12-13) : ceux du tour en cours à mesure qu'ils finissent, puis, la ligne
        franchie, ceux du tour terminé pendant SECTOR_HOLD secondes. Écart contre vos meilleurs secteurs d'AVANT ce tour ;
        violet = meilleur de la séance toutes voitures, vert = votre record, jaune = plus lent, gris = tour annulé."""
        cur, pending, done = self._current, self._pending, self.laps[-1] if self.laps else None
        times, laps, invalid = [None, None, None], self.laps, False
        if pending is not None and now - pending["crossed"] < SECTOR_HOLD:
            times, invalid = [pending["sectors"][0], pending["sectors"][1], None], pending["invalid"]
        elif done is not None and now - done.get("crossed", -SECTOR_HOLD) < SECTOR_HOLD:
            times, invalid, laps = list(done["sectors"]), done.get("invalid"), self.laps[:-1]
        elif cur is not None:
            times, invalid = [cur["sectors"][0], cur["sectors"][1], None], cur["invalid"]
        best = self._best_sectors(laps) or [None, None, None]
        out = []
        for i, (value, mine) in enumerate(zip(times, best)):
            value, record = _num(value), _num(session.get(f"sector{i + 1}SessionBestSeconds"))
            if not value or value <= 0:
                out.append({"gap": None, "cls": None})
                continue
            if invalid:
                cls = "off"
            elif record and value <= record + 0.0005:
                cls = "violet"
            else:
                cls = "green" if mine is None or value <= mine + 0.0005 else "yellow"
            out.append({"gap": round(value - mine, 3) if mine else None, "cls": cls})
        return out

    def _best_sectors(self, laps: Optional[list] = None) -> Optional[list]:
        """Vos meilleurs secteurs de la séance (le plus petit de chaque secteur, tours ANNULÉS exclus : un secteur coupé ne compte pas).
        Essais en jeu du 2026-12-11 : les « meilleurs secteurs » du plugin changeaient en plein tour (S3 37,72 → 37,83)."""
        best = [None, None, None]
        for lap in (self.laps if laps is None else laps):
            if lap.get("invalid"):
                continue
            for i, s in enumerate((lap.get("sectors") or [])[:3]):
                s = _num(s)
                if s and s > 0 and (best[i] is None or s < best[i]):
                    best[i] = round(s, 3)
        return best if any(b is not None for b in best) else None

    def _rule_session(self, frame: dict, session: dict):
        if self.kind == "practice" and self.laps and self.laps[-1]["clean"]:
            last = self.laps[-1]
            best = self._best_sectors() or [None, None, None]
            gaps = [(s - b, i + 1) for i, s in enumerate(last["sectors"]) for b in [best[i]] if s is not None and b]
            if gaps:
                gap, n = max(gaps)
                if gap >= 0.05:
                    return self._msg(80, "secteurs", "white", f"Vous perdez surtout dans le secteur {n} : +{_fr(gap)} s", "Dernier tour contre votre meilleur secteur.")
                return self._msg(80, "secteurs", "green", "Dernier tour au niveau de vos meilleurs secteurs", "")
        # phase 3 : plus de « Je mesure votre consommation » (valeurs du plugin ou de la mémoire en attendant)
        if self._values["autonomyLaps"] is None and _num((frame.get("fuel") or {}).get("liters")) is None:
            return self._msg(90, "plan_inconnu", "white", "Carburant non transmis : pas de plan", "")
        return None

    def _choose(self, candidates: list, now: float) -> None:
        best = min(candidates, key=lambda m: m["priority"], default=None)
        cur = self._message
        if cur is not None:
            same = next((m for m in candidates if m["key"] == cur["key"]), None)
            urgent = best is not None and best["priority"] < cur["priority"]
            if not urgent and now - self._since < HOLD_SECONDS:
                if same:
                    self._message = same
                return
        if best is None or cur is None or best["key"] != cur["key"]:
            self._since = now
        self._message = best

    # ── Situations du bloc gauche de la Samsung et bandeaux (dash simplifié) ──
    @staticmethod
    def _menu_text(text: Any) -> Optional[str]:
        t = str(text or "").strip()
        m = re.match(r"(\d+(?:[.,]\d+)?)\s*%\s*(\d+)\s*laps?$", t, re.I)
        return f"{m.group(1)} % · {m.group(2)} tours" if m else (t or None)

    def _situation_start(self, frame: dict, session: dict) -> Optional[dict]:
        """Procédure de départ (phase 6, n° 15) : tour de formation puis feux, jusqu'au drapeau vert."""
        phase = _num(session.get("gamePhase"))
        if self.kind != "race" or phase not in (PHASE_FORMATION, PHASE_LIGHTS):
            return None
        temps = [_num(((frame.get("tires") or {}).get(c) or {}).get("temp")) for c in ("fl", "fr", "rl", "rr")]
        temps = [t for t in temps if t is not None and t > 0]
        tyres = round(_mean(temps), 1) if temps else None
        br = frame.get("brakes") if isinstance(frame.get("brakes"), dict) else {}
        brakes = max((t for t in (_num(br.get(c)) for c in ("fl", "fr")) if t is not None), default=None)
        pos, total = _num(session.get("position")), _num(session.get("totalCars"))
        lights, red = _num(session.get("startLight")), _num(session.get("redLights"))
        return {"kind": "start", "phase": "formation" if phase == PHASE_FORMATION else "lights",
                "position": int(pos) if pos and pos > 0 else None, "total": int(total) if total and total > 0 else None,
                "tyres": tyres, "tyresCold": tyres is not None and tyres < TYRE_COLD,
                "brakes": round(brakes, 1) if brakes is not None else None, "brakesCold": brakes is not None and brakes < self._brake_limits(frame)[1],
                "pitLane": bool(frame.get("isInPit")),
                "lights": int(lights) if lights is not None and lights >= 0 else None, "redLights": int(red) if red and red > 0 else None}

    def _situation_pit(self, frame: dict) -> Optional[dict]:
        v = self._values
        a = v["autonomyLaps"]
        planned = v["stops"] if self.kind == "race" else (v["refuelLiters"] is not None or v["refuelVePercent"] is not None)   # essais / qualif : 2026-12-11
        if not planned or a is None or frame.get("isInPit") or a >= 1 + RESERVE_LAPS:
            return None
        text, need, over = self._menu_energy(frame)
        tyres, tyres_over = self._menu_tyres(frame)
        total = _num((frame.get("pit") or {}).get("totalSeconds"))
        return {"kind": "pit", "autonomyLaps": round(a, 1), "menu": text, "need": need, "needOver": bool(over), "tyres": tyres, "tyresOver": tyres_over,
                "pitSeconds": round(total, 1) if total and total > 0 else None}

    def _ve_target(self, frame: dict) -> Optional[int]:
        """Énergie virtuelle à demander au menu des stands (niveau à atteindre, 100 % au plus)."""
        v = self._values
        if v.get("refuelVeTarget") is not None:
            return int(v["refuelVeTarget"])
        if v["refuelVePercent"] is None:
            return None
        now = _num((frame.get("fuel") or {}).get("ersPercent")) or 0.0
        return int(round(min(100.0, now + v["refuelVePercent"])))

    def _menu_energy(self, frame: dict):
        """(ce que le menu des stands va remettre, ce qu'il faut au moins, le menu ne suffit pas)."""
        v = self._values
        menu, fuel = frame.get("pitMenu") or {}, frame.get("fuel") or {}
        text, need, over = None, None, False
        if v["refuelVePercent"] is not None or (v["limiter"] == "énergie"):
            level = _num(menu.get("virtualEnergy"))
            level = level if level is not None and 0 <= level <= 100 else None           # valeur incohérente ignorée (spec § 7)
            if level is not None:
                text = self._menu_text(menu.get("virtualEnergyText")) or f"{round(level)} %"
            target = self._ve_target(frame)
            if target is not None:
                need = f"{target} %"
                over = level is not None and level < target
        else:
            liters, cap = _num(menu.get("fuel")), _num(fuel.get("maxCapacity"))
            liters = liters if liters is not None and liters >= 0 and (not cap or liters <= cap) else None
            if liters is not None:
                text = f"{round(liters)} L"
            if v["refuelLiters"] is not None:
                need = f"+{round(v['refuelLiters'])} L"
                over = liters is not None and liters < v["refuelLiters"]
        return text, need, bool(over)

    def _menu_tyres(self, frame: dict):
        """(pneus prévus au menu, pneus à changer d'après l'usure mais aucun changement prévu)."""
        menu = frame.get("pitMenu") or {}
        names = [menu.get("tyre" + c) for c, _ in CORNERS]
        known = [n for n in names if isinstance(n, str) and n.strip()]
        changed = sum(1 for n in known if n.strip().lower() != "no change")
        tyres = None if not known else ("aucun changement" if not changed else f"{changed} pneu{'s' if changed > 1 else ''}")
        return tyres, bool(known) and not changed and self._values["tyresAdvice"] == "changer"

    def _situation_damage(self, frame: dict) -> Optional[dict]:
        d = frame.get("damage") or {}
        parts, items = {}, []
        aero = _num(d.get("aero")) or 0.0
        if aero >= AERO_CRITICAL:
            parts["aero"] = "hit"
            items.append(["Carrosserie (aéro)", f"{round(aero * 100)} %"])
        for code, fr in CORNERS:
            susp = _num(d.get("susp" + code)) or 0.0
            if d.get("wheelOff" + code):
                parts[code] = "bad"; items.append([f"Roue {fr}", "perdue"])
            elif d.get("flat" + code):
                parts[code] = "bad"; items.append([f"Pneu {fr}", "crevé"])
            if susp >= SUSP_SERIOUS:
                parts.setdefault(code, "hit"); items.append([f"Suspension {fr}", f"{round(susp * 100)} %"])
        if not items:
            return None
        repair = _num((frame.get("pit") or {}).get("damageSeconds"))
        choice = str((frame.get("pitMenu") or {}).get("repairDamage") or "").strip()
        # [à vérifier en jeu] libellés du menu : « N/A » = inconnu ; « Do not repair » / « Ne pas réparer » = non
        answer = None if not choice or choice.upper() == "N/A" else ("non" if re.search(r"\b(no|not|non|ne pas|aucune?)\b", choice, re.I) else "oui")
        return {"kind": "damage", "parts": parts, "items": items, "repairSeconds": round(repair, 1) if repair and repair > 0 else None, "repair": answer}

    def _situation_rain(self, frame: dict, session: dict) -> Optional[dict]:
        msg = self._rule_weather(frame, session)
        if msg is None:
            return None
        coming = self._rain_coming(frame, session)
        if msg["title"].startswith("Pluie dans") and (coming is None or coming[0] > RAIN_SOON_SECONDS):
            return None
        w = frame.get("weather") or {}
        return {"kind": "rain", "minutes": max(1, round(coming[0] / 60)) if coming and msg["title"].startswith("Pluie dans") else None,
                "nodes": [_num(w.get(f"n{i}Rain")) for i in range(5)], "title": msg["title"]}

    def _banner_now(self, frame: dict, session: dict) -> Optional[dict]:
        speed = _num(frame.get("speedKmh")) or 0.0
        if frame.get("isInPit") and frame.get("pitLimiterOn") is False and speed > LIMITER_SPEED:
            return {"kind": "limiter", "text": "Limiteur oublié"}
        pen = self._rule_penalty(frame, session)
        if pen:
            return {"kind": "penalty", "text": pen["title"]}
        flag = str(session.get("flag") or "").lower()
        if flag == "yellow":
            return {"kind": "yellow", "text": "Drapeau jaune · ne doublez pas"}
        if flag == "blue":
            return {"kind": "blue", "text": "Drapeau bleu · laissez passer"}
        return None

    def _follow_situation(self, frame: dict, session: dict, now: float) -> None:
        found = {"start": self._situation_start(frame, session), "pit": self._situation_pit(frame), "damage": self._situation_damage(frame), "rain": self._situation_rain(frame, session),
                 "stint": self._stint_now()}
        best = next((found[k] for k in SITUATION_ORDER if found[k]), None)
        cur = self._situation
        if cur is not None and (best is None or best["kind"] != cur["kind"]):
            urgent = best is not None and SITUATION_ORDER.index(best["kind"]) < SITUATION_ORDER.index(cur["kind"])
            if not urgent and now - self._situation_since < SITUATION_HOLD:
                self._situation = found[cur["kind"]] or cur          # données à jour si elle dure encore
                self._banner = self._banner_now(frame, session)
                return
        if best is not None and (cur is None or best["kind"] != cur["kind"]):
            self._situation_since = now
        self._situation = best
        self._banner = self._banner_now(frame, session)

    def state(self) -> dict:
        m = self._message
        stint = [[x["n"], x["time"]] for x in self.laps if x["clean"] and x["stint"] == self.stint][-8:]
        return {"session": self.kind, "track": self.track, "stint": self.stint, "laps": len(self.laps), "values": dict(self._values),
                "stintLaps": stint, "lastSectors": list(self.laps[-1]["sectors"]) if self.laps else None,
                "bestSectors": self._best_sectors(), "sectors": self._sectors,
                "message": None if m is None else {k: m[k] for k in ("key", "level", "title", "reason")},
                "situation": self._situation, "banner": self._banner, "live": self._live,
                "duel": self._duel, "rain": self._rain}


from core.fuel_memory import fuel_memory  # noqa: E402  (mémoires sur le PC ; les autres ingénieurs n'en ont pas)
from core.setup_memory import setup_memory  # noqa: E402
from core.session_summary import session_summary_store  # noqa: E402

engineer = Engineer(memory=fuel_memory, setups=setup_memory, summaries=session_summary_store)
