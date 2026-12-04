"""Rejoue un relevé vers un serveur, sans lancer le jeu.

    python tools/rejouer.py <dossier du relevé> [--url http://127.0.0.1:8000/telemetry/ingest] [--vitesse 1] [--depuis 0]
"""
import argparse
import sys
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from config import settings  # noqa: E402
from core import diag_report  # noqa: E402
from core.recorder import record_dir  # noqa: E402


def main():
    p = argparse.ArgumentParser(description="Rejoue un relevé de la boîte noire.")
    p.add_argument("releve")
    p.add_argument("--url", default=f"http://127.0.0.1:{settings.PORT}/telemetry/ingest")
    p.add_argument("--vitesse", type=float, default=1.0)
    p.add_argument("--depuis", type=float, default=0.0)
    a = p.parse_args()
    folder = Path(a.releve) if Path(a.releve).is_dir() else record_dir() / a.releve
    refused = [0]

    def post(raw):
        req = urllib.request.Request(a.url, data=raw.encode("utf-8"), headers={"Content-Type": "application/json"}, method="POST")
        try:
            urllib.request.urlopen(req, timeout=3).read()
        except urllib.error.HTTPError:
            refused[0] += 1

    n = diag_report.replay(folder / "telemetrie.jsonl.gz", post, speed=a.vitesse, start=a.depuis)
    print(f"{n} trames envoyées, {refused[0]} refusées par le serveur.")


if __name__ == "__main__":
    main()
