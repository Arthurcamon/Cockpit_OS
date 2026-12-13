"""
Cockpit OS — Gestionnaire WebSocket
Toute la communication temps réel entre le frontend et le backend passe ici.
Le frontend ne communique JAMAIS directement avec les services Python.

Protocole :
  Frontend → Backend : {"type": "media.command", "command": "play"}
  Backend → Frontend : {"type": "media.state", "title": "...", "artist": "...", "status": "playing"}
"""

import asyncio
import json
import math
import time
import uuid
from typing import Awaitable, Callable, Coroutine, Optional

from fastapi import WebSocket, WebSocketDisconnect

from core.background import spawn
from core.logger import get_logger
from core.race_state import race_state
from services.deezer_queue import deezer_queue

logger = get_logger(__name__)

# Flux coûteux côté PC (psutil, énumération de fenêtres, netsh) : un client
# ne les reçoit — et le serveur ne les calcule — que s'il s'y est abonné
# (message "subscribe", envoyé par le frontend selon l'onglet affiché).
SUBSCRIBABLE_TOPICS = {"system", "apps", "wifi", "queue"}      # « queue » : liste complète de la file d'attente (S4)

# Messages « le dernier gagne » : un curseur de volume ou une frappe de recherche envoie des dizaines de messages
# par seconde, seul le plus récent compte. Pendant qu'un message de la même file est en cours de traitement, les
# suivants ne s'empilent pas : le plus récent remplace le message en attente (audit ASY-02).
_LATEST_WINS = {
    ("audio.command", "audio.volume.set"),
    ("audio.command", "audio.app.volume.set"),
    ("deezer.search", ""),
}
# Plafond de messages en cours ou en attente pour un même client ; au-delà, les nouveaux sont refusés.
_MAX_PENDING_PER_CLIENT = 64
_COMMAND_TYPES = {"media.command", "audio.command", "bluetooth.command", "wifi.command"}
_VOLUME_COMMANDS = {"audio.volume.set", "audio.app.volume.set"}

# Chantier combiné iPad, phase 3 (docs/ipad/JOURNAL-combine-ipad.md) : rôle de chaque écran.
# « master » = la tablette Samsung (l'app complète), « slave » = l'iPad combiné, qui ne marche pas sans maître.
# Un client qui ne s'annonce pas (device.hello) reste « master » : l'app existante fonctionne sans changement.
DEVICE_ROLES = {"master", "slave"}
# Messages refusés à un esclave : il n'agit pas sur le clavier (Échap, Alt+F4), le Wi-Fi ni le Bluetooth du PC.
# Les touches de la button box arriveront en phase 5 avec leur propre message, limité à une liste de touches.
_SLAVE_FORBIDDEN = {"game.action", "wifi.command", "bluetooth.command"}
_ID_MAX = 32
# (S3, 2026-11-25) La synchronisation d'onglets Samsung ↔ iPad (scene.set / scene.request / scene.state / scene.goto) est
# retirée : Endurance est une page unique et les onglets de l'iPad sont indépendants (docs/ipad/TRANSITIONS.md, T-20).


def _is_number(value) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value)


def _validate_message(data: dict) -> Optional[str]:
    """Contrôle minimal de la forme d'un message avant de le confier à un service (audit ASY-07).
    Retourne la raison du refus, ou None si le message est acceptable."""
    msg_type = data.get("type")
    if not isinstance(msg_type, str):
        return None                     # type absent ou inconnu : _dispatch_message répond « non reconnu »
    if msg_type in _COMMAND_TYPES:
        command = data.get("command")
        if not isinstance(command, str) or not command or len(command) > 64:
            return "« command » manquant ou invalide"
        if command in _VOLUME_COMMANDS and not _is_number(data.get("value")):
            return "« value » doit être un nombre"
    elif msg_type == "subscribe":
        topics = data.get("topics")
        if topics is not None and (not isinstance(topics, (list, tuple)) or not all(isinstance(t, str) for t in topics)):
            return "« topics » doit être une liste de textes"
    elif msg_type == "device.hello":
        if data.get("role") not in DEVICE_ROLES:
            return "« role » doit valoir « master » ou « slave »"
    elif msg_type == "buttonbox.press":
        button = data.get("button")
        if not isinstance(button, str) or not button or len(button) > _ID_MAX:
            return "« button » manquant ou invalide"
        if data.get("action") not in ("down", "up"):
            return "« action » doit valoir « down » ou « up »"
    elif msg_type.startswith("queue."):
        return _validate_queue_message(msg_type, data)
    elif msg_type == "race.auto_switch":
        if not isinstance(data.get("enabled"), bool):
            return "« enabled » doit valoir true ou false"
    elif msg_type == "buttonbox.set":
        button, key = data.get("button"), data.get("key")
        if not isinstance(button, str) or not button or len(button) > _ID_MAX:
            return "« button » manquant ou invalide"
        if not isinstance(key, str) or not key or len(key) > _ID_MAX:
            return "« key » manquant ou invalide"
    elif msg_type == "buttonbox.keys":
        if not isinstance(data.get("show"), bool):
            return "« show » doit valoir true ou false"
    elif msg_type == "deezer.search":
        query, kind = data.get("query", ""), data.get("filter")
        if not isinstance(query, str) or len(query) > 200:
            return "« query » doit être un texte de 200 caractères au plus"
        if kind is not None and not isinstance(kind, str):
            return "« filter » doit être un texte"
    return None


