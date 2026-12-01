"""
Cockpit OS — Endpoints Raccourcis (Shortcuts)
"""

import asyncio
import ctypes
import json
import os
import platform
import re
import subprocess
from pathlib import Path

from fastapi import APIRouter, Depends, Header, HTTPException, Query

from core.logger import get_logger

logger = get_logger(__name__)

# Sans ce flag, chaque subprocess.Popen/run ci-dessous ouvre sa PROPRE
# fenêtre console visible (brièvement) dès que le process Python appelant
# n'a lui-même aucune console — le cas depuis que l'app compagnon lance
# main.py avec CREATE_NO_WINDOW (companion_app/server_control.py).
_IS_WINDOWS = platform.system() == "Windows"
_CREATE_NO_WINDOW = subprocess.CREATE_NO_WINDOW if _IS_WINDOWS else 0


# ── Authentification ──────────────────────────────────────────────────────
# Toutes les routes de ce router exigent le token d'accès (settings.AUTH_TOKEN),
# passé soit via l'en-tête "Authorization: Bearer <token>" (utilisé par le
# frontend), soit via ?token= (repli pratique pour un test manuel/curl).

from core.security import token_ok  # noqa: E402  (comparaison en temps constant, audit SEC-04)


async def verify_token(
    authorization: str | None = Header(default=None),
    token: str | None = Query(default=None),
) -> None:
    provided = None
    if authorization and authorization.lower().startswith("bearer "):
        provided = authorization[7:]
    elif token:
        provided = token

    if not token_ok(provided):
        raise HTTPException(status_code=401, detail="Token d'authentification invalide ou manquant")


router = APIRouter(prefix="/shortcuts", tags=["Shortcuts"], dependencies=[Depends(verify_token)])


# ── Configuration des raccourcis (apps / jeux) ───────────────────────────────
# Chargée depuis shortcuts_config.json (racine du projet), éditable sans
# toucher au code. Voir ce fichier pour le format attendu.

CONFIG_PATH = Path(__file__).parent.parent / "shortcuts_config.json"


def _normalize_app_entry(entry: dict, index: int) -> dict:
    """
    Comble les nouveaux champs (type/icon_path/order, voir Note/ pour le
    schéma) s'ils manquent dans une entrée éditée à la main ou provenant
    d'une config antérieure à leur introduction — rétro-compatibilité :
    absence de "type" == "app", absence d'"order" == position dans le
    fichier. Ne modifie jamais le fichier lui-même, uniquement la valeur
    servie en mémoire/API.
    """
    entry.setdefault("type", "app")
    entry.setdefault("icon_path", None)
    entry["order"] = _coerce_order(entry.get("order"), index)
    if entry["type"] == "game":
        entry.setdefault("cover_path", None)
    return entry


def _normalize_macro_entry(entry: dict, index: int) -> dict:
    entry.setdefault("icon_path", None)
    entry["order"] = _coerce_order(entry.get("order"), index)
    entry.setdefault("steps", [])
    return entry


class ConfigError(ValueError):
    """shortcuts_config.json lisible mais de structure invalide."""


def _coerce_order(value, index: int) -> int:
    """`order` doit être un entier pour que le tri ne lève jamais : « 2 » → 2, 3.0 → 3, tout le reste → position."""
    if isinstance(value, bool):
        return index
    if isinstance(value, int):
        return value
    if isinstance(value, float) and value.is_integer():
        return int(value)
    if isinstance(value, str):
        try:
            return int(value.strip())
        except ValueError:
            return index
    return index


def validate_config(data) -> dict:
    """Vérifie la structure de la configuration et renvoie {"apps": [...], "macros": [...]} normalisé.
    Lève ConfigError (message en français) si la racine n'est pas un objet, si `apps` / `macros` ne sont pas
    des listes d'objets, ou si un `id` est absent, vide ou en double."""
    if not isinstance(data, dict):
        raise ConfigError("la racine du fichier doit être un objet JSON")
    sections = {}
    for key in ("apps", "macros"):
        items = data.get(key, [])
        if not isinstance(items, list):
            raise ConfigError(f"« {key} » doit être une liste")
        seen = set()
        for i, entry in enumerate(items):
            if not isinstance(entry, dict):
                raise ConfigError(f"« {key} »[{i}] doit être un objet")
            eid = entry.get("id")
            if not isinstance(eid, str) or not eid.strip():
                raise ConfigError(f"« {key} »[{i}] : « id » absent ou vide")
            if eid in seen:
                raise ConfigError(f"« {key} » : id « {eid} » en double")
            seen.add(eid)
        sections[key] = items
    apps = [_normalize_app_entry(a, i) for i, a in enumerate(sections["apps"])]
    # L'app compagnon ne réordonne QUE le champ « order », jamais la position physique dans le tableau ; la
    # tablette affiche l'ordre reçu sans re-trier : un seul tri global par « order » (entier garanti ci-dessus)
    # suffit, le filtre par type côté client préservant l'ordre relatif de chaque sous-ensemble.
    apps.sort(key=lambda a: a["order"])
    macros = [_normalize_macro_entry(m, i) for i, m in enumerate(sections["macros"])]
    return {"apps": apps, "macros": macros}


def _read_config_strict() -> dict:
    """Lit et valide le fichier. Lève OSError (verrou, absence), ValueError (JSON illisible : JSONDecodeError,
    UnicodeDecodeError) ou ConfigError (structure invalide) — jamais autre chose."""
    with open(CONFIG_PATH, encoding="utf-8") as f:
        return validate_config(json.load(f))


# Dernier message d'erreur de lecture (None si la configuration affichée correspond au fichier).
_config_error: str | None = None


