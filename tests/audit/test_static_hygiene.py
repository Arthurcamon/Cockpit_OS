"""AUDIT — hygiène statique (phase 4, lot A, MNT-07) : analyse AST de la COPIE de l'application, sans rien exécuter.

Détecte le motif qui a fait échouer le compagnon (`companion_app/tabs/macros_tab.py`) : une fonction anonyme ou imbriquée
créée DANS un bloc `except ... as e:` qui référence `e`. Python supprime `e` à la sortie du bloc : quand la fonction
s'exécute plus tard (ex. `widget.after(0, lambda: ... e ...)`), elle lève `NameError` et le message d'erreur n'apparaît jamais.
"""
import ast

import _hermetic as H
from _hermetic import check

H.use_sandbox()
root = H.sandbox()
offenders = []
scanned = 0
for d in ("core", "services", "fanatec", "companion_app"):
    for path in (root / d).rglob("*.py"):
        scanned += 1
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        for node in ast.walk(tree):
            if isinstance(node, ast.ExceptHandler) and node.name:
                for stmt in node.body:
                    for inner in ast.walk(stmt):
                        if isinstance(inner, (ast.Lambda, ast.FunctionDef, ast.AsyncFunctionDef)):
                            body = inner.body if isinstance(inner.body, list) else [inner.body]
                            used = {n.id for b in body for n in ast.walk(b) if isinstance(n, ast.Name) and isinstance(n.ctx, ast.Load)}
                            if node.name in used:
                                offenders.append(f"{path.relative_to(root)}:{inner.lineno} référence « {node.name} » dans une fonction créée dans un bloc except")
check(scanned > 40, f"{scanned} fichiers Python analysés (core, services, fanatec, companion_app)")
check(not offenders, f"MNT-07 : aucune fonction différée ne référence la variable d'un bloc `except … as e` ({offenders})")
H.finish()
