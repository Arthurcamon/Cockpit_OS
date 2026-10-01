"""
Cockpit OS — Icônes réelles des applications ouvertes (onglet Setup :
"Applications ouvertes" et mixeur de volume).

L'icône est extraite UNE fois par exécutable (icoextract + Pillow, mêmes
bibliothèques que l'app compagnon) puis écrite en PNG dans
assets/app_icons/, servi par le serveur sous /assets/app_icons/. Les appels
suivants — y compris après un redémarrage — réutilisent le fichier.

Bloquant (lecture disque/PE) : n'appeler que depuis un thread d'executor,
ce qui est déjà le cas des lectures d'état process_monitor/windows_audio.
Aucune dépendance obligatoire : sans icoextract/Pillow, ou pour un
exécutable inaccessible (processus élevé, UWP...), retourne None et
l'interface garde son emoji de repli.
"""

import hashlib
import re
import threading
from pathlib import Path

from core.logger import get_logger

logger = get_logger(__name__)

ICONS_DIR = Path(__file__).parent.parent / "assets" / "app_icons"
ICONS_URL = "/assets/app_icons"
ICON_SIZE = 64

try:
    from icoextract import IconExtractor
    from PIL import Image
    _EXTRACTION_AVAILABLE = True
except ImportError:
    _EXTRACTION_AVAILABLE = False
    logger.warning("icoextract/Pillow non installés — icônes d'applications remplacées par des emojis")

# chemin d'exécutable (minuscules) -> URL publique, ou None si l'extraction a échoué
_cache: dict[str, str | None] = {}
_lock = threading.Lock()


def _file_name_for(exe_path: str) -> str:
    stem = re.sub(r"[^a-z0-9]+", "_", Path(exe_path).stem.lower()).strip("_") or "app"
    digest = hashlib.sha1(exe_path.lower().encode("utf-8")).hexdigest()[:8]
    return f"{stem}_{digest}.png"


def _extract(exe_path: str, dest: Path) -> bool:
    try:
        buf = IconExtractor(exe_path).get_icon(num=0)
        img = Image.open(buf).convert("RGBA")
        if img.size != (ICON_SIZE, ICON_SIZE):
            img = img.resize((ICON_SIZE, ICON_SIZE), Image.LANCZOS)
        dest.parent.mkdir(parents=True, exist_ok=True)
        img.save(dest, "PNG")
        return True
    except Exception as e:
        logger.debug(f"[AppIcons] Pas d'icône pour {exe_path} : {e}")
        return False


def icon_url_for_exe(exe_path: str | None) -> str | None:
    if not exe_path or not _EXTRACTION_AVAILABLE:
        return None
    key = exe_path.lower()
    with _lock:
        if key in _cache:
            return _cache[key]

    name = _file_name_for(exe_path)
    dest = ICONS_DIR / name
    url = f"{ICONS_URL}/{name}" if (dest.exists() or _extract(exe_path, dest)) else None
    with _lock:
        _cache[key] = url
    return url


def icon_url_for_pid(pid: int | None) -> str | None:
    if not pid or not _EXTRACTION_AVAILABLE:
        return None
    try:
        import psutil
        return icon_url_for_exe(psutil.Process(pid).exe())
    except Exception:
        return None
