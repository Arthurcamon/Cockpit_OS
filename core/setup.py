"""
Cockpit OS — Endpoints Setup (actions réelles sur les applications du PC)

Même pattern que core/shortcuts.py::system_action (asyncio.to_thread autour
d'un appel bloquant) : la fermeture n'est déclenchée ici QUE par le backend,
jamais depuis le frontend seul — la confirmation (modale plein écran,
web/tabs/setup.html) a lieu côté tablette AVANT cet appel, jamais après.
"""

import asyncio
import os
import platform

from fastapi import APIRouter, Depends, HTTPException

from core.logger import get_logger
from core.shortcuts import verify_token

logger = get_logger(__name__)

router = APIRouter(prefix="/setup", tags=["Setup"], dependencies=[Depends(verify_token)])


def _close_process_sync(pid: int) -> None:
    import psutil

    proc = psutil.Process(pid)
    proc.terminate()
    try:
        proc.wait(timeout=3)
    except psutil.TimeoutExpired:
        proc.kill()


async def _refus_fermeture(pid: int) -> str | None:
    """Audit EXE-04 : raison du refus, ou None. Seule une application AFFICHÉE dans la liste « applications ouvertes »
    peut être fermée ; jamais le serveur lui-même ni ses processus parents (compagnon, console)."""
    import psutil
    from services.process_monitor import process_monitor_service

    if pid == os.getpid():
        return "Cockpit OS ne peut pas se fermer lui-même"
    try:
        if pid in {p.pid for p in psutil.Process().parents()}:
            return "Ce processus lance Cockpit OS (application compagnon ou console) : ferme-le depuis le PC"
    except psutil.Error:
        pass
    state = await process_monitor_service.get_current_state()
    if pid not in {a.get("pid") for a in (state.get("apps") or [])}:
        return f"Le processus {pid} ne fait pas partie des applications ouvertes affichées"
    return None


@router.post("/apps/close/{pid}")
async def close_app(pid: int):
    """Ferme réellement l'application (PID donné) sur le PC."""
    if platform.system() != "Windows":
        raise HTTPException(status_code=501, detail="Fermeture de processus non supportée hors Windows")

    import psutil

    refus = await _refus_fermeture(pid)
    if refus:
        logger.warning(f"[Setup] Fermeture refusée (PID {pid}) : {refus}")
        raise HTTPException(status_code=403, detail=refus)

    logger.info(f"[Setup] Fermeture d'application demandée : PID {pid}")

    try:
        await asyncio.to_thread(_close_process_sync, pid)
    except psutil.NoSuchProcess:
        raise HTTPException(status_code=404, detail=f"Processus {pid} introuvable (déjà fermé ?)")
    except psutil.AccessDenied:
        raise HTTPException(status_code=403, detail=f"Accès refusé pour fermer le processus {pid}")
    except Exception:
        logger.exception(f"[Setup] Échec fermeture processus {pid}")
        raise HTTPException(status_code=500, detail="Échec de la fermeture — voir les logs du PC")

    return {"status": "ok", "pid": pid, "message": "Application fermée"}
