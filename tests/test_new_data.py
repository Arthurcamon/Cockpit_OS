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
NEW = ("damage.", "weather.", "penalties.", "pit.", "tyreOptimal.", "session.lapInvalidated", "pitMenu.", "fuel.", "session.currentLapTimeSeconds", "session.gamePhase", "session.startLight", "session.redLights", "electronics.motorMap", "electronics.regenNative", "electronics.regenLovely")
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
    # Couche multilink du volant (2026-12-13), affichée sur la Samsung
    by_key = {r["key"]: r for r in json.loads(rules.read_text(encoding="utf-8-sig"))["rows"]}
    wheel_rows = [by_key.get("wheel." + k) for k in ("layer", "layerName", "layerColor")]
    check([r and r["sources"][0]["prop"] for r in wheel_rows] == ["SimEnginePlugin.PE_F499.MultiLink1.Position", "SimEnginePlugin.PE_F499.MultiLink1.LayerName",
                                                              "SimEnginePlugin.PE_F499.MultiLink1.Color"], "couche multilink : trois règles SimHub")
    got = TelemetryIngestModel.model_validate({"timestamp": time.time(), "wheel": {"layer": 3, "layerName": "LAYER 3", "layerColor": "#FF7800"}}).model_dump().get("wheel")
    check(got == {"layer": 3, "layerName": "LAYER 3", "layerColor": "#FF7800"}, f"couche multilink : reçue par le serveur ({got})")
    menu = {r["key"]: r for r in rows if r["key"].startswith("pitMenu.")}
    check(set(menu) == {"pitMenu.virtualEnergyText", "pitMenu.virtualEnergy", "pitMenu.fuel", "pitMenu.fuelRatio", "pitMenu.repairDamage",
                        "pitMenu.tyreFL", "pitMenu.tyreFR", "pitMenu.tyreRL", "pitMenu.tyreRR"}
          and menu["pitMenu.virtualEnergyText"]["sources"][0]["prop"] == "LMU_NeoRedPlugin.PitMenu.Virtual_Energy_Text"
          and menu["pitMenu.tyreRR"]["sources"][0]["prop"] == "LMU_NeoRedPlugin.PitMenu.Tyre.RR_TyreChange_Name", f"menu des stands : 9 règles ({sorted(menu)})")
    fuel = {r["key"]: r for r in rows if r["key"].startswith("fuel.")}
    check([s["prop"] for s in fuel.get("fuel.vePerLapPlugin", {}).get("sources", [])] == ["LMU_NeoRedPlugin.Energy.VE.PerLast5ClearLap_%", "LMU_NeoRedPlugin.Energy.VE.PerLast5Lap_%"]
          and fuel.get("fuel.veRefillPercent", {}).get("sources", [{}])[0].get("prop") == "LMU_NeoRedPlugin.Energy.VE.toRefill_safe_%",
          "phase 3 : VE par tour et VE à remettre des plugins")
    cur = next((r for r in rows if r["key"] == "session.currentLapTimeSeconds"), {})
    check(cur.get("sources", [{}])[0].get("prop") == "DataCorePlugin.GameData.CurrentLapTime" and cur["sources"][0].get("do") == ["timeSpanToSeconds"],
          "phase 4 : chrono du tour en cours")
    src = lambda k: [s_.get("prop") for s_ in next((r for r in rows if r["key"] == k), {}).get("sources", [])]
    check(src("session.gamePhase")[:1] == ["DataCorePlugin.GameRawData.Scoring.mScoringInfo.mGamePhase"]
          and src("session.startLight")[:1] == ["DataCorePlugin.GameRawData.Scoring.mScoringInfo.mStartLight"]
          and src("session.redLights")[:1] == ["DataCorePlugin.GameRawData.Scoring.mScoringInfo.mNumRedLights"]
          and src("fuel.batteryPercent")[:1] == ["DataCorePlugin.GameRawData.PlayerNativeTelemetry.mBatteryChargeFraction"]
          and src("electronics.motorMap")[:1] == ["DataCorePlugin.GameRawData.PlayerNativeTelemetry.mMotorMap"], "phase 6 : départ et batterie")
    check(src("electronics.regenNative")[:1] == ["DataCorePlugin.GameRawData.PlayerNativeTelemetry.mRegen"]
          and src("electronics.regenLovely")[:1] == ["LovelyPlugin.TeamLINQ.Vehicle.Regen"], "essais du 2026-12-11 : deux sources de regen à comparer")
else:
    print("(livraison absente sur ce PC : correspondance règles / serveur non vérifiée)")

frame = {"timestamp": time.time(), "damage": {"aero": 0.25, "suspFR": 0.1, "flatFL": False, "dent1": 2, "repairSeconds": 18.0},
         "weather": {"trackWetness": 0.0, "rainChance": -1, "wetnessText": "Dry", "n2Rain": 70, "n2Sky": "Pluie"},
         "penalties": {"driveThrough": 1, "trackLimitSteps": 3}, "pit": {"totalSeconds": 42.5}, "tyreOptimal": {"medium": 92},
         "session": {"lapInvalidated": True, "currentLapTimeSeconds": 41.25, "gamePhase": 3, "startLight": 2, "redLights": 5},
         "pitMenu": {"virtualEnergyText": "100% 31 laps", "virtualEnergy": 100.0, "fuel": 0, "fuelRatio": 0.91, "repairDamage": "N/A", "tyreFL": "No Change"}}
req = urllib.request.Request(BASE + "/telemetry/ingest", data=json.dumps(frame).encode(), method="POST", headers={"Content-Type": "application/json"})
check(urllib.request.urlopen(req, timeout=5).status == 200, "trame avec les nouvelles données acceptée")
got = json.load(urllib.request.urlopen(BASE + "/telemetry/latest", timeout=5))
check(got["damage"]["aero"] == 0.25 and got["weather"]["n2Rain"] == 70 and got["penalties"]["driveThrough"] == 1 and got["session"]["lapInvalidated"] is True
      and got["pit"]["totalSeconds"] == 42.5 and got["tyreOptimal"]["medium"] == 92
      and got["pitMenu"]["virtualEnergyText"] == "100% 31 laps" and got["pitMenu"]["fuelRatio"] == 0.91
      and got["session"]["currentLapTimeSeconds"] == 41.25 and got["session"]["gamePhase"] == 3 and got["session"]["redLights"] == 5,
      "valeurs rediffusées telles quelles")
finish()
