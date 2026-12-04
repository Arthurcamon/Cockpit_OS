"""Boîte noire : la sonde des tablettes (web/js/diag-probe.js) envoie erreurs, écran affiché et textes coupés. Serveur de test."""
import json
import time
import urllib.request

from playwright.sync_api import sync_playwright

from _common import BASE, OUT, TOKEN, check, finish


def api(method, path, body=None):
    req = urllib.request.Request(f"{BASE}{path}{'&' if '?' in path else '?'}token={TOKEN}", method=method, data=body,
                                 headers={"Content-Type": "application/json"} if body else {})
    with urllib.request.urlopen(req, timeout=5) as r:
        return json.loads(r.read() or b"{}")


api("POST", "/api/recorder/auto?enabled=false")
api("POST", "/api/recorder/stop")
with sync_playwright() as p:
    b = p.chromium.launch(channel="msedge", headless=True)
    sam = b.new_page(viewport={"width": 1920, "height": 1200})
    pad = b.new_page(viewport={"width": 768, "height": 954}, has_touch=True)
    sam.goto(f"{BASE}/?token={TOKEN}")
    pad.goto(f"{BASE}/combine?token={TOKEN}")
    sam.wait_for_timeout(1500)
    # une erreur survenue AVANT le relevé doit y figurer quand même
    pad.evaluate("setTimeout(function () { throw new Error('panne-avant'); }, 0)")
    pad.wait_for_timeout(300)
    d = OUT / "recordings" / api("POST", "/api/recorder/start")["file"]
    sam.evaluate("enterAutomobileFullscreen('endurance')")
    pad.wait_for_timeout(500)
    pad.evaluate("setTimeout(function () { throw new Error('panne-essai'); }, 0); console.warn('avertissement-essai')")
    sam.evaluate("document.getElementById('en-stype').textContent = 'texte beaucoup trop long pour sa case'.repeat(4);"
                 "var s = document.getElementById('en-stype').style; s.width = '100px'; s.overflow = 'hidden'; s.whiteSpace = 'nowrap'; s.display = 'block'")
    end = time.time() + 20
    while time.time() < end:                      # la sonde passe toutes les 2 s (10 s au repos)
        sam.wait_for_timeout(1000)
        rows = [json.loads(x) for x in (d / "ecrans.jsonl").read_text(encoding="utf-8").splitlines()] if (d / "ecrans.jsonl").exists() else []
        errs = " ".join(e for r in rows for e in r.get("errors") or [])
        if "panne-essai" in errs and any(r["device"] == "samsung" and r.get("cut") for r in rows) and any(r["device"] == "ipad" and r.get("text") for r in rows):
            break
    pad.evaluate("1")
    b.close()
api("POST", "/api/recorder/stop")
api("POST", "/api/recorder/auto?enabled=true")

by = {}
for r in rows:
    by.setdefault(r["device"], []).append(r)
check(set(by) == {"samsung", "ipad"}, f"les deux tablettes envoient leur rapport ({sorted(by)})")
check("panne-essai" in errs and "avertissement-essai" in errs and "panne-avant" in errs, f"erreurs et avertissements transmis, même antérieurs ({errs[:200]})")
sam_last = [r for r in by.get("samsung", []) if r.get("fields")]
check(bool(sam_last) and sam_last[-1]["tab"] == "endurance" and "en-s-posn" in sam_last[-1]["fields"], "Samsung : onglet affiché et valeurs à l'écran")
check(any("en-stype" in c for r in by.get("samsung", []) for c in r.get("cut") or []), "Samsung : texte coupé repéré")
ipad_last = [r for r in by.get("ipad", []) if r.get("text")]
check(bool(ipad_last) and ipad_last[-1]["size"] == "768x954" and ipad_last[-1]["tab"].startswith("tab-"), f"iPad : taille et onglet ({ipad_last[-1]['tab'] if ipad_last else None})")
finish()
