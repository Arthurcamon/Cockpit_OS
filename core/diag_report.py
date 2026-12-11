"""Lecture d'un relevé de la boîte noire : résumé, rapport en français, relecture (outils/…  : tools/diagnostic.py, tools/rejouer.py)."""
import gzip
import json
import time
import typing
import zlib
from pathlib import Path
from typing import Any, Callable, Iterator, Optional

from pydantic import BaseModel

from core.telemetry import TelemetryIngestModel


def read_recording(path: Path) -> Iterator[tuple]:
    """(instant en secondes, corps brut) ; un fichier tronqué (serveur planté) est lu jusqu'où il est complet."""
    try:
        with gzip.open(path, "rb") as f:
            for line in f:
                try:
                    obj = json.loads(line.decode("utf-8"))
                    yield float(obj["t"]), obj["raw"]
                except (ValueError, KeyError, TypeError):
                    return
    except (EOFError, OSError, zlib.error):
        return


def replay(path: Path, post: Callable[[str], Any], speed: float = 1.0, start: float = 0.0, sleep: Callable[[float], None] = time.sleep) -> int:
    sent, previous = 0, None
    for t, raw in read_recording(path):
        if t < start:
            continue
        if previous is not None and speed > 0:
            sleep(round((t - previous) / speed, 3))
        previous = t
        post(raw)
        sent += 1
    return sent


def _model_of(annotation) -> Optional[type]:
    """Le modèle Pydantic contenu dans une annotation (« Optional[List[X]] » → X), sinon None."""
    if isinstance(annotation, type) and issubclass(annotation, BaseModel):
        return annotation
    for a in typing.get_args(annotation):
        m = _model_of(a)
        if m:
            return m
    return None


def _expected(model=TelemetryIngestModel, prefix="") -> list:
    """Chemins de tous les champs attendus (« fuel.liters ») ; les listes (standings) restent un seul champ."""
    out = []
    for name, field in model.model_fields.items():
        sub = _model_of(field.annotation)
        is_list = "List" in str(field.annotation) or "list[" in str(field.annotation)
        if sub and not is_list:
            out += _expected(sub, prefix + name + ".")
        else:
            out.append(prefix + name)
    return out


def _unknown(frame: dict) -> list:
    out = []
    for key, value in frame.items():
        if key not in TelemetryIngestModel.model_fields:
            out.append(key)
            continue
        field = TelemetryIngestModel.model_fields[key]
        sub = _model_of(field.annotation)
        if sub:
            first = value[0] if isinstance(value, list) and value else value
            if isinstance(first, dict):
                out += [f"{key}.{k}" for k in first if k not in sub.model_fields]
    return out


def _lookup(frame: dict, path: str):
    cur: Any = frame
    for part in path.split("."):
        if not isinstance(cur, dict):
            return None
        cur = cur.get(part)
    return cur


def _jsonl(path: Path) -> list:
    out = []
    try:
        for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
            try:
                out.append(json.loads(line))
            except ValueError:
                pass
    except OSError:
        pass
    return out


