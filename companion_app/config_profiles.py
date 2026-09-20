"""
Cockpit OS — App compagnon : profils de configuration (snapshots nommés de
shortcuts_config.json).

Chaque profil est un fichier JSON dans config_profiles/ (sous-dossier du
projet, à côté de shortcuts_config.json — l'app compagnon ne stocke rien
en dehors du projet, même convention que config_writer.py/ICON_DIR) qui
enveloppe tout le contenu de shortcuts_config.json avec un nom affiché et
un horodatage, plutôt que de s'appuyer sur le nom de fichier seul — permet
de retrouver le nom exact tapé par l'utilisateur (accents, espaces...)
sans dépendre d'un slug, et affiche l'heure d'enregistrement sans avoir à
lire les métadonnées du système de fichiers.

Charger un profil ÉCRASE entièrement shortcuts_config.json. Cette
fonction n'a AUCUNE connaissance de l'UI : la confirmation avant
écrasement (charge comme enregistrement sur un profil existant) est
entièrement à la charge de l'appelant (server_tab.py), jamais faite ici.
"""

import json
import re
from datetime import datetime
from pathlib import Path
from typing import Optional

from companion_app.config_writer import read_full_config, write_full_config

PROJECT_ROOT = Path(__file__).resolve().parent.parent
PROFILES_DIR = PROJECT_ROOT / "config_profiles"


def _slugify_filename(name: str) -> str:
    slug = re.sub(r"[^a-zA-Z0-9]+", "_", name).strip("_").lower()
    return slug or "profil"


def list_profiles() -> list:
    """Profils existants, du plus récent au plus ancien — chaque entrée :
    {"path": Path, "name": str, "saved_at": str (ISO)}. Un fichier
    corrompu ou étranger dans le dossier est simplement ignoré (jamais un
    crash de la liste pour un seul fichier illisible)."""
    if not PROFILES_DIR.exists():
        return []
    profiles = []
    for f in PROFILES_DIR.glob("*.json"):
        try:
            with open(f, encoding="utf-8") as fh:
                data = json.load(fh)
        except (json.JSONDecodeError, OSError):
            continue
        profiles.append({
            "path": f,
            "name": data.get("profile_name", f.stem),
            "saved_at": data.get("saved_at", ""),
        })
    profiles.sort(key=lambda p: p["saved_at"], reverse=True)
    return profiles


def find_profile_by_name(name: str) -> Optional[Path]:
    """Chemin du profil existant portant exactement ce nom affiché, ou
    None — utilisé pour proposer une confirmation avant d'écraser un
    profil du même nom à l'enregistrement (symétrique à la confirmation
    avant écrasement demandée pour le chargement)."""
    for p in list_profiles():
        if p["name"] == name:
            return p["path"]
    return None


def save_profile(name: str, overwrite_path: Optional[Path] = None) -> Path:
    """Enregistre un nouveau snapshot de shortcuts_config.json sous `name`.
    `overwrite_path` (résultat de find_profile_by_name, déjà confirmé côté
    UI) écrase ce fichier précis au lieu d'en créer un nouveau — sans lui,
    un nouveau fichier est toujours créé (nom + horodatage dans le nom de
    fichier pour éviter toute collision, même nom affiché ou non)."""
    PROFILES_DIR.mkdir(parents=True, exist_ok=True)
    dest = overwrite_path or (PROFILES_DIR / f"{_slugify_filename(name)}_{int(datetime.now().timestamp())}.json")
    payload = {
        "profile_name": name,
        "saved_at": datetime.now().isoformat(timespec="seconds"),
        "config": read_full_config(),
    }
    with open(dest, "w", encoding="utf-8") as f:
        json.dump(payload, f, ensure_ascii=False, indent=2)
        f.write("\n")
    return dest


def load_profile(profile_path: Path) -> bool:
    """Écrase shortcuts_config.json avec le contenu du profil
    `profile_path` — AUCUNE confirmation ici, à faire côté UI avant
    l'appel. Retourne False (rien n'est écrasé) si le fichier est
    introuvable, corrompu, ou ne contient pas de config exploitable."""
    try:
        with open(profile_path, encoding="utf-8") as f:
            data = json.load(f)
    except (json.JSONDecodeError, OSError):
        return False
    config = data.get("config")
    if not isinstance(config, dict):
        return False
    write_full_config(config)
    return True
