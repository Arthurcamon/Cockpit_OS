"""AUDIT — Endurance alimentée en continu par de la télémétrie FICTIVE (phase 3, test n°7, partie interface).
Valeurs affichées = valeurs envoyées ; données absentes → tirets (jamais inventées) ; retour « hors ligne » ; flux soutenu.
"""
import datetime
import json
import time
import urllib.request

import _browser as B
import _hermetic as H
from _hermetic import check, note, xfail
from playwright.sync_api import sync_playwright

H.use_sandbox()
H.start_server()


def post(f):
    r = urllib.request.Request(H.BASE + "/telemetry/ingest", data=json.dumps(f).encode(), headers={"Content-Type": "application/json"}, method="POST")
    urllib.request.urlopen(r, timeout=5).read()


def frame(i=0, **over):
    tire = lambda t, w, c="M": {"innerTemp": t, "psi": 26.2, "wear": w, "compound": c}      # noqa: E731
    f = {"timestamp": datetime.datetime.now().isoformat(), "game": "Test", "gear": "4", "rpm": 7200 + i, "maxRpm": 8500, "speedKmh": 231, "throttle": 80, "brake": 0,
         "headlightsOn": True, "wipersMode": 3, "pitLimiterOn": False, "engineRunning": True, "drsAvailable": True, "hypercarBatteryPercent": 54,
         "session": {"type": "Race", "timeLeftSeconds": 20537, "position": 14, "lap": 87, "timeOfDay": "16:48", "deltaToSessionBest": -0.123, "lastLapTimeSeconds": 112.906,
                     "bestLapTimeSeconds": 111.884, "airTemp": 24, "trackTemp": 31},
         "fuel": {"liters": 46.2, "percent": 42, "maxCapacity": 110, "estimatedLaps": 17, "avgConsumptionPerLap": 2.64, "lastLapConsumption": 2.71, "refuelLiters": 38.5},
         "tires": {"fl": tire(87.4, 98), "fr": tire(91.2, 97), "rl": tire(84.9, 99), "rr": tire(104.3, 98, "H")}, "brakes": {"fl": 612, "fr": 648, "rl": 534, "rr": 768},
         "electronics": {"tc": 4, "tcCut": 3, "tcSlip": 2, "frontAntiSway": 5, "rearAntiSway": 4, "abs": 3, "brakeBias": 56.4, "brakeMigration": 2, "electricBoostPowerKw": 86},
         "standings": [{"position": k + 1, "vehicleNumber": str(10 + k), "vehicleClass": "Hypercar" if k < 8 else "GT3", "name": f"Pilote {k + 1}", "isPlayer": k == 13, "gap": 2.5 * k if k else None} for k in range(24)]}
    f.update(over)
    return f


def txt(page, i):
    return page.inner_text("#" + i).strip().replace("\n", " ")


def dashes(v):
    return bool(v) and all(c in "-–—:. " for c in v)


