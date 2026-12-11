"""Voiture et adversaires simulés pour les tests de l'ingénieur (dash simplifié, phase 5). 4 trames par seconde, comme le plugin."""
import json

from core.engineer import Engineer


class Sim:
    def __init__(self, kind="Race", lap_s=100.0, fuel=60.0, use=3.0, cls="Hyper", track="Essai", car="Voiture", step=0.25, **kw):
        self.e = Engineer(**kw)
        self.kind, self.lap_s, self.fuel, self.use, self.cls, self.track, self.car, self.step = kind, lap_s, fuel, use, cls, track, car, step
        self.t, self.lap, self.pct, self.elapsed = 0.0, 1, 0.0, 0.0
        self.last = self.best = None
        self.pit = False
        self.brakes = {"fl": 400.0, "fr": 400.0, "rl": 350.0, "rr": 350.0}
        self.electronics = {}
        self.me = {"position": 5, "gapLeader": 30.0, "pitstops": 0}
        self.session_extra = {}              # phase 6 : gamePhase, startLight, redLights, position, totalCars…
        self.tires = None                    # {"fl": {"temp": …}, …}
        self.opps = []                       # {"name", "cls", "pct", "lap", "inPits", "position", "gapLeader", "pitstops", "laps"}

    def frame(self):
        s = {"type": self.kind, "trackName": self.track, "lap": self.lap, "timeLeftSeconds": 3600 - self.t, "lastLapTimeSeconds": self.last,
             "bestLapTimeSeconds": self.best, "currentLapTimeSeconds": round(self.elapsed, 3), "flag": "",
             "currentSectorIndex": 0 if self.pct < 1 / 3 else (1 if self.pct < 2 / 3 else 2)}
        s.update(self.session_extra)
        me = dict(self.me, name="Moi", isPlayer=True, vehicleClass=self.cls, lapsCompleted=self.lap - 1, inPits=self.pit,
                  lastLapTime=self.last, bestLapTime=self.best)
        rows = [me] + [{"name": o["name"], "vehicleClass": o["cls"], "position": o.get("position"), "gapLeader": o.get("gapLeader"),
                        "pitstops": o.get("pitstops", 0), "lapsCompleted": o.get("laps", self.lap - 1), "inPits": o.get("inPits", False),
                        "lastLapTime": o["lap"], "bestLapTime": o["lap"]} for o in self.opps]
        tm = {"playerPct": self.pct, "oppPct": json.dumps([self.pct] + [o["pct"] for o in self.opps]),
              "oppClass": json.dumps([self.cls] + [o["cls"] for o in self.opps]), "oppName": json.dumps(["Moi"] + [o["name"] for o in self.opps])}
        return {"timestamp": self.t, "isInPit": self.pit, "session": s, "fuel": {"liters": round(self.fuel, 3), "maxCapacity": 100},
                "trackMap": tm, "standings": rows, "car": {"name": self.car, "class": self.cls}, "brakes": dict(self.brakes),
                "electronics": dict(self.electronics), **({"tires": self.tires} if self.tires else {})}

    def drive(self, seconds):
        for _ in range(int(round(seconds / self.step))):
            self.t += self.step
            self.elapsed += self.step
            self.pct += self.step / self.lap_s
            self.fuel = 100.0 if self.pit else max(0.0, self.fuel - self.use * self.step / self.lap_s)
            for o in self.opps:
                o["pct"] = (o["pct"] + self.step / o["lap"]) % 1.0
            if self.pct >= 1 - 1e-9:
                self.last = round(self.elapsed, 3)
                self.best = min(self.best or self.last, self.last)
                self.pct, self.elapsed, self.lap = 0.0, 0.0, self.lap + 1
            self.e.ingest(self.frame())
        return self.e.state()

    def to_line(self):
        """Roule jusqu'au passage de la ligne (début de tour)."""
        return self.drive((1 - self.pct) * self.lap_s + self.step)

    def rule(self, name):
        f = self.frame()
        return getattr(self.e, name)(f, f["session"])
