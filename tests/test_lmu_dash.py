"""Phase 5 (2026-12-04) : le dash « Le Mans Ultimate » de la Samsung (ingénieur, classement, trafic, bloc de séance).

Trames factices injectées (Endurance.render) : aucun jeu requis. Captures dans tests/.output/lmu-*.png.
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
PCT = [(0.27 + (ME - i) * 0.01) % 1 for i in range(24)]
VALUES = {"fuelPerLap": 2.64, "vePerLap": 2.9, "paceSeconds": 112.5, "paceEstimated": False, "regularitySeconds": 0.34, "trendSecondsPerLap": 0.12,
          "lapsRemaining": 20.5, "autonomyLaps": 6.4, "limiter": "carburant", "pitLap": 18, "stops": 1, "refuelLiters": 38.0, "refuelVePercent": 42,
          "wearPerLap": 0.9, "tyresAtFinish": 58.0, "tyresAdvice": "garder", "trackLimitPoints": 0.0, "trackLimitAllowed": 5.0, "lapInvalid": False}


def frame(kind="Race", message=("arret", "white", "Rentrez dans 6 tours, à la fin du tour 18", "Carburant limitant. À remettre : 38 L. 1 arrêt."), **extra):
    engineer = {"session": {"Race": "race", "Practice": "practice", "Qualifying": "qualifying"}[kind], "values": dict(VALUES),
                "stintLaps": [[5 + i, t] for i, t in enumerate([112.4, 112.1, 112.0, 112.2, 112.5, 112.7, 112.9, 113.1])],
                "lastSectors": [28.45, 52.39, 30.895],
                "message": None if message is None else dict(zip(("key", "level", "title", "reason"), message))}
    f = {"engineer": engineer, "standings": json.loads(json.dumps(STANDINGS)),
         "session": {"type": kind, "trackName": "Le Mans", "timeLeftSeconds": 2292, "position": 9, "lap": 12, "totalLaps": 33, "timeOfDay": "16:48",
                     "airTemp": 24.4, "trackTemp": 31.2, "flag": "", "lastLapTimeSeconds": 112.104, "bestLapTimeSeconds": 111.684,
                     "sector1BestSeconds": 28.412, "sector2BestSeconds": 52.077, "sector3BestSeconds": 30.913,
                     "sector1SessionBestSeconds": 28.322, "sector2SessionBestSeconds": 51.697, "sector3SessionBestSeconds": 30.865},
         "fuel": {"liters": 16.9, "ersPercent": 41.0, "maxCapacity": 90}, "hypercarBatteryPercent": 62,
         "tires": {c: {"wear": 71 if c == "fl" else 80} for c in ("fl", "fr", "rl", "rr")},
         "weather": {"rainChance": 0, "trackWetness": 0, "wetnessText": "Dry", "sessionMinutes": 60}, "damage": {"aero": 0},
         "trackMap": {"playerPct": PCT[ME], "oppPct": json.dumps(PCT), "oppName": json.dumps(NAMES), "oppClass": json.dumps([s["vehicleClass"] for s in STANDINGS])}}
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

    def render(f):
        ev("(f) => Endurance.render(f)", f); page.wait_for_timeout(150)

    def text(i):
        return ev("(i) => document.getElementById(i).textContent", i)

    def rows():
        return ev("""[...document.querySelectorAll('#en-std-rows .en-sr')].filter(r => !r.classList.contains('is-empty'))
            .sort((a, b) => (+a.style.order) - (+b.style.order))
            .map(r => [...r.querySelectorAll('span')].map(c => c.textContent + (c.classList.contains('is-red') ? '(r)' : c.classList.contains('is-green') ? '(v)' : '')).join('|')
                      + (r.classList.contains('is-me') ? '|MOI' : ''))""")

    def shown():
        return ev("[...document.querySelectorAll('.en-stat:not([hidden])')].sort((a, b) => (+a.style.order) - (+b.style.order)).map(e => e.querySelector('.en-k').textContent)")

    def overflow():
        return ev("""(() => { const o = [], W = innerWidth, H = innerHeight;
            document.querySelectorAll('#en-root *').forEach(e => { if (e instanceof SVGElement || !e.getClientRects().length) return; const r = e.getBoundingClientRect();
              if (r.right > W + 1 || r.bottom > H + 1) o.push('hors écran ' + (e.id || e.className));
              if (!e.children.length && e.textContent.trim() && e.scrollWidth > e.clientWidth + 1 && getComputedStyle(e).textOverflow !== 'ellipsis' && getComputedStyle(e).display !== 'inline') o.push('coupé ' + (e.id || e.className) + ' ' + e.textContent.slice(0, 30)); });
            return o.slice(0, 6); })()""")

    # ── Course ──
    render(frame())
    check(text("en-stype") == "Course" and text("en-where") == "Le Mans\n16:48 · piste 31° · air 24°", f"en-tête ({text('en-stype')} · {text('en-where')})")
    heads = shown()
    check(heads == ["Position", "Temps restant", "Tour", "Dernier", "Meilleur", "Carburant"], f"chiffres de course ({heads})")
    check(text("en-s-pos") == "P9/24", f"position ({text('en-s-pos')})")
    check("tour 18" in text("en-eng-title") and "Carburant limitant" in text("en-eng-reason") and ev("document.getElementById('en-eng').dataset.level") == "white", "bandeau Ingénieur")
    figs = ev("[...document.querySelectorAll('#en-eng .en-fig')].filter(e => !e.hidden).map(e => e.textContent)")
    check(figs == ["À remettre42 %", "Autonomie6,4 t"] or figs == ["À remettre38 L", "Autonomie6,4 t"], f"chiffres de l'ingénieur ({figs})")
    r = rows()
    check(r[0].startswith("1|L. Bianchi|Tête|—") and any(x.endswith("|MOI") and x.startswith("9|P. Martin") for x in r), f"classement : nom du pilote, ma ligne ({r[:2]})")
    above = next(x for x in r if "N. Haddad" in x)
    below = next(x for x in r if "J. Moreau" in x)
    check("+0,6 s(r)" in above and "−0,2 s(v)" in below, f"écart face à moi : rouge je suis plus lent, vert plus rapide ({above} / {below})")
    check(any("P. Almeida" in x and "|—|STAND" in x for x in r), "pilote au stand : « — » et STAND")
    check(any(x.endswith("|MOI") and "1:52.104" in x for x in r), "ma ligne garde mon temps")
    rel = ev("[...document.querySelectorAll('#en-rel-list li:not([hidden])')].map(e => e.textContent)")
    check(len(rel) == 5 and "Vous" in rel[2] and "E. Lindqvist" in rel[1] and "−1,1" in rel[1] and "J. Moreau" in rel[3] and "+1,1" in rel[3], f"trafic : 2 devant, vous, 2 derrière ({rel})")
    check(ev("document.getElementById('en-block').dataset.view") == "race" and text("en-b1-v") == "±0,34" and ev("document.querySelectorAll('#en-pace-svg circle').length") == 8,
          "bloc course : rythme du relais, régularité")
    check(not overflow(), f"course : rien ne dépasse ({overflow()})")
    clash = ev("(() => { const a = document.getElementById('en-s-fuel-sub').getBoundingClientRect(), b = document.getElementById('en-keys').getBoundingClientRect(); return [Math.round(a.right), Math.round(b.left)]; })()")
    check(clash[0] <= clash[1], f"en-tête : la ligne carburant ne passe pas sous « Touches » ({clash})")
    page.screenshot(path=str(OUT / "lmu-course.png"))
    page.click(".en-filt[data-f=GT3]"); page.wait_for_timeout(150)
    r = rows()
    check(all("MOI" in x or int(x.split("|")[0]) >= 19 for x in r), f"filtre GT3, vous restez affiché ({r[:2]})")
    page.click(".en-filt[data-f=all]"); page.wait_for_timeout(150)

    # ── Alerte : pluie et dégâts ──
    f = frame(message=("meteo", "amber", "Pluie dans 8 min (70 %)", "Votre arrêt prévu est au tour 18."),
              weather={"rainChance": 70, "trackWetness": 0, "wetnessText": "Dry", "sessionMinutes": 60}, damage={"aero": 0.15, "suspRR": 0.44})
    f["pit"] = {"damageSeconds": 18}
    f["session"]["flag"] = "Yellow"
    render(f)
    check(ev("document.getElementById('en-eng').dataset.level") == "amber" and ev("document.getElementById('en-block').dataset.view") == "alerte", "alerte : bandeau orange, bloc météo / piste / dégâts")
    check(text("en-b3-v") == "44 %" and "18 s" in text("en-b3-s"), f"dégâts ({text('en-b3-v')} · {text('en-b3-s')})")
    check(ev("getComputedStyle(document.querySelector('.en-flagband')).display") == "block", "drapeau jaune : bande conservée")
    check(not overflow(), f"alerte : rien ne dépasse ({overflow()})")
    page.screenshot(path=str(OUT / "lmu-alerte.png"))

    # ── Essais ──
    render(frame("Practice", ("secteurs", "white", "Vous perdez surtout dans le secteur 2 : +0,31 s", "Dernier tour contre votre meilleur secteur.")))
    heads = shown()
    check(heads == ["Temps restant", "Tours", "Dernier", "Meilleur", "Idéal", "Carburant"] and text("en-s-ideal") == "1:51.402", f"essais : chiffres, tour idéal ({heads}, {text('en-s-ideal')})")
    r = rows()
    check(any("L. Bianchi" in x and "1:50.884" in x and "+0,800(r)" in x for x in r), f"essais : meilleur tour et « face à vous » ({r[0]})")
    check([text(f"en-b{i}-v") for i in (1, 2, 3)] == ["+0,04", "+0,31", "−0,02"] and ev("document.getElementById('en-block').dataset.view") == "practice", "essais : secteurs contre mes meilleurs")
    check(text("en-c1-v") == "2,64 L" and text("en-c2-v") == "0,9 %", "essais : consommation et usure")
    check(not overflow(), f"essais : rien ne dépasse ({overflow()})")
    page.screenshot(path=str(OUT / "lmu-essais.png"))

    # ── Qualification ──
    render(frame("Qualifying", ("qualif", "green", "Carburant suffisant : 3 tours possibles", "Inutile de rentrer.")))
    heads = shown()
    check(heads == ["Temps restant", "Position", "Dernier", "Meilleur", "Pole", "Carburant"] and text("en-s-pole") == "1:50.884", f"qualification : chiffres ({heads})")
    check([text(f"en-b{i}-v") for i in (1, 2, 3)] == ["+0,13", "+0,69", "+0,03"], f"qualification : secteurs contre la session ({[text(f'en-b{i}-v') for i in (1, 2, 3)]})")
    check(text("en-c1-v") == "0 %" and text("en-c3-v") == "Sèche", f"qualification : météo toujours visible ({text('en-c1-v')}, {text('en-c3-v')})")
    check(not overflow(), f"qualification : rien ne dépasse ({overflow()})")
    page.screenshot(path=str(OUT / "lmu-qualif.png"))

    # ── Défauts vus en course (2026-12-04) : message sur la carte chargée, en-tête coupé ──
    long = frame()
    long["session"].update(trackName="Silverstone National Circuit", timeOfDay="12:02", trackTemp=23, airTemp=22, flag="Yellow")
    render(long)
    cut = ev("(() => { const e = document.getElementById('en-where'); return [e.scrollWidth, e.clientWidth, Math.round(e.getBoundingClientRect().bottom)]; })()")
    check(cut[0] <= cut[1] + 1 and cut[2] <= 120, f"en-tête : circuit et températures entiers, sur deux lignes ({cut})")
    hidden = ev("(() => { const m = document.getElementById('en-map'); m.classList.add('has-map'); const d = getComputedStyle(document.getElementById('en-map-msg')).display; m.classList.remove('has-map'); return d; })()")
    check(hidden == "none", f"carte chargée : plus de message par-dessus ({hidden})")

    # ── Données absentes ──
    render({})
    check(text("en-s-pos") == "--" and text("en-s-last") == "--:--.---" and rows() == [] and ev("document.getElementById('en-eng').dataset.level") == "none",
          "sans données : « -- », aucun conseil")
    check(not overflow(), f"vide : rien ne dépasse ({overflow()})")
    browser.close()

check(not errors, f"aucune erreur JS ({errors})")
finish()