def _is_index(v) -> bool:
    return isinstance(v, int) and not isinstance(v, bool) and 0 <= v < 100000


def _validate_queue_message(msg_type: str, data: dict) -> Optional[str]:
    """Messages de la file d'attente musicale (S4) : formes contrôlées avant de confier quoi que ce soit au service."""
    if msg_type in ("queue.play", "queue.add"):
        tracks = data.get("tracks")
        if not isinstance(tracks, list) or not tracks or len(tracks) > 2000:
            return "« tracks » doit être une liste de 1 à 2000 pistes"
        if not all(isinstance(t, dict) and t.get("id") not in (None, "") for t in tracks):
            return "chaque piste doit être un objet avec un « id »"
        if msg_type == "queue.play":
            if "index" in data and not _is_index(data.get("index")):
                return "« index » doit être un entier positif"
            if data.get("source") is not None and not isinstance(data.get("source"), dict):
                return "« source » doit être un objet"
        elif data.get("position", "end") not in ("end", "next"):
            return "« position » doit valoir « end » ou « next »"
    elif msg_type in ("queue.jump", "queue.remove"):
        if not _is_index(data.get("index")):
            return "« index » doit être un entier positif"
    elif msg_type == "queue.move":
        if not _is_index(data.get("from")) or not _is_index(data.get("to")):
            return "« from » et « to » doivent être des entiers positifs"
    return None


class WebSocketManager:
    """
    Gère toutes les connexions WebSocket actives.
    Centralise l'envoi de messages à tous les clients connectés, et garde en
    mémoire (non persistant, réinitialisé à chaque redémarrage du serveur)
    {ip, connected_at} par connexion pour l'onglet "Appareils connectés" de
    l'app compagnon (voir GET /api/devices, core/app.py).
    """

    def __init__(self):
        # id de connexion (uuid court) -> {"ws", "ip", "connected_at"}
        self._connections: dict[str, dict] = {}
        # Lettres des touches affichées sur les boutons de l'iPad (bouton « Touches » d'Endurance). Mémoire seulement.
        self.keys_shown: bool = False

    async def connect(self, websocket: WebSocket) -> str:
        """Accepte et enregistre une nouvelle connexion client. Retourne
        l'id généré pour cette connexion (non utilisé par le protocole
        WS lui-même, seulement pour le suivi des appareils)."""
        await websocket.accept()
        conn_id = uuid.uuid4().hex[:12]
        ip = websocket.client.host if websocket.client else "?"
        self._connections[conn_id] = {
            "ws": websocket,
            "ip": ip,
            "connected_at": time.time(),
            "topics": set(),
            "tasks": set(),     # tâches lancées pour ce client (spawn_for), annulées à son départ
            "role": "master",   # voir DEVICE_ROLES ; changé par le message device.hello
            "announced": False, # True après un device.hello (sinon : page qui ne se déclare pas, comptée maître)
        }
        logger.info(f"Client connecté ({ip}, id={conn_id}). Total : {len(self._connections)}")
        return conn_id

    def disconnect(self, websocket: WebSocket) -> None:
        """Supprime une connexion déconnectée de la liste active."""
        conn_id = self._find_id(websocket)
        if conn_id:
            info = self._connections.pop(conn_id)
            self._cancel_tasks(info)
            logger.info(f"Client déconnecté. Total : {len(self._connections)}")
            self._after_departure(info)

    def _after_departure(self, info: dict) -> None:
        """Un maître est parti : prévenir les esclaves (« En attente du maître » s'il n'en reste aucun).
        Le dernier iPad est parti : relâcher toute touche encore maintenue par la button box."""
        try:
            if info.get("role") == "master" and self.has_role("slave"):
                spawn(self.notify_presence(), name="devices-presence")
            if info.get("role") == "slave" and not self.has_role("slave"):
                from services.scancode_input import button_box
                spawn(button_box.release_all(), name="buttonbox-release")
        except RuntimeError:
            pass                        # hors boucle asyncio (arrêt du serveur)

    # ── Rôles maître / esclave (combiné iPad) ──
    def set_role(self, websocket: WebSocket, role: str) -> Optional[str]:
        """Enregistre le rôle annoncé par le client. Retourne l'ancien rôle (None si client inconnu)."""
        conn_id = self._find_id(websocket)
        if conn_id is None:
            return None
        info = self._connections[conn_id]
        previous, info["role"] = info["role"], role
        info["announced"] = True
        if previous != role:
            logger.info(f"Appareil {conn_id} ({info['ip']}) : rôle « {role} »")
        return previous

    def role_of(self, websocket: WebSocket) -> str:
        conn_id = self._find_id(websocket)
        return self._connections[conn_id]["role"] if conn_id else "master"

    def has_role(self, role: str) -> bool:
        return any(info["role"] == role for info in self._connections.values())

    def presence_message(self) -> dict:
        roles = [info["role"] for info in self._connections.values()]
        return {
            "type": "devices.presence",
            "master": "master" in roles,
            "masters": roles.count("master"),
            "slaves": roles.count("slave"),
        }

    async def notify_presence(self) -> None:
        await self.broadcast(self.presence_message(), role="slave")

    @staticmethod
    def _cancel_tasks(info: dict) -> None:
        """Client parti : inutile de finir ce qui était en cours pour lui (chargement de playlist, état initial…)."""
        for task in list(info.get("tasks", ())):
            task.cancel()

    def spawn_for(self, websocket: WebSocket, coro: Coroutine, name: Optional[str] = None) -> Optional[asyncio.Task]:
        """Lance `coro` en tâche de fond rattachée à ce client : référence conservée (ASY-01), annulée s'il part.
        Si le client est déjà parti, la coroutine n'est pas lancée."""
        conn_id = self._find_id(websocket)
        if conn_id is None:
            coro.close()
            return None
        return spawn(coro, name=name, owner=self._connections[conn_id]["tasks"])

    def _find_id(self, websocket: WebSocket) -> Optional[str]:
        for conn_id, info in self._connections.items():
            if info["ws"] is websocket:
                return conn_id
        return None

    async def send_to_client(self, websocket: WebSocket, message: dict) -> None:
        """Envoie un message JSON à un client spécifique."""
        try:
            await websocket.send_text(json.dumps(message))
        except Exception as e:
            logger.warning(f"Erreur lors de l'envoi au client : {e}")

    async def broadcast(self, message: dict, topic: Optional[str] = None, role: Optional[str] = None) -> None:
        """Diffuse un message JSON à tous les clients connectés, ou seulement
        aux abonnés de `topic` et/ou aux clients du rôle `role` si fournis.
        Envois en parallèle : un client lent (téléphone en veille) ne retarde pas les autres."""
        targets = [
            info["ws"] for info in list(self._connections.values())
            if (topic is None or topic in info["topics"]) and (role is None or info["role"] == role)
        ]
        if not targets:
            return

        payload = json.dumps(message)
        results = await asyncio.gather(
            *(ws.send_text(payload) for ws in targets),
            return_exceptions=True,
        )
        for ws, result in zip(targets, results):
            if isinstance(result, Exception):
                self.disconnect(ws)

    def set_topics(self, websocket: WebSocket, topics: set[str]) -> set[str]:
        """Remplace les abonnements du client. Retourne les sujets nouvellement
        ajoutés (à qui envoyer tout de suite l'état courant)."""
        conn_id = self._find_id(websocket)
        if conn_id is None:
            return set()
        info = self._connections[conn_id]
        added = topics - info["topics"]
        info["topics"] = topics
        return added

    def has_subscribers(self, topic: str) -> bool:
        return any(topic in info["topics"] for info in self._connections.values())

    @property
    def client_count(self) -> int:
        """Nombre de clients actuellement connectés."""
        return len(self._connections)

    def list_devices(self) -> list[dict]:
        """Appareils actuellement connectés — voir GET /api/devices."""
        now = time.time()
        return [
            {
                "id": conn_id,
                "ip": info["ip"],
                "connected_at": info["connected_at"],
                "connected_seconds": round(now - info["connected_at"]),
                "role": info["role"],
                "announced": info.get("announced", False),
            }
            for conn_id, info in self._connections.items()
        ]

    async def kick(self, conn_id: str) -> bool:
        """Ferme de force la connexion `conn_id` (voir POST /api/devices/
        {id}/kick, déclenché depuis l'onglet Appareils de l'app compagnon).
        Retourne False si l'id est inconnu (déjà déconnecté entre-temps)."""
        info = self._connections.get(conn_id)
        if info is None:
            return False
        try:
            await info["ws"].close(code=1000)
        except Exception as e:
            logger.debug(f"Fermeture de la connexion {conn_id} lors du kick : {e}")
        if self._connections.pop(conn_id, None) is not None:
            self._after_departure(info)
        self._cancel_tasks(info)
        logger.info(f"Appareil {conn_id} ({info['ip']}) déconnecté de force (kick)")
        return True


