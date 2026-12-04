"""
WebSocket /ws/fanatec — pousse l'état de la base à la page Fanatec du dashboard
Endurance, seulement quand il change (voir service.FanatecService.run).

Même authentification que /ws et /ws/remote : `?token=<AUTH_TOKEN>`, fermeture
1008 avant `accept()` si le jeton est absent ou invalide.

Commandes acceptées :
  {"type": "fanatec.profile.select", "file": "Nom.pws" | null}
→ choix manuel du profil (niveau 4). Ne touche ni à la base ni à aucun fichier.
  {"type": "fanatec.set", "key": "ffb", "value": 61, "id": 12}
→ UN pas d'un réglage (sous-étape B). Le serveur valide (plage, un seul pas,
  base connectée, pas de verrou), met en file, écrit et vérifie ; le résultat
  revient dans un message {"type": "fanatec.result", "id", "key", "status", ...}.
  {"type": "fanatec.unlock"}
→ réactivation manuelle des écritures après une anomalie.
  {"type": "fanatec.save", "file": "Nom.pws", "keys": ["ffb", ...], "id": 3, "ack": "voiture"}
→ sous-étape C : écrit dans le .pws les écarts montrés à l'utilisateur (refusé si
  l'état a changé depuis). Résultat : {"type": "fanatec.saveResult", ...}.
  {"type": "fanatec.revert", "file": "Nom.pws", "id": 4, "ack": "voiture"}
→ sous-étape C : ramène la base aux valeurs du .pws, un pas à la fois (file d'écriture).
  {"type": "fanatec.ramp", "key": "sen", "target": 540, "id": 7}
→ D2b : amène la rotation à la valeur demandée PAS À PAS (rotation seulement). Progression {"type": "fanatec.ramp",
  "active", "from", "target", "value", "done", "total"} à tous, puis {"type": "fanatec.rampResult", ...}. S'arrête avec
  {"type": "fanatec.ramp.cancel"} (n'importe quel écran), si l'écran demandeur se déconnecte, ou à la moindre anomalie.
  {"type": "fanatec.favorites.set", "key": "ffb", "on": true}
→ réglage favori ajouté / retiré (préférence d'affichage, fanatec/favorites.py ; rien n'est écrit sur la base). La liste
  {"type": "fanatec.favorites", "keys": [...]} est envoyée à la connexion puis à tous après chaque changement.
  `ack` = méthode d'identification affichée à l'utilisateur ; obligatoire (et égale à la méthode courante) quand le
  profil vient de la télémétrie (« voiture » / « equipe »), sinon refus « confirm » (audit FAN-02).
"""

import asyncio
import json

from fastapi import APIRouter, WebSocket, WebSocketDisconnect

from config import settings  # noqa: F401
from core.security import token_ok
from core.logger import get_logger
from fanatec import favorites
from fanatec.service import fanatec_service

logger = get_logger(__name__)

router = APIRouter(tags=["fanatec"])


@router.websocket("/ws/fanatec")
async def websocket_fanatec_endpoint(websocket: WebSocket):
    if not token_ok(websocket.query_params.get("token")):
        await websocket.close(code=1008)
        return
    await websocket.accept()
    fanatec_service.add_listener(websocket)
    try:
        await websocket.send_text(json.dumps(fanatec_service.state))
        await websocket.send_text(json.dumps(await asyncio.to_thread(favorites.message)))
        ramp = fanatec_service.ramp_message()
        if ramp["active"]:                        # un écran qui arrive pendant un changement le voit et peut l'arrêter
            await websocket.send_text(json.dumps(ramp))
        while True:
            raw = await websocket.receive_text()
            try:
                msg = json.loads(raw)
            except ValueError:
                continue
            if not isinstance(msg, dict):
                continue
            kind = msg.get("type")
            if kind == "fanatec.profile.select":
                file = msg.get("file")
                await asyncio.to_thread(fanatec_service.select_profile, file if isinstance(file, str) else None)
                await fanatec_service.broadcast()
            elif kind == "fanatec.set":
                refused = fanatec_service.submit(msg.get("key"), msg.get("value"), msg.get("id"))
                if refused:                       # refus immédiat : rien n'est mis en file
                    await fanatec_service.broadcast_json(refused)
            elif kind == "fanatec.ramp":
                refused = fanatec_service.submit_ramp(msg.get("key"), msg.get("target"), msg.get("id"), owner=websocket)
                if refused:
                    await websocket.send_text(json.dumps(refused))
            elif kind == "fanatec.ramp.cancel":
                fanatec_service.cancel_ramp()
            elif kind == "fanatec.favorites.set":
                keys = await asyncio.to_thread(favorites.set_favorite, msg.get("key"), msg.get("on"))
                if keys is None:                  # refus : l'écran qui a demandé reçoit la liste réelle
                    await websocket.send_text(json.dumps(await asyncio.to_thread(favorites.message)))
                else:
                    await fanatec_service.broadcast_json(favorites.message(keys))
            elif kind == "fanatec.unlock":
                await asyncio.to_thread(fanatec_service.unlock)
                await fanatec_service.broadcast()
            elif kind == "fanatec.save":
                result = await asyncio.to_thread(
                    fanatec_service.save_profile, msg.get("file"), msg.get("keys"), msg.get("id"), msg.get("ack"))
                await fanatec_service.broadcast_json(result)
                await fanatec_service.broadcast()
            elif kind == "fanatec.revert":
                refused = fanatec_service.submit_revert(msg.get("file"), msg.get("id"), msg.get("ack"))
                if refused:
                    await fanatec_service.broadcast_json(refused)
    except WebSocketDisconnect:
        pass
    except Exception as e:
        logger.warning(f"WebSocket Fanatec fermé : {e}")
    finally:
        fanatec_service.remove_listener(websocket)
