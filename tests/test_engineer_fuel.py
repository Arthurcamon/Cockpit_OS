"""Dash simplifié, phase 3 : carburant de l'ingénieur. Valeurs des plugins tant qu'il n'y a pas de mesures, consommation
mémorisée par voiture et circuit, objectif d'économie. Spec : docs/ipad/SPEC-dash-simplifie-LMU.md § 6 (n° 1, 11) et § 7.
Logique pure, sans serveur ; le fichier de mémoire des tests est écrit dans tests/.output, jamais dans data/."""
from _common import OUT, check, finish
from core.engineer import Engineer
from core.fuel_memory import FuelMemory


class Car:
    """Voiture simulée : un tour de `lap_s` secondes, une trame par seconde (comme tests/test_engineer.py)."""

    def __init__(self, kind="Race", length=1200.0, lap_s=60.0, fuel=60.0, use=3.0, ve=100.0, ve_use=0.0, memory=None, name="Porsche 963", track="Essai"):
        self.e = Engineer(memory=memory)
        self.kind, self.lap_s, self.use, self.ve_use, self.track = kind, lap_s, use, ve_use, track
        self.t, self.left, self.lap, self.pct = 0.0, length, 1, 0.0
        self.fuel, self.ve = fuel, ve
        self.last = None
        self.pit = False
        self.extra = {"car": {"name": name}}

    def frame(self):
        f = {"timestamp": self.t, "isInPit": self.pit,
             "session": {"type": self.kind, "trackName": self.track, "lap": self.lap, "timeLeftSeconds": self.left, "totalLaps": 0,
                         "lastLapTimeSeconds": self.last, "bestLapTimeSeconds": self.last, "flag": ""},
             "fuel": {"liters": self.fuel, "maxCapacity": 100, "ersPercent": self.ve},
             "tires": {c: {"wear": 90, "compound": "M"} for c in ("fl", "fr", "rl", "rr")}, "trackMap": {"playerPct": self.pct}}
        for key, value in self.extra.items():
            f.setdefault(key, {}).update(value)
        return f

    def drive(self, seconds):
        for _ in range(int(seconds)):
            self.t += 1
            self.left -= 1
            d = 1 / self.lap_s
            self.pct += d
            self.fuel -= self.use * d
            self.ve -= self.ve_use * d
            if self.pct >= 1 - 1e-9:
                self.pct, self.lap, self.last = 0.0, self.lap + 1, self.lap_s
            self.e.ingest(self.frame())
        return self.e.state()


def key(st):
    return (st.get("message") or {}).get("key")


def title(st):
    return (st.get("message") or {}).get("title", "")


# ── Tâche 1 : valeurs des plugins tant qu'il n'y a pas de mesures ──
car = Car()
car.extra["fuel"] = {"avgConsumptionPerLap": 2.8, "vePerLapPlugin": 5.5}
st = car.drive(20)
v = st["values"]
check(v["fuelPerLap"] == 2.8 and v["vePerLap"] == 5.5 and v["fuelSource"] == "plugin" and v["autonomyLaps"] is not None,
      f"tour 1 : valeurs du plugin ({v['fuelPerLap']}, {v['vePerLap']}, {v['fuelSource']})")
check(key(st) != "mesure", f"plus de « je mesure » ({key(st)})")
seen = set()
for _ in range(4):
    seen.add(key(car.drive(60)))
st = car.e.state()
check(abs(st["values"]["fuelPerLap"] - 3.0) < 0.05 and st["values"]["fuelSource"] == "mesure", f"la mesure prend le relais ({st['values']['fuelPerLap']}, {st['values']['fuelSource']})")
check("mesure" not in seen, f"jamais « je mesure » ({seen})")
for bad in (-1, 0, 500):
    c = Car(); c.extra["fuel"] = {"avgConsumptionPerLap": bad, "vePerLapPlugin": 150 if bad == 500 else bad}
    v = c.drive(20)["values"]
    check(v["fuelPerLap"] is None and v["vePerLap"] is None and v["fuelSource"] is None, f"valeur incohérente du plugin ({bad}) ignorée")