# Instance unique partagée dans toute l'application
ws_manager = WebSocketManager()
race_state.set_broadcaster(ws_manager.broadcast)    # état « course » diffusé à toutes les tablettes (core/race_state.py)


def _session_summary():
    from core.engineer import engineer        # import tardif : pas de cycle au chargement
    return engineer.summary()


race_state.set_summary_provider(_session_summary)   # phase 6 : bilan de la dernière séance sur l'écran d'attente
deezer_queue.set_broadcaster(ws_manager.broadcast)  # file d'attente musicale partagée (services/deezer_queue.py)


async def handle_websocket(websocket: WebSocket) -> None:
    """
    Gère le cycle de vie complet d'une connexion WebSocket.
    - Accepte la connexion
    - Traite les messages entrants
    - Gère la déconnexion proprement
    """
    await ws_manager.connect(websocket)

    # Message de bienvenue envoyé au client
    await ws_manager.send_to_client(websocket, {
        "type": "system.connected",
        "message": "Cockpit OS connecté",
        "clients": ws_manager.client_count,
    })
    # État « course » (LIVE / ATTENTE) : instantané à chaque connexion, pour que la tablette sache où on en est
    await ws_manager.send_to_client(websocket, race_state.message(None))
    # File d'attente musicale : état léger à chaque connexion (la liste complète vient avec l'abonnement « queue »)
    await ws_manager.send_to_client(websocket, deezer_queue.state_message())

    # Traitement EN PARALLÈLE des messages de ce client. Avant, ils étaient
    # traités un par un : une seule opération lente (état média Windows figé,
    # recherche Deezer, lecture Wi-Fi) retenait toutes les commandes suivantes
    # de la tablette — volume, lecture, muet — jusqu'à ce qu'elle se termine.
    # L'ordre reste garanti DANS une même file (même type + même commande) :
    # deux réglages de volume successifs s'appliquent toujours dans l'ordre
    # d'envoi, alors qu'ils n'attendent plus une recherche Deezer en cours.
    lanes: dict[str, asyncio.Task] = {}
    running: set[asyncio.Task] = set()      # toutes les tâches en cours, pour les annuler au départ du client
    latest: dict[str, dict] = {}            # file « le dernier gagne » : message en attente par file (ASY-02)
    last_overload_notice = 0.0

    async def process(data: dict) -> None:
        try:
            # Chaque message est isolé : une erreur de traitement ne déconnecte pas le client
            await _dispatch_message(websocket, data)
        except asyncio.CancelledError:
            raise
        except Exception:
            # Détail complet (trace) dans les logs du serveur uniquement :
            # le client reçoit un message générique, sans interne Python.
            logger.exception(f"Erreur lors du traitement du message '{data.get('type')}'")
            await ws_manager.send_to_client(websocket, {
                "type": "error",
                "message": "Erreur interne du serveur — voir les logs du PC",
            })
            # La connexion reste ouverte

    async def run_in_lane(lane: str, previous: Optional[asyncio.Task], data: dict) -> None:
        if previous is not None:
            # Attend la fin du message précédent de la même file, qu'il ait
            # réussi ou non (ses erreurs sont déjà traitées dans sa tâche).
            await asyncio.wait([previous])
        try:
            await process(data)
        finally:
            if lanes.get(lane) is asyncio.current_task():
                del lanes[lane]             # file vide : rien à garder en mémoire

    async def run_latest(lane: str, data: Optional[dict]) -> None:
        """File « le dernier gagne » : traite le message, puis seulement le plus récent arrivé entre-temps."""
        try:
            while data is not None:
                await process(data)
                data = latest.pop(lane, None)   # aucun await entre ce pop et le finally : pas de message perdu
        finally:
            if lanes.get(lane) is asyncio.current_task():
                del lanes[lane]

    try:
        while True:
            # Attente d'un message du client
            raw = await websocket.receive_text()

            try:
                data = json.loads(raw)
            except json.JSONDecodeError:
                logger.warning(f"Message JSON invalide reçu : {raw[:100]}")
                await ws_manager.send_to_client(websocket, {
                    "type": "error",
                    "message": "Format JSON invalide",
                })
                continue  # Connexion conservée — on passe au message suivant

            if not isinstance(data, dict):
                continue

            problem = _validate_message(data)
            if not problem and data.get("type") in _SLAVE_FORBIDDEN and ws_manager.role_of(websocket) == "slave":
                problem = "commande interdite à un écran esclave"
                logger.warning(f"WS [{data.get('type')}] refusé : envoyé par un écran esclave")
            if problem:
                await ws_manager.send_to_client(websocket, {
                    "type": "error",
                    "message": f"Message « {data.get('type')} » invalide : {problem}",
                })
                continue

            msg_type, command = data.get("type", ""), data.get("command", "")
            if not isinstance(msg_type, str):
                msg_type = ""               # valeurs non hachables (liste…) : pas de file spéciale, « non reconnu » plus loin
            if not isinstance(command, str):
                command = ""
            if (msg_type, command if msg_type != "deezer.search" else "") in _LATEST_WINS:
                # Volume d'une application : une file par application, sinon un réglage écraserait celui d'une autre.
                target = f"{data.get('pid')}/{data.get('name') or data.get('app')}" if command == "audio.app.volume.set" else ""
                lane = f"{msg_type}:{command}:{target}"
                if lane in lanes:
                    latest[lane] = data         # remplace le message en attente : seul le plus récent compte
                    continue
                task = asyncio.create_task(run_latest(lane, data))
            else:
                if len(running) >= _MAX_PENDING_PER_CLIENT:
                    now = time.monotonic()
                    if now - last_overload_notice > 1.0:
                        last_overload_notice = now
                        await ws_manager.send_to_client(websocket, {
                            "type": "error",
                            "message": "Trop de commandes en attente — message ignoré",
                        })
                    continue
                lane = f"{msg_type}:{command}"
                task = asyncio.create_task(run_in_lane(lane, lanes.get(lane), data))
            lanes[lane] = task
            running.add(task)
            task.add_done_callback(running.discard)

    except WebSocketDisconnect:
        ws_manager.disconnect(websocket)

    except Exception as e:
        logger.error(f"Erreur WebSocket inattendue : {e}")
        ws_manager.disconnect(websocket)

    finally:
        # Client parti : inutile de finir ce qui était en cours pour lui.
        for task in list(running):
            task.cancel()


