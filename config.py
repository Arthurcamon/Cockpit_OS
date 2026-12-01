"""
Cockpit OS — Configuration centrale
Toutes les constantes et paramètres de l'application sont définis ici.
"""

import os
import secrets
from dataclasses import dataclass, field
from pathlib import Path

_TOKEN_FILE = Path(__file__).parent / ".cockpit_token"
_DEEZER_USER_FILE = Path(__file__).parent / ".deezer_user_id"


def _load_deezer_user_id() -> str:
    """
    Identifiant du profil Deezer dont on affiche les playlists.
    Priorité : variable d'env DEEZER_USER_ID > fichier local .deezer_user_id (jamais commité) > vide.
    Audit SEC-09 : plus de valeur personnelle codée dans le dépôt. Vide = pas de playlists personnelles
    (la recherche Deezer reste disponible).
    """
    env_id = os.environ.get("DEEZER_USER_ID", "").strip()
    if env_id:
        return env_id
    try:
        return _DEEZER_USER_FILE.read_text(encoding="utf-8").strip()
    except OSError:
        return ""


def _load_or_create_auth_token() -> str:
    """
    Résout le token d'accès à l'app.
    Priorité : variable d'env COCKPIT_TOKEN > fichier local .cockpit_token
    (créé au premier lancement, jamais commité) > génération à la volée.
    Le fichier local garantit que le token reste stable entre redémarrages,
    pour que le favori tablette (avec le token dans l'URL) reste valide.
    """
    env_token = os.environ.get("COCKPIT_TOKEN")
    if env_token:
        return env_token

    if _TOKEN_FILE.exists():
        existing = _TOKEN_FILE.read_text(encoding="utf-8").strip()
        if existing:
            return existing

    new_token = secrets.token_urlsafe(24)
    try:
        _TOKEN_FILE.write_text(new_token, encoding="utf-8")
    except OSError:
        pass  # Répertoire en lecture seule ou autre — token valide pour cette session uniquement
    return new_token


def regenerate_auth_token() -> str:
    """
    Génère un nouveau jeton, l'écrit dans le fichier local (écrasant
    l'ancien) et met à jour `settings.AUTH_TOKEN` en mémoire pour ce
    processus. N'a aucun effet sur un processus serveur déjà démarré tant
    qu'il n'est pas redémarré : celui-ci a lu `AUTH_TOKEN` une fois au
    démarrage (voir `Settings.AUTH_TOKEN` ci-dessous) et le garde en
    mémoire jusqu'à sa prochaine relecture du fichier au prochain lancement.
    """
    new_token = secrets.token_urlsafe(24)
    try:
        _TOKEN_FILE.write_text(new_token, encoding="utf-8")
    except OSError:
        pass  # Répertoire en lecture seule ou autre — nouveau token valide pour cette session uniquement
    settings.AUTH_TOKEN = new_token
    return new_token


@dataclass
class Settings:
    # Serveur
    # Audit SEC-10 : 0.0.0.0 = toutes les interfaces (dont un éventuel VPN). COCKPIT_HOST=<IP de la carte réseau>
    # limite l'écoute à cette seule interface ; la valeur par défaut reste inchangée pour ne pas couper la tablette.
    HOST: str = os.environ.get("COCKPIT_HOST", "").strip() or "0.0.0.0"
    PORT: int = int(os.environ.get("PORT", 8000))
    DEBUG: bool = os.environ.get("DEBUG", "false").lower() == "true"

    # Authentification minimale (accès à la page, au WebSocket et aux routes /shortcuts)
    AUTH_TOKEN: str = field(default_factory=_load_or_create_auth_token)

    # Deezer
    DEEZER_API_BASE: str = "https://api.deezer.com"
    DEEZER_USER_ID: str = field(default_factory=_load_deezer_user_id)
    # OAuth Deezer (prévu pour une future version)
    DEEZER_APP_ID: str = os.environ.get("DEEZER_APP_ID", "")
    DEEZER_SECRET: str = os.environ.get("DEEZER_SECRET", "")

    # WebSocket
    # Pings WebSocket de protocole (voir main.py::build_config). Délai de réponse large : un appel Windows
    # (winsdk, énumération de fenêtres) peut occuper la boucle quelques centaines de ms, jamais 20 s.
    WS_PING_INTERVAL: float = float(os.environ.get("COCKPIT_WS_PING_INTERVAL", 30))  # secondes entre chaque ping
    WS_PING_TIMEOUT: float = float(os.environ.get("COCKPIT_WS_PING_TIMEOUT", 20))    # délai de réponse avant fermeture

    # Polling média Windows (millisecondes)
    MEDIA_POLL_INTERVAL: float = 1.0  # secondes entre chaque lecture de l'état


# Instance unique partagée dans toute l'application
settings = Settings()
