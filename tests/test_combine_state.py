"""Dash simplifié, phase 1 : zone d'état de l'iPad (pneus 2 × 2, case centrale et électronique selon la catégorie,
fenêtre de réglage). Peinte directement, sans jeu. Spec : docs/ipad/SPEC-dash-simplifie-LMU.md § 5.1, 5.2, 5.4."""
import urllib.request

from playwright.sync_api import sync_playwright

from _common import BASE, OUT, TOKEN, check, finish
from core.telemetry import combine_view

# ── Flux allégé : ce que la zone a besoin de recevoir ──
light = combine_view({"wheel": {"layer": 3}, "fuel": {"liters": 16.9}, "engineer": {"session": "race"}, "playerClass": "HY",
                      "hypercarBatteryPercent": 62, "tires": {"fl": {"carcassTemp": 90, "wear": 80, "compound": "M", "psi": 26}}, "standings": [1]})
check(light["fuel"] == {"liters": 16.9} and light["engineer"] and light["hypercarBatteryPercent"] == 62 and light["playerClass"] == "HY"
      and light["tires"]["fl"]["compound"] == "M" and "standings" not in light and "psi" not in light["tires"]["fl"], "flux iPad : carburant, catégorie, ingénieur ; pas le classement")
check(light["wheel"] == {"layer": 3}, "flux iPad : couche du volant")

ELEC = {"tc": 4, "tcMax": 11, "tcSlip": 5, "tcCut": 3, "abs": 3, "brakeBias": 54.2, "brakeMigration": 2, "frontAntiSway": 4, "rearAntiSway": 1,
        "engineMap": 7, "motorMap": 3, "regenSetting": 5}
VISIBLE = {"HY": ["tc", "tcs", "tcc", "bb", "bbm", "arbf", "arbr"], "LMP2": ["tc", "tcs", "tcc", "bb", "bbm"], "LMP3": ["tc", "tcs", "tcc", "bb", "bbm"],
           "GT3": ["tc", "tcs", "tcc", "abs", "bb"], "GTE": ["tc", "tcs", "tcc", "bb"], None: ["tc", "tcs", "tcc", "abs", "bb", "bbm", "arbf", "arbr"]}


def frame(cat="HY", elec=None, battery=62, fuel=None, damage=None):
    tyre = {"carcassTemp": 88, "wear": 83, "compound": "M"}
    return {"playerClass": cat, "tires": {"fl": dict(tyre, wear=71), "fr": dict(tyre, carcassTemp=91), "rl": dict(tyre, carcassTemp=74), "rr": tyre},
            "electronics": dict(ELEC, **(elec or {})), "fuel": fuel if fuel is not None else {"liters": 16.9, "maxCapacity": 90, "ersPercent": 41},
            "hypercarBatteryPercent": battery, "damage": damage or {}, "engineer": {"session": "race", "values": {"autonomyLaps": 6.4}}}


