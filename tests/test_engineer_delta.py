"""Dash simplifié, phase 4 : delta en direct contre votre meilleur tour (calculé sur le PC, le delta du plugin étant
inutilisable) et tour idéal. Spec : docs/ipad/SPEC-dash-simplifie-LMU.md § 6 (n° 2 et 14). Logique pure, sans serveur."""
from _common import check, finish
from core.engineer import Engineer


class Car:
    """Voiture simulée, 10 trames par seconde. `lap_s` = durée du tour en cours ; `timer` = envoie le chrono du tour du jeu."""

    def __init__(self, kind="Practice", lap_s=60.0, timer=True):
        self.e = Engineer()
        self.kind, self.lap_s, self.timer = kind, lap_s, timer
        self.t, self.lap, self.pct, self.elapsed = 0.0, 1, 0.0, 0.0
        self.last = self.best = None
        self.pit = self.invalid = self.paused = False
        self.track = "Essai"
        self.penalties = {}

    def frame(self):
        s = {"type": self.kind, "trackName": self.track, "lap": self.lap, "timeLeftSeconds": 3600 - self.t, "lastLapTimeSeconds": self.last,
             "bestLapTimeSeconds": self.best, "lapInvalidated": self.invalid, "flag": "",
             "sector1BestSeconds": 18.0, "sector2BestSeconds": 24.5, "sector3BestSeconds": 17.2}
        if self.timer:
            s["currentLapTimeSeconds"] = round(self.elapsed, 3)
        return {"timestamp": self.t, "isInPit": self.pit, "gamePaused": self.paused, "session": s,
                "fuel": {"liters": 50, "maxCapacity": 100}, "trackMap": {"playerPct": self.pct}, "standings": self.standings, "penalties": dict(self.penalties)}

    standings = [{"position": 1, "name": "A", "vehicleClass": "Hyper", "bestLapTime": 59.5}, {"position": 2, "name": "Moi", "isPlayer": True, "vehicleClass": "Hyper", "bestLapTime": 60.0},
                 {"position": 3, "name": "B", "vehicleClass": "GT3", "bestLapTime": 50.0}]

    def drive(self, seconds, step=0.1):
        for _ in range(int(round(seconds / step))):
            self.t += step
            if self.paused:
                self.e.ingest(self.frame())
                continue
            self.elapsed += step
            self.pct += step / self.lap_s
            if self.pct >= 1 - 1e-9:
                self.last = round(self.elapsed, 3)
                self.best = min(self.best or self.last, self.last)
                self.pct, self.elapsed, self.lap = 0.0, 0.0, self.lap + 1
                self.invalid = False
            self.e.ingest(self.frame())
        return self.e.state()


def live(st):
    return st.get("live")


# ── Pas de référence au premier tour ──
car = Car()
check(live(car.drive(30)) is None, "premier tour : pas de delta")
car.drive(30 + 60 + 5)                       # tour 1 (incomplet, départ) puis tour 2 propre de 60 s : la référence
st = car.drive(25)
check(live(st) is not None and abs(live(st)["delta"]) < 0.15 and live(st)["valid"] is True, f"même rythme : delta ≈ 0 ({live(st)})")
car.drive(30)                                # fin du tour 3 à 60 s
car.lap_s = 59.4                             # tour 4 plus rapide de 0,6 s
st = car.drive(30)
check(abs(live(st)["delta"] + 0.3) < 0.1, f"plus rapide : delta négatif (−0,3 à mi-tour) ({live(st)})")
car.drive(30)                                # tour 4 bouclé en 59,4 : nouvelle référence
car.lap_s = 60.0
st = car.drive(30)
check(abs(live(st)["delta"] - 0.3) < 0.1, f"nouveau meilleur tour = référence : +0,3 à mi-tour ({live(st)})")
car.invalid = True
st = car.drive(1)
check(live(st)["valid"] is False, "tour invalidé : delta « non valide »")

