"""Dash simplifié, phase 1 : catégorie de la voiture (core/car_category.py), posée dans la trame et transmise à l'iPad."""
import json
import time
import urllib.request

from _common import BASE, check, finish
from core.car_category import car_category
from core.standings import apply
from core.telemetry import combine_view

for raw, cat in (("Hyper", "HY"), ("Hypercar", "HY"), ("LMH", "HY"), ("LMDh", "HY"), ("LMP2", "LMP2"), ("LMP2_ELMS", "LMP2"), ("LMP3", "LMP3"),
                 ("GT3", "GT3"), ("LMGT3", "GT3"), ("GTE", "GTE"), ("LMGTE", "GTE"), ("", None), (None, None), ("Formule", None)):
    check(car_category(raw) == cat, f"{raw!r} → {cat}")
f = {"car": {"class": "Hyper"}, "standings": [{"isPlayer": True, "vehicleClass": "GT3"}]}
apply(f)
check(f["playerClass"] == "GT3", "le classement l'emporte sur car.class")
f = {"car": {"class": "Hyper"}}
apply(f)
check(f["playerClass"] == "HY", "repli sur car.class")
f = {}
apply(f)
check(f["playerClass"] is None, "rien de connu : None")
check(combine_view({"playerClass": "HY"})["playerClass"] == "HY", "transmis à l'iPad")

frame = {"timestamp": time.time(), "car": {"name": "Cadillac #3:LM", "id": "Cadillac", "model": "Cadillac", "class": "Hyper"}}
req = urllib.request.Request(BASE + "/telemetry/ingest", data=json.dumps(frame).encode(), method="POST", headers={"Content-Type": "application/json"})
check(urllib.request.urlopen(req, timeout=5).status == 200, "trame avec « car » acceptée")
latest = json.load(urllib.request.urlopen(BASE + "/telemetry/latest", timeout=5))
check(latest["car"]["class"] == "Hyper" and latest["playerClass"] == "HY", f"car.class rediffusé, catégorie posée ({latest.get('car')}, {latest.get('playerClass')})")
finish()
