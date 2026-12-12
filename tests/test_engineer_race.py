"""Dash simplifié, phase 5 : trafic à doubler (n° 6), undercut (n° 7), bilan de relais (n° 8), freins (n° 9).
Plan : docs/ipad/PLAN-dash-simplifie-phase5.md. Logique pure, sans serveur."""
from _common import check, finish
from _sim_race import Sim


def title(m):
    return (m or {}).get("title") or ""


# ── Trafic à doubler ──
car = Sim(lap_s=100.0, fuel=90)
car.drive(300)                                            # 3 tours : rythme et secteurs appris
car.drive(40)                                             # position 0,40
d = 12.0 * (1 / 100 - 1 / 110)                            # GT3 à 110 s rejointe dans 12 s
car.opps = [{"name": "Lent", "cls": "GT3", "pct": car.pct + d, "lap": 110.0}]
m = car.rule("_rule_traffic")
check(m and m["key"] == "trafic" and title(m) == "GT3 lente dans 12 s · secteur 2", f"GT3 lente rejointe ({title(m)})")
car.opps = [{"name": "Lent", "cls": "GT3", "pct": car.pct + d, "lap": 110.0},
            {"name": "Lent 2", "cls": "GT3", "pct": car.pct + d + 0.001, "lap": 111.0},
            {"name": "Lent 3", "cls": "LMP2", "pct": car.pct + d + 0.001, "lap": 108.0}]
check(title(car.rule("_rule_traffic")).startswith("3 voitures lentes dans 12 s"), f"plusieurs voitures ({title(car.rule('_rule_traffic'))})")
car.opps = [{"name": "Lent", "cls": "GT3", "pct": car.pct + d, "lap": 110.0, "inPits": True}]
check(car.rule("_rule_traffic") is None, "voiture aux stands ignorée")
car.opps = [{"name": "Pareil", "cls": "Hyper", "pct": car.pct + 0.005, "lap": 100.5}]
check(car.rule("_rule_traffic") is None, "même rythme : ignorée")
car.opps = [{"name": "Loin", "cls": "GT3", "pct": car.pct + 3 * d, "lap": 110.0}]
check(car.rule("_rule_traffic") is None, "rejointe dans plus de 30 s : rien")
car.opps = [{"name": "Derrière", "cls": "GT3", "pct": car.pct - d, "lap": 110.0}]
check(car.rule("_rule_traffic") is None, "voiture derrière : rien")
car.drive(58)                                             # position 0,98
car.opps = [{"name": "Ligne", "cls": "GT3", "pct": (car.pct + d) % 1.0, "lap": 110.0}]
m = car.rule("_rule_traffic")
check(m and "dans 12 s" in title(m) and title(m).endswith("secteur 1"), f"de l'autre côté de la ligne ({title(m)})")
p = Sim(kind="Practice", fuel=90)
p.drive(340)
p.opps = [{"name": "Lent", "cls": "GT3", "pct": p.pct + d, "lap": 110.0}]
check(p.rule("_rule_traffic") is None, "essais : pas de message de trafic")

# ── Undercut ──
def undercut_car(fuel=33.0):
    c = Sim(fuel=fuel)
    c.drive(600)                                          # tours 1 à 6 à 100 s
    c.lap_s = 101.5
    c.drive(310)                                          # tours 7 à 9 à 101,5 s (pneus usés)
    return c

c = undercut_car()
c.opps = [{"name": "L. Bianchi", "cls": "Hyper", "pct": 0.5, "lap": 101.0, "position": 4, "gapLeader": 29.0}]
m = c.rule("_rule_undercut")
check(m and m["key"] == "undercut" and title(m) == "Undercut possible sur L. Bianchi : 1,0 s devant, pneus neufs ≈ 1,5 s",
      f"undercut proposé ({title(m)}, autonomie {c.e.state()['values']['autonomyLaps']})")
c.opps[0]["gapLeader"] = 28.0
check(c.rule("_rule_undercut") is None, "écart plus grand que le gain : rien")
c.opps[0].update(gapLeader=29.0, pitstops=1)
check(c.rule("_rule_undercut") is None, "rival déjà arrêté : rien")
c.opps = [{"name": "GT", "cls": "GT3", "pct": 0.5, "lap": 101.0, "position": 4, "gapLeader": 29.0},
          {"name": "Loin", "cls": "Hyper", "pct": 0.6, "lap": 101.0, "position": 3, "gapLeader": 20.0}]
check(c.rule("_rule_undercut") is None, "autre catégorie juste devant : ignorée")
far = undercut_car(fuel=90.0)
far.opps = [{"name": "L. Bianchi", "cls": "Hyper", "pct": 0.5, "lap": 101.0, "position": 4, "gapLeader": 29.0}]
check(far.rule("_rule_undercut") is None, "arrêt encore loin : rien")
few = Sim(fuel=12.0)
few.drive(400)
few.opps = [{"name": "L. Bianchi", "cls": "Hyper", "pct": 0.5, "lap": 101.0, "position": 4, "gapLeader": 29.9}]
check(few.rule("_rule_undercut") is None, "moins de 6 tours propres : rien")

