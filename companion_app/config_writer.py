"""
Cockpit OS — App compagnon : lecture/écriture de shortcuts_config.json.

Même discipline de concurrence que services/steam_covers.py côté serveur :
relecture du fichier JUSTE avant chaque écriture (jamais depuis une copie
en mémoire obsolète), modification CIBLÉE des seuls champs qui reviennent
à l'app compagnon, écriture atomique (fichier temporaire + os.replace).
main.py peut écrire "cover_path" en tâche de fond à tout moment (voir
_game_covers_task, core/app.py) — ces fonctions ne doivent JAMAIS
l'écraser, d'où le filtrage explicite dans update_app().
"""

import functools
import json
import re
from pathlib import Path
from typing import Optional

from core.config_io import atomic_write_json, config_lock

PROJECT_ROOT = Path(__file__).resolve().parent.parent
CONFIG_PATH = PROJECT_ROOT / "shortcuts_config.json"

# Seul services/steam_covers.py (côté serveur) est autorisé à écrire ce
# champ — voir Note/, volet A point 2. Filtré même si transmis par erreur
# à update_app() par un appelant interne à l'app compagnon.
_PROTECTED_FIELDS = {"cover_path"}


def _read_raw() -> dict:
    if not CONFIG_PATH.exists():
        return {"apps": [], "macros": []}
    with open(CONFIG_PATH, encoding="utf-8") as f:
        return json.load(f)


def _write_raw(data: dict) -> None:
    with config_lock(CONFIG_PATH):
        atomic_write_json(CONFIG_PATH, data)


def _transaction(fn):
    """Verrouille TOUT le cycle lecture → modification → écriture (verrou inter-processus partagé avec
    services/steam_covers.py) : l'écriture du serveur ne peut plus s'intercaler et être écrasée."""
    @functools.wraps(fn)
    def wrapper(*args, **kwargs):
        with config_lock(CONFIG_PATH):
            return fn(*args, **kwargs)
    return wrapper


def read_full_config() -> dict:
    """Contenu COMPLET de shortcuts_config.json (apps, macros, et tout
    autre champ top-level tel que "_comment") — utilisé par
    config_profiles.py pour enregistrer un snapshot fidèle, contrairement
    à read_apps()/read_macros() qui n'exposent qu'un sous-ensemble."""
    return _read_raw()


@_transaction
def write_full_config(data: dict) -> None:
    """Remplace ENTIÈREMENT shortcuts_config.json par `data` — utilisé par
    config_profiles.py pour charger un profil. Aucune fusion, aucune
    confirmation ici : l'appelant (UI) doit avoir déjà confirmé l'écrasement
    avant d'appeler cette fonction."""
    _write_raw(data)


def read_apps() -> list:
    return _read_raw().get("apps", [])


def read_macros() -> list:
    return _read_raw().get("macros", [])


def _slugify(name: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "_", name.lower()).strip("_")
    return slug or "app"


def _unique_id(base_id: str, existing_ids: set) -> str:
    if base_id not in existing_ids:
        return base_id
    i = 2
    while f"{base_id}_{i}" in existing_ids:
        i += 1
    return f"{base_id}_{i}"


def _is_game(entry: dict) -> bool:
    return entry.get("type") == "game"


def find_duplicate_entries(command: str, process_names: list) -> list:
    """Entrées existantes (apps ET jeux confondus) qui semblent désigner la
    MÊME application qu'un ajout en cours — même `command` (comparaison
    exacte insensible à la casse : les chemins Windows le sont) OU au
    moins un `process_names` en commun (non vide des deux côtés). Appelé
    avant l'ajout pour avertir plutôt que de laisser silencieusement deux
    entrées lancer la même chose (étape 9 du plan)."""
    command_norm = (command or "").strip().lower()
    proc_set = {p.lower() for p in (process_names or []) if p}
    duplicates = []
    for a in read_apps():
        existing_command = (a.get("command") or "").strip().lower()
        existing_procs = {p.lower() for p in (a.get("process_names") or []) if p}
        if command_norm and existing_command == command_norm:
            duplicates.append(a)
            continue
        if proc_set and (proc_set & existing_procs):
            duplicates.append(a)
    return duplicates


APPS_GRID_SLOTS = 8  # miroir exact de la grille Apps rapides tablette (4×2)


