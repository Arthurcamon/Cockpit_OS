"""Essai de détection du volant (widgets phase 4). Sur le PC de jeu :  python tools/volant.py

Affiche les volants et manettes que Windows voit, puis chaque bouton appuyé. Ctrl+C pour terminer (ou --duree en secondes).
Tout est recopié dans data/volant/ (ou --sortie). Rien n'est envoyé au volant ni au jeu.
"""
import argparse
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from core import wheel  # noqa: E402


def main() -> int:
    parser = argparse.ArgumentParser(description="Détection des boutons du volant")
    parser.add_argument("--duree", type=float, default=None, help="arrêt automatique après ce nombre de secondes")
    parser.add_argument("--sortie", type=Path, default=None, help="fichier du compte rendu")
    args = parser.parse_args()
    if sys.platform != "win32":
        print("Cet essai ne fonctionne que sous Windows.")
        return 1
    for stream in (sys.stdout, sys.stderr):
        stream.reconfigure(errors="replace")
    path = args.sortie or ROOT / "data" / "volant" / time.strftime("essai_%Y-%m-%d_%Hh%Mm%S.txt")
    path.parent.mkdir(parents=True, exist_ok=True)
    reader, state, seen, names = wheel.Reader(), wheel.Buttons(), {}, {}
    with path.open("w", encoding="utf-8") as report:
        def say(line: str = "") -> None:
            print(line, flush=True)
            report.write(line + "\n")
            report.flush()

        devices = reader.devices()
        say(f"Volants et manettes vus par Windows : {len(devices)}")
        for d in devices:
            names[d.handle] = d.label
            say(f"  - {d.label}")
        if not devices:
            say("  Aucun. Vérifiez que le volant est allumé, puis relancez.")
        say()
        say("Appuyez sur les boutons que vous comptez utiliser, un par un (Ctrl+C pour terminer).")
        reader.open()
        start = time.monotonic()
        try:
            while args.duree is None or time.monotonic() - start < args.duree:
                for device, report_id, pressed in reader.poll():
                    names[device.handle] = device.label
                    for number, down in state.update(device.handle, report_id, pressed):
                        if down:
                            seen.setdefault(device.handle, set()).add(number)
                        say(f"{time.monotonic() - start:7.2f} s  bouton {number:3d} {'appuyé  ' if down else 'relâché '}  {device.label}")
                time.sleep(0.005)
        except KeyboardInterrupt:
            pass
        finally:
            reader.close()
        say()
        say("Bilan")
        for handle, label in names.items():
            numbers = ", ".join(str(n) for n in sorted(seen.get(handle, ()))) or "aucun"
            say(f"  - {label} : {reader.reports.get(handle, 0)} rapports reçus ; boutons vus : {numbers}")
    print(f"\nCompte rendu : {path}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
