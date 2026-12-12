"""Widgets phase 4, préparation (2026-12-12) : lecture des boutons du volant (core/wheel.py) et outil de détection (tools/volant.py).

Aucun volant n'est nécessaire : les rapports sont fabriqués par Windows à partir du descripteur d'un vrai périphérique HID
présent sur le PC (touches multimédia, etc.). Rien n'est envoyé à ce périphérique.
"""
import os
import subprocess
import sys
import tempfile
from pathlib import Path

from _common import ROOT, check, finish
from core import wheel

# ── Appuis et relâchements ──
t = wheel.Buttons()
check(t.update(1, 1, {3}) == [(3, True)], "un bouton appuyé : un événement")
check(t.update(1, 1, {3}) == [], "maintenu : rien de nouveau")
check(t.update(1, 1, {3, 40}) == [(40, True)], "un second bouton (au-delà de 32)")
check(t.update(1, 1, None) == [] and t.update(1, 1, {3, 40}) == [], "rapport sans boutons : l'état ne change pas")
check(t.update(1, 2, {50}) == [(50, True)] and t.update(1, 2, set()) == [(50, False)], "boutons répartis sur deux types de rapports : indépendants")
check(t.update(2, 1, {3}) == [(3, True)], "même numéro sur un autre périphérique : distinct")
check(sorted(t.update(1, 1, set())) == [(3, False), (40, False)], "relâchements")

# ── Libellés ──
d = wheel.Device(handle=1, vid=0x0EB7, pid=0x0006, usage=4, name="Volant d'essai", path="x")
check(d.ident == "0EB7:0006" and "Volant d'essai" in d.label and "0EB7:0006" in d.label, f"identité d'un périphérique ({d.label})")

if sys.platform == "win32":
    # ── Décodage sur un vrai descripteur HID ──
    reader = wheel.Reader(usages=None)                  # None : tous les périphériques HID (pour l'essai de décodage)
    samples = [s for s in (reader.sample(dev) for dev in reader.devices()) if s]
    check(bool(samples), f"au moins un périphérique HID à boutons pour vérifier le décodage ({len(samples)})")
    good = 0
    for dev, page, report_id, buttons, pressed, idle in samples[:5]:
        got = reader.decode(dev.handle, pressed, page)
        none = reader.decode(dev.handle, idle, page)
        good += got == (report_id, set(buttons)) and none == (report_id, set())
    check(good == min(len(samples), 5), f"appui puis relâchement relus correctement ({good}/{min(len(samples), 5)})")
    # ── Écoute : ouverture, attente, fermeture ──
    live = wheel.Reader()
    live.open()
    events = list(live.poll())
    live.close()
    live.close()
    check(isinstance(events, list), "écoute ouverte puis refermée sans erreur")

    # ── Outil ──
    out = Path(tempfile.mkdtemp()) / "essai.txt"
    run = subprocess.run([sys.executable, str(Path(ROOT) / "tools" / "volant.py"), "--duree", "1", "--sortie", str(out)],
                         capture_output=True, text=True, encoding="utf-8", timeout=30, env={**os.environ, "PYTHONUTF8": "1"})
    text = out.read_text(encoding="utf-8") if out.exists() else ""
    check(run.returncode == 0 and "Volants et manettes vus" in run.stdout and "Bilan" in text,
          f"outil : liste, attente, bilan écrit ({run.returncode} {run.stderr[-300:]})")

finish()