def _load_shortcuts_config() -> dict:
    """Chargement initial : en cas d'échec, configuration vide et message d'erreur (le serveur démarre quand même)."""
    if not CONFIG_PATH.exists():
        logger.warning(f"[Shortcuts] Fichier de config introuvable : {CONFIG_PATH} — apps/macros vides")
        return {"apps": [], "macros": []}
    global _config_error
    try:
        config = _read_config_strict()
        _config_error = None
        return config
    except (ValueError, OSError) as e:
        _config_error = str(e)
        logger.error(f"[Shortcuts] Erreur de lecture de {CONFIG_PATH} : {e} — apps/macros vides")
        return {"apps": [], "macros": []}


_SHORTCUTS_CONFIG = _load_shortcuts_config()

# Horodatage de dernière lecture (mtime disque) — sert à détecter que le
# fichier a changé sous nos pieds (édition manuelle, ou l'app compagnon
# CustomTkinter qui écrit dans ce même fichier pendant que main.py tourne)
# sans avoir à le relire à chaque requête API. Voir
# reload_shortcuts_config_if_changed, appelée périodiquement par une tâche
# de fond (core/app.py) plutôt qu'à la demande.
try:
    # Chargement initial en échec : mtime non mémorisé → le premier passage de rechargement réessaie.
    _config_mtime: float | None = None if _config_error else CONFIG_PATH.stat().st_mtime
except OSError:
    _config_mtime = None


def reload_shortcuts_config_if_changed() -> bool:
    """
    Recharge _SHORTCUTS_CONFIG depuis le disque si shortcuts_config.json a
    changé depuis la dernière lecture connue (mtime). Retourne True si un
    rechargement a eu lieu. Sans ce mécanisme, une app/un jeu/une macro
    ajouté(e) par l'app compagnon pendant que le serveur tourne resterait
    invisible pour la tablette jusqu'au prochain redémarrage.
    """
    global _SHORTCUTS_CONFIG, _config_mtime, _config_error
    try:
        current_mtime = CONFIG_PATH.stat().st_mtime
    except OSError:
        return False

    if _config_mtime is not None and current_mtime == _config_mtime:
        return False

    try:
        new_config = _read_config_strict()
    except OSError as e:
        # Verrou Windows pendant un remplacement : mtime NON mémorisé → nouvel essai au prochain passage.
        logger.warning(f"[Shortcuts] Lecture de {CONFIG_PATH.name} impossible pour l'instant ({e}) — nouvel essai, configuration actuelle conservée")
        return False
    except ValueError as e:
        # JSON tronqué / structure invalide : on garde la dernière configuration valide et on n'insiste pas
        # tant que le fichier ne change pas (une seule alerte par version du fichier).
        _config_mtime = current_mtime
        _config_error = str(e)
        logger.error(f"[Shortcuts] {CONFIG_PATH.name} invalide ({e}) — dernière configuration valide conservée")
        return False

    _config_mtime = current_mtime
    _config_error = None
    _SHORTCUTS_CONFIG = new_config
    logger.info("[Shortcuts] shortcuts_config.json rechargé (changement détecté)")
    return True


def get_games_missing_cover() -> list[dict]:
    """Entrées "type":"game" sans cover_path — utilisé par la tâche de
    fond de récupération de jaquettes (core/app.py + services/steam_covers.py)."""
    return [a for a in _SHORTCUTS_CONFIG["apps"] if a.get("type") == "game" and not a.get("cover_path")]


# --- Jeu en cours d'exécution (notch du header, vignettes Jeux) ---
# Deux sources, la première qui répond l'emporte :
#  1. jeux Steam (command "steam://rungameid/<id>") : Steam écrit l'id du jeu
#     lancé dans HKCU\Software\Valve\Steam\RunningAppID (0 sinon) — fiable
#     même quand on ignore le nom de l'exécutable (process_names vide) ;
#  2. tout jeu ayant des process_names : présence d'un de ces processus.

_STEAM_PROCESS_NAMES = {"steam.exe"}
_STEAM_RUNGAMEID_RE = re.compile(r"steam://rungameid/(\d+)", re.IGNORECASE)


def _read_steam_running_appid() -> int:
    if not _IS_WINDOWS:
        return 0
    try:
        import winreg
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\Valve\Steam") as key:
            value, _ = winreg.QueryValueEx(key, "RunningAppID")
            return int(value or 0)
    except (OSError, ValueError):
        return 0


def _running_process_names() -> set[str]:
    try:
        import psutil
    except ImportError:
        return set()
    names = set()
    for proc in psutil.process_iter(["name"]):
        name = proc.info.get("name")
        if name:
            names.add(name.lower())
    return names


# ── Jeux Steam : retrouver le jeu par son DOSSIER D'INSTALLATION ───────────
#  3. un jeu Steam (command "steam://rungameid/<id>") est aussi reconnu quand un processus
#     tourne depuis son dossier d'installation (steamapps/common/<installdir>) : sans avoir à
#     connaître le nom de l'exécutable, et même si le jeu n'a pas été lancé par Steam ou si
#     RunningAppID n'a pas (encore) été mis à jour. C'est aussi ce qui permet de retrouver
#     la fenêtre du jeu pour la mettre au premier plan (voir _find_game_window).

_install_dir_cache: dict[int, tuple[float, str | None]] = {}      # appid -> (instant, dossier ou None)
_INSTALL_DIR_MISS_TTL_S = 60.0
_exe_table_cache: tuple[float, list] = (0.0, [])
_EXE_TABLE_TTL_S = 1.0


def _steam_library_paths() -> list[str]:
    """Dossiers de bibliothèques Steam (libraryfolders.vdf), le dossier principal d'abord."""
    root = None
    if _IS_WINDOWS:
        try:
            import winreg
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\Valve\Steam") as key:
                root, _ = winreg.QueryValueEx(key, "SteamPath")
        except OSError:
            root = None
    roots = [root] if root else []
    roots.append(r"C:\Program Files (x86)\Steam")
    libs: list[str] = []
    seen: set[str] = set()                       # comparaison insensible à la casse (c:\ ≠ C:\ pour Python)

    def add(path: str) -> None:
        key = os.path.normcase(os.path.normpath(path))
        if key not in seen and os.path.isdir(path):
            seen.add(key)
            libs.append(os.path.normpath(path))

    for r in roots:
        add(r)
        vdf = os.path.join(os.path.normpath(r), "steamapps", "libraryfolders.vdf")
        try:
            text = Path(vdf).read_text(encoding="utf-8", errors="replace")
        except OSError:
            continue
        for m in re.finditer(r'"path"\s+"([^"]+)"', text):
            add(m.group(1).replace("\\\\", "\\"))
    return libs


