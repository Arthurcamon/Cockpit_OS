"""Boîte noire (2026-12-04) : enregistreur de séance, résumé / relecture d'un relevé, routes du serveur.

Partie unitaire : dossier temporaire et horloge simulée. Partie serveur : serveur de test (run_all), relevés dans tests/.output.
"""
import gzip
import json
import tempfile
import time
import urllib.error
import urllib.request
from pathlib import Path

from _common import BASE, OUT, TOKEN, check, finish
from core import diag_report
from core.recorder import Recorder


class Clock:
    t = 100.0

    def __call__(self):
        return self.t


def lines(p):
    return [json.loads(x) for x in p.read_text(encoding="utf-8").splitlines() if x]


tmp = Path(tempfile.mkdtemp())
clk = Clock()
rec = Recorder(directory=tmp, clock=clk)

# ── Enregistrement ──
rec.ingest_raw(b'{"timestamp": 0}')
check(not rec.status()["recording"] and not list(tmp.glob("2*")), "hors relevé : rien n'est écrit")
st = rec.start()
session = tmp / st["file"]
check(st["recording"] and session.is_dir() and rec.start()["file"] == st["file"], "démarrage ; un second démarrage garde le même relevé")
rec.ingest_raw(b'{"timestamp": 1, "session": {"type": "Race", "trackName": "Le Mans", "lap": 7}}')
clk.t += 0.05
rec.ingest_raw(b'{"timestamp": 2}')
check(rec.status()["frames"] == 1, "deux trames à 50 ms : une seule gardée")
clk.t += 0.95
rec.ingest_raw(json.dumps({"timestamp": 3, "inconnue": {"x": 1}, "standings": [{"name": "A"}, {"name": "B"}]}).encode())
clk.t += 2.0
rec.ingest_raw(b'{"timestamp": 4, "standings": [{"position": "premier"}]}')
rec.event("essai", valeur=1)
rec.event("repere", appareil="ipad")                     # phase 6 : bouton Repère de l'iPad
rec.client({"device": "ipad", "errors": ["TypeError: x"], "fields": {"lim-l": "activé"}, "cut": []})
rec.client({"device": "ipad", "errors": ["TypeError: x"], "fields": {}, "cut": ["#en-s-pos P12"]})
st = rec.stop()
check(not st["recording"] and st["frames"] == 3, f"arrêt ({st['frames']} trames)")
check(any(e["kind"] == "essai" for e in lines(session / "evenements.jsonl")) and len(lines(session / "ecrans.jsonl")) == 2, "événements et écrans écrits")

# ── Résumé et relecture ──
s = diag_report.summarize(session)
check((s["frames"], s["seconds"], s["rejected"], s["max_standings"]) == (3, 3.0, 1, 2), f"résumé ({s['frames']}, {s['seconds']}, {s['rejected']}, {s['max_standings']})")
check("position" in (s["first_error"] or "") and "inconnue" in s["unknown_keys"], "refus expliqué, clé inconnue signalée")
check(s["session_types"] == ["Race"] and s["tracks"] == ["Le Mans"], "session et circuit")
check(s["fields"]["session.type"]["present"] == 1 and s["fields"]["fuel.liters"]["present"] == 0, "présence des données champ par champ")
check(s["screens"]["ipad"]["errors"] == {"TypeError: x": 2} and "#en-s-pos P12" in s["screens"]["ipad"]["cut"], "erreurs et textes coupés des tablettes")
text = diag_report.format_report(s)
check("Refus" in text and "ipad" in text and "fuel.liters" in text, "rapport lisible en français")
mk = s.get("markers") or []
check(len(mk) == 1 and mk[0]["device"] == "ipad" and mk[0]["t"] == 3.0 and mk[0]["lap"] == 7, f"phase 6 : repère avec l'instant et le tour ({mk})")
check("## Repères" in text and "3 s · tour 7 · ipad" in text, "phase 6 : repères dans le rapport")

sent, waits = [], []
path = session / "telemetrie.jsonl.gz"
check(diag_report.replay(path, sent.append, speed=2, sleep=waits.append) == 3 and waits == [0.5, 1.0], f"relecture deux fois plus vite ({waits})")
check(diag_report.replay(path, sent.append, start=0.5, sleep=lambda x: None) == 2, "relecture à partir d'un instant")
cut = tmp / "tronque.jsonl.gz"
cut.write_bytes(path.read_bytes()[:-10])
check(isinstance(list(diag_report.read_recording(cut)), list), "fichier tronqué (serveur planté) : lu sans erreur")