with sync_playwright() as p:
    browser, ctx, page = B.new_page(p)
    B.open_app(page)
    B.goto_tab(page, "automobile")
    page.click('#tab-automobile [data-launch="endurance"]')
    page.wait_for_timeout(2500)
    ids = ("en-gear", "en-speed", "en-rpm", "en-position", "en-lap", "en-remaining", "en-delta", "en-last-lap", "en-best-lap")
    off = {i: txt(page, i) for i in ids}
    check(all(dashes(v) for v in off.values()), f"sans télémétrie : tirets partout, aucune valeur inventée ({off})")
    check(page.evaluate("document.getElementById('en-root').classList.contains('is-offline')"), "sans télémétrie : l'écran est marqué « hors ligne »")
    for k in range(12):
        post(frame(k))
        page.wait_for_timeout(80)
    page.wait_for_timeout(500)
    v = {i: txt(page, i) for i in ids + ("en-air", "en-track", "en-tire-temp-fl", "en-tire-wear-fl", "en-tire-psi-fl", "en-tire-brake-fl", "en-fv-value", "en-fv-last", "en-fv-avg", "en-fv-add", "en-set-tc", "en-set-abs", "en-set-bb", "en-set-mig", "en-hyb-pct", "en-hyb-deploy")}
    check(v["en-gear"] == "4" and v["en-speed"] == "231" and "7" in v["en-rpm"] and v["en-position"] == "14" and v["en-lap"] == "87", f"rapport/vitesse/régime/position/tour affichés ({v['en-gear']}, {v['en-speed']}, {v['en-rpm']}, {v['en-position']}, {v['en-lap']})")
    check(v["en-remaining"] == "05:42:17" and v["en-delta"] in ("−0.123", "-0.123"), f"temps restant 05:42:17 et delta −0.123 ({v['en-remaining']}, {v['en-delta']})")
    check(v["en-last-lap"] == "1:52.906" and v["en-best-lap"] == "1:51.884", "dernier tour 1:52.906, meilleur tour 1:51.884")
    check(v["en-air"] == "24" and v["en-track"] == "31", f"températures air 24 / piste 31 ({v['en-air']}, {v['en-track']})")
    check(v["en-tire-temp-fl"].startswith("87") and v["en-tire-wear-fl"].startswith("98") and v["en-tire-psi-fl"].startswith("26") and v["en-tire-brake-fl"].startswith("612"), "pneu avant gauche : 87 °C, 98 %, 26,2 PSI, frein 612 °C")
    check(v["en-fv-value"].startswith("46") and "2.71" in v["en-fv-last"] and "2.64" in v["en-fv-avg"] and "38.5" in v["en-fv-add"], f"carburant : 46,2 L, 2,71 dernier tour, 2,64 moyenne, +38,5 ({v['en-fv-value']}, {v['en-fv-last']}, {v['en-fv-avg']}, {v['en-fv-add']})")
    check(v["en-set-tc"] == "4" and v["en-set-abs"] == "3" and v["en-set-bb"].startswith("56") and v["en-set-mig"] == "2", "réglages électroniques (lecture) : TC 4, ABS 3, BB 56,4, migration 2")
    check(v["en-hyb-pct"].startswith("54") and v["en-hyb-deploy"] == "86", f"batterie hybride 54 % et déploiement 86 kW ({v['en-hyb-pct']}, {v['en-hyb-deploy']})")
    check(page.evaluate("!document.getElementById('en-root').classList.contains('is-offline')"), "avec télémétrie : l'écran n'est plus « hors ligne »")
    page.click('.en-tab[data-page="classement"]')
    page.wait_for_timeout(500)
    for k in range(3):
        post(frame(k))
        page.wait_for_timeout(60)
    rows = page.evaluate("[...Array(10).keys()].map(i => ['pos','num','cat','name','gap','int'].map(c => (document.getElementById('en-st-' + c + '-' + i) || {}).textContent))")
    check(len(rows) == 10 and any(r[3] == "Vous" for r in rows) and page.evaluate("document.querySelectorAll('.en-st__row.is-me').length") == 1, "classement : 10 lignes, une seule ligne « Vous » mise en évidence")
    check(rows[0][0] == "P10" and rows[0][1] == "#19", f"classement : fenêtre glissante autour du joueur (P10 … P19), n° de voiture #19 ({rows[0][:2]})")
    page.click('.en-tab[data-page="course"]')
    page.wait_for_timeout(300)

    print("\n— Donnée absente → tirets")
    for k in range(6):
        post({"timestamp": datetime.datetime.now().isoformat(), "game": "Test", "speedKmh": 120})
        page.wait_for_timeout(80)
    page.wait_for_timeout(400)
    miss = {i: txt(page, i) for i in ("en-gear", "en-rpm", "en-position", "en-fv-value", "en-tire-temp-fl", "en-set-tc")}
    check(all(dashes(x) for x in miss.values()) and txt(page, "en-speed") == "120", f"trame réduite à la vitesse : les autres champs retombent à des tirets ({miss})")

    print("\n— Flux soutenu ≈ 25 Hz pendant 8 s")
    t0 = time.time()
    n = 0
    while time.time() - t0 < 8:
        post(frame(n, rpm=3000 + n))
        n += 1
        time.sleep(max(0, 0.04 - 0.002))
    page.wait_for_timeout(300)
    last = txt(page, "en-rpm").replace(" ", "").replace(" ", "").replace(" ", "")
    check(last == str(3000 + n - 1), f"après {n} trames ({n / 8:.0f} Hz), la dernière valeur de régime affichée est celle de la dernière trame ({last} / {3000 + n - 1})")
    check(not page._errs, f"aucune erreur JavaScript pendant le flux soutenu ({page._errs[:2]})")
    print("\n— Retour hors ligne après l'arrêt des trames")
    page.wait_for_timeout(7000)
    check(page.evaluate("document.getElementById('en-root').classList.contains('is-offline')") and dashes(txt(page, "en-speed")), "7 s sans trame : écran « hors ligne » et vitesse en tirets (le watchdog fonctionne)")
    page.close(); ctx.close(); browser.close()

H.stop_server()
H.finish()
