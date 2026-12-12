"""Widgets, phase 3 : devant / derrière dans la catégorie (core/engineer.py, champ `duel`) et pluie à venir (champ `rain`).
Spec : docs/ipad/SPEC-widgets-samsung.md § 3. Logique pure, sans serveur."""
from _common import check, finish
from core.engineer import Engineer


def car(name, pos, gap, cls="Hyper", me=False, best=100.0, pits=False, behind=0, stops=0):
    return {"name": name, "position": pos, "gapLeader": gap, "vehicleClass": cls, "isPlayer": me, "bestLapTime": best, "inPits": pits,
            "lapsBehindLeader": behind, "pitstops": stops}


class Race:
    def __init__(self, kind="Race"):
        self.e, self.kind, self.t = Engineer(), kind, 0.0

    def feed(self, lap, rows, **session):
        self.t += 1.0
        s = dict({"type": self.kind, "trackName": "Essai", "lap": lap, "timeLeftSeconds": 3600 - self.t}, **session)
        self.e.ingest({"timestamp": self.t, "session": s, "standings": rows, "weather": session.get("weather") or {}})
        return self.e.state()["duel"]


def field(ahead=2.0, behind=1.0, **kw):
    return [car("Tête", 1, 0.0), car("GT", 2, 5.0, cls="GT3"), car("Devant", 3, 30.0 - ahead, **kw), car("Moi", 4, 30.0, me=True, best=101.0),
            car("Derrière", 5, 30.0 + behind, best=101.4), car("GT2", 6, 33.0, cls="GT3")]


r = Race()
d = r.feed(1, field())
check(d["mode"] == "gap" and d["pos"] == 3, f"course : écarts, 3e de la catégorie ({d['mode']}, {d['pos']})")
check(d["ahead"]["name"] == "Devant" and d["ahead"]["pos"] == 2 and abs(d["ahead"]["gap"] - 2.0) < 1e-6, f"voisin devant de la catégorie ({d['ahead']})")
check(d["behind"]["name"] == "Derrière" and d["behind"]["pos"] == 4 and abs(d["behind"]["gap"] - 1.0) < 1e-6, f"voisin derrière ({d['behind']})")
check(d["ahead"]["closing"] is None and d["behind"]["closing"] is None, "aucun tour bouclé : pas de tendance")
r.feed(2, field(2.0, 1.0))
d = r.feed(2, field(1.9, 1.0))
check(d["ahead"]["closing"] is None and abs(d["ahead"]["gap"] - 1.9) < 1e-6, "l'écart suit en direct ; la tendance attend un tour entier mesuré")
d = r.feed(3, field(1.7, 0.8))
check(d["ahead"]["closing"] == 0.3 and d["behind"]["closing"] == 0.2, f"tendance par tour : positive = l'écart se réduit ({d['ahead']['closing']}, {d['behind']['closing']})")
r.feed(4, field(1.4, 0.9))
r.feed(5, field(1.1, 1.0))
d = r.feed(6, field(1.4, 1.1))
check(d["ahead"]["closing"] == 0.1 and d["behind"]["closing"] == -0.1, f"moyenne des trois derniers tours ({d['ahead']['closing']}, {d['behind']['closing']})")
d = r.feed(7, field(1.4, 1.1, pits=True))
check(d["ahead"]["inPits"] and d["ahead"]["closing"] is None, "voiture devant aux stands : pas de tendance")
r.feed(8, field(25.0, 1.1, stops=1))
r.feed(9, field(24.0, 1.1, stops=1))
d = r.feed(10, field(23.0, 1.1, stops=1))
check(d["ahead"]["closing"] == 1.0, f"après son arrêt, la tendance repart de zéro ({d['ahead']['closing']})")

rows = field()
rows[2] = car("Nouveau", 3, 29.0)
d = r.feed(11, rows)
check(d["ahead"]["name"] == "Nouveau" and d["ahead"]["closing"] is None, "nouveau voisin : pas de tendance héritée")