@_transaction
def add_app(name: str, command: str, type_: str, icon_path: Optional[str], process_names: list, order: Optional[int] = None) -> dict:
    """Ajoute une nouvelle entrée "apps". `order` a un sens différent selon
    le type — voir APPS_GRID_SLOTS : pour "app", c'est un numéro
    d'EMPLACEMENT dans la grille fixe 0..7 de la tablette (passé
    explicitement par l'appelant qui sait sur quelle case vide le fichier a
    été déposé) ; pour "game", c'est juste une position de fin de liste
    (liste libre, non plafonnée). Si `order` est omis : premier emplacement
    0..7 libre pour une app, fin de liste pour un jeu. Retourne l'entrée
    créée (avec son id définitif)."""
    data = _read_raw()
    apps = data.setdefault("apps", [])
    existing_ids = {a.get("id") for a in apps}
    same_type = [a for a in apps if _is_game(a) == (type_ == "game")]

    if order is None:
        if type_ == "game":
            # max(...) + 1, PAS len(same_type) : les "order" de jeux ne sont
            # réindexés 0..N-1 que par reorder_games() (glisser ▲▼), jamais
            # par un ajout ou une suppression — une config où des jeux ont
            # encore des "order" non contigus (résidu de l'ancien schéma où
            # apps et jeux partageaient une seule position de liste globale,
            # avant l'introduction de la grille Apps à emplacements fixes)
            # ferait sinon collision avec un jeu existant et s'insérerait au
            # milieu de la liste au lieu d'être ajouté à la fin.
            existing_orders = [a.get("order") for a in same_type if isinstance(a.get("order"), int)]
            order = (max(existing_orders) + 1) if existing_orders else 0
        else:
            used = {a.get("order") for a in same_type if isinstance(a.get("order"), int)}
            order = next((i for i in range(APPS_GRID_SLOTS) if i not in used), len(same_type))

    entry = {
        "id": _unique_id(_slugify(name), existing_ids),
        "name": name,
        "type": type_,
        "icon_class": "icon-app",  # repli générique si icon_path absent/échoué — voir shortcuts.js::resolveIconMarkup
        "icon_path": icon_path,
        "category": "Personnalisé",
        "command": command,
        "process_names": process_names,
        "order": order,
    }
    if type_ == "game":
        entry["cover_path"] = None
    apps.append(entry)
    _write_raw(data)
    return entry


@_transaction
def update_app(app_id: str, **fields) -> bool:
    """Met à jour uniquement les champs donnés sur l'entrée `app_id`
    (rename, changement de type, etc.) — jamais "cover_path" (filtré)."""
    fields = {k: v for k, v in fields.items() if k not in _PROTECTED_FIELDS}
    if not fields:
        return False
    data = _read_raw()
    for app in data.get("apps", []):
        if app.get("id") == app_id:
            app.update(fields)
            _write_raw(data)
            return True
    return False


@_transaction
def remove_app(app_id: str) -> bool:
    data = _read_raw()
    apps = data.get("apps", [])
    new_apps = [a for a in apps if a.get("id") != app_id]
    if len(new_apps) == len(apps):
        return False
    data["apps"] = new_apps
    _write_raw(data)
    return True


def macros_referencing_app(app_id: str) -> list:
    """Macros contenant au moins une étape "launch_app" référençant
    `app_id` — à appeler AVANT une suppression d'app/jeu pour avertir
    l'utilisateur (voir apps_games_tab.py, étape 8 du plan) plutôt que de
    laisser silencieusement une étape de macro devenir orpheline."""
    return [
        m for m in read_macros()
        if any(s.get("type") == "launch_app" and s.get("app_id") == app_id for s in m.get("steps", []))
    ]


@_transaction
def strip_macro_references(app_id: str) -> None:
    """Retire, dans TOUTES les macros, les étapes "launch_app" qui
    référencent `app_id`. Fonction séparée de remove_app (qui reste une
    simple suppression d'entrée, sans connaissance des macros) : à
    appeler explicitement seulement après que l'utilisateur a confirmé
    vouloir continuer malgré l'avertissement de macros_referencing_app."""
    data = _read_raw()
    macros = data.get("macros", [])
    changed = False
    for m in macros:
        steps = m.get("steps", [])
        new_steps = [s for s in steps if not (s.get("type") == "launch_app" and s.get("app_id") == app_id)]
        if len(new_steps) != len(steps):
            m["steps"] = new_steps
            changed = True
    if changed:
        _write_raw(data)


@_transaction
def reorder_games(id_order: list) -> None:
    """Réassigne "order" (0..N-1) uniquement aux entrées "game" listées
    dans `id_order` — ne touche JAMAIS les entrées "app" (grille à
    emplacements fixes, gérée séparément via set_app_order/swap_app_order)."""
    data = _read_raw()
    apps = data.get("apps", [])
    order_map = {gid: i for i, gid in enumerate(id_order)}
    games = [a for a in apps if _is_game(a)]
    games.sort(key=lambda a: order_map.get(a.get("id"), len(id_order)))
    for i, g in enumerate(games):
        g["order"] = i
    _write_raw(data)


