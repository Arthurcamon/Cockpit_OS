# Tests d'audit (phase 3)

Ajouts uniquement : aucun code applicatif n'est modifié. Hermétiques (copie de l'application, token et configuration temporaires, faux modules), sans effet sur le PC.

    python tests/audit/run_audit_tests.py            # tout
    python tests/audit/run_audit_tests.py --fast     # sans navigateur ni performance
    python -m pytest tests/audit/pytest_suites.py    # mêmes suites, un test pytest par fichier (lot J)
    python tests/run_quality.py                      # ruff + tests d'audit sans navigateur (--full : tout)

`XFAIL <ID>` = défaut confirmé par l'audit (référence `findings.md`), n'échoue pas ; `XPASS` = défaut disparu, à activer en `check`.
Documentation complète : `docs/Audit/resultats/tests_ajoutes.md`.
