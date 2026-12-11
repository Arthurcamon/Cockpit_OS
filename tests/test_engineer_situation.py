"""Dash simplifié, phase 2 : situations du bloc gauche (Rentrez, Dégâts critiques, Pluie) et bandeaux, calculés par l'ingénieur.
Spec : docs/ipad/SPEC-dash-simplifie-LMU.md § 4.3 et 4.4. Logique pure, sans serveur."""
from _common import check, finish
from core.engineer import Engineer

T = [1000.0]


def eng(values=None, kind="race"):
    e = Engineer()
    e.kind = kind
    e._values.update({"autonomyLaps": 1.2, "stops": 1, "refuelVePercent": 42, "lapsRemaining": 20.0, "limiter": "énergie", "vePerLap": 3.0})
    e._values.update(values or {})
    return e


def run(e, frame, dt=0.1):
    T[0] += dt
    frame = dict(frame)
    frame.setdefault("session", {"type": "Race", "lap": 12, "timeLeftSeconds": 2300})
    e._follow_situation(frame, frame["session"], T[0])
    return e.state()


MENU = {"virtualEnergyText": "100% 31 laps", "virtualEnergy": 100.0, "tyreFL": "No Change", "tyreFR": "No Change", "tyreRL": "No Change", "tyreRR": "No Change"}
BASE = {"fuel": {"ersPercent": 4.0, "liters": 30}, "pitMenu": MENU, "pit": {"totalSeconds": 41.6}}

# ── Rentrez ce tour ──
s = run(eng(), BASE)["situation"]
check(s and s["kind"] == "pit" and s["autonomyLaps"] == 1.2 and s["menu"] == "100 % · 31 tours" and s["need"] == "+42 %" and s["needOver"] is False
      and s["tyres"] == "aucun changement" and s["pitSeconds"] == 41.6, f"Rentrez ce tour ({s})")
s = run(eng({"autonomyLaps": 1.6}), BASE)["situation"]
check(s is None, "autonomie de 1,6 tour (au-delà d'un tour + réserve) : pas encore")
s = run(eng({"stops": 0}), BASE)["situation"]
check(s is None, "fin sans arrêt : rien")
# Essais en jeu du 2026-12-11 : hors course aussi, « Rentrez » dès que l'ingénieur a une quantité à remettre pour finir la séance
s = run(eng(kind="qualifying"), BASE)["situation"]
check(s and s["kind"] == "pit" and s["need"] == "+42 %", f"hors course, quantité connue : « Rentrez ce tour » ({s})")
s = run(eng({"refuelVePercent": None, "refuelLiters": None}, kind="qualifying"), BASE)["situation"]
check(s is None, "hors course, rien à remettre (la séance finit avant la panne) : pas de « Rentrez »")
s = run(eng(), dict(BASE, pitMenu={"virtualEnergy": 30.0, "virtualEnergyText": "30%", "tyreFL": "Medium", "tyreFR": "Medium"}))["situation"]
check(s["menu"] == "30%" and s["needOver"] is True and s["tyres"] == "2 pneus", f"menu trop court : besoin en orange, texte du jeu tel quel ({s})")
s = run(eng(), {"fuel": {"ersPercent": 4.0}})["situation"]
check(s["kind"] == "pit" and s["menu"] is None and s["tyres"] is None and s["pitSeconds"] is None, "menu des stands absent : « -- »")
s = run(eng(), dict(BASE, pitMenu=dict(MENU, virtualEnergy=250.0, virtualEnergyText="")))["situation"]
check(s["menu"] is None and s["needOver"] is False, "valeur incohérente (250 %) ignorée")
s = run(eng({"refuelVePercent": None, "refuelLiters": 30.0, "limiter": "carburant", "vePerLap": None}),
        {"fuel": {"liters": 3, "maxCapacity": 90}, "pitMenu": {"fuel": 20.0}})["situation"]
check(s["menu"] == "20 L" and s["need"] == "+30 L" and s["needOver"] is True, f"voiture sans VE : litres ({s})")

# ── Dégâts critiques ──
DMG = {"damage": {"aero": 0.4, "suspRR": 0.5, "flatFL": True}, "pit": {"damageSeconds": 18.4}, "pitMenu": {"repairDamage": "Repair All"}}
s = run(eng({"autonomyLaps": 9.0}), DMG)["situation"]
check(s and s["kind"] == "damage" and s["parts"] == {"aero": "hit", "FL": "bad", "RR": "hit"} and s["repairSeconds"] == 18.4 and s["repair"] == "oui"
      and ["Pneu AVG", "crevé"] in s["items"] and ["Carrosserie (aéro)", "40 %"] in s["items"], f"dégâts critiques ({s})")
s = run(eng({"autonomyLaps": 9.0}), {"damage": {"aero": 0.29, "suspFR": 0.29}})["situation"]
check(s is None, "aéro et suspension à 29 % : pas critique")
s = run(eng({"autonomyLaps": 9.0}), {"damage": {"wheelOffRL": True}, "pitMenu": {"repairDamage": "N/A"}})["situation"]
check(s["parts"] == {"RL": "bad"} and ["Roue ARG", "perdue"] in s["items"] and s["repair"] is None, "roue perdue ; réparation inconnue")

# ── Pluie ──
W = {"weather": {"trackWetness": 0, "sessionMinutes": 60, "n0Rain": 0, "n1Rain": 40, "n2Rain": 80, "n3Rain": 20, "n4Rain": 0},
     "session": {"type": "Race", "lap": 12, "timeLeftSeconds": 45 * 60 + 180}, "tires": {"fl": {"compound": "M"}}}
