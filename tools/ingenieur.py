"""Rejoue un relevé à travers l'ingénieur, sans serveur ni jeu : la suite de ses messages et son bilan.

    python tools/ingenieur.py            # dernier relevé
    python tools/ingenieur.py <dossier>  # un relevé précis
"""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from core import diag_report, standings  # noqa: E402
from core.engineer import Engineer  # noqa: E402
from core.recorder import SESSION_NAME, record_dir  # noqa: E402


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    if sys.argv[1:]:
        folder = Path(sys.argv[1]) if Path(sys.argv[1]).is_dir() else record_dir() / sys.argv[1]
    else:
        folder = sorted(p for p in record_dir().iterdir() if p.is_dir() and SESSION_NAME.match(p.name))[-1]
    eng, shown, laps = Engineer(), None, 0
    for _, raw in diag_report.read_recording(folder / "telemetrie.jsonl.gz"):
        try:
            frame = json.loads(raw)
        except ValueError:
            continue
        standings.apply(frame)
        eng.ingest(frame)
        clock = str(frame.get("timestamp", ""))[11:19]
        if len(eng.laps) > laps:
            x = eng.laps[-1]
            print(f"{clock}   tour {x['n']} : {x['time']} s · carburant {x['fuel'] and round(x['fuel'], 2)} L · énergie {x['ve'] and round(x['ve'], 2)} % · "
                  f"{'propre' if x['clean'] else 'écarté des chronos'}")
        laps = len(eng.laps)
        m = eng.state()["message"]
        key = m and (m["key"], m["title"])
        if key != shown:
            shown = key
            print(f"{clock} " + (f"[{m['level']:5}] {m['title']} — {m['reason']}" if m else "(aucun message)"))
    st = eng.state()
    print("\nBilan :", st["session"], st["track"], "·", st["laps"], "tours retenus")
    print(json.dumps(st["values"], ensure_ascii=False))


if __name__ == "__main__":
    main()
