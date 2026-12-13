"""Phase 4 : l'ingénieur de course (core/engineer.py). Trames fabriquées ; aucune interface."""
import copy
import json
import time
import urllib.request

from _common import BASE, TOKEN, check, finish
from core.engineer import Engineer


class Car:
    """Petite voiture simulée : un tour de `lap_s` secondes, une trame par seconde."""

    def __init__(self, kind="Race", length=1200.0, lap_s=60.0, fuel=60.0, use=3.0, ve=100.0, ve_use=5.0, wear_use=1.0, compound="M"):
        self.e = Engineer()
        self.kind, self.lap_s, self.use, self.ve_use, self.wear_use, self.compound = kind, lap_s, use, ve_use, wear_use, compound
        self.t, self.left, self.lap, self.pct = 0.0, length, 1, 0.0
        self.fuel, self.ve, self.wear = fuel, ve, 100.0
        self.last = self.best = None
        self.extra = {}
        self.pit = False

    def frame(self):
        done = self.pct
        sec = {1: self.lap_s * 0.3, 2: self.lap_s * 0.4, 3: self.lap_s * 0.3}
        f = {"timestamp": self.t, "gamePaused": False, "isInPit": self.pit,
             "session": {"type": self.kind, "trackName": "Essai", "lap": self.lap, "timeLeftSeconds": self.left, "totalLaps": 0,
                         "lastLapTimeSeconds": self.last, "bestLapTimeSeconds": self.best, "lapInvalidated": False, "flag": "",
                         "sector1Seconds": sec[1] if done > .3 else None, "sector2Seconds": sec[2] if done > .7 else None,
                         "sector3Seconds": None, "sector1BestSeconds": sec[1], "sector2BestSeconds": sec[2], "sector3BestSeconds": sec[3]},
             "fuel": {"liters": self.fuel, "maxCapacity": 100, "ersPercent": self.ve},
             "tires": {c: {"wear": self.wear, "carcassTemp": 90, "compound": self.compound} for c in ("fl", "fr", "rl", "rr")},
             "trackMap": {"playerPct": self.pct}}
        for key, value in self.extra.items():
            if isinstance(value, dict):
                f.setdefault(key, {}).update(value)
            else:
                f[key] = value
        return f

    def drive(self, seconds, step=1.0):
        for _ in range(int(seconds / step)):
            self.t += step
            self.left -= step
            d = step / self.lap_s
            self.pct += d
            self.fuel -= self.use * d
            self.ve -= self.ve_use * d
            self.wear -= self.wear_use * d
            if self.pct >= 1 - 1e-9:
                self.pct = 0.0
                self.lap += 1
                self.last = self.lap_s
                self.best = min(self.best or self.lap_s, self.lap_s)
            self.e.ingest(self.frame())
        return self.e.state()


def msg(state):
    m = state.get("message") or {}
    return m.get("key"), m.get("level"), m.get("title", ""), m.get("reason", "")


# ── Mesure puis plan d'arrêt ──
car = Car(length=1200, fuel=30, ve=100, ve_use=2)
st = car.drive(30)
check(msg(st)[0] != "mesure", f"premier tour : plus de « je mesure » (phase 3) ({msg(st)})")
st = car.drive(60 * 4)                                   # 4,5 tours bouclés : conso 3 L/tour, 20 tours au total
v = st["values"]
check(abs(v["fuelPerLap"] - 3) < 0.05 and abs(v["vePerLap"] - 2) < 0.05 and abs(v["paceSeconds"] - 60) < 0.5, f"moyennes sur tours propres ({v['fuelPerLap']}, {v['vePerLap']}, {v['paceSeconds']})")
check(abs(v["lapsRemaining"] - 15.5) < 0.6 and abs(v["autonomyLaps"] - 5.5) < 0.2 and v["limiter"] == "carburant", f"tours restants {v['lapsRemaining']}, autonomie {v['autonomyLaps']} ({v['limiter']})")
key, level, title, reason = msg(st)
check(key == "arret" and v["pitLap"] == 9 and "tour 9" in title and v["stops"] == 1 and 30 <= v["refuelLiters"] <= 33, f"arrêt : {title} · {v['refuelLiters']} L · {v['stops']} arrêt")
check(v["tyresAdvice"] == "garder" and "garder" in reason.lower(), f"pneus : 80 % à l'arrivée, à garder ({reason})")

