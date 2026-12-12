"""Classement reconstruit à partir des listes de LovelyPlugin (phase 2, 2026-12-04).

La source d'origine (lmuDataPlugin StandingsDataJson) ne donnait en jeu que quelques noms sans temps. Le plugin envoie
désormais une liste par information (`opponents.*`, tableaux JSON sous forme de texte, même ordre dans chaque liste).
Essais et qualification : classés par meilleur tour ; course : ordre du jeu, écart au leader et tours de retard.
Sans ces listes (anciennes règles SimHub), la trame n'est pas touchée.
"""
import json
from typing import Any, List, Optional


def _list(value: Any) -> list:
    try:
        out = json.loads(value) if isinstance(value, str) else value
    except ValueError:
        return []
    return out if isinstance(out, list) else []


def _num(v: Any) -> Optional[float]:
    return float(v) if isinstance(v, (int, float)) and not isinstance(v, bool) and v == v and abs(v) != float("inf") else None


def _seconds(v: Any) -> Optional[float]:
    """« 00:01:52.1230000 » (ou nombre) → secondes ; nul ou illisible → None."""
    if isinstance(v, str):
        try:
            total = 0.0
            for part in v.split(":"):
                total = total * 60 + float(part)
        except ValueError:
            return None
        v = total
    n = _num(v)
    return round(n, 4) if n is not None and n > 0 else None


def _is_race(session_type: Any) -> bool:
    return "race" in str(session_type or "").lower()


def build(opponents: Optional[dict], session_type: Any) -> Optional[List[dict]]:
    if not isinstance(opponents, dict):
        return None
    cols = {k: _list(v) for k, v in opponents.items()}
    names = cols.get("driverName") or []
    if not names:
        return None

    def at(key: str, i: int):
        col = cols.get(key) or []
        return col[i] if i < len(col) else None

    race = _is_race(session_type)
    rows = []
    for i, name in enumerate(names):
        if at("isConnected", i) is False:
            continue
        pos, lap, ve, stops = (_num(at(k, i)) for k in ("position", "currentLap", "ve", "pitCount"))
        compound, number = at("tyreCompound", i), at("number", i)
        rows.append({
            "name": str(name or "") or None, "isPlayer": bool(at("isPlayer", i)),
            "position": int(pos) if pos is not None else None,
            "vehicleClass": str(at("carClass", i) or "") or None, "teamName": str(at("teamName", i) or "") or None,
            "vehicleNumber": None if number in (None, "") else str(number), "tireCompound": str(compound) if compound else None,
            "bestLapTime": _seconds(at("bestLapTime", i)), "lastLapTime": _seconds(at("lastLapTime", i)),
            "lapsCompleted": max(int(lap) - 1, 0) if lap is not None else None,
            "inPits": bool(at("isInPit", i) or at("isInPitLane", i) or at("isInGarage", i)),
            "pitstops": int(stops) if stops is not None else None,
            "virtualEnergy": round(ve * 100 if ve <= 1 else ve, 1) if ve is not None else None,
            "gap": _num(at("gapToLeader", i)) if race else None, "gapLeader": _num(at("gapToLeader", i)) if race else None,
            "gapNext": None, "lapsBehindLeader": None, "lapsBehindNext": None,
            "_precise": _num(at("currentLapPrecise", i)),
        })

    by_position = lambda e: e["position"] if e["position"] and e["position"] > 0 else 10_000
    if race:
        rows.sort(key=by_position)
        leader = rows[0] if rows else None
        for k, e in enumerate(rows):
            if k == 0:
                continue
            ahead = rows[k - 1]
            for key, other in (("lapsBehindLeader", leader), ("lapsBehindNext", ahead)):
                if e["_precise"] is not None and other["_precise"] is not None and other["_precise"] - e["_precise"] >= 1:
                    e[key] = int(other["_precise"] - e["_precise"])
            ref = 0.0 if k == 1 else ahead["gapLeader"]
            # au 1er tour l'ordre du jeu et les écarts peuvent se contredire : pas d'intervalle plutôt qu'un « 0 » inventé
            if e["gapLeader"] is not None and ref is not None and not e["lapsBehindNext"] and e["gapLeader"] >= ref:
                e["gapNext"] = round(e["gapLeader"] - ref, 3)
    else:
        rows.sort(key=lambda e: (e["bestLapTime"] is None, e["bestLapTime"] or 0, by_position(e)))
        for k, e in enumerate(rows):
            e["position"] = k + 1
    for e in rows:
        e["lapsDriven"] = e.pop("_precise")     # tours parcourus : seul moyen de comparer deux voitures que le leader sépare
    return rows


