"""Endurance R3b : carte du circuit. Le serveur enregistre le tracé au premier tour (positions envoyées par le plugin), la page
dessine ce tracé et place les voitures. Trames factices POSTées au vrai serveur de test (tracés écrits dans tests/.output/tracks,
jamais dans data/tracks) : aucun jeu requis.
"""
import json
import math
import time
import urllib.parse
import urllib.request

from playwright.sync_api import sync_playwright

from _common import BASE, OUT, TOKEN, check, finish

errors = []
TRACK = "Circuit de Test é-%d" % int(time.time())          # nom unique : jamais de tracé déjà enregistré
TRACK_DIR = OUT / "tracks"


def api(path):
    sep = "&" if "?" in path else "?"
    return json.loads(urllib.request.urlopen(f"{BASE}{path}{sep}token={TOKEN}").read())


def track_api(name):
    return api("/api/track-map?track=" + urllib.parse.quote(name))


def post(frame):
    f = dict(frame); f["timestamp"] = time.time()
    r = urllib.request.Request(BASE + "/telemetry/ingest", data=json.dumps(f).encode(), method="POST", headers={"Content-Type": "application/json"})
    urllib.request.urlopen(r).read()


def lap_frame(pct, in_pit=False, name=TRACK):
    return {"session": {"trackName": name}, "isInPit": in_pit,
            "trackMap": {"playerPct": pct, "playerX": 1000 * math.cos(2 * math.pi * pct), "playerZ": 600 * math.sin(2 * math.pi * pct)}}


# ── Serveur : enregistrement du tracé ──
check(track_api("")["status"] == "unknown", "sans nom de circuit : « unknown »")
check(track_api(TRACK)["status"] == "recording" and track_api(TRACK)["points"] == [], "circuit jamais roulé : « recording », aucun point")
for k in range(0, 100):                                     # un quart de tour
    post(lap_frame(k / 400 + 0.0001))
d = track_api(TRACK)
check(d["status"] == "recording" and 0.2 < d["progress"] < 0.3, f"un quart de tour : enregistrement en cours ({d.get('progress')})")
post(lap_frame(0.5, in_pit=True) | {})                       # aux stands : ignoré (ne remplit pas de tranche)
check(abs(track_api(TRACK)["progress"] - d["progress"]) < 0.005, "passage aux stands : ignoré")
post(lap_frame(100 / 400 + 0.0001)); post(lap_frame(100 / 400 + 0.0002))   # voiture presque arrêtée : une seule tranche compte
for k in range(101, 400):
    post(lap_frame(k / 400 + 0.0001))
d = track_api(TRACK)
check(d["status"] == "ready" and len(d["points"]) == 400, f"tour complet : tracé « ready » de 400 points ({d['status']}, {len(d['points'])})")
p0, p100 = d["points"][0], d["points"][100]
check(abs(p0[0] - 1000) < 5 and abs(p0[1]) < 20 and abs(p100[0]) < 20 and abs(p100[1] - 600) < 5, f"points à la bonne position sur la piste ({p0}, {p100})")
files = list(TRACK_DIR.glob("*.json"))
check(any("circuit-de-test-e" in f.name for f in files), f"fichier écrit dans tests/.output/tracks ({[f.name for f in files][-1:]})")
post(lap_frame(0.3, name=TRACK)); post({"session": {"trackName": TRACK}, "trackMap": {"playerPct": 0.5, "playerX": 99999, "playerZ": 99999}})
check(track_api(TRACK)["points"][200] == d["points"][200], "tracé enregistré : ne change plus")
other = TRACK + " B"
post(lap_frame(0.1, name=other))
check(track_api(other)["status"] == "recording", "autre circuit : enregistrement indépendant")

# ── Page : carte ──
OPP_PCT = [0.25, 0.5, 0.75, 0.1, 0.9]
OPP_NAME = ["Moi Même", "Pilote A", "Pilote B", "Pilote C", "Pilote D"]
OPP_CLS = ["Hyper", "Hyper", "LMP2_ELMS", "LMGT3", "Hyper"]


