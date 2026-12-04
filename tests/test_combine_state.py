"""Phase 6 : zone d'état de l'iPad (pneus + case centrale selon la séance, dégâts). Peinte directement, sans jeu."""
import urllib.request

from playwright.sync_api import sync_playwright

from _common import BASE, OUT, TOKEN, check, finish
from core.telemetry import combine_view

# ── Flux allégé : ce que la zone a besoin de recevoir ──
light = combine_view({"fuel": {"liters": 16.9}, "damage": {"aero": 0.1}, "pit": {"damageSeconds": 18}, "engineer": {"session": "race"},
                      "hypercarBatteryPercent": 62, "tires": {"fl": {"carcassTemp": 90, "wear": 80, "compound": "M", "psi": 26}}, "standings": [1]})
check(light["fuel"] == {"liters": 16.9} and light["damage"] and light["pit"] and light["engineer"] and light["hypercarBatteryPercent"] == 62
      and light["tires"]["fl"]["compound"] == "M" and "standings" not in light and "psi" not in light["tires"]["fl"], "flux iPad : carburant, dégâts, ingénieur ; pas le classement")

VALUES = {"autonomyLaps": 6.4, "fuelPerLap": 2.64, "wearPerLap": 0.9, "pitLap": 18, "stops": 1, "lapsRemaining": 20.5}


def frame(session="race", values=None, damage=None, temp=88):
    tyre = {"carcassTemp": temp, "wear": 83, "compound": "M"}
    return {"tires": {"fl": dict(tyre, wear=71), "fr": tyre, "rl": tyre, "rr": tyre}, "electronics": {"tc": 4, "abs": 3, "brakeBias": 54.2},
            "fuel": {"liters": 16.9, "ersPercent": 41}, "hypercarBatteryPercent": 62, "damage": damage or {"aero": 0, "suspRR": 0}, "pit": {"damageSeconds": 18},
            "engineer": {"session": session, "values": dict(VALUES, **(values or {}))}}