def _steam_install_dir(appid: int) -> str | None:
    """steamapps/common/<installdir> du jeu Steam `appid`, ou None s'il n'est pas installé."""
    import time
    hit = _install_dir_cache.get(appid)
    if hit and (hit[1] or time.monotonic() - hit[0] < _INSTALL_DIR_MISS_TTL_S):
        return hit[1]
    found = None
    for lib in _steam_library_paths():
        manifest = os.path.join(lib, "steamapps", f"appmanifest_{appid}.acf")
        try:
            text = Path(manifest).read_text(encoding="utf-8", errors="replace")
        except OSError:
            continue
        m = re.search(r'"installdir"\s+"([^"]+)"', text)
        if m:
            candidate = os.path.join(lib, "steamapps", "common", m.group(1))
            if os.path.isdir(candidate):
                found = os.path.normpath(candidate)
                break
    _install_dir_cache[appid] = (time.monotonic(), found)
    return found


def _process_exe_table() -> list[tuple[int, str, str]]:
    """[(pid, nom en minuscules, chemin de l'exécutable normalisé)] — mis en cache ~1 s, car lire le
    chemin de chaque processus coûte quelques dizaines de ms et le sondage tourne toutes les 3 s."""
    global _exe_table_cache
    import time
    now = time.monotonic()
    if now - _exe_table_cache[0] < _EXE_TABLE_TTL_S:
        return _exe_table_cache[1]
    try:
        import psutil
    except ImportError:
        return []
    table = []
    for proc in psutil.process_iter(["pid", "name", "exe"]):
        info = proc.info
        exe = info.get("exe")
        if exe:
            table.append((info["pid"], (info.get("name") or "").lower(), os.path.normcase(os.path.normpath(exe))))
    _exe_table_cache = (now, table)
    return table


def _pids_in_dir(directory: str | None) -> set[int]:
    if not directory:
        return set()
    prefix = os.path.normcase(os.path.normpath(directory)) + os.sep
    return {pid for pid, _name, exe in _process_exe_table() if exe.startswith(prefix)}


def _game_pids(game: dict) -> set[int]:
    """Processus du jeu : ceux de `process_names` + ceux lancés depuis son dossier d'installation Steam."""
    pids: set[int] = set()
    wanted = {p.lower() for p in (game.get("process_names") or []) if p}
    if wanted:
        pids |= {pid for pid, name, _exe in _process_exe_table() if name in wanted}
    match = _STEAM_RUNGAMEID_RE.search(game.get("command") or "")
    if match:
        pids |= _pids_in_dir(_steam_install_dir(int(match.group(1))))
    return pids


_GAME_FIRST_SEEN: dict[str, float] = {}


def _game_started_at(game: dict) -> float | None:
    """Heure de début (epoch, secondes) du jeu : plus ancien processus du jeu (psutil), sinon première détection.
    Sert à la durée de session affichée sur la carte du jeu en cours et dans la notch."""
    import time
    try:
        import psutil
        created = []
        for pid in _game_pids(game):
            try:
                created.append(psutil.Process(pid).create_time())
            except psutil.Error:
                continue
        if created:
            return min(created)
    except ImportError:
        pass
    return _GAME_FIRST_SEEN.setdefault(game["id"], time.time())


def _running_entry(game: dict) -> dict:
    return {"id": game["id"], "name": game.get("name") or game["id"], "started_at": _game_started_at(game)}


def detect_running_game_sync() -> dict | None:
    """{"id", "name"} du premier jeu configuré actuellement lancé, sinon None.
    Bloquant (registre + liste des processus) : à appeler via to_thread."""
    games = [a for a in _SHORTCUTS_CONFIG["apps"] if a.get("type") == "game"]
    if not games:
        return None

    steam_appid = _read_steam_running_appid()
    process_names = None
    if steam_appid:
        # Steam ne remet pas RunningAppID à 0 s'il est fermé brutalement : une valeur périmée annonçait un jeu
        # fantôme en permanence (audit FUN-05). La valeur n'est crue que si Steam tourne.
        process_names = _running_process_names()
        if not (_STEAM_PROCESS_NAMES & process_names):
            steam_appid = 0
    for game in games:
        match = _STEAM_RUNGAMEID_RE.search(game.get("command") or "")
        if match and steam_appid and int(match.group(1)) == steam_appid:
            return _running_entry(game)

        wanted = {p.lower() for p in (game.get("process_names") or []) if p}
        if wanted:
            if process_names is None:
                process_names = _running_process_names()
            if wanted & process_names:
                return _running_entry(game)

    # Repli : un processus tourne depuis le dossier d'installation Steam d'un jeu configuré.
    for game in games:
        match = _STEAM_RUNGAMEID_RE.search(game.get("command") or "")
        if match and _pids_in_dir(_steam_install_dir(int(match.group(1)))):
            return _running_entry(game)
    return None


