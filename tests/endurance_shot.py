"""Capture de l'onglet Endurance à 1920×1200 + contrôles de mise en page (refonte v48).

Lancer :  python tests/endurance_shot.py [page ...]      (pages : course medias boutons classement fanatec)
Écrit tests/.output/endurance-<page>.png et vérifie : aucun texte coupé, aucun défilement,
cibles tactiles >= 72 px. Données = une trame de télémétrie factice injectée (aucun jeu requis).
"""
import json
import sys

from _common import BASE, OUT, TOKEN, check, finish, kill_server, start_server, wait_until_up
from playwright.sync_api import sync_playwright

PAGES = sys.argv[1:] or ["course", "medias", "boutons", "classement", "fanatec"]

TIRE = lambda t, w: {"innerTemp": t, "psi": 26.2, "wear": w, "compound": "M"}
FRAME = {
    "gear": 4, "rpm": 7200, "maxRpm": 8500, "speedKmh": 231, "throttle": 80, "brake": 0,
    "headlightsOn": True, "wipersMode": 3, "pitLimiterOn": False, "engineRunning": True,
    "drsAvailable": True, "hypercarBatteryPercent": 54,
    "session": {"type": "Race", "timeLeftSeconds": 20537, "position": 14, "lap": 87, "timeOfDay": "16:48",
                "deltaToSessionBest": -0.123, "lastLapTimeSeconds": 112.906, "bestLapTimeSeconds": 111.884,
                "airTemp": 24, "trackTemp": 31, "currentSectorIndex": 3,
                "sector1Seconds": 28.412, "sector2Seconds": 31.077},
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
        page.evaluate("() => document.getElementById('en-root').classList.remove('is-offline')")
        page.evaluate("""() => {
          Endurance.onServerMessage({type: 'media.state', status: 'playing', title: 'Ligne droite', artist: 'Les Voies Rapides', player: 'deezer', position: 74, duration: 214, shuffle: false, repeat: 'all'});
          Endurance.onServerMessage({type: 'audio.state', master_volume: 0.72, muted: false, applications: [
            {channel: 'jeu', volume: 0.85, muted: false}, {channel: 'musique', volume: 0.40, muted: false}, {channel: 'vocal', volume: 0.60, muted: true}]});
        }""")
        page.evaluate("""() => {
          const T = (g, key, abbr, name, extra) => Object.assign({group: g, key, abbr, name, kind: 'step'}, extra || {});
          const table = [
            T('DIRECTION', 'sen', 'SEN', 'Sensitivity', {unit: '°', max: 2520}), T('DIRECTION', 'ffb', 'FFB', 'Force Feedback', {unit: '%', max: 100}),
            T('DIRECTION', 'ffs', 'FFS', 'FFB Scale', {kind: 'toggle', options: ['Linear', 'Peak']}),
            T('EFFETS NATURELS', 'ndp', 'NDP', 'Natural Damper', {unit: '%'}), T('EFFETS NATURELS', 'nfr', 'NFR', 'Natural Friction', {unit: '%'}), T('EFFETS NATURELS', 'nin', 'NIN', 'Natural Inertia', {unit: '%'}),
            T('EFFETS DU JEU', 'for', 'FOR', 'Force Effect', {unit: '%'}), T('EFFETS DU JEU', 'spr', 'SPR', 'Spring Effect', {unit: '%'}), T('EFFETS DU JEU', 'dpr', 'DPR', 'Damper Effect', {unit: '%'}), T('EFFETS DU JEU', 'fei', 'FEI', 'Force Effect Intensity'),
            T('FILTRE', 'int', 'INT', 'FFB Interpolation Filter'),
            T('PÉDALES', 'brf', 'BRF', 'Brake Force', {unit: '%'}), T('PÉDALES', 'bli', 'BLI', 'Brake Level Indicator', {max: 101})];
          const vals = {sen: 2530, ffb: 62, ffs: 'Peak', ndp: 25, nfr: 0, nin: 0, for: 100, spr: 0, dpr: 100, fei: 70, int: 3, brf: 85, bli: 101};
          const pv = Object.assign({}, vals, {ffb: 60, ndp: 30});
          Endurance.setFanatecState({table, values: vals, diffs: ['ffb', 'ndp'], writable: true, base: {name: 'Podium DD1', status: 'connected'},
            car: {name: 'BMW M Team WRT 2024 #15'}, profile: {name: 'LMU BMW M Hybrid V8', values: pv, sharedCount: 4, method: 'voiture'}, candidates: []});
        }""")
        for pg in PAGES:
            page.evaluate("(pg) => Endurance.setPage(pg)", pg)
            page.evaluate("(f) => Endurance.render(f)", FRAME)
            page.wait_for_timeout(400)
            page.screenshot(path=str(OUT / f"endurance-{pg}.png"))
            r = page.evaluate(CHECKS_JS)
            check(not r["cut"], f"{pg} : aucun texte coupé {r['cut'][:4]}")
            check(not r["scroll"], f"{pg} : aucun défilement interne {r['scroll'][:4]}")
            check(r["rootScroll"][0] <= r["rootScroll"][1] and r["rootScroll"][2] <= r["rootScroll"][3], f"{pg} : pas de débordement {r['rootScroll']}")
            check(not r["small"], f"{pg} : cibles tactiles >= 72 px {r['small'][:6]}")
        # Course : états du widget central, bascule Fuel/VE
        page.evaluate("() => Endurance.setPage('course')"); page.wait_for_timeout(300)
        for name, patch in [("pit", {"pitLimiterOn": True}), ("eng", {"engineRunning": False}), ("ign", {"ignitionOn": False}),
                            ("pit-eng", {"pitLimiterOn": True, "engineRunning": False})]:
            f3 = json.loads(json.dumps(FRAME)); f3.update(patch)
            page.evaluate("(f) => Endurance.render(f)", f3); page.wait_for_timeout(250)
            page.screenshot(path=str(OUT / f"endurance-course-{name}.png"))
            r = page.evaluate(CHECKS_JS)
            check(not r["cut"] and not r["small"], f"course/{name} : pas de texte coupé ni cible < 72 px {r['cut'][:3]} {r['small'][:3]}")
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
        if "nav" in PAGES or len(sys.argv) == 1 or "course" in PAGES:
            # Navigation : swipe + boucle + STAND (bandeau orange)
            page.evaluate("() => Endurance.setPage('course')")
            def swipe(x0, x1, y=600, dy=0):
                page.mouse.move(x0, y); page.mouse.down(); page.mouse.move((x0 + x1) / 2, y + dy / 2); page.mouse.move(x1, y + dy); page.mouse.up()
                page.wait_for_timeout(400)
            cur = lambda: page.evaluate("document.getElementById('en-root').dataset.page")
            swipe(1000, 800); check(cur() == "medias", "swipe gauche sur le widget central → page suivante (" + cur() + ")")
            swipe(900, 1200, y=1000 - 1000 + 100); check(cur() == "medias", "swipe hors zone (bandeau haut) : sans effet")
            swipe(1200, 900, y=170); check(cur() == "boutons", "swipe gauche sur le bandeau compact → boutons (" + cur() + ")")
            swipe(900, 1000, y=170, dy=120); check(cur() == "boutons", "geste trop vertical : refusé")
            swipe(900, 960, y=170); check(cur() == "boutons", "geste trop court : refusé")
            swipe(900, 1200, y=170); check(cur() == "medias", "swipe droite → page précédente (" + cur() + ")")
            for _ in range(4): swipe(1200, 900, y=170)
            check(cur() == "course", "boucle : 4 swipes depuis médias reviennent à course (" + cur() + ")")
            page.click('.en-tab[data-page=classement]'); page.wait_for_timeout(400)
            check(cur() == "classement", "clic onglet avec fondu")
            f2 = json.loads(json.dumps(FRAME)); f2["fuel"]["estimatedLaps"] = 0.6
            page.evaluate("(f) => Endurance.render(f)", f2); page.wait_for_timeout(200)
            check(page.evaluate("getComputedStyle(document.getElementById('en-stand')).display") == "flex", "carburant < 1 tour : bandeau STAND CE TOUR")
            check(page.evaluate("getComputedStyle(document.querySelector('.en-band')).display") == "none", "bandeau compact masqué pendant le STAND")
            page.screenshot(path=str(OUT / "endurance-nav-stand.png"))
            page.evaluate("(f) => Endurance.render(f)", FRAME)
        browser.close()
finally:
    srv.terminate()
    kill_server()
finish()