errors = []
with sync_playwright() as p:
    browser = p.chromium.launch(channel="msedge", headless=True)
    page = browser.new_page(viewport={"width": 768, "height": 954}, has_touch=True)
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.goto(f"{BASE}/combine?token={TOKEN}")
    page.wait_for_function("window.CombineCourse && window.Combine")
    page.wait_for_timeout(800)
    ev = page.evaluate

    def api(path):
        urllib.request.urlopen(urllib.request.Request(f"{BASE}{path}&token={TOKEN}", method="POST"), timeout=5).read()

    # vraie situation : une tablette principale connectée et la course « en direct » (forcée, sans jeu)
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
        return ev("(i) => document.getElementById(i).textContent", i)

    def cut():
        return ev("""(() => [...document.querySelectorAll('#zone .num, #zone .cap, #zone .tag, #zone .sub, #zone li')].filter(e => { if (!e.getClientRects().length) return false;
            const box = e.closest('.ty, .mid, .damage'), r = e.getBoundingClientRect(), b = box.getBoundingClientRect();
            return r.right > b.right + .5 || r.bottom > b.bottom + .5 || r.left < b.left - .5; }).map(e => e.textContent.trim().slice(0, 24)))()""")

    def visible(i):
        return ev("(i) => { var e = document.getElementById(i); return !!e.getClientRects().length && getComputedStyle(e).visibility !== 'hidden'; }", i)

    button_before = None
    show(frame())
    button_before = ev("Math.round(document.getElementById('bbx').getBoundingClientRect().height)")
    check(ev("document.getElementById('mid').dataset.view") == "race" and t("mid-cap") == "Carburant" and t("mid-v") == "6,4", f"course : tours à bord ({t('mid-v')})")
    check("16,9 L · 2,64 L / tour" in t("mid-sub") and "énergie 41 %" in t("mid-extra") and "batterie 62 %" in t("mid-extra") and t("mid-tag") == "arrêt tour 18", f"course : détail ({t('mid-sub')} · {t('mid-extra')} · {t('mid-tag')})")
    wear = ev("[...document.querySelectorAll('#tyres .ty')].map(e => [e.querySelector('.bar i').style.width, e.querySelector('.w').classList.contains('low')])")
    check(wear[0] == ["71%", True] and wear[1] == ["83%", False], f"barre de gomme restante ({wear[:2]})")
    check(not cut(), f"course : rien ne sort de sa case ({cut()})")
    page.screenshot(path=str(OUT / "combine-etat-course.png"))
    show(frame(values={"stops": 0, "pitLap": None}))
    check(t("mid-tag") == "sans arrêt", "course sans arrêt")

    show(frame("practice"))
    check(t("mid-cap") == "Consommation" and t("mid-v") == "2,64" and "17 L à bord · 6 tours" in t("mid-sub") and t("mid-tag") == "usure 0,9 % / tour", f"essais ({t('mid-sub')} · {t('mid-tag')})")
    check(not cut(), f"essais : rien ne sort ({cut()})")
    page.screenshot(path=str(OUT / "combine-etat-essais.png"))

    show(frame("qualifying", {"autonomyLaps": 3.4, "lapsRemaining": 2.6}))
    check(t("mid-v") == "3" and t("mid-tag") == "suffisant" and t("mid-tag2") == "pneus à température", f"qualification ({t('mid-v')} · {t('mid-tag')} · {t('mid-tag2')})")
    check(ev("document.querySelector('#tyres .ty').classList.contains('ok')"), "qualification : température en vert dans la plage")
    show(frame("qualifying", {"autonomyLaps": 1.2, "lapsRemaining": 2.6}, temp=60))
    check(t("mid-tag") == "juste" and not visible("mid-tag2"), "qualification : carburant juste, pneus froids")
    page.screenshot(path=str(OUT / "combine-etat-qualif.png"))

    show({"tires": None, "engineer": None, "fuel": None})
    check(t("mid-v") == "—" and not visible("mid-tag") and ev("document.querySelector('#tyres .ty .bar i').style.width") == "0%", "sans données : « — », rien d'inventé")

    # ── Dégâts : schéma à l'apparition, 10 s, puis les pneus avec un rappel ; toucher bascule ──
    hit = {"aero": 0.15, "suspRR": 0.44}
    show(frame(damage=hit))
    check(visible("damage") and not visible("tyres"), "choc : le schéma des dégâts remplace les pneus")
    items = ev("[...document.querySelectorAll('#dmg-list li')].map(e => e.textContent)")
    check(items == ["Carrosserie (aéro)15 %", "Suspension ARD44 %", "Réparation au stand≈ 18 s", "Carburant6,4 tours"], f"liste des dégâts ({items})")
    check(not cut() and ev("document.querySelector('#damage [data-part=aero]').classList.contains('hit') && document.querySelector('#damage [data-part=RR]').classList.contains('hit')"), f"zones touchées en orange ({cut()})")
    page.screenshot(path=str(OUT / "combine-etat-degats.png"))
    page.wait_for_timeout(10300)
    show(frame(damage=hit))
    check(visible("tyres") and not visible("damage") and t("mid-dmg") == "Dégâts · toucher", f"après 10 s : les pneus, avec le rappel ({t('mid-dmg')})")
    ev("document.getElementById('zone').click()"); page.wait_for_timeout(150)
    check(visible("damage"), "toucher : retour au schéma")
    ev("document.getElementById('zone').click()"); page.wait_for_timeout(150)
    check(visible("tyres"), "toucher encore : les pneus")
    show(frame(damage={"aero": 0.15, "suspRR": 0.44, "flatFL": True}))
    check(visible("damage") and any("Pneu AVG" in x and "crevé" in x for x in ev("[...document.querySelectorAll('#dmg-list li')].map(e => e.textContent)")), "aggravation (crevaison) : le schéma revient")
    show(frame())
    check(visible("tyres") and not visible("damage") and not visible("mid-dmg"), "après réparation : plus de rappel")
    after = ev("Math.round(document.getElementById('bbx').getBoundingClientRect().height)")
    check(after == button_before and after > 250, f"la button box garde sa taille ({button_before} → {after})")
    api("/api/race-state/force?state=auto")
    browser.close()
check(not errors, f"aucune erreur JS ({errors})")
finish()