def _windows_for_pids(pids: set[int]) -> list[tuple[int, int]]:
    """[(hwnd, surface)] des fenêtres de premier niveau, visibles, appartenant à ces processus."""
    if not pids or not _IS_WINDOWS:
        return []
    user32 = ctypes.windll.user32
    found: list[tuple[int, int]] = []
    GWL_EXSTYLE, WS_EX_TOOLWINDOW = -20, 0x00000080

    class RECT(ctypes.Structure):
        _fields_ = [("left", ctypes.c_long), ("top", ctypes.c_long), ("right", ctypes.c_long), ("bottom", ctypes.c_long)]

    def callback(hwnd, _extra):
        if not user32.IsWindowVisible(hwnd):
            return True
        pid = ctypes.c_ulong()
        user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
        if pid.value not in pids:
            return True
        if user32.GetWindowLongW(hwnd, GWL_EXSTYLE) & WS_EX_TOOLWINDOW:
            return True
        rect = RECT()
        user32.GetWindowRect(hwnd, ctypes.byref(rect))
        width, height = max(0, rect.right - rect.left), max(0, rect.bottom - rect.top)
        area = width * height
        if user32.IsIconic(hwnd):                 # réduite : GetWindowRect donne une petite taille
            area = max(area, 1)
        # Fenêtres-outils et minuscules (20 x 39 px de SimHub) exclues. On garde pourtant les petites
        # BARRES : un jeu plein écran « réduit » devient une barre de 160 x 28 px que Windows ne
        # considère pas comme réduite ; elle doit rester retrouvable, c'est elle qu'on réactive.
        if (width >= 100 and height >= 20) or user32.IsIconic(hwnd):
            found.append((int(hwnd), area))
        return True

    try:
        WNDENUMPROC = ctypes.WINFUNCTYPE(ctypes.c_bool, ctypes.c_void_p, ctypes.c_void_p)
        user32.EnumWindows(WNDENUMPROC(callback), 0)
    except Exception as e:
        logger.debug(f"[Shortcuts] _windows_for_pids a échoué : {e}")
        return []
    return found


def _find_game_window(game: dict) -> int | None:
    """Fenêtre principale du jeu : la plus grande fenêtre visible de ses processus."""
    windows = _windows_for_pids(_game_pids(game))
    return max(windows, key=lambda w: w[1])[0] if windows else None


def running_game_pids_sync() -> tuple[dict | None, set[int]]:
    """(jeu configuré lancé ou None, ses processus). Bloquant : à appeler via to_thread.
    Sert à la button box du combiné iPad (services/scancode_input.py), qui garde le résultat quelques secondes."""
    running = detect_running_game_sync()
    if not running:
        return None, set()
    game = next((a for a in _SHORTCUTS_CONFIG["apps"] if a.get("id") == running["id"]), None)
    return running, (_game_pids(game) if game else set())


def foreground_pid_sync() -> int | None:
    """Processus de la fenêtre au premier plan (Windows), sinon None. Rapide : appelé à chaque appui."""
    if not _IS_WINDOWS:
        return None
    try:
        user32 = ctypes.windll.user32
        hwnd = user32.GetForegroundWindow()
        if not hwnd:
            return None
        pid = ctypes.c_ulong()
        user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
        return pid.value or None
    except Exception as e:
        logger.warning(f"[Shortcuts] fenêtre au premier plan illisible : {e}")
        return None


def game_is_foreground_sync() -> tuple[bool, str]:
    """(True, "") si un jeu configuré est lancé ET que la fenêtre au premier plan appartient à ses processus ;
    sinon (False, raison). Sert à autoriser « Quitter le jeu » (Alt+F4), qui frappe sinon n'importe quelle
    fenêtre au premier plan (audit EXE-08). Bloquant : à appeler via to_thread."""
    if not _IS_WINDOWS:
        return False, "Fermeture du jeu disponible uniquement sous Windows"
    running = detect_running_game_sync()
    if not running:
        return False, "Aucun jeu en cours : fermeture refusée"
    game = next((a for a in _SHORTCUTS_CONFIG["apps"] if a.get("id") == running["id"]), None)
    pids = _game_pids(game) if game else set()
    try:
        user32 = ctypes.windll.user32
        hwnd = user32.GetForegroundWindow()
        pid = ctypes.c_ulong()
        user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
    except Exception as e:
        logger.warning(f"[Shortcuts] fenêtre au premier plan illisible : {e}")
        return False, "Fenêtre au premier plan illisible : fermeture refusée"
    if not hwnd or pid.value not in pids:
        return False, f"« {running['name']} » n'est pas la fenêtre au premier plan : fermeture refusée"
    return True, ""


async def refresh_game_state() -> dict:
    running = await asyncio.to_thread(detect_running_game_sync)
    if not running:
        _GAME_FIRST_SEEN.clear()
    return {"type": "game.state", "running": running}


# --- Fenêtres ouvertes : repli si l'énumération Win32 échoue ---

MOCK_WINDOWS = [
    {"hwnd": 1001, "title": "Assetto Corsa Competizione", "icon_url": "game"},
    {"hwnd": 1002, "title": "Discord — #salon-simracing", "icon_url": "chat"},
    {"hwnd": 1003, "title": "Google Chrome — Live Timing", "icon_url": "browser"},
    {"hwnd": 1004, "title": "SimHub — Cockpit Dash v2", "icon_url": "gauge"},
    {"hwnd": 1005, "title": "Spotify — Heavy Metal Workout", "icon_url": "music"},
]


@router.get("/apps")
async def get_apps():
    """Retourne la liste des applications rapides (depuis shortcuts_config.json)."""
    return _SHORTCUTS_CONFIG["apps"]


# ── Détection "app déjà ouverte" (focus au lieu de relancer) ────────────────

def _get_process_name_for_pid(pid: int) -> str | None:
    """Retourne le nom de l'exécutable (ex: 'Discord.exe') propriétaire du PID, ou None."""
    PROCESS_QUERY_LIMITED_INFORMATION = 0x1000
    h_process = ctypes.windll.kernel32.OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, False, pid)
    if not h_process:
        return None
    try:
        buf = ctypes.create_unicode_buffer(260)
        size = ctypes.c_ulong(260)
        ok = ctypes.windll.kernel32.QueryFullProcessImageNameW(h_process, 0, buf, ctypes.byref(size))
        if not ok:
            return None
        return os.path.basename(buf.value)
    finally:
        ctypes.windll.kernel32.CloseHandle(h_process)


