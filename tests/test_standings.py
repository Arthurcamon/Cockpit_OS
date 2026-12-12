"""Phase 2 (2026-12-04) : classement reconstruit à partir des listes LovelyPlugin (core/standings.py) et tracé de carte."""
import json
import time
import urllib.request

from _common import BASE, check, finish
from core import standings, track_map


def opp(**kw):
    base = dict(driverName=["A Alpha", "B Bravo", "C Charlie", "D Delta"], isPlayer=[False, True, False, False], position=[1, 2, 3, 4],
                carClass=["Hyper", "Hyper", "GT3", "GT3"], number=["7", "3", "92", "85"], teamName=["T1", "T2", "T3", "T4"],
                bestLapTime=["00:00:52.5000000", "00:00:51.8620000", "00:00:00", "00:00:58.1000000"],
                lastLapTime=["00:00:53.0000000", "00:00:56.3740000", "00:00:00", "00:00:58.4000000"],
                currentLap=[6, 6, 2, 5], currentLapPrecise=[5.60, 5.50, 1.10, 4.50], gapToLeader=[0.0, 3.2, None, 12.0],
                isInPit=[False, False, True, False], isInPitLane=[False, False, True, False], isInGarage=[False] * 4, isConnected=[True] * 4,
                pitCount=[0, 1, 0, 0], tyreCompound=["Medium"] * 4, ve=[1.0, 0.93, 0.5, 0.4])
    base.update(kw)
    return {k: json.dumps(v) for k, v in base.items()}


# ── Essais / qualification : par meilleur tour ──
r = standings.build(opp(), "Practice")
check([(e["position"], e["name"]) for e in r] == [(1, "B Bravo"), (2, "A Alpha"), (3, "D Delta"), (4, "C Charlie")], f"essais : classés par meilleur tour, sans temps à la fin ({[e['name'] for e in r]})")
me = r[0]
check(me["isPlayer"] and me["bestLapTime"] == 51.862 and me["lastLapTime"] == 56.374 and me["vehicleClass"] == "Hyper" and me["vehicleNumber"] == "3"
      and me["lapsCompleted"] == 5 and me["pitstops"] == 1 and me["virtualEnergy"] == 93.0, f"valeurs reprises ({me})")
check(r[3]["bestLapTime"] is None and r[3]["inPits"] is True and me["gap"] is None, "pas de temps = vide ; stands ; pas d'écart en piste en essais")

# ── Course : par position, écarts et tours de retard ──
r = standings.build(opp(), "Race")
check([e["name"] for e in r] == ["A Alpha", "B Bravo", "C Charlie", "D Delta"], "course : ordre du jeu")
check(r[1]["gapLeader"] == 3.2 and r[1]["gapNext"] == 3.2 and r[2]["lapsBehindLeader"] == 4 and r[3]["lapsBehindLeader"] == 1, f"écarts et tours de retard ({[(e['gapLeader'], e['lapsBehindLeader']) for e in r]})")

check(r[0]["lapsDriven"] is not None and abs(r[0]["lapsDriven"] - r[1]["lapsDriven"]) < 1, f"tours parcourus gardés pour comparer deux voitures ({[e.get('lapsDriven') for e in r]})")

from core.telemetry import StandingEntry
check(StandingEntry(**r[1]).model_dump().get("lapsDriven") == r[1]["lapsDriven"], "tours parcourus gardés jusqu'aux tablettes (modèle de la trame)")

# 1er tour : l'ordre du jeu et les écarts se contredisent → pas d'intervalle plutôt que « +0,0 »
r = standings.build(opp(gapToLeader=[0.0, 3.2, 1.1, 12.0], currentLapPrecise=[1.60, 1.50, 1.48, 1.45]), "Race")
check([e["gapNext"] for e in r] == [None, 3.2, None, 10.9], f"écart négatif avec la voiture devant : vide ({[e['gapNext'] for e in r]})")