s = run(eng({"autonomyLaps": 9.0}), W)["situation"]
check(s and s["kind"] == "rain" and s["minutes"] == 3 and s["nodes"] == [0, 40, 80, 20, 0] and "Pluie" in s["title"], f"pluie dans 3 min ({s})")
far = dict(W, session={"type": "Race", "lap": 12, "timeLeftSeconds": 60 * 60 - 60})
s = run(eng({"autonomyLaps": 9.0}), far)["situation"]
check(s is None, "pluie dans 14 min : pas encore")
s = run(eng({"autonomyLaps": 9.0}), {"weather": {"trackWetness": 20}, "tires": {"fl": {"compound": "M"}}})["situation"]
check(s["kind"] == "rain" and s["minutes"] is None and "pneus pluie" in s["title"], "piste mouillée en slicks")
s = run(eng({"autonomyLaps": 9.0}), {"weather": {"trackWetness": 14}, "tires": {"fl": {"compound": "M"}}})["situation"]
check(s is None, "piste à 14 % : rien")

# ── Priorité et maintien ──
e = eng()
s = run(e, dict(BASE, **DMG))["situation"]
check(s["kind"] == "pit", "rentrez > dégâts")
e._values["autonomyLaps"] = 5.0
check(run(e, dict(BASE, **DMG), dt=1.0)["situation"]["kind"] == "pit", "la situation tient au moins 3 s")
check(run(e, dict(BASE, **DMG), dt=2.5)["situation"]["kind"] == "damage", "puis la suivante prend la place")
check(run(e, {}, dt=3.5)["situation"] is None, "plus rien : le bloc normal revient")
e = eng({"autonomyLaps": 9.0})
run(e, W)
check(run(e, dict(W, **DMG), dt=0.2)["situation"]["kind"] == "damage", "plus urgent : remplace tout de suite")

# ── Bandeaux ──
def banner(frame):
    return run(eng({"autonomyLaps": 9.0}), frame)["banner"]
check(banner({"session": {"type": "Race", "flag": "Yellow"}}) == {"kind": "yellow", "text": "Drapeau jaune · ne doublez pas"}, "drapeau jaune")
check(banner({"session": {"type": "Race", "flag": "Blue"}})["kind"] == "blue", "drapeau bleu")
check(banner({"session": {"type": "Race", "flag": "Blue"}, "penalties": {"driveThrough": 1}})["kind"] == "penalty", "pénalité > drapeau bleu")
check(banner({"session": {"type": "Race", "flag": "Yellow"}, "penalties": {"stopGo": 1}, "isInPit": True, "pitLimiterOn": False, "speedKmh": 60})["kind"] == "limiter",
      "limiteur oublié > tout")
check(banner({"isInPit": True, "pitLimiterOn": False, "speedKmh": 3}) is None, "à l'arrêt dans les stands : pas d'alerte limiteur")
check(banner({"session": {"type": "Race", "flag": "Green"}}) is None, "drapeau vert : pas de bandeau")

# ── Dernier tour (message de l'ingénieur seulement) ──
e = eng({"autonomyLaps": 9.0, "lapsRemaining": 0.8, "stops": 0})
msg = e._rule_last_lap({}, {"type": "Race"})
check(msg and msg["title"] == "Dernier tour" and run(e, {})["banner"] is None, "dernier tour : message, sans bandeau")
check(eng({"lapsRemaining": 1.5})._rule_last_lap({}, {}) is None, "1,5 tour restant : pas encore")
# ── Vérification du menu des stands (phase 3, n° 3) ──
def menu_eng(**values):
    e = eng(dict({"pitLap": 13, "tyresAdvice": "garder", "autonomyLaps": 2.4}, **values))
    return e
S = {"type": "Race", "lap": 12}
F = {"fuel": {"ersPercent": 4.0}, "session": S}
m = menu_eng()._rule_pit_menu(dict(F, pitMenu=dict(MENU, virtualEnergy=30.0)), S)
check(m and m["title"] == "Menu des stands : remettez au moins +42 %" and m["level"] == "amber", f"menu : trop peu d'énergie ({m})")
check(menu_eng()._rule_pit_menu(dict(F, pitMenu=MENU), S) is None, "menu suffisant : rien")
m = menu_eng(tyresAdvice="changer")._rule_pit_menu(dict(F, pitMenu=MENU), S)
check(m and m["title"] == "Menu des stands : pneus non changés", f"menu : pneus usés non changés ({m})")
check(menu_eng(tyresAdvice="changer")._rule_pit_menu(dict(F, pitMenu=dict(MENU, tyreFL="Medium")), S) is None, "pneus prévus : rien")
check(menu_eng()._rule_pit_menu(F, S) is None, "menu non transmis : rien")
check(menu_eng(pitLap=20)._rule_pit_menu(dict(F, pitMenu=dict(MENU, virtualEnergy=30.0)), S) is None, "arrêt dans plus de 2 tours : rien")
check(menu_eng(refuelVePercent=None, refuelLiters=30.0, limiter="carburant", vePerLap=None)._rule_pit_menu(
      {"fuel": {"liters": 3}, "pitMenu": {"fuel": 20.0}, "session": S}, S)["title"] == "Menu des stands : remettez au moins +30 L", "menu : trop peu de carburant")
s = run(eng({"tyresAdvice": "changer"}), BASE)["situation"]
check(s["tyresOver"] is True, "Rentrez : pneus usés non changés signalés")
check(run(eng(), BASE)["situation"]["tyresOver"] is False, "Rentrez : pneus gardés, pas d'alerte")
finish()