async def _handle_media_command(websocket: WebSocket, data: dict) -> None:
    """Commandes média Windows."""
    command = data.get("command", "")
    # Q-03 : « suivant » / « précédent » passent par la file d'attente quand elle est active (notch, Endurance, iPad, Deezer…)
    if command in ("next", "previous"):
        reply = lambda m: ws_manager.send_to_client(websocket, m)
        if await (deezer_queue.next(reply) if command == "next" else deezer_queue.previous(reply)):
            return
    from services.windows_media import windows_media_service
    # C1 : file active → c'est elle qui gère l'aléatoire (le réglage de Deezer n'aurait aucun effet sur son ordre)
    if command == "shuffle.toggle" and await deezer_queue.toggle_shuffle():
        await ws_manager.broadcast(deezer_queue.decorate(await windows_media_service.get_current_state()))
        return
    result = await windows_media_service.handle_command(command, data)
    await ws_manager.broadcast(deezer_queue.decorate(result))


async def _handle_game_action(websocket: WebSocket, data: dict) -> None:
    """Commandes de jeu : Échap, ou « Quitter » (Alt+F4) — envoyées par le service pynput de l'onglet Remote,
    dans un thread (audit EXE-08 / ASY-03). « Quitter » n'est envoyé que si un jeu configuré est lancé ET au
    premier plan : sinon Alt+F4 frapperait n'importe quelle autre fenêtre."""
    from core import shortcuts
    from services import remote_input
    action = data.get("action", "")
    key = data.get("key", "")
    logger.info(f"WS [game.action] -> action={action}, key={key}")

    async def refuse(message: str) -> None:
        logger.warning(f"WS [game.action] refusé ({action}) : {message}")
        await ws_manager.send_to_client(websocket, {"type": "error", "message": message})

    if action == "escape" or key == "Escape":
        shortcut = "escape"
    elif action == "exit":
        shortcut = "close_window"
    else:
        await refuse("Action de jeu inconnue")
        return
    if not remote_input.PYNPUT_AVAILABLE:
        await refuse("Contrôle du clavier indisponible : le module pynput n'est pas installé sur le PC")
        return
    if shortcut == "close_window":
        allowed, reason = await asyncio.to_thread(shortcuts.game_is_foreground_sync)
        if not allowed:
            await refuse(reason)
            return
    await asyncio.to_thread(remote_input.remote_input_service.run_shortcut, shortcut)

    await ws_manager.send_to_client(websocket, {
        "type": "game.action.ack",
        "action": action,
        "status": "ok"
    })