st = car.drive(60 * 5)                                   # on dépasse la fenêtre : plus qu'un demi-tour d'essence
key, level, title, _ = msg(st)
check(key == "carburant" and level == "red" and "Rentrez" in title, f"panne imminente : rouge ({level}, {title})")

car = Car(length=600, fuel=80, ve_use=2)
st = car.drive(60 * 4)
check(msg(st)[0] == "plan" and msg(st)[1] == "green" and st["values"]["stops"] == 0, f"carburant suffisant : vert, aucun arrêt ({msg(st)[2]})")

car = Car(length=1200, fuel=90, use=2, ve=40, ve_use=5)
st = car.drive(60 * 4)
check(st["values"]["limiter"] == "énergie" and st["values"]["refuelVePercent"] > 0 and "%" in msg(st)[2] + msg(st)[3], f"énergie virtuelle limitante, quantité en % ({msg(st)[2]} / {msg(st)[3]})")

# ── Pneus à changer ──
car = Car(length=1800, fuel=45, ve_use=2, wear_use=3)
st = car.drive(60 * 4)
check(st["values"]["tyresAdvice"] == "changer" and "changer" in msg(st)[3].lower(), f"usure projetée sous 50 % : changer ({msg(st)[3]})")

# ── Plan d'arrêts pour finir la séance (demande du 2026-12-13) : course, essais et qualifications ──
def stops_of(st):
    plan = st["values"]["plan"]
    return None if plan is None else [(p["lap"], p["ve"], p["last"]) for p in plan]


for kind in ("Race", "Practice", "Qualifying"):
    car = Car(kind=kind, length=3600, fuel=30, ve=100, ve_use=5)     # 60 tours ; 20 tours par plein (énergie)
    st = car.drive(60 * 3 + 30)
    check(stops_of(st) == [(9, 100, False), (28, 100, False), (47, 68, True)], f"{kind} : trois arrêts, au plus tard, le dernier au plus juste ({stops_of(st)})")
    check(st["values"]["plan"][0]["liters"] == 57, f"{kind} : litres remis au premier arrêt ({st['values']['plan'][0]['liters']})")
    check((st["values"]["stops"] == 3) if kind == "Race" else (st["values"]["stops"] is None), f"{kind} : le compte d'arrêts des messages reste réservé à la course ({st['values']['stops']})")
car = Car(length=600, fuel=80, ve_use=2)
check(stops_of(car.drive(60 * 4)) == [], "assez de carburant : plan vide")
check(Car().drive(5)["values"]["plan"] is None, "consommation encore inconnue : pas de plan")

# ── Dégâts, crevaison, pénalité ──
car = Car(length=600, fuel=80)
car.drive(60 * 3)
car.extra = {"damage": {"aero": 0.15, "suspRR": 0.44}, "pit": {"damageSeconds": 79.7}}
st = car.drive(2)
key, level, title, reason = msg(st)
check(key == "degats" and level == "red" and "80 s" in title + reason and "ARD" in title + reason, f"choc : suspension touchée, durée de réparation ({title} / {reason})")
car.extra = {"damage": {"aero": 0.06}}
st = car.drive(15)
check(msg(st)[0] == "degats" and msg(st)[1] == "amber", f"petits dégâts : orange ({msg(st)[:3]})")
car.extra = {"damage": {"aero": 0.0, "flatRR": True}}
st = car.drive(2)
check(msg(st)[:2] == ("crevaison", "red") and "ARD" in msg(st)[2], f"crevaison : rouge ({msg(st)[2]})")
car.extra = {"damage": {"flatFR": True, "flatRR": True}}
st = car.drive(2)
check(msg(st)[2] == "Pneus AVD et ARD crevés : rentrez au stand", f"deux crevaisons : au pluriel ({msg(st)[2]})")
car.extra = {"damage": {"flatFR": False, "flatRR": False}, "penalties": {"driveThrough": 1}}
st = car.drive(12)
check(msg(st)[:2] == ("penalite", "amber") and "drive" in msg(st)[2].lower(), f"pénalité à purger ({msg(st)[2]})")

