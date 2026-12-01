"""Refonte d'Endurance, R2 : page Course = bandeau de session + classement (1er + vous ±4, filtre de catégorie),
drapeau (bande jaune), puce de session. Trames de télémétrie factices injectées (Endurance.render) : aucun jeu requis.
"""
import json

from playwright.sync_api import sync_playwright

from _common import BASE, OUT, TOKEN, check, finish

CLS = ["Hypercar"] * 12 + ["LMP2_ELMS"] * 6 + ["GT3"] * 6
TEAMS = ["Toyota Gazoo Racing", "Ferrari AF Corse", "Porsche Penske", "Ferrari AF Corse", "Cadillac Racing", "Toyota Gazoo Racing",
         "Alpine Endurance", "BMW M Team WRT", "Porsche Penske", "Peugeot TotalEnergies", "Lamborghini Iron Lynx", "Aston Martin THOR",
         "United Autosports", "IDEC Sport", "Inter Europol", "AO by TF", "Vector Sport", "Cool Racing",
         "Manthey Pure Rxcing", "Heart of Racing", "Iron Dames", "WRT", "Proton", "Akkodis ASP"]
STANDINGS = [{"position": i + 1, "vehicleNumber": str(2 + i * 3), "vehicleClass": CLS[i], "teamName": TEAMS[i], "name": "Pilote %d" % (i + 1),
              "isPlayer": i == 8, "gap": (i * 4.7 if i < 12 else None), "lapsBehindLeader": (0 if i < 12 else i - 10),
              "gapNext": (None if i == 0 else 1.2 + i % 4), "inPits": i == 5} for i in range(24)]
FRAME = {"hypercarBatteryPercent": 58,
         "session": {"type": "Race", "trackName": "Bahrain", "timeLeftSeconds": 13272, "position": 9, "totalCars": 24, "positionInClass": 9,
                     "lap": 12, "timeOfDay": "14:32", "airTemp": 24.4, "trackTemp": 31.2, "flag": "Green"},
         "standings": STANDINGS}
errors = []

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
        ev("(f) => Endurance.render(f)", f); page.wait_for_timeout(150)

    def rows():
        return ev("""[...document.querySelectorAll('#en-std-rows .en-sr')].filter(r => !r.classList.contains('is-empty') && r.style.display !== 'none')
            .sort((x, y) => (+x.style.order || 0) - (+y.style.order || 0))   // ordre d'affichage (flex order)
            .map(r => r.classList.contains('en-sr--sep') ? '···' : [...r.children].slice(1).map(c => c.textContent).join('|') + (r.classList.contains('is-me') ? '|ME' : ''))""")

    render(FRAME)
    sess = ev("['en-s-pos','en-s-total','en-s-class','en-s-tl','en-s-lap','en-s-clock','en-s-track','en-s-air','en-s-flag','en-s-batt-v','en-stype'].map(i => document.getElementById(i).textContent)")
    check(sess == ["P9", "/24", "Hypercar · P9", "3:41:12", "12", "14:32", "31°", "24°", "Vert", "58", "Course · Bahrain"], f"bandeau de session ({sess})")
    on = ev("document.querySelectorAll('#en-s-batt-c i.is-on').length")
    check(on == 6, f"batterie 58 % : 6 cases sur 10 ({on})")
    r = rows()
    check(len(r) == 11 and r[0].startswith("1|#2|Toyota Gazoo Racing|Tête|—") and r[1] == "···", f"1er en tête puis « ··· » ({r[:2]})")
    me = [x for x in r if x.endswith("|ME")]
    check(len(me) == 1 and me[0].startswith("9|"), f"votre ligne en surbrillance ({me})")
    check(r[2].startswith("5|") and r[-1].startswith("13|"), f"vous ±4 : P5 à P13 ({r[2][:3]} … {r[-1][:3]})")
    check(any(x.startswith("6|") and x.split("|")[5] == "STAND" for x in r), "voiture aux stands : « STAND »")
    check(any(x.startswith("13|") and "+2 T" in x for x in r), f"voiture à un tour ou plus : « +N T » ({r[-1]})")
    over = ev("(() => { const h = document.getElementById('en-std-rows'); return [h.scrollHeight, h.clientHeight]; })()")
    check(over[0] <= over[1] + 1, f"classement : 10 lignes sans débordement ({over})")
    page.screenshot(path=str(OUT / "endurance-r2-course.png"))

    page.click(".en-filt[data-f=P2]"); page.wait_for_timeout(150)
    r = rows()
    check(r[0].startswith("13|") and r[-1].endswith("|ME") and r[-2] == "···", f"filtre P2 : P2 en tête, « ··· » puis vous en bas ({r[:1]} … {r[-2:]})")
    check(all(x == "···" or x.endswith("|ME") or int(x.split("|")[0]) >= 13 for x in r), "filtre P2 : seulement des P2 (et vous)")
    page.click(".en-filt[data-f=GT3]"); page.wait_for_timeout(150)
    r = rows()
    check(r[0].startswith("19|"), f"filtre GT3 ({r[:2]})")
    page.click(".en-filt[data-f=all]"); page.wait_for_timeout(150)

    # Drapeau jaune : bande en haut + puce ; retour au vert
    f = json.loads(json.dumps(FRAME)); f["session"]["flag"] = "Yellow"; render(f)
    band = ev("getComputedStyle(document.querySelector('.en-flagband')).display")
    check(band == "block" and ev("document.getElementById('en-s-flag').textContent") == "Jaune", f"drapeau jaune : bande en haut + « Jaune » ({band})")
    page.screenshot(path=str(OUT / "endurance-r2-jaune.png"))
    f["session"]["flag"] = ""; f["hypercarBatteryPercent"] = 12; render(f)
    check(ev("getComputedStyle(document.querySelector('.en-flagband')).display") == "none" and ev("document.getElementById('en-s-flag').textContent") == "--",
          "aucun drapeau : pas de bande, « -- »")
    check(ev("document.getElementById('en-s-batt').classList.contains('is-low')"), "batterie 12 % : en rouge")

    # Début de session : classement vide
    render({"session": {"position": 3}})
    check(rows() == [], "classement vide : aucune ligne (pas de valeur inventée)")
    check(ev("document.getElementById('en-s-pos').textContent") == "P3", "position sans classement : prise dans la session")
    browser.close()

check(not errors, f"aucune erreur JS ({errors})")
finish()
