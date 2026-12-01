"""
Cockpit OS — dossier d'échange avec la tâche planifiée élevée (Bluetooth / Wi-Fi).

Audit EXE-05 : la demande d'action (JSON) et son résultat ne doivent pas transiter par %TEMP%, où n'importe quel
processus du compte peut les déposer ou les remplacer. Après `scripts/setup_admin_task.bat`, le dossier d'échange est
`%ProgramData%\\CockpitOS\\exchange` (ACL : administrateurs et SYSTEM en contrôle total, l'utilisateur en modification).
Tant que ce dossier n'existe pas (tâche installée à l'ancienne), on retombe sur %TEMP% : le comportement reste celui
d'avant et l'ancienne tâche continue de fonctionner.
"""
import os
import tempfile


def exchange_dir() -> str:
    """Dossier où écrire la demande d'action et lire le résultat de la tâche élevée."""
    override = os.environ.get("COCKPIT_EXCHANGE_DIR", "").strip()
    if override:
        return override
    base = os.environ.get("ProgramData", "").strip()
    if base:
        protected = os.path.join(base, "CockpitOS", "exchange")
        if os.path.isdir(protected):
            return protected
    return tempfile.gettempdir()