# ── Automatique : le jeu démarre / s'arrête ──
rec2 = Recorder(directory=tmp / "auto", clock=clk, standby_grace=120)
check(rec2.status()["auto"] is True, "enregistrement automatique activé par défaut")
rec2.tick("standby")
check(not rec2.status()["recording"], "hors course : rien")
rec2.tick("live")
check(rec2.status()["recording"] and rec2.status()["source"] == "auto", "jeu en direct : le relevé démarre seul")
rec2.tick("standby")
clk.t += 60
rec2.tick("standby")
check(rec2.status()["recording"], "pause d'une minute : même relevé")
clk.t += 70
rec2.tick("standby")
check(not rec2.status()["recording"], "deux minutes sans course : relevé fermé")
rec2.set_auto(False)
rec2.tick("live")
check(not rec2.status()["recording"] and Recorder(directory=tmp / "auto").status()["auto"] is False, "automatique désactivé, et le réglage est gardé")
rec2.set_auto(True)
rec2.note_rejected("standings.0.position : type inattendu")
check(rec2.status()["recording"] and rec2.status()["rejected"] == 1, "trame refusée : le relevé démarre même sans « en direct »")
rec2.stop()
rec3 = Recorder(directory=tmp / "manuel", clock=clk)
rec3.start()
rec3.tick("standby")
clk.t += 500
rec3.tick("standby")
check(rec3.status()["recording"], "un relevé lancé à la main n'est pas fermé par l'automatique")
rec3.stop()

# ── Limites ──
r = Recorder(directory=tmp / "lim", clock=clk, max_seconds=10)
r.start()
clk.t += 11
r.ingest_raw(b"{}")
check(not r.status()["recording"] and r.status()["error"] == "arrêt automatique : durée maximale", "arrêt à la durée maximale")
r.tick("live")
check(not r.status()["recording"], "après un arrêt automatique de sécurité, pas de redémarrage pendant la même course")
r = Recorder(directory=tmp / "lim2", clock=clk, max_bytes=1)
r.start()
r.ingest_raw(b'{"timestamp": 1}')
clk.t += 3
r.ingest_raw(b'{"timestamp": 2}')
check(r.status()["error"] == "arrêt automatique : taille maximale", "arrêt à la taille maximale")


class Broken:
    def write(self, *a):
        raise OSError("disque plein")

    def flush(self):
        pass

    def close(self):
        pass


r = Recorder(directory=tmp / "casse", clock=clk)
r.start()
r._tel = Broken()
r.ingest_raw(b"{}")
check(not r.status()["recording"] and r.status()["error"].startswith("écriture impossible"), "disque plein : message, aucune exception")

keep = tmp / "purge"
for name in ("2020-01-01_00h00m00", "2020-01-02_00h00m00", "2020-01-03_00h00m00"):
    (keep / name).mkdir(parents=True)
(keep / "a-garder").mkdir()
r = Recorder(directory=keep, clock=clk, keep_sessions=3)
r.start()
r.stop()
left = sorted(p.name for p in keep.iterdir() if p.is_dir())
check("2020-01-01_00h00m00" not in left and "2020-01-03_00h00m00" in left and "a-garder" in left and len(left) == 4, f"vieux relevés retirés, rien d'autre ({left})")

# ── Règles SimHub ──
(tmp / "a.json").write_text(json.dumps({"rows": [{"key": "x"}]}), encoding="utf-8")
(tmp / "b.json").write_text(json.dumps({"rows": [{"key": "x"}, {"key": "trackMap.oppPct"}]}), encoding="utf-8")
check(diag_report.rules_gap(tmp / "a.json", tmp / "b.json") == ["trackMap.oppPct"] and diag_report.rules_gap(tmp / "absent.json", tmp / "b.json") is None,
      "règles actives comparées à la livraison")


# ── Serveur ──
def call(method, path, body=None, token=True):
    url = BASE + path + (("?token=" + TOKEN) if token else "")
    req = urllib.request.Request(url, method=method, data=body, headers={"Content-Type": "application/json"} if body is not None else {})
    try:
        with urllib.request.urlopen(req, timeout=5) as r:
            return r.status, json.loads(r.read() or b"{}")
    except urllib.error.HTTPError as e:
        return e.code, {}


check(call("GET", "/api/recorder", token=False)[0] in (401, 403) and call("POST", "/api/diag/client", b"{}", token=False)[0] in (401, 403), "routes protégées par le jeton")
call("POST", "/api/recorder/stop")
code, st = call("POST", "/api/recorder/start")
check(code == 200 and st["recording"], "démarrage par l'API")
good = b'{"timestamp": 111111, "marque": "valide"}'
bad = b'{"timestamp": 222222, "standings": [{"position": "premier"}]}'
c1 = call("POST", "/telemetry/ingest", good, token=False)[0]
time.sleep(0.3)
c2 = call("POST", "/telemetry/ingest", bad, token=False)[0]
check((c1, c2) == (200, 422), f"la route d'ingestion répond comme avant ({c1}, {c2})")
code = call("POST", "/api/diag/client", json.dumps({"device": "samsung", "errors": [], "fields": {"a": "1"}, "cut": []}).encode())[0]
check(code == 200 and call("POST", "/api/diag/client", b"x" * 200_000)[0] == 413, "rapport d'écran accepté ; envoi trop gros refusé")
st = call("GET", "/api/recorder")[1]
call("POST", "/api/recorder/stop")
d = OUT / "recordings" / st["file"]
raws = [x for _, x in diag_report.read_recording(d / "telemetrie.jsonl.gz")]
check(any("111111" in x for x in raws) and any("222222" in x for x in raws), "la trame refusée est enregistrée aussi")
ev = lines(d / "evenements.jsonl")
check(any(e["kind"] == "refus" and "position" in e["message"] for e in ev), "motif du refus noté")
check(any(x["device"] == "samsung" for x in lines(d / "ecrans.jsonl")), "écran de la Samsung noté")
finish()