async def _handle_audio_command(websocket: WebSocket, data: dict) -> None:
    """Commandes audio & Bluetooth Windows."""
    from services.windows_audio import windows_audio_service
    cmd = data.get("command", "")
    result = await windows_audio_service.handle_command(data)
    await ws_manager.broadcast(result)
    if cmd not in ("audio.volume.set", "audio.app.volume.set"):
        full_audio_state = await windows_audio_service.get_full_state()
        await ws_manager.broadcast(full_audio_state)


async def _handle_wifi_command(websocket: WebSocket, data: dict) -> None:
    """Commandes Wi-Fi (bascule adaptateur, connexion à un réseau)."""
    from services.wifi_service import wifi_service
    result = await wifi_service.handle_command(data)
    await ws_manager.broadcast(result)
    # Rafraîchit et rediffuse tout de suite (plutôt que d'attendre le prochain
    # tick de _wifi_polling_task) pour un retour visuel rapide après une
    # action explicite — cf. _handle_audio_command, même principe.
    fresh_state = await wifi_service.refresh_state()
    await ws_manager.broadcast(fresh_state)


async def _handle_deezer_search(websocket: WebSocket, data: dict) -> None:
    """Recherche Deezer."""
    from services.deezer_api import deezer_api_service
    results = await deezer_api_service.search(data.get("query", ""), data.get("filter", "track"))
    await ws_manager.send_to_client(websocket, {
        "type": "deezer.search.results",
        "results": results,
        "query": data.get("query", ""),
        "filter": data.get("filter", "track"),
    })


async def _handle_deezer_playlists(websocket: WebSocket, data: dict) -> None:
    """Playlists Deezer."""
    from services.deezer_api import deezer_api_service
    playlists = await deezer_api_service.get_user_playlists()
    await ws_manager.send_to_client(websocket, {
        "type": "deezer.playlists.results",
        "playlists": playlists,
    })


async def _handle_deezer_playlist_tracks(websocket: WebSocket, data: dict) -> None:
    """Morceaux d'une playlist."""
    from services.deezer_api import deezer_api_service
    playlist_id = data.get("playlist_id")

    # 1. Charger et envoyer TRÈS RAPIDEMENT les 100 premiers morceaux pour afficher l'interface instantanément
    try:
        tracks_fast, is_owner = await deezer_api_service.get_playlist_tracks(playlist_id, limit=100)
        await ws_manager.send_to_client(websocket, {
            "type": "deezer.playlist.tracks.results",
            "tracks": tracks_fast,
            "playlist_id": playlist_id,
            "is_owner": is_owner,
            "is_partial": True
        })
    except Exception as e:
        logger.error(f"Erreur lors du chargement rapide de la playlist : {e}")
        tracks_fast, is_owner = [], False

    # 2. Charger l'intégralité en tâche de fond pour ne pas bloquer l'interface
    async def fetch_full_tracks_and_send():
        try:
            tracks_full, is_owner_full = await deezer_api_service.get_playlist_tracks(playlist_id, limit=2000)
            await ws_manager.send_to_client(websocket, {
                "type": "deezer.playlist.tracks.results",
                "tracks": tracks_full,
                "playlist_id": playlist_id,
                "is_owner": is_owner_full,
                "is_partial": False
            })
        except Exception as e:
            logger.error(f"Erreur lors du chargement complet de la playlist en tâche de fond : {e}")

    # Rattachée au client : annulée s'il part (sinon elle téléchargeait jusqu'à 2 000 pistes pour personne).
    ws_manager.spawn_for(websocket, fetch_full_tracks_and_send(), name="deezer-playlist-full")


