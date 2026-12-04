"""Phase 3 (2026-12-04) : dégâts, météo, pénalités, tour invalidé, arrêt estimé — acceptés par le serveur et cohérents avec les règles.

Une ligne de règle inconnue du serveur est ignorée EN SILENCE, et une valeur du mauvais type fait refuser TOUTE la trame :
on vérifie donc chaque ligne de la livraison.
"""
import json
import time
import urllib.request

from _common import BASE, ROOT, check, finish
from core.telemetry import TelemetryIngestModel

rules = ROOT.parent / "DLL_Simhub" / "livraison" / "cockpitos_bridge_rules.json"
NEW = ("damage.", "weather.", "penalties.", "pit.", "tyreOptimal.", "session.lapInvalidated")
SAMPLE = {"num": 1.5, "int": 2, "bool": True, "str": "Dry"}


def nest(target, key, value):
    parts = key.split(".")
    for p in parts[:-1]:
        target = target.setdefault(p, {})
    target[parts[-1]] = value


if rules.is_file():
    rows = [r for r in json.loads(rules.read_text(encoding="utf-8-sig"))["rows"] if r["key"].startswith(NEW)]
    check(len(rows) >= 40, f"règles de livraison : lignes dégâts / météo / pénalités / arrêt ({len(rows)})")
    frame = {"timestamp": time.time()}
    for r in rows:
        nest(frame, r["key"], SAMPLE[r["type"]])
    parsed = TelemetryIngestModel.model_validate(frame).model_dump()
    lost = []
    for r in rows:
        cur = parsed
        for p in r["key"].split("."):
            cur = cur.get(p) if isinstance(cur, dict) else None
        if cur is None:
            lost.append(r["key"])
    check(not lost, f"aucune ligne ignorée par le serveur ({lost[:6]})")
else:
    print("(livraison absente sur ce PC : correspondance règles / serveur non vérifiée)")

frame = {"timestamp": time.time(), "damage": {"aero": 0.25, "suspFR": 0.1, "flatFL": False, "dent1": 2, "repairSeconds": 18.0},
         "weather": {"trackWetness": 0.0, "rainChance": -1, "wetnessText": "Dry", "n2Rain": 70, "n2Sky": "Pluie"},
         "penalties": {"driveThrough": 1, "trackLimitSteps": 3}, "pit": {"totalSeconds": 42.5}, "tyreOptimal": {"medium": 92},
         "session": {"lapInvalidated": True}}
req = urllib.request.Request(BASE + "/telemetry/ingest", data=json.dumps(frame).encode(), method="POST", headers={"Content-Type": "application/json"})
check(urllib.request.urlopen(req, timeout=5).status == 200, "trame avec les nouvelles données acceptée")
got = json.load(urllib.request.urlopen(BASE + "/telemetry/latest", timeout=5))
check(got["damage"]["aero"] == 0.25 and got["weather"]["n2Rain"] == 70 and got["penalties"]["driveThrough"] == 1 and got["session"]["lapInvalidated"] is True
      and got["pit"]["totalSeconds"] == 42.5 and got["tyreOptimal"]["medium"] == 92, "valeurs rediffusées telles quelles")
finish()
