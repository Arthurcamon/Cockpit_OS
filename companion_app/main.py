"""
Cockpit OS — App compagnon PC — point d'entrée.

Lancer depuis la racine du projet :
    python -m companion_app.main
(le `sys.path` ci-dessous permet aussi `python companion_app/main.py`
directement, sans dépendre du répertoire de travail courant).
"""

import sys
from pathlib import Path

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

if __name__ == "__main__":
    startup = "--startup" in sys.argv[1:]
    controller = None
    if startup:
        # Démarrage avec Windows : le serveur part TOUT DE SUITE, avant le chargement de l'interface
        # (customtkinter, tray... ≈ 0,6 s) ; les deux s'initialisent en parallèle. Import léger (psutil seul).
        from companion_app.server_control import ServerController
        controller = ServerController()
        controller.start()
    from companion_app.app import run
    run(controller=controller, startup=startup)