def session_best_sectors(opponents: dict, mine: tuple = (None, None, None)) -> List[Optional[float]]:
    """Meilleur temps de chaque secteur toutes voitures confondues (`sectorsBestSplits` : {"Data": {"1": {"SplitTimeMS": 11857.0}, …}}).

    LovelyPlugin ne remet pas toujours ces listes à zéro en changeant de circuit (vu en jeu le 2026-12-04) : les secteurs d'une
    voiture ne comptent que si leur somme est cohérente avec son meilleur tour (90 % à 100 %). `mine` = mes meilleurs secteurs."""
    best: List[Optional[float]] = [None, None, None]

    def keep(n: int, value: Optional[float]) -> None:
        if value is not None and value > 0 and (best[n] is None or value < best[n]):
            best[n] = round(value, 3)

    laps = _list(opponents.get("bestLapTime"))
    for i, car in enumerate(_list(opponents.get("sectorsBestSplits"))):
        data = car.get("Data") if isinstance(car, dict) else None
        lap = _seconds(laps[i]) if i < len(laps) else None
        if not isinstance(data, dict) or lap is None:
            continue
        times = []
        for n in range(3):
            entry = data.get(str(n + 1))
            ms = _num(entry.get("SplitTimeMS")) if isinstance(entry, dict) else None
            times.append(ms / 1000 if ms is not None and ms > 0 else None)
        if None in times or not 0.9 * lap <= sum(times) <= lap + 0.05:
            continue
        for n in range(3):
            keep(n, times[n])
    for n in range(3):
        keep(n, _num(mine[n]))
    return best


def apply(frame: dict) -> None:
    """Complète une trame (classement, effectifs, catégorie du joueur) puis retire les listes brutes (pas diffusées aux tablettes)."""
    _apply(frame)
    from core.car_category import car_category
    me = next((e for e in frame.get("standings") or [] if isinstance(e, dict) and e.get("isPlayer")), None)
    car = frame.get("car") if isinstance(frame.get("car"), dict) else {}
    frame["playerClass"] = car_category(me.get("vehicleClass") if me else None) or car_category(car.get("class"))


def _apply(frame: dict) -> None:
    session = frame.get("session") if isinstance(frame.get("session"), dict) else None
    opponents = frame.get("opponents")
    rows = build(opponents, (session or {}).get("type"))
    frame["opponents"] = None
    if not rows:
        return
    frame["standings"] = rows
    if session is None:
        return
    # La valeur du plugin (secteurs du meilleur tour) n'est pas le meilleur de la session : remplacée, ou vidée.
    mine = tuple(session.get(f"sector{n}BestSeconds") for n in (1, 2, 3))
    for n, value in enumerate(session_best_sectors(opponents, mine)):
        session[f"sector{n + 1}SessionBestSeconds"] = value
    session["totalCars"] = len(rows)
    me = next((e for e in rows if e["isPlayer"]), None)
    if me is None:
        return
    same = [e for e in rows if e["vehicleClass"] == me["vehicleClass"]]
    session["totalInClass"] = len(same)
    session["positionInClass"] = same.index(me) + 1
    if not _is_race(session.get("type")):
        session["position"] = me["position"]
