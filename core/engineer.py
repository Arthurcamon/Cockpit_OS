"""L'ingénieur de course (phase 4, 2026-12-04 ; docs/ipad/SPEC-ingenieur-LMU.md § 5).

Il vit sur le PC : il lit chaque trame, retient les tours et le relais, et choisit UN message prioritaire avec sa raison.
Rien n'est affiché à cette phase (`GET /api/engineer`, événements de la boîte noire). Il ne conseille jamais sur une donnée absente.

Unités relevées en jeu (2026-12-04) : dégâts `aero` / `susp*` de 0 à 1 ; `trackWetness` en % ; prévisions `n0..n4Rain` en %,
aux 0 / 25 / 50 / 75 / 100 % de `weather.sessionMinutes` ; durées d'arrêt `pit.*` en secondes ; usure des pneus = gomme RESTANTE (%).
"""
import datetime as _dt
import math
from typing import Any, List, Optional

RESERVE_LAPS = 0.5          # marge de carburant / énergie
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
    def __init__(self) -> None:
        self.reset()

    def reset(self, kind: Optional[str] = None, track: str = "") -> None:
        self.kind, self.track = kind, track
        self.laps: List[dict] = []
        self.stint = 1
        self._current: Optional[dict] = None      # tour en cours
        self._pending: Optional[dict] = None      # tour bouclé dont le temps n'est pas encore arrivé
        self._was_pit = False
        self._message: Optional[dict] = None
        self._since = 0.0
        self._values = self._empty_values()
        self._left: Optional[float] = None
        self._points: Optional[float] = None
        self._points_at: Optional[float] = None
        self._now = 0.0

    @staticmethod
    def _empty_values() -> dict:
        return {k: None for k in ("fuelPerLap", "vePerLap", "paceSeconds", "paceEstimated", "regularitySeconds", "trendSecondsPerLap", "lapsRemaining", "autonomyLaps",
                                  "limiter", "pitLap", "stops", "refuelLiters", "refuelVePercent", "wearPerLap", "tyresAtFinish", "tyresAdvice",
                                  "trackLimitPoints", "trackLimitAllowed", "lapInvalid")}

    # ── Entrée ──
    def ingest(self, frame: Any) -> None:
        if not isinstance(frame, dict):
            return
        session = frame.get("session") if isinstance(frame.get("session"), dict) else {}
        kind = _kind(session.get("type"))
        if kind is None or frame.get("gamePaused"):
            return
        track = str(session.get("trackName") or "")
        left, lap = _num(session.get("timeLeftSeconds")), _num(session.get("lap"))
        restarted = (self._current is not None and lap is not None and lap < self._current["n"]) or \
                    (left is not None and self._left is not None and left > self._left + 30)
        if kind != self.kind or track != self.track or restarted:
            self.reset(kind, track)
        self._left = left
        now = _stamp(frame.get("timestamp")) or 0.0
        self._now = now
        self._follow_laps(frame, session, now)
        self._compute(frame, session)
        self._follow_limits(frame, now)
        self._choose(self._candidates(frame, session), now)

    # ── Mémoire des tours ──
    def _follow_laps(self, frame: dict, session: dict, now: float) -> None:
        lap = _num(session.get("lap"))
        if lap is None:
            return
        fuel = frame.get("fuel") or {}
        liters, ve = _num(fuel.get("liters")), _num(fuel.get("ersPercent"))
        wear = {c: _num(((frame.get("tires") or {}).get(c) or {}).get("wear")) for c in ("fl", "fr", "rl", "rr")}
        in_pit = bool(frame.get("isInPit"))
        if self._was_pit and not in_pit:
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
            self._current = cur = {"n": int(lap), "fuel": liters, "ve": ve, "wear": wear, "pit": in_pit, "invalid": False, "yellow": False,
                                   "out": in_pit, "partial": first, "stint": self.stint, "sectors": [None, None, None],
                                   "previousLast": _num(session.get("lastLapTimeSeconds")), "lastFuel": liters, "left": left}
        cur["lastFuel"] = liters
        cur["pit"] = cur["pit"] or in_pit
        cur["invalid"] = cur["invalid"] or bool(session.get("lapInvalidated")) or _num((frame.get("penalties") or {}).get("countLapFlag")) == 1
        cur["yellow"] = cur["yellow"] or str(session.get("flag") or "").lower() == "yellow"
        for i in (0, 1):
            value = _num(session.get(f"sector{i + 1}Seconds"))
            if value:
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
        s3 = _num(session.get("sector3Seconds"))
        sectors = [p["sectors"][0], p["sectors"][1], s3]
        if s3 is None and last and sectors[0] and sectors[1]:
            sectors[2] = round(last - sectors[0] - sectors[1], 3)

        def used(a, b):
            return a - b if a is not None and b is not None and a - b > 0 else None

        wear = [used(p["wear"][c], p["endWear"][c]) for c in p["wear"]]
        lap = {"n": p["n"], "time": last, "sectors": sectors, "stint": p["stint"], "fuel": used(p["fuel"], p["endFuel"]), "ve": used(p["ve"], p["endVe"]),
               "wear": max((w for w in wear if w is not None), default=None)}
        lap["clean"] = bool(last) and not (p["pit"] or p["out"] or p["invalid"] or p["yellow"] or p["partial"] or (self.kind == "race" and p["n"] == 1))
        lap["duration"] = p["duration"]
        lap["usable"] = not (p["pit"] or p["partial"])          # consommation exploitable même si le chrono ne compte pas
        self.laps.append(lap)
        del self.laps[:-200]

    def _follow_limits(self, frame: dict, now: float) -> None:
        p = frame.get("penalties") or {}
        steps, flag = _num(p.get("trackLimitSteps")), _num(p.get("countLapFlag"))
        points = None if steps is None else steps / STEPS_PER_POINT
        if points is not None and self._points is not None and points > self._points:
            self._points_at = now
        self._points = points
        self._values["trackLimitPoints"] = points
        self._values["trackLimitAllowed"] = _num(p.get("pointsAllowed"))
        self._values["lapInvalid"] = None if flag is None else flag == 1

    # ── Calculs ──
    def _average(self, key: str) -> Optional[float]:
        clean = [x[key] for x in self.laps if x["clean"] and x[key] is not None]
        if len(clean) < MIN_CLEAN_LAPS:
            clean = [x[key] for x in self.laps if x["usable"] and x[key] is not None]
        return _mean(clean[-AVERAGE_LAPS:]) if len(clean) >= MIN_CLEAN_LAPS else None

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
        v["fuelPerLap"], v["vePerLap"], v["wearPerLap"] = self._average("fuel"), self._average("ve"), self._average("wear")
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

        worst = min((w for w in (_num(((frame.get("tires") or {}).get(c) or {}).get("wear")) for c in ("fl", "fr", "rl", "rr")) if w is not None), default=None)
        if self.kind == "race" and worst is not None and v["wearPerLap"] and remaining is not None:
            v["tyresAtFinish"] = round(max(0.0, worst - v["wearPerLap"] * remaining), 1)
            v["tyresAdvice"] = "changer" if v["tyresAtFinish"] < TYRE_CHANGE_BELOW else "garder"
        for k in ("fuelPerLap", "vePerLap", "wearPerLap", "paceSeconds", "lapsRemaining", "autonomyLaps"):
            if v[k] is not None:
                v[k] = round(v[k], 3)
        self._values = v

    # ── Messages ──
    @staticmethod
    def _msg(priority: int, key: str, level: str, title: str, reason: str = "") -> dict:
        return {"priority": priority, "key": key, "level": level, "title": title, "reason": reason}

    def _candidates(self, frame: dict, session: dict) -> list:
        out = []
        for rule in (self._rule_fuel_critical, self._rule_damage, self._rule_penalty, self._rule_limits, self._rule_weather, self._rule_plan, self._rule_session):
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
        return self._msg(10, "carburant", "red", f"Rentrez maintenant : {what.lower()} pour {_fr(a, 1)} tour", f"{what} limitant.")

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
        if v["lapInvalid"] and self.kind != "race":
            return self._msg(46, "tour_annule", "amber", "Tour annulé", "Limites de piste : préparez le tour suivant.")
        return None

    def _rule_weather(self, frame: dict, session: dict):
        w = frame.get("weather") or {}
        wet = _num(w.get("trackWetness"))
        if wet is None:
            return None
        compound = str((((frame.get("tires") or {}).get("fl") or {}).get("compound")) or "").upper()
        rain = _num(w.get("rainIntensity")) or 0.0
        minutes, left = _num(w.get("sessionMinutes")), _num(session.get("timeLeftSeconds"))
        coming = None
        nodes = [_num(w.get(f"n{i}Rain")) for i in range(5)]
        if minutes and left is not None and 0 <= minutes * 60 - left:
            elapsed = minutes * 60 - left
            for i, chance in enumerate(nodes):
                at = minutes * 60 * i / 4
                if at > elapsed and chance is not None and chance >= RAIN_ALERT:
                    coming = (at - elapsed, chance)
                    break
        if compound and compound != "W" and wet >= WET_TRACK:
            return self._msg(35, "meteo", "amber", "Piste mouillée : passez en pneus pluie", f"Piste à {_fr(wet, 0)} % de mouillage.")
        if compound == "W" and wet < DRY_TRACK and rain <= 0 and (coming is None or coming[0] > 300):
            return self._msg(35, "meteo", "amber", "Piste sèche : repassez en slicks", "Plus de pluie annoncée dans les 5 prochaines minutes.")
        if coming and compound != "W" and wet < WET_TRACK:
            when = max(1, round(coming[0] / 60))
            pit_lap = self._values["pitLap"]
            plan = f"Votre arrêt prévu est au tour {pit_lap}." if pit_lap else "Aucun arrêt carburant prévu."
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
        if v["limiter"] == "énergie" and v["refuelVePercent"] is not None:
            amount.append(f"{v['refuelVePercent']} % d'énergie")
        if v["refuelLiters"] is not None:
            amount.append(f"{_fr(v['refuelLiters'], 0)} L")
        lap = _num(session.get("lap")) or 0
        in_laps = int(v["pitLap"] - lap)
        title = "Rentrez à la fin de ce tour" if in_laps <= 0 else f"Rentrez dans {in_laps} tour{'s' if in_laps > 1 else ''}, à la fin du tour {v['pitLap']}"
        reason = f"{v['limiter'].capitalize()} limitant. À remettre : {' · '.join(amount) or '—'}. {v['stops']} arrêt{'s' if v['stops'] > 1 else ''}.{tyres}"
        return self._msg(45 if in_laps <= 1 else 55, "arret", "amber" if in_laps <= 1 else "white", title, reason)

    def _rule_session(self, frame: dict, session: dict):
        if self.kind == "practice" and self.laps and self.laps[-1]["clean"]:
            last = self.laps[-1]
            gaps = [(s - b, i + 1) for i, s in enumerate(last["sectors"])
                    for b in [_num(session.get(f"sector{i + 1}BestSeconds"))] if s is not None and b]
            if gaps:
                gap, n = max(gaps)
                if gap >= 0.05:
                    return self._msg(80, "secteurs", "white", f"Vous perdez surtout dans le secteur {n} : +{_fr(gap)} s", "Dernier tour contre votre meilleur secteur.")
                return self._msg(80, "secteurs", "green", "Dernier tour au niveau de vos meilleurs secteurs", "")
        if sum(1 for x in self.laps if x["usable"]) < MIN_CLEAN_LAPS:
            return self._msg(90, "mesure", "white", "Je mesure votre consommation", "Encore un ou deux tours complets.")
        if self._values["autonomyLaps"] is None:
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

    def state(self) -> dict:
        m = self._message
        stint = [[x["n"], x["time"]] for x in self.laps if x["clean"] and x["stint"] == self.stint][-8:]
        return {"session": self.kind, "track": self.track, "stint": self.stint, "laps": len(self.laps), "values": dict(self._values),
                "stintLaps": stint, "lastSectors": list(self.laps[-1]["sectors"]) if self.laps else None,
                "message": None if m is None else {k: m[k] for k in ("key", "level", "title", "reason")}}


engineer = Engineer()
