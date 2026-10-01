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
import time
import uuid
from typing import Awaitable, Callable, Optional

from fastapi import WebSocket, WebSocketDisconnect

from core.logger import get_logger

logger = get_logger(__name__)

# Flux coûteux côté PC (psutil, énumération de fenêtres, netsh) : un client
# ne les reçoit — et le serveur ne les calcule — que s'il s'y est abonné
# (message "subscribe", envoyé par le frontend selon l'onglet affiché).
SUBSCRIBABLE_TOPICS = {"system", "apps", "wifi"}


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
        }
        logger.info(f"Client connecté ({ip}, id={conn_id}). Total : {len(self._connections)}")
        return conn_id

    def disconnect(self, websocket: WebSocket) -> None:
        """Supprime une connexion déconnectée de la liste active."""
        conn_id = self._find_id(websocket)
        if conn_id:
            del self._connections[conn_id]
        logger.info(f"Client déconnecté. Total : {len(self._connections)}")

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

    async def broadcast(self, message: dict, topic: Optional[str] = None) -> None:
        """Diffuse un message JSON à tous les clients connectés, ou seulement
        aux abonnés de `topic` si fourni. Envois en parallèle : un client lent
        (téléphone en veille) ne retarde pas les autres."""
        targets = [
            info["ws"] for info in list(self._connections.values())
            if topic is None or topic in info["topics"]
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
        self._connections.pop(conn_id, None)
        logger.info(f"Appareil {conn_id} ({info['ip']}) déconnecté de force (kick)")
        return True


# Instance unique partagée dans toute l'application
ws_manager = WebSocketManager()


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

            # Chaque message est isolé : une erreur de traitement ne déconnecte pas le client
            try:
                await _dispatch_message(websocket, data)
            except Exception:
                # Détail complet (trace) dans les logs du serveur uniquement :
                # le client reçoit un message générique, sans interne Python.
                logger.exception(f"Erreur lors du traitement du message '{data.get('type')}'")
                await ws_manager.send_to_client(websocket, {
                    "type": "error",
                    "message": "Erreur interne du serveur — voir les logs du PC",
                })
                # La connexion reste ouverte

    except WebSocketDisconnect:
        ws_manager.disconnect(websocket)

    except Exception as e:
        logger.error(f"Erreur WebSocket inattendue : {e}")
        ws_manager.disconnect(websocket)


async def _handle_media_command(websocket: WebSocket, data: dict) -> None:
    """Commandes média Windows."""
    from services.windows_media import windows_media_service
    result = await windows_media_service.handle_command(data.get("command", ""), data)
    await ws_manager.broadcast(result)


async def _handle_game_action(websocket: WebSocket, data: dict) -> None:
    """Commandes de jeu / simulation."""
    action = data.get("action", "")
    key = data.get("key", "")
    logger.info(f"WS [game.action] -> action={action}, key={key}")
    try:
        import pyautogui
        if action == "escape" or key == "Escape":
            pyautogui.press('escape')
        elif action == "exit":
            pyautogui.hotkey('alt', 'f4')
    except Exception as e:
        logger.debug(f"pyautogui non disponible : {e}")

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
    import asyncio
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

    asyncio.create_task(fetch_full_tracks_and_send())


async def _handle_deezer_play(websocket: WebSocket, data: dict) -> None:
    """Lancer une piste Deezer."""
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
    state = await windows_media_service.get_current_state()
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
    }
    async def send_initial(topic: str) -> None:
        try:
            state = await providers[topic].get_current_state()
        except Exception as e:
            logger.error(f"Lecture initiale du sujet '{topic}' impossible : {e}")
            return
        await ws_manager.send_to_client(websocket, state)

    for topic in added:
        asyncio.create_task(send_initial(topic))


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
}


async def _dispatch_message(websocket: WebSocket, data: dict) -> None:
    """
    Aiguille les messages entrants vers le bon service via le registre _HANDLERS.
    """
    msg_type = data.get("type", "")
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