# ── Météo ──
forecast = {"sessionMinutes": 20, "n0Rain": 0, "n1Rain": 0, "n2Rain": 90, "n3Rain": 30, "n4Rain": 0, "trackWetness": 0, "rainIntensity": 0}
car = Car(length=1200, fuel=90, use=2, ve_use=2)
car.extra = {"weather": forecast}
st = car.drive(60 * 4)                                   # écoulé 4 min : pluie prévue à 10 min
check(msg(st)[0] == "meteo" and "6 min" in msg(st)[2] and "90" in msg(st)[2] + msg(st)[3], f"pluie annoncée ({msg(st)[2]} / {msg(st)[3]})")
car.extra = {"weather": dict(forecast, n2Rain=0, n3Rain=0, trackWetness=12.5)}
st = car.drive(12)
check(msg(st)[0] != "meteo", f"piste à peine humide (12,5 %) : pas encore les pneus pluie ({msg(st)[2]})")
car.extra = {"weather": dict(forecast, trackWetness=16)}
st = car.drive(12)
check(msg(st)[0] == "meteo" and "pluie" in msg(st)[2].lower() and "mouillée" in msg(st)[2].lower(), f"piste mouillée à 16 % en slicks : pneus pluie ({msg(st)[2]})")
car = Car(length=1200, fuel=90, use=2, ve_use=2, compound="W")
car.extra = {"weather": dict(forecast, n2Rain=0, n3Rain=0)}
st = car.drive(60 * 3)
check(msg(st)[0] == "meteo" and "slicks" in msg(st)[2].lower(), f"piste sèche en pneus pluie ({msg(st)[2]})")
# Hors course (relevés du 2026-12-13) : la pluie n'est annoncée que dans les 10 minutes, sans parler d'arrêt carburant
for kind in ("Practice", "Qualifying"):
    car = Car(kind=kind, length=3600, fuel=90, use=2, ve_use=2)
    car.extra = {"weather": dict(forecast, sessionMinutes=60)}       # pluie prévue à 30 min
    st = car.drive(60 * 3)
    check(msg(st)[0] != "meteo", f"{kind} : pluie dans 27 min, pas encore annoncée ({msg(st)[2]})")
    car.extra = {"weather": dict(forecast, sessionMinutes=60, n1Rain=90)}   # pluie prévue à 15 min
    st = car.drive(60 * 3)                                            # 6 min écoulées : plus que 9 min
    check(msg(st)[0] == "meteo" and "Pluie dans" in msg(st)[2] and msg(st)[3] == "", f"{kind} : pluie proche, sans « arrêt carburant » ({msg(st)[2]} / {msg(st)[3]})")

# ── Essais : où le temps est perdu ; qualification : carburant ──
car = Car(kind="Practice", length=3600, fuel=90, use=2, ve_use=2)
car.drive(60 * 3)
real = car.frame


def slower():
    f = real()
    if car.pct > .7:
        f["session"]["sector2Seconds"] = 24.31
    return f