# ── Bilan de relais ──
s = Sim(fuel=90.0)
s.drive(500)                                              # 5 tours
s.lap_s = 99.0
s.drive(99 * 2 + 50)
s.pit = True
s.drive(30)
s.pit = False
st = s.drive(2)
b = st["situation"] or {}
check(b.get("kind") == "stint" and b.get("stint") == 1 and b.get("laps") == 8 and b.get("best") == 99.0 and b.get("unit") == "L"
      and abs((b.get("average") or 0) - 99.5) < 0.6 and abs((b.get("perLap") or 0) - 3.0) < 0.1 and b.get("vsPrevious") is None,
      f"bilan après l'arrêt ({b})")
st = s.drive(46)
check((st["situation"] or {}).get("kind") != "stint", "bilan effacé après 45 s")
s.drive(600)
s.pit = True
s.drive(30)
s.pit = False
b = s.drive(2)["situation"] or {}
check(b.get("kind") == "stint" and b.get("stint") == 2 and b.get("vsPrevious") is not None, f"second relais : écart au précédent ({b})")
n = Sim(fuel=90.0)
n.drive(50)
n.pit = True
n.drive(20)
n.pit = False
_b = n.drive(2)["situation"] or {}
check(_b.get("kind") == "stint" and _b.get("laps") == 1 and _b.get("average") is None and _b.get("best") is None,
      f"relais sans tour propre : bilan quand même, sans chronos (essais du 2026-12-12) ({_b})")
_b = n.drive(30).get("situation") or {}
n.lap += 1                                              # la ligne passée juste après la sortie des stands
n.e.ingest(n.frame())
check((n.e.state()["situation"] or {}).get("kind") == "stint", "le passage de la ligne n'efface pas le bilan avant 45 s")

g = Sim(fuel=90.0)
g.pit = True
g.drive(120)                                              # dans les stands avant de partir (grille, départ des stands)
g.pit = False
_b = g.drive(3)["situation"]
check((_b or {}).get("kind") != "stint", f"rien roulé avant de sortir des stands : pas de « relais terminé » ({_b})")

# ── Freins ──
h = Sim(fuel=90.0)
h.drive(20)
h.brakes.update(fl=870.0)
h.drive(2)
check(h.rule("_rule_brakes") is None, "pic bref (2 s) : rien")
h.drive(1.5)
m = h.rule("_rule_brakes")
check(m and m["key"] == "freins" and m["level"] == "amber" and title(m) == "Freins avant trop chauds (870 °C)", f"Hypercar : chauds après 3 s ({title(m)})")
g = Sim(fuel=90.0, cls="GT3")
g.drive(20)
g.brakes.update(rr=780.0)
g.drive(4)
check(title(g.rule("_rule_brakes")) == "Freins arrière trop chauds (780 °C)", "GT3 : seuil 750 °C")
h2 = Sim(fuel=90.0)
h2.brakes.update(fl=780.0)
h2.drive(10)
check(h2.rule("_rule_brakes") is None, "Hypercar à 780 °C : normal")
c = Sim(fuel=90.0, cls="GT3")
c.brakes.update(rl=190.0, rr=185.0)
c.drive(305)
m = c.rule("_rule_brakes")
check(m and m["level"] == "white" and title(m) == "Freins arrière froids (190 °C au plus)", f"froids sur un tour propre ({title(m)})")
z = Sim(fuel=90.0)
z.brakes = {}
z.drive(305)
check(z.rule("_rule_brakes") is None, "pas de freins transmis : rien")

# ── Phase 6 : bilan de séance (écran d'attente) ──
import json as _json
from _common import OUT
from core.session_summary import SessionSummaryStore
spath = OUT / "session_summary_test.json"
if spath.exists():
    spath.unlink()
store = SessionSummaryStore(spath)
r = Sim(fuel=90.0, summaries=store, track="Silverstone")
r.session_extra = {"position": 9}
r.me.update(position=9)
r.opps = [{"name": "A", "cls": "Hyper", "pct": 0.5, "lap": 100.0, "position": 2}, {"name": "B", "cls": "GT3", "pct": 0.6, "lap": 110.0, "position": 3}]
r.drive(450)
r.pit = True
r.drive(20)
r.pit = False
r.drive(260)
sm = r.e.summary() or {}
check(sm.get("session") == "race" and sm.get("track") == "Silverstone" and sm.get("car") == "Voiture" and sm.get("laps") == 7
      and sm.get("best") == 100.0 and abs((sm.get("average") or 0) - 100.0) < 0.01 and sm.get("position") == 9 and sm.get("classPosition") == 2
      and sm.get("className") == "Hyper" and sm.get("stops") == 1 and sm.get("unit") == "L" and sm.get("date"), f"bilan de séance ({sm})")
