"""Dash simplifié, phase 6 : procédure de départ (n° 15) — tour de formation, feux, drapeau vert.
Plan : docs/ipad/PLAN-dash-simplifie-phase6.md. Logique pure, sans serveur."""
from _common import check, finish
from _sim_race import Sim

COLD = {c: {"temp": 60.0} for c in ("fl", "fr", "rl", "rr")}
WARM = {c: {"temp": 85.0} for c in ("fl", "fr", "rl", "rr")}

s = Sim(fuel=90.0)
s.session_extra = {"gamePhase": 3, "position": 5, "totalCars": 18}
s.tires = COLD
s.brakes = {"fl": 180.0, "fr": 170.0, "rl": 150.0, "rr": 150.0}
st = s.drive(2)
sit, m = st["situation"] or {}, st["message"] or {}
check(sit.get("kind") == "start" and sit.get("phase") == "formation" and sit.get("position") == 5 and sit.get("total") == 18
      and sit.get("tyres") == 60.0 and sit.get("tyresCold") is True and sit.get("brakes") == 180.0 and sit.get("brakesCold") is True
      and sit.get("pitLane") is False, f"tour de formation ({sit})")
check(m.get("key") == "depart" and m.get("title") == "Tour de formation : chauffez pneus et freins, gardez votre place", f"message de formation ({m})")
s.tires = WARM
s.brakes = {"fl": 420.0, "fr": 410.0, "rl": 300.0, "rr": 300.0}
sit = s.drive(1)["situation"] or {}
check(sit.get("tyresCold") is False and sit.get("brakesCold") is False, "pneus et freins chauds : plus d'orange")
s.session_extra.update(gamePhase=4, startLight=3, redLights=5)
st = s.drive(1)
sit, m = st["situation"] or {}, st["message"] or {}
check(sit.get("phase") == "lights" and sit.get("lights") == 3 and sit.get("redLights") == 5, f"feux : 3 sur 5 ({sit})")
check(m.get("title") == "Feux : préparez le départ", f"message des feux ({m})")
s.session_extra.update(gamePhase=5)
st = s.drive(9)                                          # un message reste au moins 8 s (HOLD_SECONDS)
check((st["situation"] or {}).get("kind") != "start" and (st["message"] or {}).get("key") != "depart", "drapeau vert : la procédure disparaît")

s2 = Sim(fuel=90.0)
s2.session_extra = {"gamePhase": 3}
s2.pit = True
sit = s2.drive(1)["situation"] or {}
check(sit.get("kind") == "start" and sit.get("pitLane") is True and sit.get("position") is None, f"dans la voie des stands, sans position ({sit})")

p = Sim(kind="Practice", fuel=90.0)
p.session_extra = {"gamePhase": 3}
check((p.drive(1)["situation"] or {}).get("kind") != "start", "essais : pas de procédure de départ")
finish()