async def _handle_deezer_play(websocket: WebSocket, data: dict) -> None:
    """Lancer une piste Deezer."""
    await deezer_queue.note_external_play(str(data.get("source") or "piste"))      # Q-07 : hors file → la file se désactive
    try:
        from services.deezer_player import deezer_player_service
        track_id = data.get("track_id")
        title = data.get("title", "")
        source = data.get("source")
        playlist_id = data.get("playlist_id")
        album_id = data.get("album_id")
        index = data.get("index")
        loved_tracks_id = data.get("loved_tracks_id")
        queue_track_ids = data.get("queue_track_ids")

        # Déduction de la source par rétro-compatibilité si non spécifiée
        if not source:
            if playlist_id:
                source = "playlist"
            elif album_id:
                source = "album"
            else:
                source = "search"

        logger.info(f"WS [deezer.play] -> track_id={track_id}, title={title!r}, source={source}, playlist_id={playlist_id}, album_id={album_id}, index={index}")

        result = await deezer_player_service.play_track(
            track_id=track_id,
            title=title,
            source=source,
            playlist_id=playlist_id,
            album_id=album_id,
            index=index,
            loved_tracks_id=loved_tracks_id,
            queue_track_ids=queue_track_ids,
        )
        logger.info(f"WS [deezer.play] <- Résultat CDP : {result}")
        await ws_manager.send_to_client(websocket, result)
    except Exception:
        logger.exception("WS [deezer.play] <- Exception fatale lors du lancement de la piste")
        await ws_manager.send_to_client(websocket, {
            "type": "deezer.player.error",
            "track_id": data.get("track_id"),
            "title": data.get("title", ""),
            "message": "Erreur interne du serveur — voir les logs du PC"
        })


async def _handle_media_state_request(websocket: WebSocket, data: dict) -> None:
    """Demande de l'état média actuel."""
    from services.windows_media import windows_media_service
    state = deezer_queue.decorate(await windows_media_service.get_current_state())
    await ws_manager.send_to_client(websocket, state)


async def _handle_audio_state_request(websocket: WebSocket, data: dict) -> None:
    """Demande de l'état audio actuel."""
    from services.windows_audio import windows_audio_service
    state = await windows_audio_service.get_full_state()
    await ws_manager.send_to_client(websocket, state)


async def _handle_game_state_request(websocket: WebSocket, data: dict) -> None:
    """Jeu en cours (notch du header) — envoyé à chaque (re)connexion."""
    from core import shortcuts
    await ws_manager.send_to_client(websocket, await shortcuts.refresh_game_state())


async def _handle_subscribe(websocket: WebSocket, data: dict) -> None:
    """Remplace les abonnements du client ({"topics": [...]}) et lui envoie
    aussitôt le dernier état connu des sujets nouvellement suivis, sans
    attendre le prochain tick de polling. Envoi en tâche de fond : la
    première lecture Wi-Fi (netsh) prend plusieurs secondes et ne doit pas
    retarder les commandes suivantes de ce client."""
    from services.system_monitor import system_monitor_service
    from services.process_monitor import process_monitor_service
    from services.wifi_service import wifi_service

    topics = {t for t in (data.get("topics") or []) if t in SUBSCRIBABLE_TOPICS}
    added = ws_manager.set_topics(websocket, topics)

    providers = {
        "system": system_monitor_service,
        "apps": process_monitor_service,
        "wifi": wifi_service,
        "queue": deezer_queue,
    }
    async def send_initial(topic: str) -> None:
        try:
            state = await providers[topic].get_current_state()
        except Exception as e:
            logger.error(f"Lecture initiale du sujet '{topic}' impossible : {e}")
            return
        await ws_manager.send_to_client(websocket, state)

    for topic in added:
        ws_manager.spawn_for(websocket, send_initial(topic), name=f"subscribe-{topic}")


async def _handle_deezer_artist_albums(websocket: WebSocket, data: dict) -> None:
    """Albums d'un artiste."""
    from services.deezer_api import deezer_api_service
    albums = await deezer_api_service.get_artist_albums(data.get("artist_id"))
    await ws_manager.send_to_client(websocket, {
        "type": "deezer.artist.albums.results",
        "albums": albums,
        "artist_id": data.get("artist_id"),
    })


async def _handle_deezer_album_tracks(websocket: WebSocket, data: dict) -> None:
    """Morceaux d'un album."""
    from services.deezer_api import deezer_api_service
    tracks = await deezer_api_service.get_album_tracks(data.get("album_id"))
    await ws_manager.send_to_client(websocket, {
        "type": "deezer.album.tracks.results",
        "tracks": tracks,
        "album_id": data.get("album_id"),
    })


