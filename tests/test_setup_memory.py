"""Dash simplifié, phase 5 : réglages électroniques mémorisés par voiture et circuit (n° 20). Plan : docs/ipad/PLAN-dash-simplifie-phase5.md."""
import json
import os

from _common import check, finish, OUT
from _sim_race import Sim
from core.setup_memory import SetupMemory

path = OUT / "setup_memory_test.json"
if path.exists():
    path.unlink()
mem = SetupMemory(path)
a = Sim(kind="Practice", fuel=90.0, setups=mem)
a.electronics = {"tc": 5, "abs": 3, "brakeBias": 55.5, "engineMap": 1}
a.drive(305)                                              # tour 2 propre (meilleur)
saved = mem.get("Voiture", "Essai") or {}
check(saved.get("tc") == 5 and saved.get("brakeBias") == 55.5, f"mémoire écrite au meilleur tour ({saved})")
check(json.loads(path.read_text(encoding="utf-8")) and not os.path.exists("data/engineer/reglages_test.json"), "fichier de test dans tests/.output")

b = Sim(kind="Practice", fuel=90.0, setups=mem)
b.electronics = {"tc": 4, "abs": 3, "brakeBias": 54.0, "engineMap": 1}
m = b.drive(5)["message"] or {}
check(m.get("key") == "reglages" and m.get("title") == "Réglages différents de votre meilleur tour : TC 4 (5), répartition 54,0 (55,5)", f"différence signalée ({m})")
b.electronics = {"tc": 5, "abs": 3, "brakeBias": 55.5, "engineMap": 1}
check(b.rule("_rule_setup") is None, "réglages identiques : rien")
b.electronics = {"tc": 1, "abs": 1, "brakeBias": 50.0, "engineMap": 2}
check(b.rule("_rule_setup")["title"].endswith("répartition 50,0 (55,5) …"), f"au plus 3 réglages ({b.rule('_rule_setup')['title']})")
o = Sim(kind="Practice", fuel=90.0, setups=mem, track="Autre")
o.electronics = {"tc": 1}
check(o.rule("_rule_setup") is None, "autre circuit : rien")
o = Sim(kind="Practice", fuel=90.0, setups=mem, car="Autre voiture")
o.electronics = {"tc": 1}
check(o.rule("_rule_setup") is None, "autre voiture : rien")
b.drive(400)
check(b.rule("_rule_setup") is None, "après un tour propre : plus de message")

path.write_text("{abîmé", encoding="utf-8")
bad = Sim(kind="Practice", fuel=90.0, setups=SetupMemory(path))
bad.electronics = {"tc": 1}
check(bad.rule("_rule_setup") is None and bad.drive(305) is not None, "fichier abîmé : pas de plantage")
check(Sim().e.setups is None, "ingénieur sans mémoire par défaut (rejeu, tests)")
finish()