def _find_window_for_process_names(process_names: list[str]) -> int | None:
    """
    Fenêtre PRINCIPALE de l'application dont l'exécutable est l'un de ces noms
    (insensible à la casse), ou None si aucune fenêtre n'est ouverte.

    On ne prend PAS « la première fenêtre visible dans l'ordre Z » : une application comme
    SimHub possède plusieurs fenêtres de premier niveau, dont de minuscules fenêtres-outils
    « topmost » (20 x 39 px, même titre) qui passent devant la vraie fenêtre dans l'ordre Z.
    Mettre CELLE-LÀ au premier plan ne montrait rien. On exclut les fenêtres-outils et les
    fenêtres minuscules, et on garde la plus grande (réduites comprises, voir _windows_for_pids).
    """
    targets = {p.lower() for p in process_names if p}
    if not targets or not _IS_WINDOWS:
        return None
    pids = {pid for pid, name, _exe in _process_exe_table() if name in targets}
    windows = _windows_for_pids(pids)
    return max(windows, key=lambda w: w[1])[0] if windows else None

async def _launch_app_by_id(app_id: str) -> dict:
    """
    Logique de lancement partagée entre l'endpoint /launch/{app_id} (Apps
    rapides ET Jeux, mêmes entrées "apps" depuis le schéma étendu — un jeu
    n'a rien de spécial ici, il utilise "command" comme une app) et
    l'exécution d'une étape "launch_app" de macro (_run_macro_step).
    Lève HTTPException en cas d'échec — chaque appelant décide comment
    réagir (propager telle quelle pour l'endpoint direct, ou l'attraper
    pour ne pas interrompre le reste d'une macro).
    """
    app = next((a for a in _SHORTCUTS_CONFIG["apps"] if a.get("id") == app_id), None)
    if app is None:
        raise HTTPException(status_code=404, detail=f"Application inconnue : {app_id}")

    name = app.get("name", app_id)

    if platform.system() == "Windows":
        hwnd = None
        is_game = app.get("type") == "game"
        if is_game:
            # Un jeu est retrouvé par ses processus ET par son dossier d'installation Steam
            # (les jeux Steam n'ont en général pas de process_names) — voir _find_game_window.
            hwnd = await asyncio.to_thread(_find_game_window, app)
        if not hwnd:
            hwnd = await asyncio.to_thread(_find_window_for_process_names, app.get("process_names") or [])
        if hwnd:
            ok = await asyncio.to_thread(focus_real_window, hwnd)
            logger.info(f"[Shortcuts] '{app_id}' déjà ouvert (hwnd={hwnd}) — premier plan {'obtenu' if ok else 'refusé par Windows'}")
            if ok:
                return {"status": "ok", "app_id": app_id, "action": "focused", "message": f"'{name}' déjà ouvert — mis au premier plan"}
            return {"status": "ok", "app_id": app_id, "action": "focus_failed",
                    "message": f"'{name}' est ouvert mais Windows refuse de l'afficher — clique dans sa fenêtre ou utilise Alt + Tab"}
        if is_game:
            # Le jeu tourne (Steam le dit, ou un de ses processus existe) mais aucune fenêtre n'est encore prête
            # (écran de démarrage, anti-triche...) : on NE le relance PAS une deuxième fois.
            running = await asyncio.to_thread(detect_running_game_sync)
            if running and running.get("id") == app_id:
                return {"status": "ok", "app_id": app_id, "action": "running",
                        "message": f"'{name}' est en cours de démarrage — sa fenêtre n'est pas encore prête"}

    command = app.get("command")
    if not command:
        raise HTTPException(
            status_code=400,
            detail=f"Commande non configurée pour '{name}' — édite shortcuts_config.json",
        )

    logger.info(f"[Shortcuts] Lancement application : {app_id} -> {command!r}")

    if platform.system() != "Windows":
        await asyncio.sleep(0.2)
        return {"status": "ok", "app_id": app_id, "action": "launched", "message": f"(simulation non-Windows) '{name}' lancée"}

    try:
        subprocess.Popen(command, shell=True, creationflags=_CREATE_NO_WINDOW)
    except OSError:
        logger.exception(f"[Shortcuts] Échec lancement '{app_id}' ({command!r})")
        raise HTTPException(status_code=500, detail=f"Échec du lancement de '{name}' — voir les logs du PC")

    return {"status": "ok", "app_id": app_id, "action": "launched", "message": f"Application '{name}' lancée"}


@router.post("/launch/{app_id}")
async def launch_app(app_id: str):
    """
    Lance une application (ou un jeu — même schéma "apps", voir
    _normalize_app_entry) via la commande configurée dans
    shortcuts_config.json. Si déjà ouverte (détectée via `process_names`),
    sa fenêtre est mise au premier plan à la place — pas de nouvelle instance.
    """
    return await _launch_app_by_id(app_id)


# --- Actions système ---

_VALID_SYSTEM_ACTIONS = ["lock", "sleep", "restart", "shutdown", "logoff"]


def _run_system_action_sync(action: str) -> None:
    """Exécute l'action système réelle. Lève une exception si l'appel échoue."""
    if action == "lock":
        if not ctypes.windll.user32.LockWorkStation():
            raise OSError("LockWorkStation() a échoué")

    elif action == "sleep":
        if not ctypes.windll.powrprof.SetSuspendState(False, True, False):
            raise OSError("SetSuspendState() a échoué")

    elif action == "logoff":
        if not ctypes.windll.user32.ExitWindowsEx(0, 0):
            raise OSError("ExitWindowsEx(EWX_LOGOFF) a échoué")

    elif action == "restart":
        subprocess.run(["shutdown", "/r", "/t", "10"], check=True, creationflags=_CREATE_NO_WINDOW)

    elif action == "shutdown":
        subprocess.run(["shutdown", "/s", "/t", "10"], check=True, creationflags=_CREATE_NO_WINDOW)


