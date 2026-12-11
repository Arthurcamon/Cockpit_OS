"""Dash simplifié, phase 2 (2026-12-11) : le dash « Le Mans Ultimate » de la Samsung, trois pages (Course, Qualif, Essais),
classement de la catégorie, situations du bloc gauche (Rentrez, Dégâts, Pluie) et bandeaux (drapeaux, limiteur, pénalité).
Spec : docs/ipad/SPEC-dash-simplifie-LMU.md § 4. Trames factices injectées (Endurance.paint) : aucun jeu requis.
Captures dans tests/.output/lmu-*.png.
"""
import json

from playwright.sync_api import sync_playwright

from _common import BASE, OUT, TOKEN, check, finish

NAMES = ["L. Bianchi", "S. Nakamura", "M. Keller", "J. Dupont", "R. da Silva", "N. Haddad", "T. Okafor", "E. Lindqvist", "P. Martin", "J. Moreau",
         "P. Almeida", "A. Rossi", "K. Tanaka", "B. Novak", "C. Weber", "D. Laurent", "F. Gomez", "G. Smith", "H. Larsen", "I. Petrov",
         "L. Moretti", "O. Brown", "Q. Zhang", "V. Kowalski"]
ME = 8
STANDINGS = [{"position": i + 1, "name": NAMES[i], "isPlayer": i == ME, "vehicleClass": "Hyper" if i < 18 else "GT3", "vehicleNumber": str(i + 2),
              "bestLapTime": 110.884 + i * 0.1, "lastLapTime": 112.104 + (i - ME) * 0.2, "lapsCompleted": 11 if i < 18 else 10,
              "gapLeader": i * 4.2, "gapNext": None if i == 0 else 1.2, "lapsBehindLeader": None if i < 18 else 1, "inPits": i == 10} for i in range(24)]
VALUES = {"fuelPerLap": 2.64, "vePerLap": 2.9, "paceSeconds": 112.5, "paceEstimated": False, "regularitySeconds": 0.34, "trendSecondsPerLap": 0.12,
          "lapsRemaining": 20.5, "autonomyLaps": 6.4, "limiter": "carburant", "pitLap": 18, "stops": 1, "refuelLiters": 38.0, "refuelVePercent": 42,
          "wearPerLap": 0.9, "tyresAtFinish": 58.0, "tyresAdvice": "garder", "trackLimitPoints": 0.0, "trackLimitAllowed": 5.0, "lapInvalid": False}


def frame(kind="Race", message=("arret", "white", "Rentrez dans 6 tours, à la fin du tour 18", "Carburant limitant. À remettre : 38 L. 1 arrêt."), **extra):
    engineer = {"session": {"Race": "race", "Practice": "practice", "Qualifying": "qualifying"}[kind], "values": dict(VALUES),
                "stintLaps": [[5 + i, t] for i, t in enumerate([112.4, 112.1, 112.0, 112.2, 112.5, 112.7, 112.9, 113.1])],
                "lastSectors": [28.45, 52.39, 30.895], "bestSectors": [28.412, 52.077, 30.913],
                "message": None if message is None else dict(zip(("key", "level", "title", "reason"), message))}
    f = {"engineer": engineer, "standings": json.loads(json.dumps(STANDINGS)),
         "session": {"type": kind, "trackName": "Le Mans", "timeLeftSeconds": 2292, "position": 9, "lap": 12, "totalLaps": 33, "timeOfDay": "16:48",
                     "airTemp": 24.4, "trackTemp": 31.2, "flag": "", "lastLapTimeSeconds": 112.104, "bestLapTimeSeconds": 111.684,
                     "sector1BestSeconds": 20.0, "sector2BestSeconds": 40.0, "sector3BestSeconds": 20.0,    # plugin : ignoré (essais du 2026-12-11)
                     "sector1SessionBestSeconds": 28.322, "sector2SessionBestSeconds": 51.697, "sector3SessionBestSeconds": 30.865},
         "fuel": {"liters": 16.9, "ersPercent": 41.0, "maxCapacity": 90}, "hypercarBatteryPercent": 62,
         "tires": {c: {"wear": 71 if c == "fl" else 80} for c in ("fl", "fr", "rl", "rr")},
         "weather": {"rainChance": 0, "trackWetness": 0, "wetnessText": "Dry", "sessionMinutes": 60}, "damage": {"aero": 0},
         }
    f.update(extra)
    return f