r = Race()
rows = field()
rows[2]["lapsBehindLeader"], rows[3]["lapsBehindLeader"], rows[4]["lapsBehindLeader"] = 0, 1, 2
d = r.feed(1, rows)
check(d["ahead"]["gap"] is None and d["ahead"]["laps"] == 1 and d["behind"]["laps"] == 1, f"un tour d'écart ({d['ahead']}, {d['behind']})")

r = Race()
d = r.feed(1, [car("Moi", 1, 0.0, me=True), car("Derrière", 2, 1.5)])
check(d["pos"] == 1 and d["ahead"] is None and abs(d["behind"]["gap"] - 1.5) < 1e-6, "en tête : personne devant")
d = r.feed(1, [car("Moi", 1, 0.0, me=True)])
check(d["ahead"] is None and d["behind"] is None and d["pos"] == 1, "seul dans la catégorie")
d = r.feed(1, [])
check(d["pos"] is None and d["ahead"] is None, "sans classement : rien")

r = Race()
d = r.feed(1, field(), gamePhase=3)
check(d["ahead"]["gap"] is None and d["ahead"]["laps"] == 0, "tour de formation : pas d'écarts")

r = Race("Qualifying")
rows = field()
rows[2]["bestLapTime"] = 100.2
rows[4]["bestLapTime"] = None
d = r.feed(1, rows)
check(d["mode"] == "best" and d["ahead"]["best"] == 100.2 and d["ahead"]["diff"] == 0.8, f"qualif : meilleurs tours des voisins ({d['ahead']})")
check(d["behind"]["best"] is None and d["behind"]["diff"] is None, "voisin sans temps : rien")

r = Race()
d = r.feed(1, field(-0.1, 1.0))
check(d["ahead"]["gap"] == 0.0, f"écart à peine négatif (dépassement en cours) : 0 ({d['ahead']['gap']})")
d = r.feed(1, field(-32.0, 1.0))
check(d["ahead"]["gap"] is None, f"écart franchement négatif : donnée incohérente, rien ({d['ahead']['gap']})")

# ── Relecture : dépassement, voiture que le leader sépare de moi ──
def pair(rival_ahead, gap=1.0):
    other = car("A", 2 if rival_ahead else 3, 30.0 - gap if rival_ahead else 30.0 + gap)
    me = car("Moi", 3 if rival_ahead else 2, 30.0, me=True)
    return [car("Tête", 1, 0.0, cls="GT3"), other, me]


r = Race()
r.feed(4, pair(True, 1.2))
r.feed(5, pair(True, 1.0))
r.feed(6, pair(True, 1.0))
d = r.feed(6, pair(False, 0.8))
check(d["behind"]["name"] == "A" and d["behind"]["closing"] is None, f"je l'ai doublé : la tendance repart de zéro ({d['behind']})")
r.feed(7, pair(False, 0.9))
d = r.feed(8, pair(False, 1.2))
check(d["behind"]["closing"] == -0.3, f"puis je le distance de 0,3 s par tour ({d['behind']['closing']})")

r = Race()
rows = field()
for e, laps in zip(rows, (11.00, 10.5, 10.02, 9.98, 9.95, 9.5)):
    e["lapsDriven"] = laps
rows[2]["lapsBehindLeader"], rows[3]["lapsBehindLeader"], rows[4]["lapsBehindLeader"] = 0, 1, 1
d = r.feed(1, rows)
check(d["ahead"]["laps"] == 0 and d["ahead"]["gap"] == 2.0 and d["behind"]["laps"] == 0, f"le leader est entre nous : pas de « +1 tour » ({d['ahead']}, {d['behind']})")

# ── Pluie à venir (widget Météo) ──
r = Race()
dry = {f"n{i}Rain": 0 for i in range(5)}
r.feed(1, field(), weather=dict(dry, sessionMinutes=60, trackWetness=0))
check(r.e.state()["rain"] is None, "pas de pluie annoncée")
r.feed(1, field(), weather=dict(dry, n2Rain=60, sessionMinutes=60, trackWetness=0))
rain = r.e.state()["rain"]
check(rain and rain["chance"] == 60 and 1790 <= rain["seconds"] <= 1800, f"pluie au milieu de la séance ({rain})")
finish()