def _close_game_windows_sync(game: dict) -> int:
    """Demande aux fenêtres du jeu de se fermer (WM_CLOSE : comme le bouton ✕, le jeu peut proposer d'enregistrer).
    Renvoie le nombre de fenêtres sollicitées. Bloquant : à appeler via to_thread."""
    if not _IS_WINDOWS:
        return 0
    WM_CLOSE = 0x0010
    windows = _windows_for_pids(_game_pids(game))
    user32 = ctypes.windll.user32
    for hwnd, _area in windows:
        try:
            user32.PostMessageW(hwnd, WM_CLOSE, 0, 0)
        except Exception as e:
            logger.debug(f"[Shortcuts] WM_CLOSE a échoué sur {hwnd} : {e}")
    return len(windows)


@router.post("/game/close")
async def close_game():
    """Ferme le jeu en cours (celui que détecte game.state) en lui demandant de se fermer proprement ; jamais de
    kill forcé (le jeu peut afficher une confirmation). La tablette demande toujours une confirmation avant."""
    if not _IS_WINDOWS:
        raise HTTPException(status_code=501, detail="Fermeture du jeu disponible uniquement sous Windows")
    running = await asyncio.to_thread(detect_running_game_sync)
    if not running:
        raise HTTPException(status_code=404, detail="Aucun jeu en cours")
    game = next((a for a in _SHORTCUTS_CONFIG["apps"] if a.get("id") == running["id"]), None)
    if not game:
        raise HTTPException(status_code=404, detail="Jeu introuvable dans la configuration")
    logger.info(f"[Shortcuts] Fermeture du jeu demandée : {running['name']}")
    count = await asyncio.to_thread(_close_game_windows_sync, game)
    if not count:
        raise HTTPException(status_code=409, detail=f"« {running['name']} » n'a aucune fenêtre à fermer : ferme-le depuis le PC")
    return {"status": "ok", "message": f"Fermeture de {running['name']} demandée"}


@router.post("/system/{action}")
async def system_action(action: str):
    """Exécute une action système réelle (lock | sleep | restart | shutdown | logoff)."""
    if action not in _VALID_SYSTEM_ACTIONS:
        raise HTTPException(status_code=400, detail=f"Action système invalide: {action}")

    logger.info(f"[Shortcuts] Action système demandée : {action}")

    if platform.system() != "Windows":
        await asyncio.sleep(0.3)
        return {"status": "ok", "action": action, "message": f"(simulation non-Windows) Action '{action}' exécutée"}

    try:
        await asyncio.to_thread(_run_system_action_sync, action)
    except (OSError, subprocess.CalledProcessError):
        logger.exception(f"[Shortcuts] Échec action système '{action}'")
        raise HTTPException(status_code=500, detail=f"Échec de l'action système '{action}' — voir les logs du PC")

    delay_note = " (dans 10s)" if action in ("restart", "shutdown") else ""
    return {"status": "ok", "action": action, "message": f"Action système '{action}' exécutée avec succès{delay_note}"}


def get_real_windows():
    if platform.system() != "Windows":
        return MOCK_WINDOWS

    windows = []
    try:
        user32 = ctypes.windll.user32

        def enum_windows_callback(hwnd, extra):
            if user32.IsWindowVisible(hwnd):
                length = user32.GetWindowTextLengthW(hwnd)
                if length > 0:
                    buff = ctypes.create_unicode_buffer(length + 1)
                    user32.GetWindowTextW(hwnd, buff, length + 1)
                    title = buff.value.strip()
                    ignored = ["Program Manager", "Settings", "Microsoft Text Input Application", "Cortana", "NVIDIA GeForce Overlay"]
                    if title and title not in ignored and not title.startswith("Default IME"):
                        windows.append({
                            "hwnd": int(hwnd),
                            "title": title,
                            "icon_url": "window"
                        })
            return True

        WNDENUMPROC = ctypes.WINFUNCTYPE(ctypes.c_bool, ctypes.c_void_p, ctypes.c_void_p)
        user32.EnumWindows(WNDENUMPROC(enum_windows_callback), 0)
    except Exception as e:
        logger.error(f"Erreur lors de l'énumération des fenêtres Windows : {e}")
        return MOCK_WINDOWS

    return windows if windows else MOCK_WINDOWS


class _RECT(ctypes.Structure):
    _fields_ = [("left", ctypes.c_long), ("top", ctypes.c_long), ("right", ctypes.c_long), ("bottom", ctypes.c_long)]


class _MONITORINFO(ctypes.Structure):
    _fields_ = [("cbSize", ctypes.c_ulong), ("rcMonitor", _RECT), ("rcWork", _RECT), ("dwFlags", ctypes.c_ulong)]


_HWND_TOPMOST, _HWND_NOTOPMOST = -1, -2
_SWP_NOSIZE, _SWP_NOMOVE, _SWP_NOACTIVATE, _SWP_SHOWWINDOW = 0x0001, 0x0002, 0x0010, 0x0040
_TOPMOST_MAX_S = 300.0        # une fenêtre forcée « au-dessus » rend sa place dès qu'elle perd le premier plan


def _is_fullscreen_window(hwnd: int) -> bool:
    """La fenêtre couvre entièrement son écran (jeu plein écran) — hors bureau et barre des tâches."""
    try:
        user32 = ctypes.windll.user32
        buf = ctypes.create_unicode_buffer(64)
        user32.GetClassNameW(hwnd, buf, 64)
        if buf.value in ("Progman", "WorkerW", "Shell_TrayWnd", "Shell_SecondaryTrayWnd"):
            return False
        rect = _RECT()
        user32.GetWindowRect(hwnd, ctypes.byref(rect))
        info = _MONITORINFO()
        info.cbSize = ctypes.sizeof(_MONITORINFO)
        monitor = user32.MonitorFromWindow(hwnd, 2)         # MONITOR_DEFAULTTONEAREST
        if not monitor or not user32.GetMonitorInfoW(monitor, ctypes.byref(info)):
            return False
        m = info.rcMonitor
        return rect.left <= m.left and rect.top <= m.top and rect.right >= m.right and rect.bottom >= m.bottom
    except Exception:
        return False


