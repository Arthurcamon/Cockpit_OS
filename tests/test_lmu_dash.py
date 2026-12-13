"""Dash « Le Mans Ultimate » de la Samsung : une page, deux emplacements à widgets (les sept widgets),
situations du bloc gauche (Rentrez, Dégâts, Pluie, départ, relais) et bandeaux (drapeaux, limiteur, pénalité).
Specs : docs/ipad/SPEC-widgets-samsung.md, SPEC-dash-simplifie-LMU.md § 4. Trames factices (Endurance.paint) : aucun jeu requis.
Captures dans tests/.output/lmu-*.png.
"""
import json
import math

from playwright.sync_api import sync_playwright

from _common import BASE, OUT, TOKEN, check, finish

NAMES = ["L. Bianchi", "S. Nakamura", "M. Keller", "J. Dupont", "R. da Silva", "N. Haddad", "T. Okafor", "E. Lindqvist", "P. Martin", "J. Moreau",
         "P. Almeida", "A. Rossi", "K. Tanaka", "B. Novak", "C. Weber", "D. Laurent", "F. Gomez", "G. Smith", "H. Larsen", "I. Petrov",
         "L. Moretti", "O. Brown", "Q. Zhang", "V. Kowalski"]
ME = 8
STANDINGS = [{"position": i + 1, "name": NAMES[i], "isPlayer": i == ME, "vehicleClass": "Hyper" if i < 18 else "GT3", "vehicleNumber": str(i + 2),
              "bestLapTime": 110.884 + i * 0.1, "lastLapTime": 112.104 + (i - ME) * 0.2, "lapsCompleted": 11 if i < 18 else 10,
              "gapLeader": i * 4.2, "gapNext": None if i == 0 else 1.2, "lapsBehindLeader": None if i < 18 else 1, "inPits": i == 10} for i in range(24)]
VALUES = {"plan": [{"lap": 18, "ve": 46, "liters": 27.0, "last": True}], "finishLap": 33, "fuelPerLap": 2.64, "vePerLap": 2.9, "paceSeconds": 112.5, "paceEstimated": False, "regularitySeconds": 0.34, "trendSecondsPerLap": 0.12,
          "lapsRemaining": 20.5, "autonomyLaps": 6.4, "limiter": "carburant", "pitLap": 18, "stops": 1, "refuelLiters": 38.0, "refuelVePercent": 42, "refuelVeTarget": 46,
          "wearPerLap": 0.9, "tyresAtFinish": 58.0, "tyresAdvice": "garder", "trackLimitPoints": 0.0, "trackLimitAllowed": 5.0, "lapInvalid": False}


