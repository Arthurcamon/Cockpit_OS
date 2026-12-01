"""Contrôle qualité local (« CI locale », audit lot J) : analyse statique puis tests d'audit hermétiques.

    python tests/run_quality.py            # ruff + tests d'audit sans navigateur (≈ 1 min)
    python tests/run_quality.py --full     # ruff + tous les tests d'audit (≈ 6 à 8 min, Edge requis)
    python tests/run_quality.py --lint     # ruff seulement

Aucune action réelle sur le PC (voir tests/audit/README.md) ; n'utilise que le port 8799 sur 127.0.0.1. Les anciens tests
(tests/run_all.py) ne sont pas hermétiques : ils restent à lancer à la main.
"""
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def step(title, cmd):
    print(f"\n=== {title} ===", flush=True)
    return subprocess.run(cmd, cwd=str(ROOT)).returncode == 0


def main():
    results = {}
    results["ruff"] = step("ruff check", [sys.executable, "-m", "ruff", "check", "."])
    if "--lint" not in sys.argv:
        args = [] if "--full" in sys.argv else ["--fast"]
        results["tests d'audit"] = step("tests d'audit", [sys.executable, str(ROOT / "tests" / "audit" / "run_audit_tests.py"), *args])
    print("\n=== Résumé ===")
    for name, ok in results.items():
        print(("OK    " if ok else "ECHEC ") + name)
    return 0 if all(results.values()) else 1


if __name__ == "__main__":
    sys.exit(main())
