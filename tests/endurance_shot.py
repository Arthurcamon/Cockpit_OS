"""(R3a : colonne droite = chronos + courbe + relais + carburant ; widget central retiré.)
Capture de l'onglet Endurance à 1920×1200 + contrôles de mise en page (refonte v48).

Lancer :  python tests/endurance_shot.py [page ...]      (page unique depuis S2 : course)
Écrit tests/.output/endurance-<page>.png et vérifie : aucun texte coupé, aucun défilement,
cibles tactiles >= 72 px. Données = une trame de télémétrie factice injectée (aucun jeu requis).
"""
import json
import sys

from _common import BASE, OUT, TOKEN, check, finish, kill_server, start_server, wait_until_up
from playwright.sync_api import sync_playwright

PAGES = ["course"]

TIRE = lambda t, w: {"innerTemp": t, "psi": 26.2, "wear": w, "compound": "M"}
FRAME = {
    "gear": 4, "rpm": 7200, "maxRpm": 8500, "speedKmh": 231, "throttle": 80, "brake": 0,
    "headlightsOn": True, "wipersMode": 3, "pitLimiterOn": False, "engineRunning": True,
    "drsAvailable": True, "hypercarBatteryPercent": 54,
    "session": {"type": "Race", "timeLeftSeconds": 20537, "position": 14, "lap": 87, "timeOfDay": "16:48",
                "deltaToSessionBest": -0.123, "lastLapTimeSeconds": 112.906, "bestLapTimeSeconds": 111.884,
                "airTemp": 24, "trackTemp": 31, "currentSectorIndex": 3, "predictedLapSeconds": 112.2, "averageLapSeconds": 113.4,
                "sector1Seconds": 28.412, "sector2Seconds": 31.077,
                **{"lapHist%d" % k: v for k, v in enumerate([112.906, 113.2, 111.884, 114.5, 112.7, 113.0, 112.4, 115.2, 112.9, 113.3])}},
    "fuel": {"liters": 46.2, "percent": 42, "maxCapacity": 110, "ersPercent": 64, "estimatedLaps": 17,
             "avgConsumptionPerLap": 2.64, "lastLapConsumption": 2.71, "refuelLiters": 38.5},
    "tires": {"fl": TIRE(87.4, 98), "fr": TIRE(91.2, 97), "rl": TIRE(84.9, 99), "rr": TIRE(104.3, 98)},
    "brakes": {"fl": 612, "fr": 648, "rl": 534, "rr": 768},
    "electronics": {"tc": 4, "tcCut": 3, "tcSlip": 2, "frontAntiSway": 5, "rearAntiSway": 4, "abs": 3,
                    "brakeBias": 56.4, "brakeMigration": 2, "electricBoostPowerKw": 86},
    "standings": [
        {"position": i + 1, "vehicleNumber": str(10 + i), "vehicleClass": "Hypercar" if i < 8 else "GT3",
         "name": "Pilote %d" % (i + 1), "isPlayer": i == 13, "gap": 2.5 * i if i else None}
        for i in range(24)
    ],
}

CHECKS_JS = """() => {
  const root = document.getElementById('en-root'), out = {cut: [], small: [], scroll: []};
  const vis = e => { const r = e.getBoundingClientRect(); return r.width > 0 && r.height > 0 && getComputedStyle(e).visibility !== 'hidden'; };
  root.querySelectorAll('*').forEach(e => {
    if (!vis(e)) return;
    const cs = getComputedStyle(e);
    if (e.children.length === 0 && e.textContent.trim() && e.scrollWidth > e.clientWidth + 1 && cs.textOverflow !== 'ellipsis' && cs.display !== 'inline')
      out.cut.push((e.id || e.className) + ' "' + e.textContent.trim().slice(0, 20) + '"');
    if (cs.overflowY === 'auto' || cs.overflowY === 'scroll') { if (e.scrollHeight > e.clientHeight + 1) out.scroll.push(e.id || e.className); }
  });
  root.querySelectorAll('button').forEach(b => {
    if (!vis(b) || b.closest('[hidden]')) return;
    const r = b.getBoundingClientRect();
    if (r.width < 72 - 0.5 || r.height < 72 - 0.5) out.small.push((b.id || b.className) + ' ' + Math.round(r.width) + 'x' + Math.round(r.height));
  });
  out.rootScroll = [root.scrollHeight, root.clientHeight, root.scrollWidth, root.clientWidth];
  return out;
}"""