def summarize(session: Path) -> dict:
    session = Path(session)
    fields = {p: {"present": 0, "min": None, "max": None, "values": []} for p in _expected()}
    s = {"session": session.name, "frames": 0, "seconds": 0.0, "rejected": 0, "first_error": None, "session_types": [], "tracks": [],
         "max_standings": 0, "unknown_keys": [], "fields": fields, "screens": {}, "events": [], "states": [], "markers": []}
    laps = []                                           # phase 6 : (instant, tour) pour situer les repères
    unknown = set()
    for t, raw in read_recording(session / "telemetrie.jsonl.gz"):
        s["frames"] += 1
        s["seconds"] = t
        try:
            frame = json.loads(raw)
            assert isinstance(frame, dict)
        except (ValueError, AssertionError):
            s["rejected"] += 1
            s["first_error"] = s["first_error"] or "corps illisible (pas un objet JSON)"
            continue
        try:
            TelemetryIngestModel.model_validate(frame)
        except Exception as e:
            s["rejected"] += 1
            s["first_error"] = s["first_error"] or " ".join(str(e).split())[:400]
        unknown.update(_unknown(frame))
        lap = _lookup(frame, "session.lap")
        if isinstance(lap, (int, float)) and not isinstance(lap, bool) and (not laps or laps[-1][1] != lap):
            laps.append((t, int(lap)))
        for key, bucket in (("session.type", s["session_types"]), ("session.trackName", s["tracks"])):
            v = _lookup(frame, key)
            if v and v not in bucket:
                bucket.append(v)
        if isinstance(frame.get("standings"), list):
            s["max_standings"] = max(s["max_standings"], len(frame["standings"]))
        for path, info in fields.items():
            v = _lookup(frame, path)
            if v is None or v == "" or v == []:
                continue
            info["present"] += 1
            if isinstance(v, (int, float)) and not isinstance(v, bool):
                info["min"] = v if info["min"] is None else min(info["min"], v)
                info["max"] = v if info["max"] is None else max(info["max"], v)
            elif len(info["values"]) < 5:
                short = str(v)[:60]
                if short not in info["values"]:
                    info["values"].append(short)
    s["unknown_keys"] = sorted(unknown)
    for e in _jsonl(session / "evenements.jsonl"):
        if e.get("kind") == "etat_course" or (e.get("kind") == "debut" and e.get("etat")):
            s["states"].append((e.get("t"), e.get("etat")))
        elif e.get("kind") == "repere":                # bouton Repère (iPad, phase 1) : instant signalé par l'utilisateur
            t = e.get("t")
            lap = next((n for at, n in reversed(laps) if isinstance(t, (int, float)) and at <= t), None)
            s["markers"].append({"t": t, "lap": lap, "device": e.get("appareil") or "inconnu"})
        elif e.get("kind") in ("journal", "refus"):
            s["events"].append(f"{e.get('t')} s · {e.get('kind')} · {e.get('message')}")
    for r in _jsonl(session / "ecrans.jsonl"):
        d = s["screens"].setdefault(str(r.get("device")), {"reports": 0, "errors": {}, "cut": [], "last": {}})
        d["reports"] += 1
        for err in r.get("errors") or []:
            d["errors"][err] = d["errors"].get(err, 0) + 1
        for c in r.get("cut") or []:
            if c not in d["cut"] and len(d["cut"]) < 40:
                d["cut"].append(c)
        if r.get("fields") or r.get("text"):
            d["last"] = {k: r.get(k) for k in ("t", "tab", "size", "fields", "text")}
    return s


def format_report(s: dict, missing_rules: Optional[list] = None) -> str:
    out = [f"# Relevé {s['session']}", "",
           f"Durée {s['seconds']:.0f} s · {s['frames']} trames gardées · sessions : {', '.join(map(str, s['session_types'])) or '—'} · "
           f"circuits : {', '.join(map(str, s['tracks'])) or '—'}"]
    out += ["", "## Réception", f"Refus : {s['rejected']}" + (f" — {s['first_error']}" if s["first_error"] else "")]
    out.append(f"Classement : {s['max_standings']} lignes au plus")
    out.append(f"Clés envoyées que le serveur ignore : {', '.join(s['unknown_keys']) or 'aucune'}")
    if missing_rules is None:
        out.append("Règles SimHub actives : non comparées")
    else:
        out.append("Règles SimHub actives : " + ("à jour" if not missing_rules else "LIGNES MANQUANTES : " + ", ".join(missing_rules)))
    never = [p for p, i in s["fields"].items() if not i["present"]]
    out += ["", "## Données jamais reçues", ", ".join(never) or "aucune", "", "## Données reçues (part des trames · plage ou exemples)"]
    for p, i in s["fields"].items():
        if i["present"]:
            share = round(100 * i["present"] / max(s["frames"], 1))
            span = f"{i['min']} … {i['max']}" if i["min"] is not None else " | ".join(i["values"])[:120]
            out.append(f"- {p} : {share} % · {span}")
    out += ["", "## Écrans"]
    if not s["screens"]:
        out.append("Aucune tablette n'a envoyé de rapport.")
    for name, d in s["screens"].items():
        out.append(f"### {name} — {d['reports']} rapports")
        out += [f"- erreur ×{n} : {e}" for e, n in d["errors"].items()] or ["- aucune erreur"]
        out += [f"- texte coupé : {c}" for c in d["cut"]]
    out += ["", "## État de course", ", ".join(f"{t} s → {e}" for t, e in s["states"]) or "inconnu"]
    out += ["", "## Repères"] + ([f"- {m['t']:.0f} s · tour {m['lap'] if m['lap'] is not None else '?'} · {m['device']}"
                                 for m in s.get("markers", []) if isinstance(m.get("t"), (int, float))] or ["aucun"])
    out += ["", "## Avertissements et refus"] + (s["events"][:40] or ["aucun"])
    return "\n".join(out) + "\n"


def rules_gap(active: Path, reference: Path) -> Optional[list]:
    """Lignes présentes dans la livraison mais absentes des règles utilisées par SimHub ; None si l'un des fichiers manque."""
    try:
        a, b = (json.loads(Path(p).read_text(encoding="utf-8-sig")) for p in (active, reference))
        have = {r.get("key") for r in a["rows"]}
        return [r["key"] for r in b["rows"] if r.get("key") not in have]
    except (OSError, ValueError, KeyError, TypeError):
        return None
