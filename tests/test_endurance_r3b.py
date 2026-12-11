"""Endurance R3b : carte du circuit. Le serveur enregistre le tracé au premier tour (positions envoyées par le plugin), la page
dessinait ce tracé (retiré du dash le 2026-12-11 ; le tracé reste enregistré pour un usage futur). Trames factices POSTées au vrai serveur de test (tracés écrits dans tests/.output/tracks,
jamais dans data/tracks) : aucun jeu requis.
"""
import json
import math
import time
import urllib.parse
import urllib.request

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

# La carte n'est plus affichée sur le dash (dash simplifié, phase 2, 2026-12-11) : seule la partie serveur reste testée.

check(not errors, f"aucune erreur JS ({errors})")
finish()