car.frame = slower
st = car.drive(65)                                       # un tour de plus, et le temps de le clore
check(msg(st)[0] == "secteurs" and "secteur 2" in msg(st)[2] and "0,31" in msg(st)[2], f"essais : secteur 2, +0,31 s ({msg(st)[2]})")
car = Car(kind="Qualifying", length=600, fuel=40, use=3, ve_use=3)
st = car.drive(60 * 4)
check(msg(st)[:2] == ("qualif", "green") and "suffisant" in msg(st)[2].lower(), f"qualification : carburant suffisant ({msg(st)[2]})")
car = Car(kind="Qualifying", length=900, fuel=16, use=3, ve_use=3)
st = car.drive(60 * 4)
check(msg(st)[0] == "qualif" and msg(st)[1] == "amber", f"qualification : carburant juste ({msg(st)[2]})")

# ── Secteurs du tour en cours, tour idéal, tour d'arrivée (2026-12-13) ──
eng = Engineer()


def sec(t, lap, idx, s=(None, None, None), last=None, best=None, sb=(None, None, None), invalid=False):
    session = {"type": "Practice", "trackName": "Secteurs", "lap": lap, "currentSectorIndex": idx, "timeLeftSeconds": 5000 - t, "totalLaps": 0,
               "lastLapTimeSeconds": last, "bestLapTimeSeconds": best, "lapInvalidated": invalid, "flag": ""}
    for i in range(3):
        session[f"sector{i + 1}Seconds"], session[f"sector{i + 1}SessionBestSeconds"] = s[i], sb[i]
    eng.ingest({"timestamp": 1000.0 + t, "session": session, "fuel": {"liters": 50, "maxCapacity": 100}, "trackMap": {"playerPct": 0.1 + 0.3 * (idx - 1)}})
    st = eng.state()
    return [(x["gap"], x["cls"]) for x in st["sectors"]], st


EMPTY = [(None, None)] * 3
sec(0, 1, 2)
sec(50, 2, 1)
got, _ = sec(80, 2, 2, (30.0, None, None))
check(got == [(None, "green"), (None, None), (None, None)], f"secteur affiché dès qu'il est fini ({got})")
sec(120, 2, 3, (30.0, 40.0, None))
got, _ = sec(150, 3, 3, (30.0, 40.0, None), last=100.0, best=100.0)          # la ligne : le jeu montre encore le tour d'avant
check([c for _, c in got] == ["green"] * 3, f"à la ligne : les trois secteurs restent ({got})")
got, _ = sec(153, 3, 1, last=100.0, best=100.0)
check([c for _, c in got] == ["green"] * 3, f"encore affichés 3 s après ({got})")
got, _ = sec(156, 3, 1, last=100.0, best=100.0)
check(got == EMPTY, f"5 s après la ligne : vide, sans reprendre les secteurs du tour d'avant ({got})")
got, _ = sec(180, 3, 2, (29.8, None, None), last=100.0, best=100.0, sb=(29.5, None, None))
check(got[0] == (-0.2, "green"), f"mon record, pas celui de la séance : vert ({got[0]})")
got, _ = sec(220, 3, 3, (29.8, 39.9, None), last=100.0, best=100.0, sb=(29.5, 39.9, None))
check(got[1] == (-0.1, "violet"), f"record de la séance, toutes voitures : violet ({got[1]})")
got, st = sec(250, 4, 3, (29.8, 39.9, 30.0), last=99.2, best=99.0, sb=(29.5, 39.9, 29.6))      # S3 en retard : celui du tour d'avant
check(st["lastSectors"] == [29.8, 39.9, 29.5] and got[2] == (-0.5, "violet"), f"S3 = tour − S1 − S2 ({st['lastSectors']} {got[2]})")
check(st["values"]["idealLap"] == 99.0, f"tour idéal jamais plus lent que le meilleur tour ({st['values']['idealLap']})")
sec(256, 4, 1, last=99.2, best=99.0)
got, _ = sec(286, 4, 2, (31.0, None, None), last=99.2, best=99.0, sb=(29.5, 39.9, 29.5))
check(got[0] == (1.2, "yellow"), f"plus lent : jaune ({got[0]})")
got, _ = sec(300, 4, 2, (31.0, None, None), last=99.2, best=99.0, invalid=True)
check(got[0] == (1.2, "off"), f"tour annulé : gris ({got[0]})")