def page_frame(track=TRACK, pct=0.25):
    return {"session": {"trackName": track, "type": "Race", "lap": 3},
            "trackMap": {"playerPct": pct, "playerX": 0, "playerZ": 0, "oppPct": json.dumps(OPP_PCT), "oppName": json.dumps(OPP_NAME), "oppClass": json.dumps(OPP_CLS)},
            "standings": [{"position": 1, "name": "Moi Même", "isPlayer": True, "vehicleClass": "Hypercar"}, {"position": 2, "name": "Pilote A", "vehicleClass": "Hypercar"}]}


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

    def render(f, wait=250):
        ev("(f) => Endurance.render(f)", f); page.wait_for_timeout(wait)

    msg = lambda: ev("document.getElementById('en-map-msg').textContent")
    vis = lambda sel: ev(f"[...document.querySelectorAll('#en-map-svg {sel}')].filter(e => e.getAttribute('visibility') === 'visible').length")
    render({})
    check(msg() == "pas de circuit" and not ev("document.getElementById('en-map').classList.contains('has-map')"), f"sans circuit : « pas de circuit » ({msg()})")
    render(page_frame(track=other), 600)
    check("enregistrement" in msg(), f"circuit sans tracé : message d'enregistrement ({msg()})")
    check(ev("document.querySelectorAll('#en-map-svg circle').length > 0 && [...document.querySelectorAll('#en-map-svg circle')].every(c => c.getAttribute('visibility') === 'hidden')"), "sans tracé : aucune voiture dessinée (rien d'inventé)")
    render(page_frame(), 700)
    check(ev("document.getElementById('en-map').classList.contains('has-map')"), "circuit avec tracé : la carte s'affiche")
    check(ev("document.querySelector('#en-map-svg polyline.en-map__path').getAttribute('points').split(' ').length") == 401, "tracé de 400 points, fermé")
    cars = ev("[...document.querySelectorAll('#en-map-svg circle')].filter(c => c.getAttribute('visibility') === 'visible' && c.getAttribute('r') === '6').map(c => [+c.getAttribute('cx'), +c.getAttribute('cy'), c.getAttribute('fill')])")
    check(len(cars) == 4, f"4 autres voitures (le joueur est exclu de la liste) ({len(cars)})")
    fills = sorted(c[2].lower() for c in cars)
    check(fills.count("#ed2630") == 2 and fills.count("#3d8bff") == 1 and fills.count("#f2f2f0") == 1, f"couleurs par catégorie : 2 HY rouges, 1 P2 bleue, 1 GT3 blanche ({fills})")
    me = ev("(() => { const e = document.querySelector('#en-map-svg circle[r=\"8\"]'); return [+e.getAttribute('cx'), +e.getAttribute('cy'), e.getAttribute('visibility')]; })()")
    check(me[2] == "visible" and abs(me[0] - 165) < 6 and me[1] < 80, f"joueur à 25 % du tour : en haut de la carte ({me})")
    check(vis('circle[r="13"]') == 1, "cercle autour du joueur")
    render(page_frame(pct=0.75), 200)
    me = ev("(() => { const e = document.querySelector('#en-map-svg circle[r=\"8\"]'); return [+e.getAttribute('cx'), +e.getAttribute('cy')]; })()")
    check(abs(me[0] - 165) < 6 and me[1] > 150, f"joueur à 75 % : en bas de la carte ({me})")
    box = ev("(() => { const r = document.getElementById('en-map-svg').getBoundingClientRect(); return [r.width, r.height]; })()")
    check(abs(box[0] - 330) < 2 and abs(box[1] - 280) < 2, f"carte de {box[0]:.0f}×{box[1]:.0f} px")
    over = ev("(() => { const r = document.getElementById('en-root'); return [r.scrollHeight, r.clientHeight]; })()")
    check(over[0] <= over[1] + 1, f"la page ne déborde pas avec la carte ({over})")
    cut = ev("(() => { const out = []; document.querySelectorAll('#en-root .en-cright *').forEach(e => { const r = e.getBoundingClientRect(); if (r.width && e.children.length === 0 && e.textContent.trim() && e.scrollWidth > e.clientWidth + 1 && !(e instanceof SVGElement)) out.push(e.id || e.className); }); return out; })()")
    check(not cut, f"colonne droite : aucun texte coupé ({cut[:4]})")
    page.screenshot(path=str(OUT / "endurance-r3b-carte.png"))
    # Données de position mal formées : pas d'exception
    bad = page_frame(); bad["trackMap"]["oppPct"] = "pas du json"; bad["trackMap"]["oppClass"] = None
    render(bad)
    check(vis("circle") == 2, f"tableau illisible : seulement le joueur reste dessiné ({vis('circle')})")
    render({})
    check(msg() == "pas de circuit", "retour sans données : carte vidée")
    browser.close()

check(not errors, f"aucune erreur JS ({errors})")
finish()