# ── Données absentes ou abîmées ──
check(standings.build({}, "Race") is None and standings.build({"driverName": "pas du json"}, "Race") is None, "aucune liste : None (on garde l'ancienne source)")
r = standings.build({"driverName": json.dumps(["Seul", "Parti"]), "isConnected": json.dumps([True, False])}, "Practice")
check(len(r) == 1 and r[0]["position"] == 1 and r[0]["bestLapTime"] is None, "listes manquantes tolérées ; pilote déconnecté retiré")
frame = {"standings": [{"name": "YOU"}], "session": {"type": "Practice", "position": 1}, "opponents": opp()}
standings.apply(frame)
check(len(frame["standings"]) == 4 and frame["opponents"] is None and frame["session"]["totalCars"] == 4 and frame["session"]["totalInClass"] == 2
      and frame["session"]["positionInClass"] == 1 and frame["session"]["position"] == 1, "trame complétée, listes brutes retirées de la diffusion")
frame = {"standings": [{"name": "YOU"}], "opponents": None}
standings.apply(frame)
check(frame["standings"] == [{"name": "YOU"}], "anciennes règles : rien ne change")

# ── Meilleurs secteurs de la session : le plus petit temps de toutes les voitures (format relevé en jeu le 2026-12-04) ──
def splits(*ms):
    return {"Data": {str(i + 1): {"SectorIndex": i + 1, "SplitTime": "x", "SplitTimeMS": v} for i, v in enumerate(ms) if v is not None}}


frame = {"session": {"type": "Practice", "sector1SessionBestSeconds": 12.25},
         "opponents": opp(sectorsBestSplits=[splits(11857.0, 19353.0, 20119.0), splits(11741.0, 19889.0, 20265.0), {"Data": {}}, splits(None, 19000.0, 0.0)])}
standings.apply(frame)
got = [frame["session"].get(f"sector{n}SessionBestSeconds") for n in (1, 2, 3)]
check(got == [11.741, 19.353, 20.119], f"meilleurs secteurs de la session, toutes voitures ({got})")
# Relevé à Bahrain : les secteurs du joueur dataient encore de Silverstone (somme sans rapport avec son meilleur tour)
frame = {"session": {"sector1BestSeconds": 27.922, "sector2BestSeconds": 22.045, "sector3BestSeconds": 28.538},
         "opponents": opp(bestLapTime=["00:01:17.6520000", "00:01:18.7610000", "00:00:00", "00:00:40.0000000"],
                          sectorsBestSplits=[splits(26897.0, 21919.0, 28836.0), splits(11857.0, 19590.0, 20415.0), splits(5000.0, 5000.0, 5000.0),
                                             splits(26000.0, 21000.0, 28000.0)])}
standings.apply(frame)
got = [frame["session"].get(f"sector{n}SessionBestSeconds") for n in (1, 2, 3)]
check(got == [26.897, 21.919, 28.538], f"secteurs d'un autre circuit écartés, les miens comptent ({got})")
frame = {"session": {"sector1SessionBestSeconds": 12.25}, "opponents": opp()}
standings.apply(frame)
check(frame["session"]["sector1SessionBestSeconds"] is None, "sans les listes de secteurs : vide plutôt que la valeur fausse du plugin")

# ── Tracé : enregistré avec de petits trous, pas avec un grand ──
def covered(missing):
    s = track_map.TrackMapService()
    s._save = lambda: setattr(s, "saved", True)
    for i in range(track_map.N_BINS):
        if i not in missing:
            s.ingest({"session": {"trackName": "essai-trous"}, "trackMap": {"playerPct": (i + .5) / track_map.N_BINS, "playerX": i, "playerZ": i}})
    return s.saved


check(covered(set(range(0, 400, 10))), "10 % de petits trous (relevé en jeu : 90 %) : tracé enregistré")
check(not covered(set(range(100, 140))), "un trou d'un dixième du tour : pas encore")

# ── Serveur ──
req = urllib.request.Request(BASE + "/telemetry/ingest", method="POST", headers={"Content-Type": "application/json"},
                             data=json.dumps({"timestamp": time.time(), "session": {"type": "Race"}, "opponents": opp()}).encode())
urllib.request.urlopen(req, timeout=5).read()
latest = json.load(urllib.request.urlopen(BASE + "/telemetry/latest", timeout=5))
check([e["name"] for e in latest["standings"]][:2] == ["A Alpha", "B Bravo"] and latest.get("opponents") is None, "le serveur diffuse le classement reconstruit")
finish()
