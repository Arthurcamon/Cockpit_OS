"""Endurance R3a : colonne droite = chronos (prédit / dernier / meilleur) + courbe des 10 derniers tours + relais (verdict + frise).
Trames de télémétrie factices injectées (Endurance.render) : aucun jeu requis.
"""
import json

from playwright.sync_api import sync_playwright

from _common import BASE, OUT, TOKEN, check, finish

errors = []
HIST = [112.906, 113.2, 111.884, 114.5, 112.7, 113.0, 112.4, 115.2, 112.9, 113.3]       # 0 = le plus récent


def frame(**session):
    s = {"type": "Race", "timeLeftSeconds": 13272, "position": 9, "lap": 12, "totalLaps": 40, "lastLapTimeSeconds": 112.906,
         "bestLapTimeSeconds": 111.884, "predictedLapSeconds": 112.2, "averageLapSeconds": 113.4}
    s.update(session)
    return {"session": s, "fuel": {"liters": 46.2, "percent": 42, "maxCapacity": 110, "ersPercent": 64, "estimatedLaps": 17,
                                   "avgConsumptionPerLap": 2.64, "lastLapConsumption": 2.71, "refuelLiters": 38.5}}


def with_hist(**session):
    session.update({"lapHist%d" % i: v for i, v in enumerate(HIST)})
    return frame(**session)