def set_app_order(app_id: str, order: int) -> bool:
    """Assigne directement `app_id` à l'emplacement de grille `order`
    (0..7) — écriture ciblée sur une seule entrée, pas de réindexation des
    autres (une case vide reste vide tant qu'un fichier n'y est pas
    explicitement déposé, jamais de compactage automatique)."""
    return update_app(app_id, order=order)


@_transaction
def swap_app_order(app_id_a: str, app_id_b: str) -> bool:
    """Échange les emplacements de grille de deux entrées "app" (glisser-
    déposer interne d'une tuile déjà assignée vers une autre case)."""
    data = _read_raw()
    apps = data.get("apps", [])
    a = next((x for x in apps if x.get("id") == app_id_a), None)
    b = next((x for x in apps if x.get("id") == app_id_b), None)
    if a is None or b is None:
        return False
    a["order"], b["order"] = b.get("order", 0), a.get("order", 0)
    _write_raw(data)
    return True


@_transaction
def normalize_app_grid_slots() -> None:
    """Corrige les "order" des entrées "app" qui ne correspondent PAS à un
    emplacement de grille valide (0..APPS_GRID_SLOTS-1, sans collision
    avec une autre entrée) — reclasse UNIQUEMENT les entrées en conflit
    dans le premier emplacement libre restant ; ne touche jamais un
    "order" déjà valide (préserve les cases vides intentionnelles, pas de
    compactage). Idempotente : aucune écriture si déjà cohérent. À
    appeler avant toute lecture de la grille Apps — sert de migration
    douce pour une config antérieure à l'introduction de la grille à
    emplacements fixes (l'"order" y était une simple position de liste
    globale, apps et jeux mélangés)."""
    data = _read_raw()
    apps = data.get("apps", [])
    app_entries = [a for a in apps if not _is_game(a)]

    used = set()
    needs_slot = []
    for a in app_entries:
        o = a.get("order")
        if isinstance(o, int) and 0 <= o < APPS_GRID_SLOTS and o not in used:
            used.add(o)
        else:
            needs_slot.append(a)

    if not needs_slot:
        return

    free_slots = [i for i in range(APPS_GRID_SLOTS) if i not in used]
    changed = False
    for a, slot in zip(needs_slot, free_slots):
        a["order"] = slot
        changed = True
    # S'il reste des entrées sans emplacement libre (plus de
    # APPS_GRID_SLOTS apps au total — ne devrait plus arriver une fois la
    # limite appliquée à l'ajout, mais possible sur une config plus
    # ancienne) : laissées avec leur "order" invalide, l'appelant (grille)
    # les traite en overflow plutôt que de perdre l'entrée.

    if changed:
        _write_raw(data)


# ── Macros ("launch_app" / "wait" uniquement — voir core/shortcuts.py::
# _run_macro_step, seuls types d'étape réellement exécutés par le serveur ;
# ne jamais en proposer d'autres côté app compagnon) ─────────────────────

@_transaction
def add_macro(name: str, icon_class: Optional[str], steps: list) -> dict:
    data = _read_raw()
    macros = data.setdefault("macros", [])
    existing_ids = {m.get("id") for m in macros}
    entry = {
        "id": _unique_id(_slugify(name), existing_ids),
        "name": name,
        "icon_class": icon_class,
        "icon_path": None,
        "order": len(macros),
        "steps": steps,
    }
    macros.append(entry)
    _write_raw(data)
    return entry


@_transaction
def update_macro(macro_id: str, **fields) -> bool:
    data = _read_raw()
    for macro in data.get("macros", []):
        if macro.get("id") == macro_id:
            macro.update(fields)
            _write_raw(data)
            return True
    return False


@_transaction
def remove_macro(macro_id: str) -> bool:
    data = _read_raw()
    macros = data.get("macros", [])
    new_macros = [m for m in macros if m.get("id") != macro_id]
    if len(new_macros) == len(macros):
        return False
    data["macros"] = new_macros
    _write_raw(data)
    return True


@_transaction
def reorder_macros(id_order: list) -> None:
    data = _read_raw()
    macros = data.get("macros", [])
    order_map = {macro_id: i for i, macro_id in enumerate(id_order)}
    macros.sort(key=lambda m: order_map.get(m.get("id"), len(id_order)))
    for i, macro in enumerate(macros):
        macro["order"] = i
    data["macros"] = macros
    _write_raw(data)