def frame(kind="Race", message=("arret", "white", "Rentrez dans 6 tours, à la fin du tour 18", "Carburant limitant. À remettre : 38 L. 1 arrêt."), **extra):
    engineer = {"session": {"Race": "race", "Practice": "practice", "Qualifying": "qualifying"}[kind], "values": dict(VALUES),
                "stintLaps": [[5 + i, t] for i, t in enumerate([112.4, 112.1, 112.0, 112.2, 112.5, 112.7, 112.9, 113.1])],
                "lastSectors": [28.45, 52.39, 30.895], "bestSectors": [28.412, 52.077, 30.913],
                "sectors": [{"gap": -0.214, "cls": "violet"}, {"gap": -0.043, "cls": "green"}, {"gap": None, "cls": None}],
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


# Carte : un circuit rond, départ à droite, parcouru vers le bas puis vers la gauche (z croissant = vers le bas de l'écran)
TRACK = [[round(500 * math.cos(2 * math.pi * i / 400), 2), round(500 * math.sin(2 * math.pi * i / 400), 2)] for i in range(400)]


def track_map(mine=0.25, names=None, **extra):
    pcts = [mine if i == ME else (i * 0.04 + 0.01) % 1 for i in range(24)]
    f = frame(**extra)
    f["trackMap"] = {"playerPct": mine, "playerX": 0, "playerZ": 500, "oppPct": json.dumps(pcts),
                     "oppClass": json.dumps([e["vehicleClass"] for e in STANDINGS]), "oppName": json.dumps(names or NAMES)}
    f["session"]["trackName"] = "Circuit d'essai"
    return f


errors = []
with sync_playwright() as p:
    browser = p.chromium.launch(channel="msedge", headless=True)
    page = browser.new_page(viewport={"width": 1920, "height": 1200})
    page.on("pageerror", lambda e: errors.append("pageerror: " + str(e)))
    page.on("console", lambda m: m.type == "warning" and "[Endurance]" in m.text and errors.append(m.text))
    page.route("**/shortcuts/**", lambda r: r.fulfill(status=200, body="{}"))
    asked, ready = [], [False]                                    # tracé : « en cours d'enregistrement » puis prêt

    def track_api(route):
        asked.append(route.request.url)
        body = {"status": "ready", "points": TRACK} if ready[0] else {"status": "recording", "progress": 0.4, "points": []}
        route.fulfill(status=200, content_type="application/json", body=json.dumps(body))
    page.route("**/api/track-map*", track_api)
    page.goto(f"{BASE}/?token={TOKEN}")
    page.wait_for_selector('.tab-nav__btn[data-tab=automobile]', timeout=15000)
    page.click('.tab-nav__btn[data-tab=automobile]')
    page.click('#tab-automobile [data-launch="endurance"]')
    page.wait_for_selector("#en-root", state="visible")
    ev = page.evaluate
    ev("handleMessage({type: 'race.state', state: 'live', age: 0, event: null, forced: null, auto_switch: true, switch: false})")

    def render(f):
        ev("(f) => Endurance.paint(f)", f); page.wait_for_timeout(150)

    def widgets(left="chrono", right="classement", active=None, quick=(None, None)):
        side = lambda shown, q: {"active": active or ["classement", "chrono", "energie", "carte", "duel", "meteo", "voiture"], "start": shown, "quick": q, "shown": shown}
        msg = {"type": "widgets.state", "available": ["classement", "chrono", "energie", "carte", "duel", "meteo", "voiture"], "sides": {"left": side(left, quick[0]), "right": side(right, quick[1])}}
        ev("(m) => handleMessage(m)", msg); page.wait_for_timeout(150)

    def shown():
        return ev("""['left', 'right'].map(s => { const w = [...document.querySelectorAll('#en-host-' + s + ' > .en-w')]; return w.length === 1 ? w[0].dataset.w : w.length + ' panneaux'; })""")

    def dots(side):
        return ev("(s) => [...document.querySelectorAll('#en-dots-' + s + ' i')].map(i => i.className ? 1 : 0)", side)

    def sent_by(script, arg=None):
        ev("() => { window._out = []; window._old = window.send; window.send = m => window._out.push(m); }")
        script()
        out = ev("() => { window.send = window._old; return window._out; }")
        return [m for m in out if str(m.get("type", "")).startswith("widgets")]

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

    # ── Une page : Chrono à gauche, Classement à droite (course, Hypercar, VE) ──
    widgets()
    render(frame())
    check([text("en-stype"), text("en-s-tl"), text("en-s-lapn") + text("en-s-laps"), text("en-s-lapl")] == ["Course", "0:38:12", "12/33", "tour"],
          f"course : en-tête ({text('en-stype')}, {text('en-s-tl')}, {text('en-s-lapn')}{text('en-s-laps')})")
    check(ev("document.getElementById('en-stype').tagName") != "BUTTON", "le nom de la séance n'est plus un bouton")
    check(shown() == ["chrono", "classement"] and dots("left") == [0, 1, 0, 0, 0, 0, 0] and dots("right") == [1, 0, 0, 0, 0, 0, 0], f"deux emplacements et leurs points ({shown()} {dots('left')} {dots('right')})")
    check(text("en-eng-title") == "Rentrez dans 6 tours, à la fin du tour 18" and not visible("en-alert"), "message de l'ingénieur : titre seul, sans bandeau")
    check(text("en-s-posn") == "P9" and text("en-s-total") == "/18 · +33,6 s du leader", f"position dans la catégorie ({text('en-s-posn')} {text('en-s-total')})")
    r = rows()
    check(r == ["1|L. Bianchi|—|+1,6(r)", "···", "7|T. Okafor|+1,2|+0,4(r)", "8|E. Lindqvist|+1,2|+0,2(r)", "9|P. Martin|+1,2|1:52.1|MOI",
                "10|J. Moreau|+1,2|−0,2(v)", "11|P. Almeida|+1,2|STAND"], f"classement de la catégorie : le 1er, ···, vous ±2 ({r})")

    # ── Chrono : meilleur, dernier, idéal, delta, secteurs, vos tours ──
    check(text("en-best") == "1:51.684" and "is-violet" in cls("en-best") and text("en-last") == "1:52.104", f"meilleur et dernier tour ({text('en-best')} / {text('en-last')})")
    check("pole" not in ev("document.querySelector('.en-w[data-w=chrono]').textContent") and not ev("!!document.getElementById('en-tank')"), "plus d'écart à la pole ni de jauge carburant")
    secs = [text(f"en-sec{i}-v") + ":" + cls(f"en-sec{i}") for i in (1, 2, 3)]
    check(secs == ["−0,214:en-sec is-violet", "−0,043:en-sec is-fast", "--:en-sec"], f"secteurs du tour en cours : violet, vert, gris ({secs})")
    said = ev("document.querySelector('.en-w[data-w=chrono]').textContent")
    check("contre votre" not in said and "Tour en cours" not in said and "violet =" not in said, "plus de légende de couleur ni de phrases explicatives")
    boxes = ev("[1,2,3].map(i => { const r = document.getElementById('en-sec' + i).getBoundingClientRect(); return [Math.round(r.width), Math.round(r.height)]; })")
    check(max(b[0] for b in boxes) - min(b[0] for b in boxes) <= 1 and boxes[0][1] >= 140, f"trois cases égales et hautes ({boxes})")

    def cols():
        return ev("""[...document.querySelectorAll('#en-pace > div')].map(c => [c.className, c.querySelector('b').textContent,
            Math.round(c.querySelector('i').getBoundingClientRect().height), c.querySelector('small').textContent])""")

    c = cols()
    check([x[3] for x in c] == ["T8", "T9", "T10", "T11", "T12"] and [x[1] for x in c] == ["+0,516", "+0,816", "+1,016", "+1,216", "+1,416"] and c[-1][0] == "last",
          f"cinq derniers tours : temps perdu sur votre meilleur, dernier en blanc ({c})")
    check(all(a[2] < b[2] for a, b in zip(c, c[1:])), f"plus on perd, plus la colonne est haute ({[x[2] for x in c]})")
    rec = frame(); rec["engineer"]["stintLaps"] = [[3, 112.4], [4, 111.684]]
    rec["engineer"]["sectors"] = [{"gap": 1.2, "cls": "yellow"}, {"gap": None, "cls": "green"}, {"gap": 0.3, "cls": "off"}]
    render(rec)
    c = cols()
    check(len(c) == 2 and c[1][1] == "record" and c[1][0] == "best last", f"le meilleur tour est marqué « record » ({c})")
    secs = [text(f"en-sec{i}-v") + ":" + cls(f"en-sec{i}") for i in (1, 2, 3)]
    check(secs == ["+1,200:en-sec is-slow", "--:en-sec is-fast", "+0,300:en-sec is-off"], f"jaune, sans référence, tour annulé ({secs})")
    render(frame())
    check(text("en-delta-v") == "--" and text("en-ideal") == "--", "sans référence ni secteurs : « -- »")
    q4 = frame()
    q4["engineer"]["live"] = {"delta": -0.31, "valid": True}
    q4["engineer"]["values"].update(idealLap=111.21, idealVsPole=0.326)
    render(q4)
    bar = lambda: ev("(() => { const e = document.getElementById('en-delta-i'); return [e.style.left, e.style.width]; })()")
    check(text("en-delta-v") == "−0,31" and "is-fast" in cls("en-delta") and bar() == ["34.5%", "15.5%"], f"plus rapide : vert, barre vers la gauche ({text('en-delta-v')} {cls('en-delta')} {bar()})")
    check(text("en-ideal") == "1:51.210", f"tour idéal ({text('en-ideal')})")
    check(not overflow(), f"course : rien de coupé ({overflow()})")
    check(not small_labels(), f"libellés de 20 px au moins ({small_labels()})")
    shot("chrono-classement")
    q4["engineer"]["live"] = {"delta": 1.7, "valid": True}
    render(q4)
    check(text("en-delta-v") == "+1,70" and "is-slow" in cls("en-delta") and bar() == ["50%", "50%"], f"plus lent : jaune, barre pleine à droite au-delà d'1 s ({bar()})")
    q4["engineer"]["live"] = {"delta": 0.2, "valid": False}
    render(q4)
    check("is-off" in cls("en-delta"), "tour invalidé : delta en gris")
    q4["engineer"]["live"] = None
    render(q4)
    check(text("en-delta-v") == "--" and bar()[1] == "0%", "plus de référence : « -- »")
    render(dict(frame(), engineer=dict(frame()["engineer"], stintLaps=[], sectors=None)))
    check(text("en-pace") == "pas encore de tour chronométré" and [cls(f"en-sec{i}") for i in (1, 2, 3)] == ["en-sec"] * 3, "sans tour : cases grises, pas de colonnes")

    # ── Qualification et essais : la même page, classement au meilleur tour ──
    render(frame("Qualifying", message=("qualif", "green", "Carburant suffisant", "")))
    check([text("en-stype"), text("en-s-tl"), text("en-s-lapn") + text("en-s-laps"), text("en-s-lapl")] == ["Qualif", "0:38:12", "11", "tours"] and shown() == ["chrono", "classement"], "qualif : en-tête, mêmes widgets")
    r = rows()
    check(text("en-std-h1") == "Meilleur tour" and text("en-std-h2") == "Face à vous" and text("en-s-total") == "/18"
          and r[0] == "1|L. Bianchi|1:50.884(violet)|+0,800(r)" and r[4] == "9|P. Martin|1:51.684||MOI" and r[5] == "10|J. Moreau|1:51.784|−0,100(v)",
          f"classement au meilleur tour ({r})")
    check(not visible("en-std-note"), "qualif : pas de légende rouge / vert")
    render(frame("Practice", message=("secteurs", "white", "Travaillez le secteur 2", "")))
    check(text("en-stype") == "Essais" and not overflow(), "essais")

    # ── Couche multilink : sur l'iPad seulement (2026-12-13) ──
    render(frame(wheel={"layer": 3, "layerName": "LAYER 3", "layerColor": "#FF7800"}))
    check("LAYER 3" not in ev("document.getElementById('en-root').textContent"), "la couche n'est pas sur la Samsung")

    # ── Énergie ──
    widgets("energie", "classement")
    render(frame())
    check(shown() == ["energie", "classement"] and dots("left") == [0, 0, 1, 0, 0, 0, 0], f"le panneau suit widgets.state ({shown()})")
    def nrg():
        return [text(x) for x in ("en-nrg-in", "en-nrg-when", "en-nrg-finl", "en-nrg-fin")]

    def strat():
        return ev("""(() => { const q = s => [...document.querySelectorAll(s)];
            return { cuts: q('#en-nrg-cuts span').map(e => e.textContent), fills: q('#en-nrg-fills span').map(e => e.textContent),
                     bar: q('#en-nrg-bar i').map(e => Math.round(e.getBoundingClientRect().width)),
                     title: document.getElementById('en-nrg-strat').textContent, end: document.getElementById('en-nrg-end').textContent }; })()""")

    got = [text(x) for x in ("en-nrg-laps", "en-nrg-unit", "en-nrg-ve", "en-nrg-l", "en-nrg-uve", "en-nrg-ul")]
    check(got == ["6,4", "tours · 12 min", "41", "16,9", "2,9", "2,64"], f"énergie avec VE ({got})")
    check(nrg() == ["Prochain arrêt, dans 6 tours", "Fin du tour 18", "remplir à", "46 %"] and "is-amber" in cls("en-nrg-finc"), f"prochain arrêt ({nrg()})")
    check(not ev("!!document.querySelector('.en-gauge')"), "la jauge horizontale est retirée")
    check(not visible("en-nrg-ecoc"), "sans objectif d'économie : bloc masqué")
    eco = frame(); eco["engineer"]["values"].update(saveTarget=0.2, saveUnit="%", saveRate=2.753)
    render(eco)
    check(visible("en-nrg-ecoc") and text("en-nrg-eco") == "2,75" and text("en-nrg-eco-u") == "% de VE par tour à viser (−0,2)",
          f"objectif d'économie ({text('en-nrg-eco')} {text('en-nrg-eco-u')})")

    def planned(plan, session="race", finish=58, **extra):
        f = frame(**extra)
        f["engineer"] = dict(f["engineer"], session=session,
                             values=dict(f["engineer"]["values"], plan=plan, finishLap=finish, saveTarget=0.2, saveUnit="%", saveRate=2.753))
        render(f)

    stop = lambda lap, ve, liters=None, last=False: {"lap": lap, "ve": ve, "liters": liters, "last": last}
    planned([stop(18, 46, 27.0, True)], finish=25)
    a = strat()
    check(a["title"] == "Stratégie : 1 arrêt" and a["cuts"] == ["Tour 18"] and a["fills"] == ["46 %"] and len(a["bar"]) == 2 and a["end"] == "arrivée : tour 25",
          f"un arrêt : deux relais ({a})")
    check(nrg()[3] == "46 %" and not overflow(), f"un seul arrêt ({nrg()} {overflow()})")
    for session in ("race", "practice", "qualifying"):
        planned([stop(18, 100, 57.0), stop(33, 100, 60.0), stop(48, 66, 40.0, True)], session)
        a = strat()
        check(a["title"] == "Stratégie : 3 arrêts" and a["cuts"] == ["Tour 18", "Tour 33", "Tour 48"] and a["fills"] == ["100 %", "100 %", "66 %"]
              and a["end"] == "arrivée : tour 58" and len(a["bar"]) == 4 and a["bar"][1] > a["bar"][3] > a["bar"][0]
              and "is-amber" in cls("en-nrg-finc") and not overflow() and not small_labels(), f"{session} : trois arrêts ({a} {overflow()} {small_labels()})")
    foot = ev("(() => { const c = document.getElementById('en-nrg-ecoc').getBoundingClientRect(), w = document.querySelector('.en-w[data-w=energie]').getBoundingClientRect(); return Math.round(w.bottom - c.bottom); })()")
    check(abs(foot) <= 2, f"le widget occupe toute la hauteur ({foot} px sous le dernier bloc)")
    shot("energie-plan")
    planned([stop(18 + 19 * i, 100, 57.0) for i in range(21)] + [stop(417, 68, 40.0, True)], "practice", finish=430)
    a = strat()
    check(a["title"] == "Stratégie : 22 arrêts" and a["cuts"] == ["Tour 18", "Tour 37", "Tour 56"] and len(a["bar"]) == 4
          and a["end"] == "puis 19 autres arrêts · arrivée : tour 430" and not overflow(), f"séance très longue : les trois prochains ({a} {overflow()})")
    planned([stop(12, 100, 57.0), stop(27, 100, 40.0, True)], finish=28)
    a = strat()
    check(nrg()[0] == "Prochain arrêt, ce tour-ci" and not overflow(), f"arrêt à ce tour, dernier relais court ({nrg()} {a} {overflow()})")
    planned([stop(18, None, 57.0), stop(37, None, 40.0, True)], fuel={"liters": 16.9, "ersPercent": 0, "maxCapacity": 90})
    check(nrg()[2:] == ["remettre", "+57 L"] and strat()["fills"] == ["+57 L", "+40 L"] and not visible("en-nrg-ve") and not visible("en-nrg-uve"),
          f"sans énergie virtuelle : litres ({nrg()} {strat()['fills']})")
    planned([])
    a = strat()
    check(not visible("en-nrg-finc") and a["title"] == "Stratégie : sans arrêt" and a["cuts"] == [] and len(a["bar"]) == 1 and not overflow(), f"sans arrêt ({a})")
    planned(None)
    a = strat()
    check(not visible("en-nrg-finc") and a["title"] == "Stratégie : en cours de mesure" and a["bar"] == [] and a["end"] == "", f"pas encore de mesure ({a})")
    render(frame())
    shot("energie")

    # ── Toucher, maintenir ──
    widgets("chrono", "classement", quick=("energie", "chrono"))
    render(frame())
    box = lambda s: ev("(s) => { const r = document.getElementById('en-' + s).getBoundingClientRect(); return [r.left + r.width / 2, r.top + r.height / 2]; }", s)

    def tap(s, ms):
        x, y = box(s); page.mouse.move(x, y); page.mouse.down(); page.wait_for_timeout(ms); page.mouse.up(); page.wait_for_timeout(150)

    check(sent_by(lambda: tap("left", 60)) == [{"type": "widgets.next", "side": "left"}], "toucher à gauche : widgets.next gauche")
    check(sent_by(lambda: tap("right", 60)) == [{"type": "widgets.next", "side": "right"}], "toucher à droite : widgets.next droite")
    x, y = box("left"); page.mouse.move(x, y); page.mouse.down(); page.wait_for_timeout(750)
    during = shown()
    page.mouse.up(); page.wait_for_timeout(150)
    check(during == ["energie", "classement"] and shown() == ["chrono", "classement"], f"maintenir : coup d'œil, puis retour ({during} → {shown()})")
    check(sent_by(lambda: tap("left", 750)) == [], "maintenir n'envoie pas widgets.next")
    x, y = box("right"); page.mouse.move(x, y); page.mouse.down(); page.wait_for_timeout(750)
    during = shown()
    page.mouse.up(); page.wait_for_timeout(150)
    check(during == ["chrono", "classement"], f"coup d'œil déjà affiché de l'autre côté : rien ({during})")
    widgets("chrono", "classement", active=["chrono"])
    check(dots("left") == [] and dots("right") == [], "un seul widget actif : pas de points")

    # ── Les six couples gauche / droite : rien de coupé ──
    bad = []
    for left in ("classement", "chrono", "energie", "carte", "duel", "meteo", "voiture"):
        for right in ("classement", "chrono", "energie", "carte", "duel", "meteo", "voiture"):
            if left != right:
                widgets(left, right); render(eco)
                if shown() != [left, right] or overflow():
                    bad.append((left, right, shown(), overflow()))
    check(not bad, f"tous les couples tiennent à l'écran ({bad[:2]})")
    widgets()
    check(not ev("!!document.getElementById('en-keys')"), "plus de bouton « Touches »")

    # ── Carte du circuit ──
    def cars():
        return ev("""[...document.querySelectorAll('#en-map-cars > g')].filter(g => g.getAttribute('display') !== 'none').map(g => { const c = g.querySelector('circle'), r = c.getBoundingClientRect();
            return {n: g.querySelector('text').textContent, fill: c.getAttribute('fill'), me: g.getAttribute('class') === 'is-me', x: r.left + r.width / 2, y: r.top + r.height / 2}; })""")

    widgets("carte", "classement")
    render(track_map()); page.wait_for_timeout(200)
    check(shown()[0] == "carte" and visible("en-map-wait") and text("en-map-wait") == "Tracé en cours d'enregistrement, faites un tour" and not cars(),
          f"circuit pas encore enregistré ({text('en-map-wait')})")
    render(track_map()); page.wait_for_timeout(150)
    mine = lambda: [u for u in asked if "track=Circuit" in u]
    check(len(mine()) == 1 and "token=" in mine()[0], f"une seule demande tant que la précédente est récente ({len(mine())})")
    ready[0] = True
    page.wait_for_timeout(5200)
    render(track_map()); page.wait_for_timeout(300); render(track_map())
    check(len(mine()) == 2 and not visible("en-map-wait") and len(cars()) == 23, f"tracé prêt : 23 voitures, celle aux stands masquée ({len(mine())} {len(cars())})")
    got = cars()
    me = [c for c in got if c["me"]]
    check(len(me) == 1 and me[0]["n"] == "9" and me[0]["fill"] == "#f4f4f2" and got[-1]["me"], f"vous : blanc, 9e de la catégorie, au-dessus des autres ({me})")
    check(sorted(int(c["n"]) for c in got if c["fill"] == "#3d8bff") == [1, 2, 3, 4, 5, 6] and len([c for c in got if c["fill"] == "#ed2630"]) == 16,
          "toutes numérotées par catégorie : Hypercar en rouge, GT3 en bleu")
    frame_box = ev("(() => { const r = document.getElementById('en-map-svg').getBoundingClientRect(); return [r.left, r.right, r.top, r.bottom]; })()")
    mid = ((frame_box[0] + frame_box[1]) / 2, (frame_box[2] + frame_box[3]) / 2)
    check(abs(me[0]["x"] - mid[0]) < 3 and me[0]["y"] > mid[1] + 200, f"à un quart de tour : en bas (pas de circuit en miroir) ({me[0]['x']:.0f}, {me[0]['y']:.0f})")
    check(all(frame_box[0] <= c["x"] <= frame_box[1] and frame_box[2] <= c["y"] <= frame_box[3] for c in got), "toutes les voitures dans la carte")
    render(track_map(mine=0.75))
    moved = [c for c in cars() if c["me"]][0]
    check(moved["y"] < mid[1] - 200, f"la voiture avance sur le tracé ({moved['y']:.0f})")
    check(not overflow() and not small_labels(), f"carte : rien de coupé ({overflow()} {small_labels()})")
    shot("carte-classement")
    pitted = track_map()
    pitted["standings"][ME]["inPits"] = True
    render(pitted)
    check([c["n"] for c in cars() if c["me"]] == ["9"], "vous restez affiché aux stands")
    render(track_map(names=["?"] * 24))
    me = [c for c in cars() if c["me"]]
    check(len(me) == 1 and me[0]["y"] > mid[1] + 200, f"noms inconnus : vous êtes placé par votre propre position ({me})")
    render({})
    check(not cars(), "sans données : aucune voiture")
    widgets()

    # ── Devant / derrière ──
    def duel(**kw):
        f = frame()
        f["engineer"]["duel"] = dict({"mode": "gap", "pos": 9,
                                      "ahead": {"pos": 8, "name": "E. Lindqvist", "inPits": False, "gap": 1.427, "laps": 0, "closing": 0.313},
                                      "behind": {"pos": 10, "name": "J. Moreau", "inPits": False, "gap": 0.8, "laps": 0, "closing": 0.2}}, **kw)
        return f

    def two():
        return [[text("en-du-" + s + "-" + k) for k in ("t", "v", "u", "s")] + [cls("en-du-" + s + "-s")] for s in ("a", "b")]

    widgets("duel", "classement")
    render(duel())
    check(shown()[0] == "duel" and two() == [["Devant · P8 E. Lindqvist", "1,427", "s", "vous reprenez 0,313 s par tour", "en-du-s is-green"],
                                            ["Derrière · P10 J. Moreau", "0,800", "s", "il reprend 0,200 s par tour", "en-du-s is-red"]], f"écarts et tendance ({two()})")
    check(not overflow() and not small_labels(), f"devant / derrière : rien de coupé ({overflow()} {small_labels()})")
    shot("duel-meteo-avant")
    render(duel(ahead={"pos": 8, "name": "E. Lindqvist", "inPits": False, "gap": 2.0, "laps": 0, "closing": -0.2},
                behind={"pos": 10, "name": "J. Moreau", "inPits": False, "gap": 3.0, "laps": 0, "closing": -0.4}))
    check([x[3] for x in two()] == ["il s'éloigne de 0,200 s par tour", "vous le distancez de 0,400 s par tour"] and "is-red" in two()[0][4] and "is-green" in two()[1][4],
          f"sens inverse ({[x[3] for x in two()]})")
    render(duel(ahead={"pos": 8, "name": "E. Lindqvist", "inPits": True, "gap": 12.0, "laps": 0, "closing": None},
                behind={"pos": 10, "name": "J. Moreau", "inPits": False, "gap": None, "laps": 1, "closing": None}))
    check([x[1:4] for x in two()] == [["12,000", "s", "au stand"], ["+1", "tour", ""]], f"au stand, un tour d'écart ({two()})")
    render(duel(ahead={"pos": 8, "name": "E. Lindqvist", "inPits": False, "gap": 1.0, "laps": 0, "closing": 0.01}, behind=None))
    check(two()[0][3] == "écart stable" and two()[1][:4] == ["Derrière", "--", "", "personne derrière vous"], f"stable ; dernier de la catégorie ({two()})")
    render(duel(pos=1, ahead=None))
    check(two()[0][:4] == ["Devant", "--", "", "vous êtes en tête de la catégorie"], f"en tête ({two()[0]})")
    render(duel(mode="best", ahead={"pos": 8, "name": "E. Lindqvist", "inPits": False, "best": 110.9, "diff": 0.784},
                behind={"pos": 10, "name": "J. Moreau", "inPits": False, "best": 112.0, "diff": -0.316}))
    check([x[1:4] for x in two()] == [["+0,784", "s", "son meilleur tour : 1:50.900"], ["−0,316", "s", "son meilleur tour : 1:52.000"]]
          and cls("en-du-a-v") == "en-v is-red" and cls("en-du-b-v") == "en-v is-green", f"essais et qualif : meilleurs tours, devant en rouge, derrière en vert ({two()})")
    check(not overflow(), f"meilleurs tours : rien de coupé ({overflow()})")
    shot("duel-essais")
    render({})
    check([x[1:4] for x in two()] == [["--", "", ""], ["--", "", ""]] and cls("en-du-a-v") == "en-v", f"sans données ({two()})")

    widgets("meteo", "duel")

    # ── Météo ──
    def sky():
        bars = ev("[...document.querySelectorAll('#en-mt-bars > div')].map(d => d.children[0].textContent + '/' + d.children[2].textContent)")
        return [text("en-mt-hero"), text("en-mt-sub")], bars, [text("en-mt-" + k) for k in ("track", "air", "wet", "hour")]

    widgets("meteo", "duel")
    w1 = frame()
    w1["weather"].update(n0Rain=5, n1Rain=10, n2Rain=35, n3Rain=70, n4Rain=60, sessionMinutes=60, rainIntensity=0, trackWetness=0)
    w1["session"].update(timeLeftSeconds=3600, timeOfDay="16:48", airTemp=24.4, trackTemp=31.2)
    w1["engineer"]["rain"] = {"seconds": 1800, "chance": 35}
    w1["engineer"]["duel"] = duel()["engineer"]["duel"]
    render(w1)
    check(sky() == (["Pluie", "dans ≈ 30 min"], ["5 %/maintenant", "10 %/+15 min", "35 %/+30 min", "70 %/+45 min", "60 %/fin"], ["31", "24", "0", "16:48"]), f"pluie annoncée ({sky()})")
    check(not overflow() and not small_labels(), f"météo : rien de coupé ({overflow()} {small_labels()})")
    shot("meteo-duel")
    w1["engineer"]["rain"] = None
    render(w1)
    check(sky()[0] == ["Sec", "pas de pluie annoncée"], f"sec ({sky()[0]})")
    w1["weather"].update(rainIntensity=0, trackWetness=60)
    render(w1)
    check(sky()[0] == ["Humide", "pas de pluie annoncée"], f"plus de pluie mais piste mouillée : pas « Sec » ({sky()[0]})")
    w1["weather"].update(rainIntensity=20, trackWetness=35)
    render(w1)
    check(sky()[0] == ["Pluie", "en cours"] and sky()[2][2] == "35", f"il pleut ({sky()[0]})")
    render({})
    check(sky() == (["--", ""], ["--/"] * 5, ["--"] * 4), f"sans données ({sky()})")

    # ── Voiture : dégâts et points de pénalité ──
    def parts():
        return {p: ev("(i) => document.getElementById(i).getAttribute('class')", "en-car-" + p).replace("en-car-part", "").strip() for p in ("body", "FL", "FR", "RL", "RR")}

    def notes():
        return ev("[...document.querySelectorAll('#en-car-list > span')].filter(e => e.getClientRects().length).map(e => e.textContent + '|' + e.className)")

    widgets("voiture", "energie")
    v1 = frame(damage={"aero": 0.35, "flatRL": True, "suspFR": 0.44, "partDetached": False})
    v1["engineer"]["values"].update(trackLimitPoints=1.5, trackLimitAllowed=5.0)
    render(v1)
    check(parts() == {"body": "is-hit", "FL": "", "FR": "is-hit", "RL": "is-bad", "RR": ""}, f"schéma : carrosserie et roues ({parts()})")
    check(notes() == ["Pneu ARG crevé|is-red", "Carrosserie (aéro) 35 %|is-amber", "Suspension AVD 44 %|is-amber"], f"liste des dégâts ({notes()})")
    check([text("en-car-pts"), text("en-car-max")] == ["1,5", "sur 5"], f"points de pénalité ({text('en-car-pts')} {text('en-car-max')})")
    check(not overflow() and not small_labels(), f"voiture : rien de coupé ({overflow()} {small_labels()})")
    shot("voiture-energie")
    render(frame(damage={"aero": 0.5, "wheelOffFL": True, "flatFL": True, "flatFR": True, "flatRL": True, "flatRR": True, "suspFL": 0.5, "suspRR": 0.2, "partDetached": True}))
    check(parts()["FL"] == "is-bad" and len(notes()) <= 6 and notes()[0].startswith("Roue AVG perdue") and not overflow(), f"tout cassé : roue perdue d'abord, rien de coupé ({notes()})")
    render(frame(damage={"aero": 0}))
    check(set(parts().values()) == {""} and notes() == ["Aucun dégât|"] and text("en-car-pts") == "0", f"voiture intacte ({notes()} {text('en-car-pts')})")
    render({})
    check(notes() == ["--|"] and [text("en-car-pts"), text("en-car-max")] == ["--", ""], "sans données")
    widgets()

    # ── Autres catégories ──
    lmp2 = frame(fuel={"liters": 16.9, "ersPercent": 0, "maxCapacity": 90})
    for e in lmp2["standings"]:
        e["vehicleClass"] = "LMP2" if e["vehicleClass"] == "Hyper" else e["vehicleClass"]
    render(lmp2)
    check(text("en-s-posn") == "P9", "LMP2 : classement de la catégorie")
    gt3 = frame()
    for e in gt3["standings"]:
        e["isPlayer"] = e["name"] == "I. Petrov"
    render(gt3)
    r = rows()
    check(text("en-s-posn") == "P2" and text("en-s-total") == "/6 · +1,2 s du leader" and len(r) == 6 and "···" not in r and r[1].endswith("|MOI"),
          f"GT3, 2e de la catégorie : lignes contiguës, sans « ··· » ({text('en-s-total')} {r})")

    # ── Classement : le leader entre deux voitures ne fait pas un « +1 tour » ──
    lapped = frame()
    for i, e in enumerate(lapped["standings"]):
        e["lapsDriven"] = 11.0 - i * 0.01 if i else 12.0
        e["lapsBehindLeader"] = None if i < ME else 1
    render(lapped)
    ecarts = [x.split("|")[2] for x in rows() if x != "···"]
    check(not any("tour" in x for x in ecarts[1:]), f"écarts entre voisins du même tour ({ecarts})")

    # ── Situations du bloc gauche ──
    def with_eng(**kw):
        f = frame(); f["engineer"].update(kw); return f
    render(with_eng(situation={"kind": "pit", "autonomyLaps": 0.8, "menu": "100 % · 31 tours", "need": "+42 %", "needOver": True, "tyres": "aucun changement", "pitSeconds": 41.6}))
    check(ev("document.getElementById('en-left').dataset.sit") == "pit" and not visible("en-best") and visible("en-pit-menu"), "Rentrez : remplace le bloc gauche")
    check([text("en-pit-auto"), text("en-pit-menu"), text("en-pit-need"), text("en-pit-tyres"), text("en-pit-time")] == ["0,8", "100 %\n31 tours", "+42 %", "aucun changement", "≈ 42 s"]
          and "is-amber" in cls("en-pit-need") and "is-amber" not in cls("en-pit-tyres"), "Rentrez : valeurs, besoin en orange")
    check(not overflow(), f"Rentrez : rien de coupé ({overflow()})")
    fill = ev("""(() => { const s = document.querySelector('.en-sit--pit'), c = [...s.querySelectorAll('.en-wcell')];
        return [Math.round(s.getBoundingClientRect().bottom - c[3].getBoundingClientRect().bottom), Math.round(c[0].getBoundingClientRect().height)]; })()""")
    check(abs(fill[0]) <= 2 and fill[1] >= 240, f"Rentrez : les quatre cases remplissent le bloc ({fill})")
    shot("course-rentrez")
    render(with_eng(situation={"kind": "pit", "autonomyLaps": 0.8, "menu": "100 % · 31 tours", "need": "+42 %", "needOver": False, "tyres": "aucun changement",
                               "tyresOver": True, "pitSeconds": 41.6}))
    check("is-amber" in cls("en-pit-tyres") and "is-amber" not in cls("en-pit-need"), "Rentrez : pneus usés non changés en orange (phase 3)")
    render(with_eng(situation={"kind": "pit", "autonomyLaps": 0.8, "menu": None, "need": None, "needOver": False, "tyres": None, "pitSeconds": None}))
    check([text("en-pit-menu"), text("en-pit-need"), text("en-pit-tyres"), text("en-pit-time")] == ["--"] * 4, "Rentrez sans menu des stands : « -- »")
    render(with_eng(situation={"kind": "damage", "parts": {"aero": "hit", "FR": "bad", "RR": "hit"}, "items": [["Carrosserie (aéro)", "40 %"], ["Pneu AVD", "crevé"], ["Suspension ARD", "44 %"]],
                               "repairSeconds": 80.2, "repair": "oui"}))
    dl = ev("[...document.querySelectorAll('#en-dlist > div')].filter(d => d.getClientRects().length).map(d => d.textContent)")
    check(dl == ["Carrosserie (aéro)40 %", "Pneu AVDcrevé", "Suspension ARD44 %", "Réparation≈ 80 s", "Au standréparer : oui"]
          and cls("en-dp-FR") == "en-part is-bad" and cls("en-dp-aero") == "en-part is-hit" and cls("en-dp-FL") == "en-part", f"Dégâts : plan et liste ({dl})")
    check(not overflow(), f"Dégâts : rien de coupé ({overflow()})")
    shot("course-degats")
    rain = with_eng(situation={"kind": "rain", "minutes": 3, "nodes": [10, 50, 90, 30, 0], "title": "Pluie dans 3 min"})
    rain["weather"].update(trackWetness=5, sessionMinutes=60); rain["session"]["timeLeftSeconds"] = 45 * 60 + 180
    rain["tires"]["fl"]["compound"] = "Medium"
    render(rain)
    fc = ev("[...document.querySelectorAll('#en-forecast > div')].map(d => d.children[0].textContent + '/' + d.children[2].textContent + (d.children[1].classList.contains('is-rain') ? '*' : ''))")
    check(text("en-rain-t") == "PLUIE DANS 3 MIN" and fc == ["10 %/passé", "50 %/+3 min*", "90 %/+18 min*", "30 %/+33 min*", "0 %/arrivée"]
          and text("en-rain-track") == "5 %" and text("en-rain-tyres") == "Medium", f"Pluie : prévision ({text('en-rain-t')} {fc})")
    check(not overflow(), f"Pluie : rien de coupé ({overflow()})")
    shot("course-pluie")
    # ── Phase 5 : bilan de relais ──
    render(with_eng(situation={"kind": "stint", "stint": 2, "laps": 18, "average": 112.43, "best": 111.7, "perLap": 3.12, "unit": "L", "vsPrevious": -0.4}))
    check(ev("document.getElementById('en-left').dataset.sit") == "stint" and visible("en-st-title") and not visible("en-best"), "bilan : remplace le bloc gauche")
    check(sent_by(lambda: tap("left", 60)) == [], "situation affichée : le toucher ne fait pas défiler")
    check([text("en-st-title"), text("en-st-laps"), text("en-st-avg"), text("en-st-best"), text("en-st-use"), text("en-st-vs")]
          == ["RELAIS 2 TERMINÉ", "18", "1:52.430", "1:51.700", "3,12 L", "−0,40 s par tour contre le relais 1"] and "is-green" in cls("en-st-vs"),
          f"bilan : valeurs ({[text(x) for x in ('en-st-title', 'en-st-laps', 'en-st-avg', 'en-st-best', 'en-st-use', 'en-st-vs')]})")
    check(not overflow() and not small_labels(), f"bilan : rien de coupé ({overflow()} {small_labels()})")
    shot("course-bilan")
    # ── Phase 6 : procédure de départ ──
    start = {"kind": "start", "phase": "formation", "position": 5, "total": 18, "tyres": 60.0, "tyresCold": True, "brakes": 180.0, "brakesCold": True,
             "pitLane": False, "lights": None, "redLights": None}
    render(with_eng(situation=start))
    check(ev("document.getElementById('en-left').dataset.sit") == "start" and text("en-sd-title") == "TOUR DE FORMATION"
          and [text("en-sd-pos"), text("en-sd-tyres"), text("en-sd-brakes")] == ["P5 / 18", "60 °C", "180 °C"]
          and "is-amber" in cls("en-sd-tyres") and "is-amber" in cls("en-sd-brakes") and not visible("en-sd-lights") and text("en-sd-note") == "",
          f"tour de formation ({[text(x) for x in ('en-sd-title', 'en-sd-pos', 'en-sd-tyres', 'en-sd-brakes', 'en-sd-note')]})")
    check(not overflow() and not small_labels(), f"départ : rien de coupé ({overflow()} {small_labels()})")
    shot("course-formation")
    # Essais du 2026-12-12 : au tour de formation les écarts ne veulent rien dire (« +-0,0 » à l'écran) : « — »
    r = rows()
    ecarts = [x.split("|")[2] for x in r if x != "···"]
    check(text("en-s-total") == "/18" and set(ecarts) == {"—"}, f"formation : pas d'écarts ({text('en-s-total')} {ecarts})")
    neg = json.loads(json.dumps(STANDINGS))
    neg[ME]["gapNext"] = -0.1
    render(frame(standings=neg))
    mine = [x for x in rows() if x.endswith("|MOI")]
    check(mine and "−0,1" in mine[0] and "+−" not in mine[0] and "+-" not in mine[0], f"écart négatif : un seul signe ({mine})")
    render(with_eng(situation=dict(start, position=None, total=None, tyresCold=False, tyres=82.0, pitLane=True)))
    check(text("en-sd-pos") == "--" and "is-amber" not in cls("en-sd-tyres") and text("en-sd-note") == "Limiteur dans la voie des stands", "sans position ; dans les stands")
    render(with_eng(situation=dict(start, phase="lights", lights=3, redLights=5)))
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
    render(with_eng(situation={"kind": "stint", "stint": 1, "laps": 9, "average": 112.0, "best": 111.0, "perLap": 2.4, "unit": "%", "vsPrevious": None}))
    check(text("en-st-use") == "2,4 %" and text("en-st-vs") == "" and "is-green" not in cls("en-st-vs"), "premier relais : pas de comparaison ; VE en %")
    render(with_eng(situation={"kind": "stint", "stint": 3, "laps": 9, "average": 112.0, "best": 111.0, "perLap": None, "unit": "L", "vsPrevious": 0.25}))
    check(text("en-st-use") == "--" and "is-amber" in cls("en-st-vs") and text("en-st-vs").startswith("+0,25"), "plus lent que le relais précédent : orange")
    render(with_eng(situation=None))
    check(ev("document.getElementById('en-left').dataset.sit") == "" and visible("en-best"), "plus de situation : le widget revient")
    q2 = frame("Qualifying"); q2["engineer"]["situation"] = {"kind": "damage", "parts": {}, "items": [["Pneu AVG", "crevé"]], "repairSeconds": None, "repair": None}
    render(q2)
    check(visible("en-dmg-time") and text("en-dmg-time") == "--" and text("en-dmg-rep") == "--" and not visible("en-best"), "Dégâts en qualif ; réparation inconnue : « -- »")

    # ── Bandeaux ──
    for kind, txt, sub in (("yellow", "DRAPEAU JAUNE", "ne doublez pas"), ("blue", "DRAPEAU BLEU", "laissez passer"), ("limiter", "LIMITEUR OUBLIÉ", ""), ("penalty", "DRIVE-THROUGH À PURGER", "")):
        label = txt.capitalize() + (" · " + sub if sub else "")
        render(with_eng(banner={"kind": kind, "text": label}))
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
    render(with_eng(banner=None))
    check(not visible("en-alert") and visible("en-eng") and ev("!document.getElementById('en-root').hasAttribute('data-alert')"), "bandeau terminé : le message revient")

    # ── Données absentes ──
    render({})
    check(text("en-s-posn") == "--" and text("en-best") == "--:--.---" and text("en-s-tl") == "--:--" and rows() == [] and text("en-nrg-laps") == "--" and text("en-nrg-fin") == "--"
          and ev("document.getElementById('en-eng').dataset.level") == "none", "sans données : « -- », aucun conseil")
    check(not overflow(), f"vide : rien ne dépasse ({overflow()})")
    browser.close()

check(not errors, f"aucune erreur JS ({errors})")
finish()