with sync_playwright() as p:
    browser = p.chromium.launch(channel="msedge", headless=True)
    page = browser.new_page(viewport={"width": 1920, "height": 1200})
    page.on("pageerror", lambda e: errors.append("pageerror: " + str(e)))
    page.route("**/shortcuts/**", lambda r: r.fulfill(status=200, body="{}"))
    page.goto(f"{BASE}/?token={TOKEN}")
    page.wait_for_selector('.tab-nav__btn[data-tab=automobile]', timeout=15000)
    page.click('.tab-nav__btn[data-tab=automobile]')
    page.wait_for_selector('#tab-automobile [data-launch="endurance"]', state="visible", timeout=15000)
    page.click('#tab-automobile [data-launch="endurance"]')
    page.wait_for_selector("#en-root", state="visible")
    ev = page.evaluate
    ev("handleMessage({type: 'race.state', state: 'live', age: 0, event: null, forced: null, auto_switch: true, switch: false})")

    def render(f):
        ev("(f) => Endurance.render(f)", f); page.wait_for_timeout(120)

    txt = lambda i: ev(f"document.getElementById('{i}').textContent")
    dots = lambda: ev("[...document.querySelectorAll('#en-spark-svg circle')].filter(c => c.getAttribute('visibility') === 'visible').map(c => [c.getAttribute('cx'), c.getAttribute('cy'), c.getAttribute('fill')])")
    npts = lambda: len((ev("document.querySelector('#en-spark-svg polyline').getAttribute('points')") or "").split()) if ev("document.querySelector('#en-spark-svg polyline').getAttribute('points')") else 0

    # ── Chronos ──
    render(with_hist())
    check([txt("en-predicted"), txt("en-last-lap"), txt("en-best-lap")] == ["1:52.200", "1:52.906", "1:51.884"], "prédit / dernier / meilleur affichés")
    d = dots()
    check(len(d) == 10 and npts() == 10, f"10 tours → 10 points et une courbe de 10 points ({len(d)}/{npts()})")
    xs = [float(x[0]) for x in d]
    check(xs == sorted(xs) and xs[0] < 30 and xs[-1] > 600, "le plus ancien à gauche, le plus récent à droite")
    cols = [x[2] for x in d]
    best_i = HIST.index(min(HIST))                       # série du plugin : 0 = récent → affichage inversé
    check(cols[9 - best_i].lower() == "#b061ff" and cols.count("#b061ff") == 1, f"meilleur tour de la série en violet ({cols})")
    check(cols[9 - HIST.index(max(HIST))].lower() == "#ffb020", "tour le plus lent en orange")
    check(not ev("document.getElementById('en-spark').classList.contains('has-data') === false"), "texte « pas encore de tour » masqué")
    ys = {round(float(x[1])) for x in d}
    check(min(ys) >= 5 and max(ys) <= 85, f"points dans le cadre ({min(ys)}–{max(ys)})")

    # Tours d'une session précédente (lapHistCur faux) : exclus
    f = with_hist(); f["session"]["lapHistCur8"] = False; f["session"]["lapHistCur9"] = False
    render(f)
    check(len(dots()) == 8, f"2 tours d'une session précédente exclus ({len(dots())})")

    # Série régulière : plage minimale, pas de division par zéro
    f = frame(); f["session"].update({"lapHist%d" % i: 112.0 for i in range(10)})
    render(f)
    d = dots()
    check(len(d) == 10 and all(x[1] not in ("nan", "NaN") for x in d), "série parfaitement régulière : tracé valide")

    # Plugin ancien : repli sur les « dernier tour » vus passer
    render({})
    check(ev("document.getElementById('en-spark').classList.contains('has-data')") is False and len(dots()) == 0, "sans donnée : « pas encore de tour bouclé », aucun point")
    for t in (113.1, 112.4, 113.9):
        render(frame(lastLapTimeSeconds=t))
    check(len(dots()) == 3, f"repli : 3 tours vus passer → 3 points ({len(dots())})")
    page.screenshot(path=str(OUT / "endurance-r3-chronos.png"))

    # ── Relais ──
    v = lambda: (txt("en-rel-v"), txt("en-rel-sub"), txt("en-rel-l"), txt("en-rel-m"), txt("en-rel-r"))
    render(frame(lap=12, totalLaps=20))                           # 17 tours d'autonomie, 9 tours restants (20 − 12 + 1)
    check(v()[0] == "Tient jusqu'à l'arrivée" and ev("document.getElementById('en-rel-fill').style.width") == "100%" and not ev("document.getElementById('en-rel').classList.contains('has-stop')"), f"autonomie suffisante : « Tient jusqu'à l'arrivée » ({v()})")
    check(v()[2] == "Tour 12" and v()[4] == "Arrivée ~T20", f"frise : tour actuel et arrivée ({v()})")
    render(frame(lap=12, totalLaps=40))                           # 29 tours restants, 17 d'autonomie
    check(v()[0] == "Arrêt dans 17 tours" and v()[1] == "à ajouter 38.5 L" and v()[3] == "Arrêt ~T29" and v()[4] == "Arrivée ~T40", f"autonomie insuffisante : arrêt dans 17 tours ({v()})")
    check(ev("document.getElementById('en-rel').classList.contains('has-stop')") and ev("getComputedStyle(document.getElementById('en-rel-stop')).display") == "block", "repère d'arrêt affiché sur la frise")
    left = float(ev("document.getElementById('en-rel-stop').style.left.replace('%','')"))
    check(55 < left < 62, f"repère à 17 / 29 de la frise ({left:.0f} %)")
    f = frame(lap=12, totalLaps=40); f["fuel"]["estimatedLaps"] = 2.4
    render(f)
    check(v()[0] == "Arrêt dans 2 tours" and ev("document.getElementById('en-rel-v')._enColor") == "#ffb020", f"moins de 3 tours : orange ({v()[0]})")
    f["fuel"]["estimatedLaps"] = 0.6
    render(f)
    check(v()[0] == "Arrêt maintenant" and ev("document.getElementById('en-rel-v')._enColor") == "#ed2630", f"moins d'un tour : « Arrêt maintenant » rouge ({v()[0]})")
    # Course au temps (totalLaps inconnu) : temps restant / durée moyenne d'un tour
    f = frame(lap=12, totalLaps=None, timeLeftSeconds=3000, averageLapSeconds=100); f["fuel"]["estimatedLaps"] = 40
    render(f)
    check(v()[0] == "Tient jusqu'à l'arrivée", f"course au temps : 30 tours restants, 40 d'autonomie ({v()[0]})")
    f = frame(lap=12, totalLaps=None, timeLeftSeconds=3000, averageLapSeconds=100); f["fuel"]["estimatedLaps"] = 10
    render(f)
    check(v()[0] == "Arrêt dans 10 tours", f"course au temps : arrêt dans 10 tours ({v()[0]})")
    # Données absentes : rien d'inventé
    render({})
    check(v()[0] == "--" and v()[1] == "" and v()[2] == "Tour --" and not ev("document.getElementById('en-rel').classList.contains('has-stop')"), f"sans données : « -- » ({v()})")
    f = frame(lap=12, totalLaps=40); f["fuel"] = {}
    render(f)
    check(v()[0] == "--", "autonomie inconnue : « -- » (aucun verdict inventé)")
    render(frame(lap=12, totalLaps=40))
    page.screenshot(path=str(OUT / "endurance-r3-relais.png"))

    # ── Nettoyage du code mort de R2 ──
    gone = ev("['en-leds','en-tires','en-center','en-flag','en-sectors','en-band','en-bottom','en-take-speed'].filter(i => document.getElementById(i))")
    check(not gone, f"éléments morts de R2 retirés ({gone})")
    js = ev("fetch('/js/endurance.js?token=" + TOKEN + "').then(r => r.text())")
    check(not [w for w in ("renderTires", "renderLeds", "renderCenter", "renderSectors", "renderBand", "renderBottom", "renderPulse") if w in js], "fonctions de rendu mortes retirées d'endurance.js")
    browser.close()

check(not errors, f"aucune erreur JS ({errors})")
finish()