kill_server()
srv = start_server()
try:
    check(wait_until_up(), "serveur de test démarré")
    with sync_playwright() as p:
        browser = p.chromium.launch(channel="msedge", headless=True)
        page = browser.new_page(viewport={"width": 1920, "height": 1200})
        page.goto(f"{BASE}/?token={TOKEN}")
        page.wait_for_selector('.tab-nav__btn[data-tab=automobile]', timeout=15000)
        page.click('.tab-nav__btn[data-tab=automobile]')
        page.wait_for_selector('#tab-automobile [data-launch="endurance"]', state="visible", timeout=15000)
        page.click('#tab-automobile [data-launch="endurance"]')
        page.wait_for_selector("#en-root", state="visible")
        page.evaluate("() => handleMessage({type: 'race.state', state: 'live', age: 0, event: null, forced: null, auto_switch: true, switch: false})")
        for pg in PAGES:
            page.evaluate("(f) => Endurance.render(f)", FRAME)
            page.wait_for_timeout(400)
            page.screenshot(path=str(OUT / f"endurance-{pg}.png"))
            r = page.evaluate(CHECKS_JS)
            check(not r["cut"], f"{pg} : aucun texte coupé {r['cut'][:4]}")
            check(not r["scroll"], f"{pg} : aucun défilement interne {r['scroll'][:4]}")
            check(r["rootScroll"][0] <= r["rootScroll"][1] and r["rootScroll"][2] <= r["rootScroll"][3], f"{pg} : pas de débordement {r['rootScroll']}")
            check(not r["small"], f"{pg} : cibles tactiles >= 72 px {r['small'][:6]}")
        # Course : bascule Fuel/VE
        page.evaluate("(f) => Endurance.render(f)", FRAME)
        page.click("#en-fv"); page.wait_for_timeout(250)
        check(page.evaluate("document.getElementById('en-fv').dataset.view") == "ve", "tap sur le widget : bascule vers VE")
        page.screenshot(path=str(OUT / "endurance-course-ve.png"))
        page.click("#en-fv-tab-fuel"); page.wait_for_timeout(250)
        check(page.evaluate("document.getElementById('en-fv').dataset.view") == "fuel", "tap sur l'onglet FUEL : retour carburant")
        f4 = json.loads(json.dumps(FRAME)); f4["session"]["lastLapTimeSeconds"] = 111.5
        page.evaluate("(f) => Endurance.render(f)", f4); page.wait_for_timeout(250)
        check(page.evaluate("document.getElementById('en-laps').classList.contains('is-best')"), "nouveau meilleur tour : bande violette")
        page.evaluate("(f) => Endurance.render(f)", FRAME)
        # Écran d'attente (S2) : le serveur est en ATTENTE tant qu'aucune donnée cohérente n'arrive
        page.evaluate("() => handleMessage({type: 'race.state', state: 'standby', age: 12, event: 'standby', forced: null, auto_switch: true, switch: false})")
        page.wait_for_timeout(300)
        check(page.evaluate("getComputedStyle(document.querySelector('.en-wait')).display") == "flex", "ATTENTE : écran d'attente affiché")
        page.screenshot(path=str(OUT / "endurance-attente.png"))
        r = page.evaluate(CHECKS_JS)
        check(not r["cut"] and not r["small"], f"attente : pas de texte coupé ni cible < 72 px {r['cut'][:3]} {r['small'][:3]}")
        browser.close()
finally:
    srv.terminate()
    kill_server()
finish()