errors = []
with sync_playwright() as p:
    browser = p.chromium.launch(channel="msedge", headless=True)
    page = browser.new_page(viewport={"width": 768, "height": 1024}, has_touch=True)
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.goto(f"{BASE}/combine?token={TOKEN}")
    page.wait_for_function("window.CombineCourse && window.Combine")
    page.wait_for_timeout(800)
    ev = page.evaluate

    def api(path):
        urllib.request.urlopen(urllib.request.Request(f"{BASE}{path}&token={TOKEN}", method="POST"), timeout=5).read()

    master = browser.new_page()
    master.goto(f"{BASE}/?token={TOKEN}")
    api("/api/race-state/force?state=live")
    page.wait_for_function("getComputedStyle(document.getElementById('app')).display === 'flex'", timeout=15000)
    page.evaluate("Combine.selectTab('course')")
    page.wait_for_function("!document.getElementById('tab-course').classList.contains('standby')", timeout=15000)
    page.wait_for_timeout(800)

    def show(f):
        ev("(f) => window.CombineCourse.paint(f)", f)
        page.wait_for_timeout(120)

    def t(i):
        return ev("(i) => document.getElementById(i).textContent.trim()", i)

    def visible(i):
        return ev("(i) => { var e = document.getElementById(i); return !!e && !!e.getClientRects().length && getComputedStyle(e).visibility !== 'hidden'; }", i)

    def cells():
        return ev("[...document.querySelectorAll('#elec [data-e]')].filter(e => e.getClientRects().length).map(e => e.dataset.e)")

    def cut():
        return ev("""(() => [...document.querySelectorAll('#zone .num, #zone .lab, #zone small, #zone b, #elec .num, #elec .cap')].filter(e => { if (!e.getClientRects().length) return false;
            const box = e.closest('.ty, .mid, .dial, section'), r = e.getBoundingClientRect(), b = box.getBoundingClientRect();
            return r.right > b.right + .5 || r.bottom > b.bottom + .5 || r.left < b.left - .5 || r.top < b.top - .5; }).map(e => e.textContent.trim().slice(0, 24)))()""")

    def small_labels():
        return ev("""[...document.querySelectorAll('#zone .lab, #zone em, #elec .cap')].filter(e => e.getClientRects().length && parseFloat(getComputedStyle(e).fontSize) < 17)
            .map(e => e.textContent.trim())""")

    for cat in ("HY", "LMP2", "LMP3", "GT3", "GTE", None):
        show(frame(cat))
        check(cells() == VISIBLE[cat], f"électronique {cat} : {cells()}")
        check(not cut(), f"{cat} : rien ne sort de sa case ({cut()})")
        page.screenshot(path=str(OUT / f"combine-simplifie-{cat or 'inconnue'}.png"))

    show(frame("HY"))
    check(t("mid-cap") == "Batterie" and t("mid-v") == "62" and t("mid-deploy") == "3" and ev("!document.getElementById('mid-regen')") and not visible("mid-2") and visible("mid-dr"),
          f"Hypercar : batterie et deploy seuls, sans % de VE ni regen ({t('mid-v')} {t('mid-deploy')} {t('mid-2')})")
    check(ev("document.getElementById('mid-bar').style.width") == "62%", "Hypercar : barre de la batterie")
    check(not small_labels(), f"libellés d'au moins 17 px ({small_labels()})")
    # Essai en jeu du 2026-12-11 : la carte moteur (mMotorMap) suit vos réglages, engineMap restait figé à 80 → deploy = carte moteur
    show(frame("HY", elec={"motorMap": None}))
    check(t("mid-deploy") == "7", f"deploy : engineMap faute de carte moteur ({t('mid-deploy')})")
    show(frame("HY", battery=None, elec={"engineMap": None, "motorMap": None, "regenSetting": None}))
    check(t("mid-v") == "—" and t("mid-deploy") == "—" and not visible("mid-2"), "Hypercar sans batterie transmise : « — »")
    show(frame("GT3"))
    check(t("mid-cap") == "Énergie" and t("mid-v") == "41" and visible("mid-2") and t("mid-2") == "6,4" and not visible("mid-dr"), f"GT3 : énergie virtuelle et tours ({t('mid-v')} {t('mid-2')})")
    show(frame("LMP2"))
    check(t("mid-cap") == "Carburant" and t("mid-v") == "16,9" and t("mid-u") == "L" and t("mid-2") == "6,4" and not visible("mid-dr")
          and ev("document.getElementById('mid-bar').style.width") == "19%", f"LMP2 : litres et tours ({t('mid-v')} {t('mid-2')})")
    show(frame(None))
    check(t("mid-cap") == "Batterie", "catégorie inconnue avec batterie et VE : comme une Hypercar")
    show(frame(None, battery=None, fuel={"liters": 30, "maxCapacity": 75}, elec={"tc": 2, "tcSlip": None, "tcCut": None, "abs": None, "brakeMigration": None,
                                                                                  "frontAntiSway": None, "rearAntiSway": None}))
    check(t("mid-cap") == "Carburant" and cells() == ["tc", "bb"] and visible("el-brk") and not visible("el-arb"),
          f"catégorie inconnue : seulement ce que la voiture transmet ({cells()})")

    # Pneus 2 × 2, pas de dégâts sur l'iPad
    show(frame("HY", damage={"aero": 0.4, "suspRR": 0.5, "flatFL": True}))
    pos = ev("[...document.querySelectorAll('#tyres .ty')].map(e => { const r = e.getBoundingClientRect(); return [e.dataset.k, e.querySelector('.lab').textContent, Math.round(r.left), Math.round(r.top)]; })")
    by = {k: (lab, x, y) for k, lab, x, y in pos}
    check(by["fl"][0] == "AVG" and by["fr"][0] == "AVD" and by["rl"][0] == "ARG" and by["rr"][0] == "ARD"
          and by["fl"][1] == by["rl"][1] < by["fr"][1] == by["rr"][1] and by["fl"][2] == by["fr"][2] < by["rl"][2] == by["rr"][2], f"pneus en 2 × 2 ({pos})")
    check(ev("!document.getElementById('damage') && !/Dégâts/.test(document.getElementById('tab-course').textContent)"), "aucun dégât affiché sur l'iPad")
    check(ev("[...document.querySelectorAll('#tyres .ty')].map(e => e.querySelector('.t .num').textContent).join(' ')") == "88 91 74 88"
          and ev("document.querySelector('[data-k=rl]').classList.contains('cold') && document.querySelector('[data-k=fr]').classList.contains(\'hot\') === false"),
          "températures et couleur du froid")

    # Couche multilink du volant, dans la case centrale (2026-12-13)
    ev("window.CombineCourse.reset()")      # pas de fenêtre de réglage (changement de voiture simulé) par-dessus la case
    check(not visible("mid-layer"), "sans couche reçue : pas de pastille")

    def pill():
        return ev("""(() => { const e = document.getElementById('mid-layer'), c = getComputedStyle(e), r = e.getBoundingClientRect(), m = document.getElementById('mid').getBoundingClientRect();
            return [e.textContent, c.backgroundColor, c.color, Math.round(r.height), Math.round(m.bottom - r.bottom)]; })()""")

    for cat in ("HY", "GT3", "LMP2"):
        ev("window.CombineCourse.reset()")
        show(dict(frame(cat), wheel={"layer": 3, "layerName": "LAYER 3", "layerColor": "#FF7800"}))
        got = pill()
        check(visible("mid-layer") and got[:3] == ["LAYER 3", "rgb(255, 120, 0)", "rgb(10, 10, 10)"] and got[3] >= 40 and 0 <= got[4] <= 16 and not cut()
              and ev("(() => { const m = document.getElementById('mid'); return m.scrollHeight <= m.clientHeight + 1; })()"), f"{cat} : pastille de la couche en bas de la case ({got} {cut()} {ev('[document.getElementById(\"mid\").scrollHeight, document.getElementById(\"mid\").clientHeight]')})")
        page.screenshot(path=str(OUT / f"combine-couche-{cat}.png"))
    ev("window.CombineCourse.reset()")
    show(dict(frame("HY"), wheel={"layer": 2, "layerName": "", "layerColor": "#FF2030FF"}))
    got = pill()
    check(got[:3] == ["COUCHE 2", "rgb(32, 48, 255)", "rgb(255, 255, 255)"], f"sans nom, couleur foncée : texte blanc ({got})")
    show(dict(frame("HY"), wheel={"layer": 4, "layerName": None, "layerColor": "rouge"}))
    check(t("mid-layer") == "COUCHE 4" and visible("mid-layer"), f"couleur illisible : la couche reste affichée ({t('mid-layer')!r} {visible('mid-layer')})")
    show(dict(frame("HY"), wheel={"layer": None, "layerName": None, "layerColor": None}))
    check(not visible("mid-layer"), "plus de couche : masquée")

    # Fenêtre de réglage
    show(frame("HY", elec={"tc": 5}))
    check(visible("dial") and t("dial-l") == "TC" and t("dial-from") == "4 →" and t("dial-v") == "5", f"réglage TC 4 → 5 ({t('dial-l')} {t('dial-from')} {t('dial-v')})")
    steps = ev("[document.querySelectorAll('#dial-steps i').length, document.querySelectorAll('#dial-steps i.on').length]")
    check(steps == [11, 5] and t("dial-r") == "5 sur 11", f"échelle des crans ({steps}, {t('dial-r')})")
    check(not cut(), f"fenêtre de réglage : rien ne sort ({cut()})")
    page.screenshot(path=str(OUT / "combine-simplifie-reglage.png"))
    page.wait_for_timeout(2300)
    check(not visible("dial"), "la fenêtre se ferme après 2 s")
    show(frame("HY", elec={"brakeBias": 55.0}))
    check(t("dial-l") == "BB" and t("dial-v") == "55.0" and not visible("dial-steps"), "réglage sans maximum : pas d'échelle")

    # Sans données
    ev("window.CombineCourse.reset()")
    check(t("mid-v") == "—" and ev("document.querySelector('#tyres .ty .bar i').style.width") == "0%" and t("mid-2") == "—", "sans données : « — », rien d'inventé")
    page.close(); master.close(); browser.close()

check(not errors, f"aucune erreur JS ({errors})")
finish()