errors = []
with sync_playwright() as p:
    browser = p.chromium.launch(channel="msedge", headless=True)
    page = browser.new_page(viewport={"width": 1920, "height": 1200})
    page.on("pageerror", lambda e: errors.append("pageerror: " + str(e)))
    page.on("console", lambda m: m.type == "warning" and "[Endurance]" in m.text and errors.append(m.text))
    page.route("**/shortcuts/**", lambda r: r.fulfill(status=200, body="{}"))
    page.goto(f"{BASE}/?token={TOKEN}")
    page.wait_for_selector('.tab-nav__btn[data-tab=automobile]', timeout=15000)
    page.click('.tab-nav__btn[data-tab=automobile]')
    page.click('#tab-automobile [data-launch="endurance"]')
    page.wait_for_selector("#en-root", state="visible")
    ev = page.evaluate
    ev("handleMessage({type: 'race.state', state: 'live', age: 0, event: null, forced: null, auto_switch: true, switch: false})")

    def render(f, pg=None):
        if pg:
            ev("(p) => Endurance.setPage(p)", pg)
        ev("(f) => Endurance.paint(f)", f); page.wait_for_timeout(150)

    def text(i):
        return ev("(i) => document.getElementById(i).textContent", i)

    def cls(i):
        return ev("(i) => document.getElementById(i).getAttribute('class')", i)

    def visible(i):
        return ev("(i) => { const e = document.getElementById(i); return !!e && e.getClientRects().length > 0; }", i)

    def rows():
        return ev("""[...document.querySelectorAll('#en-std-rows > div')].filter(r => r.getClientRects().length)
            .map(r => r.classList.contains('en-rsep') ? '···' : [...r.querySelectorAll('span, b')].map(c => c.textContent
              + (c.classList.contains('is-red') ? '(r)' : c.classList.contains('is-green') ? '(v)' : c.classList.contains('is-violet') ? '(violet)' : c.classList.contains('is-amber') ? '(o)' : '')).join('|')
              + (r.classList.contains('is-me') ? '|MOI' : ''))""")

    def overflow():
        return ev("""(() => { const o = [], W = innerWidth, H = innerHeight;
            document.querySelectorAll('#en-root *').forEach(e => { if (e instanceof SVGElement || !e.getClientRects().length || e.closest('.en-wait')) return; const r = e.getBoundingClientRect();
              if (r.right > W + 1 || r.bottom > H + 1) o.push('hors écran ' + (e.id || e.className));
              if (!e.children.length && e.textContent.trim() && e.scrollWidth > e.clientWidth + 1 && getComputedStyle(e).display !== 'inline') o.push('coupé ' + (e.id || e.className) + ' ' + e.textContent.slice(0, 30)); });
            return o.slice(0, 6); })()""")

    def small_labels():
        return ev("""(() => [...document.querySelectorAll('#en-root *')].filter(e => !(e instanceof SVGElement) && !e.closest('.en-wait') && e.getClientRects().length
              && [...e.childNodes].some(n => n.nodeType === 3 && n.textContent.trim()) && parseFloat(getComputedStyle(e).fontSize) < 20)
              .map(e => (e.id || e.className) + ' ' + getComputedStyle(e).fontSize).slice(0, 6))()""")

    def shot(name):
        page.screenshot(path=str(OUT / f"lmu-{name}.png"))

    # ── Course (Hypercar, VE) ──
    render(frame(), "race")
    check([text("en-stype"), text("en-s-tl"), text("en-s-lapn") + text("en-s-laps"), text("en-s-lapl")] == ["Course", "0:38:12", "12/33", "tour"],
          f"course : en-tête ({text('en-stype')}, {text('en-s-tl')}, {text('en-s-lapn')}{text('en-s-laps')})")
    check(text("en-eng-title") == "Rentrez dans 6 tours, à la fin du tour 18" and not visible("en-alert"), "message de l'ingénieur : titre seul, sans bandeau")
    check(text("en-auto") == "6,4" and text("en-auto-s") == "tours d'autonomie · 41 %", f"autonomie en tours, VE ({text('en-auto')} {text('en-auto-s')})")
    check(text("en-strat-lap") == "arrêt T18" and text("en-strat-txt") == "remettre +42 %", f"frise du relais ({text('en-strat-lap')} / {text('en-strat-txt')})")
    check(text("en-pace-r") == "régularité ±0,34 s" and ev("document.querySelectorAll('#en-pace-svg circle').length") == 8
          and ev("document.querySelectorAll('#en-pace-svg circle[fill=\"#b061ff\"]').length") == 1 and ev("!!document.querySelector('#en-pace-svg line[stroke-dasharray]')"),
          "courbe du relais : 8 tours, meilleur en violet, moyenne en pointillé")
    check(text("en-s-posn") == "P9" and text("en-s-total") == "/18 · +33,6 s du leader", f"position dans la catégorie ({text('en-s-posn')} {text('en-s-total')})")
    r = rows()
    check(r == ["1|L. Bianchi|—|+1,6(r)", "···", "7|T. Okafor|+1,2|+0,4(r)", "8|E. Lindqvist|+1,2|+0,2(r)", "9|P. Martin|+1,2|1:52.1|MOI",
                "10|J. Moreau|+1,2|−0,2(v)", "11|P. Almeida|+1,2|STAND"], f"classement de la catégorie : le 1er, ···, vous ±2 ({r})")
    check(not visible("en-best") and not visible("en-tank"), "course : pas de meilleur tour ni de jauge")
    check(not overflow(), f"course : rien de coupé ({overflow()})")
    check(not small_labels(), f"libellés de 20 px au moins ({small_labels()})")
    shot("course")

    # ── Qualification ──
    q = frame("Qualifying", message=("qualif", "green", "Carburant suffisant", ""))
    render(q, "qualifying")
    check([text("en-stype"), text("en-s-tl"), text("en-s-lapn") + text("en-s-laps"), text("en-s-lapl")] == ["Qualif", "0:38:12", "11", "tours"], "qualif : en-tête")
    check(text("en-best") == "1:51.684" and "is-violet" in cls("en-best"), "meilleur tour en violet")
    secs = [text(f"en-sec{i}-v") + ":" + cls(f"en-sec{i}") for i in (1, 2, 3)]
    check(secs == ["+0,04:en-sec is-slow", "+0,31:en-sec is-slow", "−0,02:en-sec is-fast"], f"secteurs colorés contre vos meilleurs secteurs ({secs})")
    # Essais en jeu du 2026-12-11 : référence écrite en clair, trois barres de même largeur
    check(text("en-sec-cap") == "Dernier tour, secteur par secteur, contre votre meilleur secteur de la séance", f"légende des secteurs ({text('en-sec-cap')})")
    widths = ev("[1,2,3].map(i => Math.round(document.getElementById('en-sec' + i).getBoundingClientRect().width))")
    check(max(widths) - min(widths) <= 1, f"trois barres de même largeur ({widths})")
    check(text("en-tank") == "carburant : 6 tours" and visible("en-tank"), f"jauge carburant ({text('en-tank')})")
    check(text("en-pace-t") == "Vos tours" and text("en-pace-r") == "violet = meilleur" and not visible("en-auto"), "courbe « Vos tours », pas d'autonomie")
    r = rows()
    check(text("en-std-h1") == "Meilleur tour" and text("en-std-h2") == "Face à vous" and text("en-s-total") == "/18"
          and r[0] == "1|L. Bianchi|1:50.884(violet)|+0,800(r)" and r[4] == "9|P. Martin|1:51.684||MOI" and r[5] == "10|J. Moreau|1:51.784|−0,100(v)",
          f"classement au meilleur tour ({r})")
    check(not visible("en-std-note"), "qualif : pas de légende rouge / vert")
    # ── Phase 4 : delta en direct et tour idéal (Qualif / Essais) ──
    check(text("en-delta-v") == "--" and text("en-ideal-v") == "idéal --" and text("en-ideal-p") == "", "sans référence ni secteurs : « -- »")
    q4 = frame("Qualifying", message=("qualif", "green", "Carburant suffisant", ""))
    q4["engineer"]["live"] = {"delta": -0.31, "valid": True}
    q4["engineer"]["values"].update(idealLap=111.21, idealVsPole=0.326)
    render(q4, "qualifying")
    bar = lambda: ev("(() => { const e = document.getElementById('en-delta-i'); return [e.style.left, e.style.width]; })()")
    check(text("en-delta-v") == "−0,31" and "is-fast" in cls("en-delta") and bar() == ["34.5%", "15.5%"], f"plus rapide : vert, barre vers la gauche ({text('en-delta-v')} {cls('en-delta')} {bar()})")
    check(text("en-ideal-v") == "idéal 1:51.210" and text("en-ideal-p") == " · pole +0,33" and "is-red" in cls("en-ideal-p"), f"tour idéal et écart à la pole ({text('en-ideal-v')}{text('en-ideal-p')})")
    check(not overflow() and not small_labels(), f"qualif avec delta : rien de coupé, libellés ≥ 20 px ({overflow()} {small_labels()})")
    shot("qualif-delta")
    q4["engineer"]["live"] = {"delta": 1.7, "valid": True}
    q4["engineer"]["values"].update(idealVsPole=-0.12)
    render(q4, "qualifying")
    check(text("en-delta-v") == "+1,70" and "is-slow" in cls("en-delta") and bar() == ["50%", "50%"] and "is-green" in cls("en-ideal-p"),
          f"plus lent : jaune, barre pleine à droite au-delà d'1 s ({bar()})")
    q4["engineer"]["live"] = {"delta": 0.2, "valid": False}
    render(q4, "qualifying")
    check("is-off" in cls("en-delta"), "tour invalidé : delta en gris")
    q4["engineer"]["live"] = None
    render(q4, "qualifying")
    check(text("en-delta-v") == "--" and bar()[1] == "0%", "plus de référence : « -- »")
    render(frame("Race"), "race")
    check(not visible("en-delta-v") and not visible("en-ideal-v"), "page Course : pas de delta ni de tour idéal")
    check(not overflow(), f"qualif : rien de coupé ({overflow()})")
    shot("qualif")

    # ── Essais ──
    render(frame("Practice", message=("secteurs", "white", "Travaillez le secteur 2", "")), "practice")
    check(text("en-stype") == "Essais" and text("en-tank") == "carburant : 6 tours" and not overflow(), "essais : comme la qualif")
    shot("essais")

    # ── Page choisie par le serveur ; toucher le nom = page suivante ──
    ev("handleMessage({type: 'dash.page', page: 'race', manual: true})"); page.wait_for_timeout(150)
    check(text("en-stype") == "Course" and ev("document.getElementById('en-root').dataset.page") == "race", "dash.page : la page suit le serveur")
    sent = ev("""(() => { const out = [], old = window.send; window.send = m => out.push(m); document.getElementById('en-stype').click(); window.send = old; return out; })()""")
    check(sent == [{"type": "dash.page.next"}], f"toucher le nom de la page : dash.page.next ({sent})")
    check(not ev("!!document.getElementById('en-keys') || !!document.getElementById('en-map')"), "plus de bouton « Touches » ni de carte")

    # ── Autres catégories ──
    lmp2 = frame(fuel={"liters": 16.9, "ersPercent": 0, "maxCapacity": 90})
    for e in lmp2["standings"]:
        e["vehicleClass"] = "LMP2" if e["vehicleClass"] == "Hyper" else e["vehicleClass"]
    render(lmp2, "race")
    check(text("en-auto-s") == "tours d'autonomie · 16,9 L" and text("en-strat-txt") == "remettre +38 L", f"LMP2 : litres ({text('en-auto-s')} / {text('en-strat-txt')})")
    gt3 = frame()
    for e in gt3["standings"]:
        e["isPlayer"] = e["name"] == "I. Petrov"
    render(gt3, "race")
    r = rows()
    check(text("en-s-posn") == "P2" and text("en-s-total") == "/6 · +1,2 s du leader" and len(r) == 6 and "···" not in r and r[1].endswith("|MOI"),
          f"GT3, 2e de la catégorie : lignes contiguës, sans « ··· » ({text('en-s-total')} {r})")
    nostop = frame()
    nostop["engineer"]["values"].update(stops=0, pitLap=None)
    render(nostop, "race")
    check(text("en-strat-txt") == "sans arrêt" and text("en-strat-lap") == "", "sans arrêt : frise toute blanche")

    # ── Situations du bloc gauche ──
    def with_eng(**kw):
        f = frame(); f["engineer"].update(kw); return f
    render(with_eng(situation={"kind": "pit", "autonomyLaps": 0.8, "menu": "100 % · 31 tours", "need": "+42 %", "needOver": True, "tyres": "aucun changement", "pitSeconds": 41.6}), "race")
    check(ev("document.getElementById('en-left').dataset.sit") == "pit" and not visible("en-auto") and visible("en-pit-menu"), "Rentrez : remplace le bloc gauche")
    check([text("en-pit-auto"), text("en-pit-menu"), text("en-pit-need"), text("en-pit-tyres"), text("en-pit-time")] == ["0,8", "100 % · 31 tours", "+42 %", "aucun changement", "≈ 42 s"]
          and "is-amber" in cls("en-pit-need") and "is-amber" not in cls("en-pit-tyres"), "Rentrez : valeurs, besoin en orange")
    check(not overflow(), f"Rentrez : rien de coupé ({overflow()})")
    shot("course-rentrez")
    render(with_eng(situation={"kind": "pit", "autonomyLaps": 0.8, "menu": "100 % · 31 tours", "need": "+42 %", "needOver": False, "tyres": "aucun changement",
                               "tyresOver": True, "pitSeconds": 41.6}), "race")
    check("is-amber" in cls("en-pit-tyres") and "is-amber" not in cls("en-pit-need"), "Rentrez : pneus usés non changés en orange (phase 3)")
    render(with_eng(situation={"kind": "pit", "autonomyLaps": 0.8, "menu": None, "need": None, "needOver": False, "tyres": None, "pitSeconds": None}), "race")
    check([text("en-pit-menu"), text("en-pit-need"), text("en-pit-tyres"), text("en-pit-time")] == ["--"] * 4, "Rentrez sans menu des stands : « -- »")
    render(with_eng(situation={"kind": "damage", "parts": {"aero": "hit", "FR": "bad", "RR": "hit"}, "items": [["Carrosserie (aéro)", "40 %"], ["Pneu AVD", "crevé"], ["Suspension ARD", "44 %"]],
                               "repairSeconds": 80.2, "repair": "oui"}), "race")
    dl = ev("[...document.querySelectorAll('#en-dlist > div')].filter(d => d.getClientRects().length).map(d => d.textContent)")
    check(dl == ["Carrosserie (aéro)40 %", "Pneu AVDcrevé", "Suspension ARD44 %", "Réparation≈ 80 s", "Au standréparer : oui"]
          and cls("en-dp-FR") == "en-part is-bad" and cls("en-dp-aero") == "en-part is-hit" and cls("en-dp-FL") == "en-part", f"Dégâts : plan et liste ({dl})")
    check(not overflow(), f"Dégâts : rien de coupé ({overflow()})")
    shot("course-degats")
    rain = with_eng(situation={"kind": "rain", "minutes": 3, "nodes": [10, 50, 90, 30, 0], "title": "Pluie dans 3 min"})
    rain["weather"].update(trackWetness=5, sessionMinutes=60); rain["session"]["timeLeftSeconds"] = 45 * 60 + 180
    rain["tires"]["fl"]["compound"] = "Medium"
    render(rain, "race")
    fc = ev("[...document.querySelectorAll('#en-forecast > div')].map(d => d.children[0].textContent + '/' + d.children[2].textContent + (d.children[1].classList.contains('is-rain') ? '*' : ''))")
    check(text("en-rain-t") == "PLUIE DANS 3 MIN" and fc == ["10 %/passé", "50 %/+3 min*", "90 %/+18 min*", "30 %/+33 min*", "0 %/arrivée"]
          and text("en-rain-track") == "5 %" and text("en-rain-tyres") == "Medium", f"Pluie : prévision ({text('en-rain-t')} {fc})")
    check(not overflow(), f"Pluie : rien de coupé ({overflow()})")
    shot("course-pluie")
    # ── Phase 5 : bilan de relais ──
    render(with_eng(situation={"kind": "stint", "stint": 2, "laps": 18, "average": 112.43, "best": 111.7, "perLap": 3.12, "unit": "L", "vsPrevious": -0.4}), "race")
    check(ev("document.getElementById('en-left').dataset.sit") == "stint" and visible("en-st-title") and not visible("en-auto"), "bilan : remplace le bloc gauche")
    check([text("en-st-title"), text("en-st-laps"), text("en-st-avg"), text("en-st-best"), text("en-st-use"), text("en-st-vs")]
          == ["RELAIS 2 TERMINÉ", "18", "1:52.430", "1:51.700", "3,12 L", "−0,40 s par tour contre le relais 1"] and "is-green" in cls("en-st-vs"),
          f"bilan : valeurs ({[text(x) for x in ('en-st-title', 'en-st-laps', 'en-st-avg', 'en-st-best', 'en-st-use', 'en-st-vs')]})")
    check(not overflow() and not small_labels(), f"bilan : rien de coupé ({overflow()} {small_labels()})")
    shot("course-bilan")
    # ── Phase 6 : procédure de départ ──
    start = {"kind": "start", "phase": "formation", "position": 5, "total": 18, "tyres": 60.0, "tyresCold": True, "brakes": 180.0, "brakesCold": True,
             "pitLane": False, "lights": None, "redLights": None}
    render(with_eng(situation=start), "race")
    check(ev("document.getElementById('en-left').dataset.sit") == "start" and text("en-sd-title") == "TOUR DE FORMATION"
          and [text("en-sd-pos"), text("en-sd-tyres"), text("en-sd-brakes")] == ["P5 / 18", "60 °C", "180 °C"]
          and "is-amber" in cls("en-sd-tyres") and "is-amber" in cls("en-sd-brakes") and not visible("en-sd-lights") and text("en-sd-note") == "",
          f"tour de formation ({[text(x) for x in ('en-sd-title', 'en-sd-pos', 'en-sd-tyres', 'en-sd-brakes', 'en-sd-note')]})")
    check(not overflow() and not small_labels(), f"départ : rien de coupé ({overflow()} {small_labels()})")
    shot("course-formation")
    render(with_eng(situation=dict(start, position=None, total=None, tyresCold=False, tyres=82.0, pitLane=True)), "race")
    check(text("en-sd-pos") == "--" and "is-amber" not in cls("en-sd-tyres") and text("en-sd-note") == "Limiteur dans la voie des stands", "sans position ; dans les stands")
    render(with_eng(situation=dict(start, phase="lights", lights=3, redLights=5)), "race")
    on = ev("Array.from(document.getElementById('en-sd-lights').children).map(e => e.classList.contains('is-on'))")
    check(text("en-sd-title") == "DÉPART" and visible("en-sd-lights") and on == [True, True, True, False, False], f"feux : 3 sur 5 ({on})")
    shot("course-feux")
    # ── Phase 6 : bilan de la dernière séance sur l'écran d'attente ──
    summary = {"session": "race", "track": "Silverstone", "car": "Voiture", "laps": 23, "best": 111.7, "average": 112.43, "position": 9,
               "classPosition": 5, "className": "Hypercar", "stops": 2, "perLap": 3.1, "unit": "L", "trackLimitPoints": 1.5, "date": "2026-12-11T21:00:00"}
    ev("window.State = window.State || {}")
    ev(f"Endurance.onServerMessage({{type: 'race.state', state: 'standby', age: 5, summary: {json.dumps(summary)}}})")
    check(visible("en-wait-last") and text("en-wait-last") == "Course · Silverstone — 23 tours · meilleur 1:51.700 · moyenne 1:52.430 · P5 en Hypercar · 2 arrêts",
          f"attente : bilan de la dernière séance ({text('en-wait-last')})")
    box = ev("(() => { const r = document.getElementById('en-wait-last-row').getBoundingClientRect(); return [r.left, r.right]; })()")
    check(box[0] >= 0 and box[1] <= 1920, f"attente : le bilan tient dans l'écran ({box})")
    shot("attente-bilan")
    ev("Endurance.onServerMessage({type: 'race.state', state: 'standby', age: 5, summary: null})")
    check(not visible("en-wait-last"), "sans bilan : ligne cachée")
    ev("Endurance.onServerMessage({type: 'race.state', state: 'live', age: 0})")
    render(with_eng(situation={"kind": "stint", "stint": 1, "laps": 9, "average": 112.0, "best": 111.0, "perLap": 2.4, "unit": "%", "vsPrevious": None}), "race")
    check(text("en-st-use") == "2,4 %" and text("en-st-vs") == "" and "is-green" not in cls("en-st-vs"), "premier relais : pas de comparaison ; VE en %")
    render(with_eng(situation={"kind": "stint", "stint": 3, "laps": 9, "average": 112.0, "best": 111.0, "perLap": None, "unit": "L", "vsPrevious": 0.25}), "race")
    check(text("en-st-use") == "--" and "is-amber" in cls("en-st-vs") and text("en-st-vs").startswith("+0,25"), "plus lent que le relais précédent : orange")
    render(with_eng(situation=None), "race")
    check(ev("document.getElementById('en-left').dataset.sit") == "" and visible("en-auto"), "plus de situation : le bloc normal revient")
    q2 = frame("Qualifying"); q2["engineer"]["situation"] = {"kind": "damage", "parts": {}, "items": [["Pneu AVG", "crevé"]], "repairSeconds": None, "repair": None}
    render(q2, "qualifying")
    check(visible("en-dmg-time") and text("en-dmg-time") == "--" and text("en-dmg-rep") == "--" and not visible("en-best"), "Dégâts en qualif ; réparation inconnue : « -- »")

    # ── Bandeaux ──
    for kind, txt, sub in (("yellow", "DRAPEAU JAUNE", "ne doublez pas"), ("blue", "DRAPEAU BLEU", "laissez passer"), ("limiter", "LIMITEUR OUBLIÉ", ""), ("penalty", "DRIVE-THROUGH À PURGER", "")):
        label = txt.capitalize() + (" · " + sub if sub else "")
        render(with_eng(banner={"kind": kind, "text": label}), "race")
        check(visible("en-alert") and not visible("en-eng") and text("en-alert-t") == txt and text("en-alert-s") == sub
              and ev("document.getElementById('en-root').dataset.alert") == kind
              and ev("getComputedStyle(document.getElementById('en-frame')).display") == "block", f"bandeau {kind} : à la place du message, cadre autour de l'écran")
        check(not overflow(), f"bandeau {kind} : rien de coupé ({overflow()})")
        if kind == "yellow":
            shot("course-jaune")
        if kind == "limiter":
            anim = ev("""document.getAnimations().filter(a => a.effect && a.effect.target && a.effect.target.closest('#en-root') && !a.effect.target.closest('.en-wait'))
                      .map(a => a.effect.getKeyframes().map(k => Object.keys(k).filter(x => !['offset', 'easing', 'composite', 'computedOffset'].includes(x)).join(',')).join(';'))""")
            check(anim and all(set(a.split(';')) <= {"opacity"} for a in anim), f"animation limitée à l'opacité ({anim})")
    render(with_eng(banner=None), "race")
    check(not visible("en-alert") and visible("en-eng") and ev("!document.getElementById('en-root').hasAttribute('data-alert')"), "bandeau terminé : le message revient")

    # ── Données absentes ──
    render({})
    check(text("en-s-posn") == "--" and text("en-auto") == "--" and text("en-s-tl") == "--:--" and rows() == []
          and ev("document.getElementById('en-eng').dataset.level") == "none" and text("en-strat-txt") == "--", "sans données : « -- », aucun conseil")
    check(not overflow(), f"vide : rien ne dépasse ({overflow()})")
    browser.close()

check(not errors, f"aucune erreur JS ({errors})")
finish()