def _try_foreground(hwnd: int) -> bool:
    """Tentative de base : rattacher notre file d'entrée à celle de la fenêtre au premier plan, autoriser
    le changement et simuler une entrée clavier neutre (F24, ne déclenche aucun menu) juste avant."""
    user32, kernel32 = ctypes.windll.user32, ctypes.windll.kernel32
    if user32.GetForegroundWindow() == hwnd:
        return True
    current = kernel32.GetCurrentThreadId()
    foreground = user32.GetForegroundWindow()
    threads = {user32.GetWindowThreadProcessId(foreground, None) if foreground else 0,
               user32.GetWindowThreadProcessId(hwnd, None)} - {0, current}
    attached = [t for t in threads if user32.AttachThreadInput(current, t, True)]
    try:
        user32.AllowSetForegroundWindow(0xFFFFFFFF)         # ASFW_ANY
        user32.keybd_event(0x87, 0, 0, 0)
        user32.keybd_event(0x87, 0, 2, 0)
        user32.BringWindowToTop(hwnd)
        user32.SetForegroundWindow(hwnd)
    finally:
        for t in attached:
            user32.AttachThreadInput(current, t, False)
    return user32.GetForegroundWindow() == hwnd


def _release_topmost_later(hwnd: int) -> None:
    """Une fenêtre passée « toujours au-dessus » pour s'afficher devant un jeu plein écran garde ce
    statut seulement tant qu'elle reste au premier plan : dès qu'on la quitte, elle redevient normale."""
    import threading
    import time

    def worker():
        user32 = ctypes.windll.user32
        deadline = time.monotonic() + _TOPMOST_MAX_S
        while time.monotonic() < deadline and user32.IsWindow(hwnd):
            time.sleep(0.5)
            if user32.GetForegroundWindow() != hwnd:
                break
        if user32.IsWindow(hwnd):
            user32.SetWindowPos(hwnd, _HWND_NOTOPMOST, 0, 0, 0, 0, _SWP_NOMOVE | _SWP_NOSIZE | _SWP_NOACTIVATE)

    threading.Thread(target=worker, daemon=True, name="release-topmost").start()


class _POINT(ctypes.Structure):
    _fields_ = [("x", ctypes.c_long), ("y", ctypes.c_long)]