# ── Pause : le delta ne dérive pas ──
car = Car()
car.drive(60 * 3 + 20)
before = live(car.e.state())["delta"]
car.paused = True
car.drive(20)
car.paused = False
after = live(car.drive(0.1))["delta"]
check(abs(after - before) < 0.1, f"pause : pas de dérive ({before} → {after})")
car = Car(timer=False)                       # sans chrono du jeu : horloge des trames, pauses retirées
car.drive(60 * 3 + 20)
before = live(car.e.state())["delta"]
car.paused = True
car.drive(20)
car.paused = False
after = live(car.drive(0.1))["delta"]
check(abs(before) < 0.2 and abs(after - before) < 0.2, f"sans chrono du jeu : delta juste, pause retirée ({before} → {after})")

# ── Tour aux stands et saut de position : jamais référence ──
car = Car()
car.drive(55)
car.pit = True
car.drive(10)
car.pit = False
car.drive(60)                                # tour 2 avec passage aux stands
check(live(car.drive(20)) is None, "tour avec passage aux stands : pas de référence")
car = Car()
car.drive(60 + 20)
car.pct = 0.9                                # saut de position (téléportation)
car.drive(10)
st = car.drive(30)
check(live(st) is None, f"saut de position : tour écarté ({live(st)})")
st = car.drive(60)
check(live(st) is not None and abs(live(st)["delta"]) < 0.2, f"tour suivant normal : référence, delta normal ({live(st)})")

car.pit = True
check(car.drive(2).get("live") is None, "dans la voie des stands : pas de delta affiché (essais du 2026-12-12)")
car.pit = False

# ── Changement de séance : référence oubliée ──
car.kind = "Qualifying"
check(live(car.drive(5)) is None, "nouvelle séance : plus de référence")

# ── Tour idéal et écart à la pole ──
# Essais du 2026-12-12 : l'idéal vient de VOS secteurs de tours valides (ingénieur), plus des secteurs du plugin
def ideal_car(best=(18.0, 24.5, 17.2)):
    c = Car()
    c.e._best_sectors = lambda laps=None: list(best)
    return c


v = ideal_car().drive(1)["values"]
check(v["idealLap"] == 59.7 and v["idealVsPole"] == 0.2, f"tour idéal = somme des meilleurs secteurs ; écart à la pole de la catégorie ({v['idealLap']}, {v['idealVsPole']})")
c = ideal_car(); c.standings = [{"position": 1, "name": "Moi", "isPlayer": True, "vehicleClass": "Hyper", "bestLapTime": None}]
v = c.drive(1)["values"]
check(v["idealLap"] == 59.7 and v["idealVsPole"] is None, "sans pole connue : idéal seul")
v = ideal_car((18.0, None, 17.2)).drive(1)["values"]
check(v["idealLap"] is None, "un secteur manque : pas de tour idéal")
# ── Tour annulé = point de pénalité pris (essais du 2026-12-12) : countLapFlag s'allume aussi à 0 point ──
def points(steps, flag=2):
    return {"trackLimitSteps": steps, "pointsAllowed": 5, "countLapFlag": flag}


car = Car()
car.penalties = points(0)
car.drive(60 * 3 + 10)
car.penalties = points(0, flag=1)                    # sortie de piste sans point
st = car.drive(5)
check(st["values"]["lapInvalid"] is False and live(st)["valid"] is True and (st.get("message") or {}).get("key") != "tour_annule",
      f"sortie de piste sans point : tour valable ({st['values']['lapInvalid']}, {live(st)})")
car.penalties = points(1, flag=1)                    # un quart de point
st = car.drive(12)
check(st["values"]["lapInvalid"] is True and live(st)["valid"] is False and (st.get("message") or {}).get("key") == "tour_annule",
      f"point pris : tour annulé ({st['values']['lapInvalid']}, {(st.get('message') or {}).get('key')})")
st = car.drive(60)                                   # tour suivant, même total de points
check(st["values"]["lapInvalid"] is False and live(st)["valid"] is True, f"tour suivant : de nouveau valable ({st['values']['lapInvalid']})")
check([x["invalid"] for x in car.e.laps[-1:]] == [True] and car.e.laps[-1]["clean"] is False, "le tour avec point n'est ni propre ni une référence")
car.penalties = points(0)                            # total remis à zéro après une pénalité
check(car.drive(5)["values"]["lapInvalid"] is False, "remise à zéro des points : pas une annulation")

finish()