car = Car(length=1200, fuel=30, ve=100, ve_use=2)
st = car.drive(270)
check(st["values"]["finishLap"] == 20, f"tour d'arrivée ({st['values']['finishLap']})")

# ── Aucun tour chronométré (tous invalidés) : rythme estimé d'après les voitures de ma catégorie ──
class Untimed(Car):
    def frame(self):
        f = super().frame()
        f["session"]["lastLapTimeSeconds"] = f["session"]["bestLapTimeSeconds"] = None
        f["standings"] = [{"isPlayer": True, "vehicleClass": "Hyper", "bestLapTime": None},
                          {"vehicleClass": "Hyper", "bestLapTime": 59.0}, {"vehicleClass": "Hyper", "bestLapTime": 60.0},
                          {"vehicleClass": "Hyper", "bestLapTime": 75.0}, {"vehicleClass": "GT3", "bestLapTime": 90.0}]
        return f


car = Untimed(length=1200, fuel=30, ve=100, ve_use=2)
st = car.drive(60 * 4 + 10)
v = st["values"]
check(v["paceSeconds"] == 60.0 and v["paceEstimated"] is True and v["lapsRemaining"] is not None and v["pitLap"] is not None,
      f"sans chrono : rythme médian de ma catégorie ({v['paceSeconds']}, {v['paceEstimated']}, arrêt tour {v['pitLap']})")
check(msg(st)[0] == "arret" and "estimé" in msg(st)[3], f"le message dit que c'est une estimation ({msg(st)[3]})")
class Alone(Untimed):                          # seul en piste (séance à une voiture) et aucun chrono
    def frame(self):
        f = super().frame()
        f["standings"] = [{"isPlayer": True, "vehicleClass": "Hyper", "bestLapTime": None}]
        return f


car = Alone(length=1200, fuel=30, ve=100, ve_use=2, lap_s=66.0)
v = car.drive(66 * 4 + 10)["values"]
check(v["paceSeconds"] is not None and abs(v["paceSeconds"] - 66) <= 1 and v["paceEstimated"] is True and v["pitLap"] is not None,
      f"seul et sans chrono : durée de mes tours mesurée ({v['paceSeconds']})")
car = Car(length=1200, fuel=30)
check(car.drive(60 * 4)["values"]["paceEstimated"] is False, "avec mes tours : pas d'estimation")

# ── Limites de piste (relevé du 2026-12-04 : 1 unité = 0,25 point ; countLapFlag s'allume aussi à 0 point : seul un point pris annule le tour) ──
def limits(steps, flag=2):
    return {"penalties": {"trackLimitSteps": steps, "pointsAllowed": 5, "countLapFlag": flag}}


