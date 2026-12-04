"""Rapport sur la boîte noire.

    python tools/diagnostic.py              # dernier relevé
    python tools/diagnostic.py <dossier>    # un relevé précis (nom ou chemin)
    python tools/diagnostic.py --liste      # les relevés disponibles
    python tools/diagnostic.py --direct     # ce que voit le serveur en ce moment (état de course, relevé, dernière trame)
"""
import json
import os
import sys
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from config import settings  # noqa: E402
from core import diag_report  # noqa: E402
from core.recorder import SESSION_NAME, record_dir  # noqa: E402

ACTIVE_RULES = Path(os.path.expandvars("%LOCALAPPDATA%")) / "CockpitOsBridge" / "cockpitos_bridge_rules.json"
REFERENCE_RULES = ROOT.parent / "DLL_Simhub" / "livraison" / "cockpitos_bridge_rules.json"


def sessions():
    base = record_dir()
    return sorted(p for p in base.iterdir() if p.is_dir() and SESSION_NAME.match(p.name)) if base.is_dir() else []


def direct():
    for path in ("/api/race-state", "/api/recorder", "/telemetry/latest"):
        url = f"http://127.0.0.1:{settings.PORT}{path}?token={settings.AUTH_TOKEN}"
        print(f"=== {path}")
        try:
            with urllib.request.urlopen(url, timeout=3) as r:
                print(json.dumps(json.load(r), ensure_ascii=False, indent=1)[:6000])
        except OSError as e:
            print("injoignable :", e)


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    args = sys.argv[1:]
    if "--direct" in args:
        return direct()
    found = sessions()
    if "--liste" in args:
        for p in found:
            print(p.name, f"{sum(f.stat().st_size for f in p.iterdir()) / 1e6:.1f} Mo")
        return
    if args:
        target = Path(args[0]) if Path(args[0]).is_dir() else record_dir() / args[0]
    elif found:
        target = found[-1]
    else:
        print("Aucun relevé dans", record_dir())
        return
    report = diag_report.format_report(diag_report.summarize(target), diag_report.rules_gap(ACTIVE_RULES, REFERENCE_RULES))
    (target / "rapport.md").write_text(report, encoding="utf-8")
    print(report)


if __name__ == "__main__":
    main()
