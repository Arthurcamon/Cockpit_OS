"""AUDIT — télémétrie SimHub (phase 3, test n°7, partie serveur) : validation Pydantic, diffusion, débit soutenu 30 Hz.

En processus (TestClient, sans lancer le lifespan : aucune tâche de fond). L'authentification de la télémétrie est REPORTÉE
(SEC-01) : ce test documente seulement le comportement actuel et la validation des données.
"""
import datetime
import json
import time

import _hermetic as H
from _hermetic import check, note, xfail

H.use_sandbox()
H.quiet()
from fastapi.testclient import TestClient  # noqa: E402

from core.app import create_app  # noqa: E402
from core.telemetry import telemetry_manager  # noqa: E402

client = TestClient(create_app(), base_url="http://127.0.0.1")


def frame(**over):
    f = {"timestamp": datetime.datetime.now().isoformat(), "game": "Test", "gear": "4", "rpm": 7200, "maxRpm": 8500, "speedKmh": 231.5,
         "session": {"lap": 3, "position": 5}, "tires": {"fl": {"temp": 90.0, "wear": 98.0, "compound": "M"}},
         "standings": [{"position": 1, "name": "A", "gap": None, "isPlayer": False}, {"position": 2, "name": "B", "gap": 1.5, "isPlayer": True}]}
    f.update(over)
    return f


print("\n— Validation des trames")
check(client.post("/telemetry/ingest", json=frame()).status_code == 200, "trame valide → 200")
check(client.get("/telemetry/latest").json()["speedKmh"] == 231.5, "/telemetry/latest renvoie la dernière trame")
bad = {"timestamp absent": {k: v for k, v in frame().items() if k != "timestamp"}, "vitesse en texte": frame(speedKmh="abc"), "pneu : température en liste": frame(tires={"fl": {"temp": [1]}}),
       "classement : position en texte": frame(standings=[{"position": "x"}]), "corps non-objet": [1, 2], "session : tour en texte": frame(session={"lap": "x"})}
for name, body in bad.items():
    check(client.post("/telemetry/ingest", json=body).status_code == 422, f"{name} → 422")
check(client.post("/telemetry/ingest", content=b"pas du json", headers={"Content-Type": "application/json"}).status_code == 422, "JSON invalide → 422")
check(client.post("/telemetry/ingest", json=frame(champInconnu=1)).status_code == 200 and "champInconnu" not in client.get("/telemetry/latest").json(), "champ inconnu ignoré (non rediffusé)")
minimal = client.post("/telemetry/ingest", json={"timestamp": "2026-01-01T00:00:00"})
data = client.get("/telemetry/latest").json()
check(minimal.status_code == 200 and data.get("rpm") is None and data.get("gear") is None and data.get("speedKmh") is None,
      "une trame sans donnée : les champs absents valent null (jamais 0 ni une valeur périmée)")
r = client.post("/telemetry/ingest", json=frame(rpm=-5, throttle=1e9, speedKmh=1e12))
note(f"valeurs hors plage physique (rpm=-5, accélérateur=1e9, vitesse=1e12) : acceptées et rediffusées (statut {r.status_code}) — aucune borne côté serveur")

print("\n— Diffusion WebSocket et débit soutenu")
with client.websocket_connect("/ws/telemetry", headers={"host": "127.0.0.1"}) as ws:      # le TestClient impose « testserver » aux WebSocket
    client.post("/telemetry/ingest", json=frame(rpm=1111))
    got = ws.receive_json()
    check(got["rpm"] == 1111 or ws.receive_json()["rpm"] == 1111, "un client /ws/telemetry reçoit la trame ingérée")
    N = 300
    t0 = time.perf_counter()
    for i in range(N):
        client.post("/telemetry/ingest", json=frame(rpm=2000 + i))
    dur = time.perf_counter() - t0
    received = 0
    last = None
    while received < N:
        try:
            last = ws.receive_json()
            received += 1
        except Exception:                                      # noqa: BLE001
            break
    note(f"{N} trames ingérées en {dur:.2f} s ({N / dur:.0f} trames/s) ; {received} reçues par le client WS ; taille d'une trame ≈ {len(json.dumps(frame()))} o")
    check(N / dur >= 60, f"débit d'ingestion ≥ 60 trames/s (2 fois le 30 Hz visé) : {N / dur:.0f}/s")
    check(received == N and last["rpm"] == 2000 + N - 1, f"aucune trame perdue vers un client lecteur ({received}/{N}), dernière valeur correcte")
check(len(telemetry_manager.active_connections) == 0, "après la déconnexion, aucun client de télémétrie résiduel")
H.finish()
