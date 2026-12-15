"""S7 — Onglet Diagnostic du compagnon : logique d'affichage + construction réelle de l'onglet (fenêtre Tk, serveur simulé).

Aucune requête réseau : `_api` est remplacée ; la fenêtre est créée puis détruite.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from _common import check, finish
from companion_app.tabs import diagnostic_tab as dt

diag = {"state": "standby", "natural": "standby", "forced": None, "since_seconds": 12.4, "last_frame_age_ms": 80, "last_coherent_age_ms": None,
        "missing": ["pneus", "circuit"], "frames": 42, "game_running": True, "game_paused": None, "pause_standby": False,
        "enter_live_ms": 250, "enter_standby_ms": 250, "auto_switch": True}
rows = dt.criteria_rows(diag)
check(len(rows) == 7, f"7 lignes : 5 critères + 2 champs du plugin ({len(rows)})")
by = {r[0]: r for r in rows}
check(not by["pneus"][1] and not by["circuit"][1] and by["heure de piste"][1], "critères manquants repérés (pneus, circuit)")
check(by["jeu lancé (plugin)"][1] and by["jeu lancé (plugin)"][2] == "oui", "jeu lancé : oui")
check(by["jeu en pause (plugin)"][2] == "non transmis", "jeu en pause : « non transmis » (ancien plugin)")
rows = dt.criteria_rows(dict(diag, game_paused=True, missing=[]))
check("ignoré" in {r[0]: r for r in rows}["jeu en pause (plugin)"][2], "pause vue mais ignorée tant que le réglage est désactivé")
rows = dt.criteria_rows(dict(diag, game_paused=True, pause_standby=True, missing=["jeu en pause"]))
check(not {r[0]: r for r in rows}["jeu en pause (plugin)"][1], "pause comptée quand le réglage est activé")
check(dt.age_text(None) == "aucune trame reçue" and dt.age_text(80) == "il y a 80 ms" and dt.age_text(12000) == "il y a 12 s", "âge de trame lisible")

# ── Boîte noire ──
st = {"recording": True, "file": "2026-12-04_20h00m00", "frames": 960, "seconds": 192.0, "bytes": 4_100_000, "error": None, "rejected": 0, "auto": True, "folder": "x"}
check(dt.recorder_text(st) == "Enregistrement · 3 min 12 s · 4,1 Mo · 960 trames", f"relevé en cours ({dt.recorder_text(st)})")
check(dt.recorder_text(dict(st, rejected=3)).endswith("3 REFUSÉES"), "trames refusées signalées")
check(dt.recorder_text(dict(st, recording=False)) == "Dernier relevé : 2026-12-04_20h00m00", "dernier relevé")
check(dt.recorder_text(dict(st, recording=False, error="écriture impossible : disque plein")) == "écriture impossible : disque plein", "erreur affichée")
check(dt.recorder_text(dict(st, recording=False, file=None)) == "Aucun relevé", "aucun relevé")

calls = []
def fake_api(method, path, **params):
    calls.append((method, path, params))
    return st if path.startswith("/api/recorder") else diag
dt._api = fake_api

try:
    import customtkinter as ctk
    root = ctk.CTk(); root.geometry("600x500+4000+4000")   # hors écran, mais « affichée » : sinon rien n'est demandé
    frame = ctk.CTkFrame(root); frame.pack()
    class Ctl: state = "running"
    dt.build(frame, Ctl())
    root.after(1500, root.quit)
    root.mainloop()          # les rafraîchissements viennent de threads : la boucle Tk doit tourner
    check(any(c[1] == "/api/race-state" and c[0] == "GET" for c in calls), "l'onglet interroge /api/race-state")
    def walk(w):
        for c in w.winfo_children():
            yield c
            yield from walk(c)
    labels = [c.cget("text") for c in walk(frame) if isinstance(c, ctk.CTkLabel)]
    texts = " | ".join(str(t) for t in labels)
    check("✘  pneus" in texts and "✔  heure de piste" in texts, f"critères affichés ✔ / ✘ ({texts[:80]})")
    check("Boîte noire (relevés de séance)" in texts and "Enregistrement ·" in texts, "carte de la boîte noire affichée")
    buttons = [c.cget("text") for c in walk(frame) if isinstance(c, ctk.CTkButton)]
    check("Arrêter le relevé" in buttons and any(c[1] == "/api/recorder" for c in calls), f"bouton et interrogation du relevé ({buttons})")
    root.destroy()
except Exception as e:  # pas d'affichage disponible
    check(False, f"fenêtre Tk : {e!r}")
finish()
