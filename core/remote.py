"""
Cockpit OS — Point d'entrée WebSocket de l'onglet Remote (souris + clavier
déportés). Traduit les événements reçus en entrées système réelles via
services/remote_input.py.

SÉCURITÉ — ce canal donne un contrôle total (clavier + souris) du PC : il
utilise EXACTEMENT la même vérification de jeton que le WebSocket principal
`/ws` (core/app.py) — query param `?token=<AUTH_TOKEN>`, fermeture code 1008
si absent/invalide, AVANT `accept()`. Ne pas retirer cette vérification.
"""

import asyncio
import json
import math

from fastapi import APIRouter, WebSocket, WebSocketDisconnect

from core.logger import get_logger
from config import settings  # noqa: F401
from core.security import token_ok
from services.remote_input import remote_input_service, PYNPUT_AVAILABLE

logger = get_logger(__name__)

router = APIRouter(tags=["remote"])

# Filet de sécurité : si rien n'arrive de la tablette pendant ce délai ALORS
# QU'un modificateur (Ctrl/Alt/Maj/Win) est resté en position "maintenu", on
# le relâche de force. Couvre le cas d'une tablette qui perd le réseau (Wi-Fi
# coupé en pleine conduite, tablette éteinte) sans fermeture propre du
# WebSocket : sans ce filet, la touche resterait bloquée enfoncée sur ce PC
# jusqu'au redémarrage du serveur. N'interrompt pas la connexion elle-même.
_IDLE_RELEASE_TIMEOUT_S = 15.0


@router.websocket("/ws/remote")
async def websocket_remote_endpoint(websocket: WebSocket):
    if not token_ok(websocket.query_params.get("token")):
        await websocket.close(code=1008)
        return

    await websocket.accept()
    logger.info("Client Remote connecté")

    # Permet au frontend d'afficher tout de suite un état clair si pynput
    # n'est pas installé sur ce PC, plutôt qu'un badge "PC CONNECTÉ" trompeur
    # qui ne ferait jamais rien (voir remote.js).
    await websocket.send_text(json.dumps({"type": "remote.status", "available": PYNPUT_AVAILABLE}))

    try:
        while True:
            try:
                raw = await asyncio.wait_for(
                    websocket.receive_text(), timeout=_IDLE_RELEASE_TIMEOUT_S
                )
            except asyncio.TimeoutError:
                if remote_input_service.has_held_modifiers:
                    logger.warning(
                        f"Remote inactif depuis {_IDLE_RELEASE_TIMEOUT_S:.0f}s avec un "
                        "modificateur maintenu — relâchement de sécurité"
                    )
                    remote_input_service.release_all_held()
                continue

            try:
                msg = json.loads(raw)
            except (TypeError, ValueError):
                continue
            if isinstance(msg, dict):
                _dispatch(msg)

    except WebSocketDisconnect:
        pass
    except Exception as e:
        logger.warning(f"WebSocket Remote fermé : {e}")
    finally:
        # Filet de sécurité principal : une déconnexion (propre ou non) ne
        # doit jamais laisser une touche modificatrice enfoncée sur ce PC.
        remote_input_service.release_all_held()
        logger.info("Client Remote déconnecté")


def _dispatch(msg: dict) -> None:
    """Actions rapides (mouvement, clic, molette, touche seule) : appelées
    directement — ce sont de simples appels ctypes, pas d'E/S bloquante
    (core/websocket.py::_handle_game_action passe, lui, par un thread).
    Seul `run_shortcut` (plusieurs touches, délais entre étapes) passe par un
    thread, voir plus bas."""
    t = msg.get("type")

    if t == "mouse.move":
        remote_input_service.move(_num(msg.get("dx")), _num(msg.get("dy")))

    elif t == "mouse.click":
        button = msg.get("button") if msg.get("button") in ("right", "middle") else "left"
        # Le clic reste enfoncé ~60 ms (voir remote_input._CLICK_HOLD_S) : dans un
        # thread, pour ne pas figer la boucle asyncio (et les mouvements suivants).
        _run_in_thread(remote_input_service.click, button)

    elif t == "mouse.scroll":
        remote_input_service.scroll(int(_num(msg.get("dy"))))

    elif t == "key.tap":
        char = msg.get("char")
        named = msg.get("named")
        if isinstance(char, str) and char:
            remote_input_service.type_char(char)
        elif isinstance(named, str) and named:
            remote_input_service.tap_named(named)

    elif t == "key.down":
        name = msg.get("name")
        if isinstance(name, str) and name:
            remote_input_service.modifier_down(name)

    elif t == "key.up":
        name = msg.get("name")
        if isinstance(name, str) and name:
            remote_input_service.modifier_up(name)

    elif t == "ping":
        pass    # signe de vie envoyé pendant un Alt+Tab maintenu : réarme le filet d'inactivité (voir plus haut)

    elif t == "shortcut":
        name = msg.get("name")
        if isinstance(name, str) and name:
            # Délais entre étapes (~30ms x jusqu'à 6, voir remote_input.py) :
            # ne doit pas geler la boucle asyncio pendant ce temps.
            _run_in_thread(remote_input_service.run_shortcut, name)


def _run_in_thread(func, *args) -> None:
    """Exécute `func` dans un thread SANS attendre, en lisant son exception (sinon elle n'est jamais journalisée)."""
    future = asyncio.get_running_loop().run_in_executor(None, func, *args)

    def _log(fut):
        if not fut.cancelled() and fut.exception() is not None:
            logger.warning(f"Remote : {getattr(func, '__name__', func)} a échoué : {fut.exception()!r}")
    future.add_done_callback(_log)


# Plus grand déplacement accepté en un message (pixels / crans de molette) : au-delà, la valeur est absurde.
_MAX_STEP = 10000.0


def _num(v) -> float:
    """Nombre fini et borné, sinon 0. `json.loads` accepte NaN / Infinity, que `int()` refuse en levant une
    exception qui fermait toute la connexion Remote (audit ASY-07)."""
    if isinstance(v, bool):
        return 0.0
    try:
        f = float(v)
    except (TypeError, ValueError, OverflowError):
        return 0.0
    if not math.isfinite(f):
        return 0.0
    return max(-_MAX_STEP, min(_MAX_STEP, f))
