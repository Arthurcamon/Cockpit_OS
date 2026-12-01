"""Enveloppe pytest des suites d'audit (lot J) : un test pytest par fichier, lancé en sous-processus par run_audit_tests.py.

    python -m pytest tests/audit/pytest_suites.py              # tout
    python -m pytest tests/audit/pytest_suites.py -m "not slow"  # sans navigateur

Les scripts eux-mêmes ne changent pas (ils s'exécutent à l'import et utilisent leur propre `check`). Le sous-processus est
hermétique (copie temporaire de l'application, port 8799 sur 127.0.0.1, modules Windows masqués ou remplacés par des faux).
Un XPASS (défaut disparu alors que le test l'attend encore) fait échouer le test : il faut alors l'activer en `check`.
"""
import subprocess
import sys
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import run_audit_tests as R  # noqa: E402

CASES = [pytest.param(f, id=f[:-3], marks=[pytest.mark.slow] if slow else []) for f, _label, slow in R.AUDIT]
CASES += [pytest.param(f, id=f[:-3] + "-existant") for f, _fk in R.EXISTING]


@pytest.mark.parametrize("filename", CASES)
def test_suite(filename):
    r = subprocess.run([sys.executable, str(HERE / "run_audit_tests.py"), filename], capture_output=True, text=True,
                       encoding="utf-8", errors="replace", timeout=1200)
    out = r.stdout + r.stderr
    assert r.returncode == 0, out[-3000:]
    assert "XPASS (à activer)" not in out, out[-1500:]