async def _handle_device_hello(websocket: WebSocket, data: dict) -> None:
    """Le client annonce son rôle (combiné iPad). Réponse : rôle retenu, présence du maître et scène en cours.
    Les esclaves sont prévenus quand un maître arrive (ou quand un client change de rôle)."""
    role = data["role"]
    previous = ws_manager.set_role(websocket, role)
    if previous is None:
        return
    presence = ws_manager.presence_message()
    presence.pop("type")
    await ws_manager.send_to_client(websocket, {"type": "device.welcome", "role": role, "keys_shown": ws_manager.keys_shown, **presence})
    from core.widgets import widgets
    await ws_manager.send_to_client(websocket, widgets.state())
    from core.wheel_knobs import knobs
    await ws_manager.send_to_client(websocket, knobs.state())
    if role == "slave":
        from services.scancode_input import button_box
        await ws_manager.send_to_client(websocket, button_box.public_config())
    if role == "master" or previous == "master":
        await ws_manager.notify_presence()


# ── File d'attente musicale (S4) : les clients envoient des pistes COMPACTES, le serveur suit la lecture ──
async def _queue_reply(websocket: WebSocket):
    return lambda m: ws_manager.send_to_client(websocket, m)


async def _handle_queue_play(websocket: WebSocket, data: dict) -> None:
    ok = await deezer_queue.start(data["tracks"], data.get("index", 0), data.get("source"), await _queue_reply(websocket))
    if not ok:
        await ws_manager.send_to_client(websocket, {"type": "error", "message": "File d'attente : aucune piste utilisable"})


async def _handle_queue_next(websocket: WebSocket, data: dict) -> None:
    await deezer_queue.next(await _queue_reply(websocket))


async def _handle_queue_previous(websocket: WebSocket, data: dict) -> None:
    await deezer_queue.previous(await _queue_reply(websocket))


async def _handle_queue_jump(websocket: WebSocket, data: dict) -> None:
    if not await deezer_queue.jump(data["index"], await _queue_reply(websocket)):
        await ws_manager.send_to_client(websocket, {"type": "error", "message": "File d'attente : position inconnue"})


async def _handle_queue_add(websocket: WebSocket, data: dict) -> None:
    await deezer_queue.add(data["tracks"], data.get("position", "end"))


async def _handle_queue_remove(websocket: WebSocket, data: dict) -> None:
    await deezer_queue.remove(data["index"], await _queue_reply(websocket))


async def _handle_queue_move(websocket: WebSocket, data: dict) -> None:
    await deezer_queue.move(data["from"], data["to"])


async def _handle_queue_clear(websocket: WebSocket, data: dict) -> None:
    await deezer_queue.clear()


async def _handle_queue_state_request(websocket: WebSocket, data: dict) -> None:
    await ws_manager.send_to_client(websocket, deezer_queue.state_message())


async def _handle_queue_tracks_request(websocket: WebSocket, data: dict) -> None:
    await ws_manager.send_to_client(websocket, deezer_queue.tracks_message())


async def _handle_race_auto_switch(websocket: WebSocket, data: dict) -> None:
    """Case « bascules automatiques » de Réglages (maître seulement) : mémorisée côté serveur, diffusée à tous."""
    if ws_manager.role_of(websocket) != "master":
        await ws_manager.send_to_client(websocket, {"type": "error", "message": "Seul l'écran maître règle les bascules automatiques"})
        return
    await race_state.set_auto_switch(data["enabled"])


async def _handle_voice_enabled(websocket: WebSocket, data: dict) -> None:
    """Case « Annonces vocales » de Réglages (maître seulement, phase 6) : mémorisée sur le PC, renvoyée à tous avec race.state."""
    if ws_manager.role_of(websocket) != "master":
        await ws_manager.send_to_client(websocket, {"type": "error", "message": "Seul l'écran maître règle les annonces vocales"})
        return
    from services.voice import voice
    voice.set_enabled(bool(data.get("enabled")))
    await ws_manager.broadcast(race_state.message(None))


async def _handle_race_state_request(websocket: WebSocket, data: dict) -> None:
    await ws_manager.send_to_client(websocket, race_state.message(None))


async def _handle_buttonbox_keys(websocket: WebSocket, data: dict) -> None:
    """Bouton « Touches » d'Endurance (maître) : affiche / masque les lettres des touches sur les boutons de l'iPad.
    Diffusé à tous (les autres écrans maîtres mettent leur bouton à jour, les esclaves affichent les lettres)."""
    if ws_manager.role_of(websocket) != "master":
        await ws_manager.send_to_client(websocket, {"type": "error", "message": "Seul l'écran maître affiche les touches"})
        return
    ws_manager.keys_shown = bool(data["show"])
    await ws_manager.broadcast({"type": "buttonbox.keys", "show": ws_manager.keys_shown})


async def _handle_buttonbox_settings(websocket: WebSocket, data: dict) -> None:
    """C4 — écran « Button box » des Réglages : demande la liste des boutons et de leurs touches (écran maître)."""
    if ws_manager.role_of(websocket) != "master":
        await ws_manager.send_to_client(websocket, {"type": "error", "message": "Seul l'écran maître règle les touches"})
        return
    from services.scancode_input import button_box
    await ws_manager.send_to_client(websocket, button_box.settings_message())


async def _handle_buttonbox_set(websocket: WebSocket, data: dict) -> None:
    """C4 — change la touche d'un bouton : écran maître seulement, touches limitées à la liste du serveur."""
    if ws_manager.role_of(websocket) != "master":
        await ws_manager.send_to_client(websocket, {"type": "error", "message": "Seul l'écran maître règle les touches"})
        return
    from services.scancode_input import button_box
    ok, reason = await button_box.set_key(data["button"], data["key"])
    await ws_manager.send_to_client(websocket, {"type": "buttonbox.set.result", "button": data["button"], "ok": ok, "reason": reason})
    if ok:
        await ws_manager.broadcast(button_box.public_config())        # lettres sur l'iPad
        await ws_manager.broadcast(button_box.settings_message(), role="master")