car = Car(length=600, fuel=80)
car.extra = limits(0)
car.drive(60 * 3)
car.extra = limits(0, flag=1)
st = car.drive(2)
check(st["values"]["lapInvalid"] is False, "sortie de piste sans point : tour valable")
car.extra = limits(5, flag=1)
st = car.drive(6)                      # l'annonce des points dure 10 s
check(msg(st)[:2] == ("limites", "white") and "1,25 sur 5" in msg(st)[2] and st["values"]["trackLimitPoints"] == 1.25, f"points pris : {msg(st)[2]}")
st = car.drive(20)
check(msg(st)[0] == "plan", f"peu de points : le message s'efface ({msg(st)[0]})")
car.extra = limits(14)
st = car.drive(12)
check(msg(st)[:2] == ("limites", "amber") and "3,5 sur 5" in msg(st)[2] and "1,5" in msg(st)[3], f"proche du plafond : {msg(st)[2]} — {msg(st)[3]}")
st = car.drive(60)
check(msg(st)[:2] == ("limites", "amber"), f"proche du plafond : l'avertissement reste ({msg(st)[:3]})")
car.extra = {"penalties": {"trackLimitSteps": 0, "pointsAllowed": 5, "countLapFlag": 2, "driveThrough": 1}}
st = car.drive(10)
check(msg(st)[0] == "penalite", f"plafond atteint : la pénalité prend la place ({msg(st)[2]})")
car = Car(kind="Practice", length=3600, fuel=90)
car.extra = limits(0)
car.drive(60 * 3)
before = sum(1 for x in car.e.laps if x["clean"])
car.extra = limits(1, flag=1)
st = car.drive(12)
check(msg(st)[:2] == ("tour_annule", "amber"), f"essais : « Tour annulé » ({msg(st)[2]})")
_in_pit = car.frame()
_in_pit["isInPit"] = True
check(car.e._rule_limits(_in_pit, _in_pit["session"]) is None, "au stand : pas de « Tour annulé » (essais du 2026-12-12)")
car.drive(60)
car.extra = limits(0)
car.drive(5)
check(sum(1 for x in car.e.laps if x["clean"]) <= before + 1 and car.e.laps[-1]["clean"] is False, "tour annulé écarté des chronos")

# ── Prudence ──
car = Car()
car.extra = {"fuel": {"liters": None, "ersPercent": None}}
st = car.drive(60 * 4)
check(st["values"]["autonomyLaps"] is None and msg(st)[0] in (None, "plan_inconnu"), f"carburant non transmis : pas de conseil inventé ({msg(st)})")
car = Car()
car.drive(60 * 3)
laps = len(car.e.laps)
car.kind = "Test day"
car.drive(60)
check(len(car.e.laps) == laps, "menu « Test day » : ignoré")
car.kind = "Race"
car.extra = {"gamePaused": True}
before = copy.deepcopy(car.e.state()["values"])
car.drive(30)
check(car.e.state()["values"] == before, "jeu en pause : rien ne change")
car.extra = {}
car.kind = "Practice"
car.drive(2)
check(car.e.laps == [] and car.e.state()["session"] == "practice", "nouvelle séance : mémoire remise à zéro")
check(Engineer().state()["message"] is None, "sans données : aucun message")
Engineer().ingest({"session": None})
Engineer().ingest({})

# ── Stabilité : un message ne clignote pas ──
car = Car(length=600, fuel=80)
car.drive(60 * 3)
car.extra = {"damage": {"aero": 0.1}}
car.drive(2)
car.extra = {"damage": {"aero": 0.0}}
st = car.drive(3)
check(msg(st)[0] == "degats", "message gardé au moins 8 s")
st = car.drive(10)
check(msg(st)[0] == "plan", f"puis retour au plan ({msg(st)[0]})")

# ── Serveur ──
url = f"{BASE}/api/engineer?token={TOKEN}"
st = json.load(urllib.request.urlopen(url, timeout=5))
check("message" in st and "values" in st, "GET /api/engineer")
car = Car(kind="Race")
for _ in range(3):
    car.t += time.time()
    sent = car.frame()
    sent["session"]["trackName"] = "Bahrain"          # le serveur de test garde la dernière trame : même circuit que les autres suites
    req = urllib.request.Request(BASE + "/telemetry/ingest", data=json.dumps(sent).encode(), method="POST", headers={"Content-Type": "application/json"})
    urllib.request.urlopen(req, timeout=5).read()
st = json.load(urllib.request.urlopen(url, timeout=5))
check(st["session"] == "race", f"le serveur nourrit l'ingénieur ({st['session']})")
latest = json.load(urllib.request.urlopen(BASE + "/telemetry/latest", timeout=5))
check(latest["engineer"]["session"] == "race" and "stintLaps" in latest["engineer"], "son état est diffusé avec la trame")
finish()