# ── Tâche 2 : consommation mémorisée par voiture et circuit ──
path = OUT / "fuel_memory_test.json"
path.unlink(missing_ok=True)
mem = FuelMemory(path)
car = Car(memory=mem, ve_use=4.0)
car.drive(60 * 5 + 30)
check(mem.get("Porsche 963", "Essai") is None, "rien d'écrit pendant le relais")
car.pit = True
car.drive(2)
got = FuelMemory(path).get("Porsche 963", "Essai")
check(got and abs(got["fuel"] - 3.0) < 0.05 and abs(got["ve"] - 4.0) < 0.05 and got["laps"] >= 3, f"fin de relais : consommation mémorisée ({got})")
c = Car(memory=FuelMemory(path)); c.extra["fuel"] = {"avgConsumptionPerLap": 2.0}
v = c.drive(20)["values"]
check(abs(v["fuelPerLap"] - 3.0) < 0.05 and v["fuelSource"] == "memoire", f"nouvelle séance : la mémoire dès le tour 1, avant le plugin ({v['fuelPerLap']}, {v['fuelSource']})")
for other in ({"name": "Ferrari 499P"}, {"track": "Monza"}):
    c = Car(memory=FuelMemory(path), **other); c.extra["fuel"] = {"avgConsumptionPerLap": 2.0}
    v = c.drive(20)["values"]
    check(v["fuelPerLap"] == 2.0 and v["fuelSource"] == "plugin", f"autre voiture ou circuit : mémoire non utilisée ({other})")
car = Car(memory=FuelMemory(path), use=2.0, kind="Practice", length=3600)
car.drive(60 * 5 + 30)
car.kind = "Qualifying"
car.drive(2)
got = FuelMemory(path).get("Porsche 963", "Essai")
check(got and 2.0 < got["fuel"] < 3.0 and got["laps"] > 4, f"fin de séance : moyenne pondérée par les tours ({got})")
path.write_text("{ pas du json", encoding="utf-8")
c = Car(memory=FuelMemory(path)); c.extra["fuel"] = {"avgConsumptionPerLap": 2.0}
v = c.drive(20)["values"]
check(v["fuelPerLap"] == 2.0, "fichier abîmé : ignoré, sans planter")
path.unlink(missing_ok=True)
check(FuelMemory(path).get("Porsche 963", "Essai") is None, "fichier absent : rien")
check(Engineer().memory is None, "un ingénieur créé sans mémoire n'écrit rien (outils de rejeu, tests)")

# ── Tâche 4 : objectif d'économie ──
# 60 L, 3 L/tour ; après 3,5 tours : 49,5 L pour 16,5 tours restants + réserve : il manque environ 3 % → objectif.
car = Car(fuel=60, length=60 * 19 + 30)
st = car.drive(60 * 3 + 30)
v = st["values"]
check(v["stops"] == 1 and v["saveUnit"] == "L" and v["saveTarget"] is not None and 0 < v["saveTarget"] <= 0.3,
      f"objectif proposé ({v['stops']} arrêt, {v['saveTarget']} {v['saveUnit']})")
check(key(st) == "economie" and title(st).startswith("Économisez ") and "L / tour pour finir sans arrêt" in title(st), f"message ({title(st)})")
car.drive(30)                                            # au passage de la ligne
car.use = 2.85
st = car.drive(63)
check(st["values"]["lastLapVsTarget"] is not None and st["values"]["lastLapVsTarget"] < 0 and key(st) == "economie" and st["message"]["level"] == "green",
      f"objectif tenu ({title(st)}, {st['values']['lastLapVsTarget']}, {st['values']['stops']} arrêt)")
car.drive(57)
car.use = 3.4
st = car.drive(63)
check(st["values"]["lastLapVsTarget"] is not None and st["values"]["lastLapVsTarget"] > 0 and key(st) == "economie" and "de trop" in title(st)
      and st["message"]["level"] == "amber", f"objectif manqué ({title(st)}, {st['values']['lastLapVsTarget']})")
far = Car(fuel=60, length=60 * 30)
v = far.drive(60 * 3 + 30)["values"]
check(v["stops"] == 1 and v["saveTarget"] is None, f"économie irréaliste (plus de 10 %) : pas d'objectif ({v['saveTarget']})")
easy = Car(fuel=60, length=60 * 15)
st = easy.drive(60 * 3 + 30)
check(st["values"]["stops"] == 0 and st["values"]["saveTarget"] is None and key(st) != "economie", "sans arrêt : pas d'objectif")
ve = Car(fuel=90, use=2.0, ve=60, ve_use=3.0, length=60 * 19 + 30)
v = ve.drive(60 * 3 + 30)["values"]
check(v["limiter"] == "énergie" and v["saveUnit"] == "%" and v["saveTarget"] is not None, f"énergie limitante : objectif en % de VE ({v['saveTarget']} {v['saveUnit']})")
finish()