async def _handle_buttonbox_press(websocket: WebSocket, data: dict) -> None:
    """Button box du combiné iPad (phase 5) : {"button": id, "action": "down" | "up"} → touche du jeu en code de
    balayage (services/scancode_input.py). Réservé aux écrans esclaves ; refusé si le jeu n'est pas au premier plan.
    Réponse à l'iPad : buttonbox.ack {button, action, ok, reason}."""
    from services.scancode_input import button_box
    button, action = data["button"], data["action"]
    if ws_manager.role_of(websocket) != "slave":
        ok, reason = False, "Button box réservée au combiné iPad"
    else:
        ok, reason = await button_box.press(button, action)
    if not ok:
        logger.info(f"WS [buttonbox.press] {button}/{action} non envoyé : {reason}")
    await ws_manager.send_to_client(websocket, {"type": "buttonbox.ack", "button": button, "action": action, "ok": ok, "reason": reason})


async def _handle_widgets_next(websocket: WebSocket, data: dict) -> None:
    """Widget suivant d'un côté de la Samsung (toucher l'emplacement, ou bouton « Widgets » de l'iPad)."""
    from core.widgets import widgets
    await ws_manager.broadcast(widgets.next(data.get("side")))


async def _handle_widgets_set(websocket: WebSocket, data: dict) -> None:
    """Sélection des widgets (Réglages) : actif, au départ, coup d'œil."""
    from core.widgets import widgets
    await ws_manager.broadcast(widgets.choose(data.get("side"), data.get("widget"), data.get("field"), data.get("value")))


async def _handle_wheel_set(websocket: WebSocket, data: dict) -> None:
    """Réglages › Widgets : couche des molettes du volant, côtés et sens."""
    from core.wheel_knobs import knobs
    await ws_manager.broadcast(knobs.choose(data.get("field"), data.get("value")))


async def _handle_diag_marker(websocket: WebSocket, data: dict) -> None:
    """Bouton « Repère » : marque l'instant dans la boîte noire (dash simplifié, 2026-12-11)."""
    from core.recorder import recorder
    recording = recorder.recording
    if recording:
        recorder.event("repere", appareil=ws_manager.role_of(websocket) or "inconnu")
    await ws_manager.send_to_client(websocket, {"type": "diag.marker.ack", "recording": recording})


# Registre des handlers par type de message. "audio.command" et "bluetooth.command"
# partagent le même handler (windows_audio_service route déjà sur data["command"]).
_HANDLERS: dict[str, Callable[[WebSocket, dict], Awaitable[None]]] = {
    "media.command": _handle_media_command,
    "game.action": _handle_game_action,
    "audio.command": _handle_audio_command,
    "bluetooth.command": _handle_audio_command,
    "wifi.command": _handle_wifi_command,
    "subscribe": _handle_subscribe,
    "game.state.request": _handle_game_state_request,
    "deezer.search": _handle_deezer_search,
    "deezer.playlists": _handle_deezer_playlists,
    "deezer.playlist.tracks": _handle_deezer_playlist_tracks,
    "deezer.play": _handle_deezer_play,
    "media.state.request": _handle_media_state_request,
    "audio.state.request": _handle_audio_state_request,
    "deezer.artist.albums": _handle_deezer_artist_albums,
    "deezer.album.tracks": _handle_deezer_album_tracks,
    "device.hello": _handle_device_hello,
    "buttonbox.press": _handle_buttonbox_press,
    "widgets.next": _handle_widgets_next,
    "widgets.set": _handle_widgets_set,
    "wheel.set": _handle_wheel_set,
    "diag.marker": _handle_diag_marker,
    "buttonbox.keys": _handle_buttonbox_keys,
    "buttonbox.settings.request": _handle_buttonbox_settings,
    "buttonbox.set": _handle_buttonbox_set,
    "race.auto_switch": _handle_race_auto_switch,
    "queue.play": _handle_queue_play,
    "queue.next": _handle_queue_next,
    "queue.previous": _handle_queue_previous,
    "queue.jump": _handle_queue_jump,
    "queue.add": _handle_queue_add,
    "queue.remove": _handle_queue_remove,
    "queue.move": _handle_queue_move,
    "queue.clear": _handle_queue_clear,
    "queue.state.request": _handle_queue_state_request,
    "queue.tracks.request": _handle_queue_tracks_request,
    "race.state.request": _handle_race_state_request,
    "voice.enabled": _handle_voice_enabled,
}


async def _dispatch_message(websocket: WebSocket, data: dict) -> None:
    """
    Aiguille les messages entrants vers le bon service via le registre _HANDLERS.
    """
    msg_type = data.get("type", "")
    if not isinstance(msg_type, str):
        msg_type = ""
    logger.debug(f"Message reçu : {msg_type}")

    handler = _HANDLERS.get(msg_type)
    if handler is None:
        logger.warning(f"Type de message inconnu : {msg_type}")
        await ws_manager.send_to_client(websocket, {
            "type": "error",
            "message": f"Type de message non reconnu : {msg_type}",
        })
        return

    await handler(websocket, data)
