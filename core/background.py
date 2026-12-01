"""
Cockpit OS — Tâches de fond avec référence conservée.

asyncio ne garde qu'une référence FAIBLE sur les tâches créées par create_task : sans autre référence, une tâche
peut être ramassée par le ramasse-miettes avant d'avoir fini (audit ASY-01). `spawn` garde la tâche dans un
ensemble jusqu'à sa fin, journalise toute exception non lue et, si `owner` est fourni, l'ajoute aussi à
l'ensemble de son propriétaire (ex. les tâches d'un client WebSocket, annulées à son départ).
"""

import asyncio
from typing import Coroutine, Optional

from core.logger import get_logger

logger = get_logger(__name__)

_tasks: set[asyncio.Task] = set()


def _finished(task: asyncio.Task) -> None:
    _tasks.discard(task)
    if task.cancelled():
        return
    exc = task.exception()
    if exc is not None:
        logger.error(f"Tâche de fond '{task.get_name()}' terminée par une exception : {exc!r}")


def spawn(coro: Coroutine, *, name: Optional[str] = None, owner: Optional[set] = None) -> asyncio.Task:
    """create_task + référence forte jusqu'à la fin. Doit être appelé depuis la boucle asyncio."""
    task = asyncio.get_running_loop().create_task(coro, name=name)
    _tasks.add(task)
    task.add_done_callback(_finished)
    if owner is not None:
        owner.add(task)
        task.add_done_callback(owner.discard)
    return task
