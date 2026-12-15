"""
Cockpit OS — Point d'entrée principal
Lance le serveur FastAPI et initialise tous les services.
"""

import logging

import uvicorn

from config import settings
from core.logger import get_logger
from core.app import create_app

logger = get_logger(__name__)


# Requêtes répétées en permanence (une par trame du jeu, plus celles de l'app compagnon) : les écrire, puis les
# afficher dans l'app compagnon, coûtait du processeur pendant les séances. Les erreurs et les actions restent.
_ROUTINE_PATHS = ("/telemetry/ingest", "/api/race-state", "/api/recorder", "/api/devices")


def _not_routine(record: logging.LogRecord) -> bool:
    try:
        _client, _method, path, _version, status = record.args
    except (TypeError, ValueError):
        return True
    return status >= 400 or path.split("?")[0] not in _ROUTINE_PATHS


def build_config(app) -> uvicorn.Config:
    """Configuration d'Uvicorn (séparée de main() pour pouvoir être vérifiée sans lancer le serveur)."""
    config = uvicorn.Config(
        app=app,
        host=settings.HOST,
        port=settings.PORT,
        log_level="info" if not settings.DEBUG else "debug",
        # Pings WebSocket de protocole (le navigateur répond tout seul, sans code côté page) : une connexion
        # morte (tablette en veille, Wi-Fi coupé sans fermeture du socket) est retirée au lieu de rester
        # comptée comme client — ce qui maintenait les sondages média/audio/jeu et le netsh du Wi-Fi pour
        # personne (audit ASY-04). Le délai large (WS_PING_TIMEOUT) tolère un appel Windows qui occupe la boucle.
        # Pas de rechargement automatique : il n'agit que via uvicorn.run() avec une chaîne d'import, jamais avec
        # Server.run() (audit ASY-05) ; Ctrl+C et l'arrêt système sont gérés par Uvicorn lui-même.
        ws_ping_interval=settings.WS_PING_INTERVAL,
        ws_ping_timeout=settings.WS_PING_TIMEOUT,
    )
    logging.getLogger("uvicorn.access").addFilter(_not_routine)   # après Config, qui configure les journaux
    return config


def main():
    """Point d'entrée principal de Cockpit OS."""
    logger.info("=" * 50)
    logger.info("  Cockpit OS — Démarrage")
    logger.info(f"  Serveur : http://{settings.HOST}:{settings.PORT}")
    logger.info(f"  Mode debug : {settings.DEBUG}")
    logger.info("  Lien d'accès (à mettre en favori sur la tablette) :")
    logger.info(f"    http://<ip-de-ce-pc>:{settings.PORT}/?token={settings.AUTH_TOKEN}")
    logger.info("=" * 50)

    # Création de l'application FastAPI
    app = create_app()

    # Configuration du serveur uvicorn
    config = build_config(app)

    server = uvicorn.Server(config)

    try:
        server.run()
    except KeyboardInterrupt:
        logger.info("Cockpit OS arrêté proprement.")


if __name__ == "__main__":
    main()