again = SessionSummaryStore(spath).get() or {}
check(again.get("laps") == 7 and again.get("track") == "Silverstone", "bilan relu après un redémarrage")
check(Sim(fuel=90.0, summaries=SessionSummaryStore(spath)).e.summary().get("track") == "Silverstone", "nouvel ingénieur sans tour : bilan précédent")
spath.write_text("{abîmé", encoding="utf-8")
check(SessionSummaryStore(spath).get() is None and Sim(fuel=90.0, summaries=SessionSummaryStore(spath)).e.summary() is None, "fichier abîmé : pas de bilan, pas de plantage")
check(Sim(fuel=90.0).e.summary() is None, "sans tour ni mémoire : pas de bilan")

# ── Essais en jeu du 2026-12-11 : barres des secteurs contre VOS meilleurs secteurs de la séance (calculés par l'ingénieur) ──
from core.engineer import Engineer as _Eng
_e = _Eng()
_e.laps = [{"sectors": [32.87, 26.61, 37.49]}, {"sectors": [32.70, 26.90, None]}, {"sectors": [33.10, 26.36, 37.72]}, {"sectors": [0, None, 37.05]}]
check(_e._best_sectors() == [32.70, 26.36, 37.05], f"meilleurs secteurs de la séance : le plus petit de chaque secteur ({_e._best_sectors()})")
_e.laps += [{"sectors": [20.0, 20.0, 20.0], "invalid": True}]
check(_e._best_sectors() == [32.70, 26.36, 37.05], "tour annulé : ses secteurs ne comptent pas (essais du 2026-12-12)")
_e.laps = []
check(_e._best_sectors() is None, "aucun tour : pas de meilleurs secteurs")
_s = Sim("Practice", 100.0, 60.0, 2.5, "Hyper", "Spa", "Ferrari")
_s.drive(320)
check("bestSectors" in _s.e.state(), "l'état de l'ingénieur porte bestSectors")
# ── Essais en jeu du 2026-12-11 : carburant bas en ESSAIS → « Rentrez ce tour » et la quantité pour finir la séance ──
_p = Sim("Practice", 100.0, 20.0, 3.0)
_p.drive(5 * 100 + 40)                                   # 5 tours mesurés, 3 L par tour ; il reste ≈ 3,8 L (≈ 1,3 tour)
_st = _p.drive(30)                                        # ≈ 2,9 L : moins d'un tour et demi
_sit, _m, _v = _st.get("situation") or {}, _st.get("message") or {}, _st["values"]
check(_sit.get("kind") == "pit", f"essais : situation « Rentrez ce tour » ({_sit})")
check(_v["refuelLiters"] is not None and 80 <= _v["refuelLiters"] <= 97.2, f"essais : quantité pour finir la séance, plafonnée au réservoir ({_v['refuelLiters']})")
check(_sit.get("need") == f"+{round(_v['refuelLiters'])} L", f"essais : « Il faut au moins » ({_sit.get('need')})")
# Essais du 2026-12-12 : avec l'énergie virtuelle, parler comme le menu des stands (niveau à atteindre, jamais plus de 100 %)
_h = Sim("Practice", 100.0, 60.0, 3.0)
_h.ve, _old = 27.0, _h.frame
def _with_ve():
    f = _old()
    f["fuel"]["ersPercent"] = round(max(0.0, _h.ve), 3)
    return f
_h.frame = _with_ve
for _ in range(540):
    _h.ve -= 4.0 * 1.0 / 100.0                              # 4 % de VE par tour
    _hs = _h.drive(1)
_hv, _hsit = _hs["values"], _hs.get("situation") or {}
check(_hv["limiter"] == "énergie" and _hv["refuelVeTarget"] == 100, f"essais, énergie : niveau à atteindre 100 % ({_hv['limiter']}, {_hv['refuelVeTarget']})")
check(_hsit.get("need") == "100 %", f"« Il faut au moins 100 % » ({_hsit.get('need')})")
_hm = _h.e._rule_fuel_critical(_h.frame(), _h.frame()["session"]) if _hv["autonomyLaps"] < 1.2 else None
check(_hm is None or "remplissez à 100 %" in _hm["title"], f"message rouge ({_hm and _hm['title']})")
_p.drive(15)
_m = _p.e.state().get("message") or {}
check(_m.get("key") == "carburant" and "remettez +" in (_m.get("title") or ""), f"message rouge avec la quantité ({_m.get('title')})")
_q = Sim("Qualifying", 100.0, 60.0, 3.0)
_st = _q.drive(5 * 100 + 40)
check((_st.get("situation") or {}).get("kind") != "pit" and _st["values"]["refuelLiters"] is None, "qualif avec assez de carburant : rien")
finish()