def _visible_on_top(hwnd: int) -> bool:
    """La fenêtre est RÉELLEMENT visible, pas seulement « au premier plan » : un jeu plein écran « toujours
    au-dessus » reste devant même quand une autre fenêtre reçoit le focus. On regarde quelle fenêtre est
    visible au centre de la fenêtre et en quelques points intérieurs."""
    try:
        user32 = ctypes.windll.user32
        if user32.IsIconic(hwnd) or not user32.IsWindowVisible(hwnd):
            return False
        r = _RECT()
        user32.GetWindowRect(hwnd, ctypes.byref(r))
        w, h = r.right - r.left, r.bottom - r.top
        if w < 20 or h < 20:
            return True                       # trop petite pour être testée : on se fie au premier plan

        def mine(x: int, y: int) -> bool:
            return user32.GetAncestor(user32.WindowFromPoint(_POINT(x, y)), 2) == hwnd   # GA_ROOT

        cx, cy = r.left + w // 2, r.top + h // 2
        quarter = [(r.left + w // 4, r.top + h // 4), (r.left + 3 * w // 4, r.top + h // 4),
                   (r.left + w // 4, r.top + 3 * h // 4), (r.left + 3 * w // 4, r.top + 3 * h // 4)]
        return mine(cx, cy) and sum(mine(x, y) for x, y in quarter) >= 2
    except Exception:
        return True


def focus_real_window(hwnd: int) -> bool:
    """Met la fenêtre au premier plan ET visible, y compris PAR-DESSUS un jeu plein écran. Retourne True si
    c'est bien le cas ensuite (le journal dit quelle méthode a réussi).

    SetForegroundWindow seul est souvent REFUSÉ par Windows quand l'appelant (ici le serveur) n'est pas
    l'application au premier plan ; et même accepté, un jeu plein écran garde sa fenêtre « au-dessus » des
    autres : la fenêtre reçoit le focus mais reste cachée derrière (vérifié avec une fenêtre de test).
    Méthodes essayées dans l'ordre, la suivante seulement si la précédente n'aboutit pas :
      1. rattachement de la file d'entrée + F24 + SetForegroundWindow (_try_foreground) ;
      2. SwitchToThisWindow — le même mécanisme qu'Alt + Tab ;
      3. fenêtre passée « toujours au-dessus » (rendue à la normale dès qu'elle perd le premier plan) ;
      4. le jeu plein écran au premier plan est RÉDUIT (comme le ferait Alt + Tab), puis on réessaie.
    Revenir au jeu : un tap sur sa vignette le restaure (SW_RESTORE ci-dessous)."""
    if platform.system() != "Windows":
        return False
    import time
    try:
        user32 = ctypes.windll.user32
        if user32.IsIconic(hwnd):
            user32.ShowWindow(hwnd, 9)        # SW_RESTORE : sort de la réduction
        else:
            user32.ShowWindow(hwnd, 5)        # SW_SHOW : ne touche pas à une fenêtre maximisée

        def shown() -> bool:
            time.sleep(0.12)                  # laisse Windows recalculer l'ordre des fenêtres
            return user32.GetForegroundWindow() == hwnd and _visible_on_top(hwnd)

        if _try_foreground(hwnd) and shown():
            return True

        user32.SwitchToThisWindow(hwnd, True)
        if shown():
            logger.info("[Shortcuts] premier plan obtenu via SwitchToThisWindow")
            return True

        def topmost_attempt() -> bool:
            user32.SetWindowPos(hwnd, _HWND_TOPMOST, 0, 0, 0, 0, _SWP_NOMOVE | _SWP_NOSIZE | _SWP_SHOWWINDOW)
            _try_foreground(hwnd)
            if shown():
                _release_topmost_later(hwnd)
                return True
            user32.SetWindowPos(hwnd, _HWND_NOTOPMOST, 0, 0, 0, 0, _SWP_NOMOVE | _SWP_NOSIZE | _SWP_NOACTIVATE)
            return False

        if topmost_attempt():
            logger.info("[Shortcuts] fenêtre affichée en la passant « toujours au-dessus » (rendue à la normale en la quittant)")
            return True

        # Le jeu plein écran est peut-être encore devant : on cherche une fenêtre plein écran AUTRE que la cible
        # (au premier plan, sinon celle qui est visible au centre de l'écran) et on la réduit.
        blockers = []
        foreground = user32.GetForegroundWindow()
        if foreground and foreground != hwnd:
            blockers.append(foreground)
        r = _RECT()
        user32.GetWindowRect(hwnd, ctypes.byref(r))
        center = user32.GetAncestor(user32.WindowFromPoint(_POINT((r.left + r.right) // 2, (r.top + r.bottom) // 2)), 2)
        if center and center != hwnd and center not in blockers:
            blockers.append(center)
        for blocker in blockers:
            if _is_fullscreen_window(blocker):
                logger.info(f"[Shortcuts] jeu plein écran devant (HWND {blocker}) : réduit pour afficher la fenêtre demandée")
                user32.ShowWindow(blocker, 6)  # SW_MINIMIZE
                time.sleep(0.3)
                _try_foreground(hwnd)
                if shown() or topmost_attempt():
                    return True

        logger.warning(f"[Shortcuts] Windows a refusé de mettre la fenêtre HWND {hwnd} au premier plan")
        return False
    except Exception as e:
        logger.error(f"Erreur focus fenêtre Windows HWND {hwnd} : {e}")
        return False

@router.get("/windows")
async def get_open_windows():
    """Retourne la liste des fenêtres actuellement ouvertes sur le PC."""
    return await asyncio.to_thread(get_real_windows)


@router.post("/windows/focus/{hwnd}")
async def focus_window(hwnd: int):
    """Met la fenêtre spécifiée au premier plan."""
    # Audit EXE-07 : seul un handle de fenêtre réellement visible est accepté (plus de ShowWindow/minimisation sur un
    # handle arbitraire), et l'échec de Windows est signalé au lieu d'un « ok » inconditionnel.
    known = {w["hwnd"] for w in await asyncio.to_thread(get_real_windows)}
    if hwnd not in known:
        raise HTTPException(status_code=404, detail=f"Fenêtre inconnue : {hwnd}")
    logger.info(f"[Shortcuts] Mise au premier plan fenêtre HWND : {hwnd}")
    if not await asyncio.to_thread(focus_real_window, hwnd):
        raise HTTPException(status_code=409, detail=f"Windows refuse d'afficher la fenêtre {hwnd} — clique dans sa fenêtre ou utilise Alt + Tab")
    return {"status": "ok", "hwnd": hwnd, "message": f"Fenêtre {hwnd} au premier plan"}


@router.get("/scenes")
async def get_scenes():
    """Retourne la liste des macros configurées (shortcuts_config.json::macros)."""
    return _SHORTCUTS_CONFIG["macros"]


_MACRO_WAIT_MAX_S = 60.0


async def _run_macro_step(step: dict) -> None:
    """
    Exécute une étape de macro. Deux types supportés pour l'instant (schéma
    validé — voir Note/) : "launch_app" (référence un id de la liste "apps",
    même mécanisme que le lancement direct) et "wait" (pause en secondes).
    Une étape "launch_app" qui échoue (app inconnue, commande manquante) est
    loggée mais N'INTERROMPT PAS le reste de la macro — les étapes suivantes
    s'exécutent quand même, cohérent avec l'esprit "best effort" d'une
    séquence d'actions plutôt qu'une transaction tout-ou-rien.
    """
    step_type = step.get("type")
    if step_type == "launch_app":
        app_id = step.get("app_id")
        try:
            await _launch_app_by_id(app_id)
        except HTTPException as e:
            logger.warning(f"[Shortcuts] Étape de macro 'launch_app' ({app_id}) échouée : {e.detail}")
    elif step_type == "wait":
        # Audit EXE-09 : durée numérique et bornée (0-60 s) — une chaîne levait TypeError, une grande valeur retenait la requête.
        try:
            seconds = float(step.get("seconds") or 0)
        except (TypeError, ValueError):
            logger.warning(f"[Shortcuts] Étape « wait » : durée invalide {step.get('seconds')!r}, ignorée")
            seconds = 0.0
        await asyncio.sleep(max(0.0, min(seconds, _MACRO_WAIT_MAX_S)))
    else:
        logger.warning(f"[Shortcuts] Type d'étape de macro inconnu, ignoré : {step_type!r}")


@router.post("/scenes/{scene_id}/run")
async def run_scene(scene_id: str):
    """Exécute réellement les étapes de la macro (voir _run_macro_step)."""
    macro = next((m for m in _SHORTCUTS_CONFIG["macros"] if m.get("id") == scene_id), None)
    if macro is None:
        raise HTTPException(status_code=404, detail=f"Macro inconnue : {scene_id}")

    logger.info(f"[Shortcuts] Exécution de la macro : {scene_id} ({len(macro.get('steps', []))} étape(s))")
    for step in macro.get("steps", []):
        await _run_macro_step(step)

    return {"status": "ok", "scene_id": scene_id, "message": f"Macro '{macro.get('name', scene_id)}' exécutée"}
