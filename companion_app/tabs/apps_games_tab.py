"""
Onglet Apps & Jeux — deux sections séparées, miroir de la structure réelle
tablette (voir Design_code/raccourcis-automotive-minimal.html pour la
référence visuelle des tuiles Apps rapides) :

  - "Apps" : ligne FIXE de 8 cases (1×8, comme le widget Apps rapides
    tablette). Chaque case = un emplacement ("order" 0-7) ; case vide =
    placeholder, case remplie = tuile icône+nom. Le type "app" est
    implicite (déterminé par la ZONE où le fichier est déposé, plus de
    bascule App/Jeu explicite au moment de l'ajout).
  - "Jeux" : liste libre réorganisable (▲▼), sans limite de nombre —
    miroir du widget Jeux tablette, qui pagine automatiquement côté
    tablette. Mécanisme de réorganisation/suppression inchangé. Sa propre
    zone de dépôt (_build_games_drop_zone), même traitement visuel neutre
    (SURFACE_2 + bordure discrète) que la bannière indicative de la
    section Apps (_build_drop_hint) — palette "Automotive Minimal" reprise
    de compagnon-automotive-minimal.html, où les deux zones de dépôt
    partagent désormais le même style discret plutôt qu'un accent marqué.

Étapes 1-9 du plan (Note/) faites : structure statique, dépôt de fichier
sur une case vide, glisser-déposer INTERNE entre cases (réorganisation),
suppression d'une case (bouton ✕), zone de dépôt dédiée à la section Jeux,
message clair (jamais de comportement silencieux) si un fichier est
déposé sur une case déjà remplie ou alors que la grille Apps est pleine,
vrai dégradé (PNG généré via PIL, même palette/hash que shortcuts.js) pour
les jeux sans jaquette au lieu d'une couleur pleine simplifiée, alerte
avant suppression d'une app/jeu référencé dans une macro (voir
_confirm_and_delete_app, partagée entre les deux sections), détection de
doublon à l'ajout (même command ou process_names qu'une entrée existante,
voir config_writer.find_duplicate_entries) avec choix d'annuler, indicateur
⚠ discret (rien de bloqué) si le chemin d'une entrée n'existe plus sur
disque (voir icon_extract.command_path_exists — jamais affiché pour un
lancement par protocole .url, non vérifiable par nature), bouton "Tester"
(▶) par tuile/ligne qui lance `command` directement depuis le compagnon
(_launch_command, contourne le serveur — fonctionne même serveur arrêté),
compteur d'emplacements grille Apps en temps réel dans l'en-tête de
section.

Deux mécanismes de glisser-déposer coexistent sur les mêmes tuiles, sans
se recouper — voir _build_app_slot :
  - Externe (fichier Windows) : protocole OS via tkinterdnd2
    (drop_target_register/dnd_bind), enregistré sur TOUTES les cases
    (vides ET remplies) — jamais de zone morte où déposer un fichier ne
    ferait rien. Vide : assignation à cette case précise. Remplie :
    jamais d'assignation automatique (le contenu d'une case ne change
    qu'via son ✕), juste un message — différent selon qu'il reste ou non
    une case libre ailleurs dans la grille.
  - Interne (tuile déjà assignée -> une autre case) : événements souris
    Tkinter standards (ButtonPress-1/B1-Motion/ButtonRelease-1), UNIQUEMENT
    enregistrés sur les cases REMPLIES. Ce sont deux systèmes d'événements
    Tk totalement indépendants (l'un piloté par l'extension tkdnd, l'autre
    par la boucle d'événements Tk normale) — aucun risque de conflit : le
    système externe ne fait jamais qu'assigner (case vide) ou avertir
    (case remplie), jamais déplacer, donc les deux ne se marchent jamais
    dessus même quand ils coexistent sur la même case remplie.

order pour "app" vs "game" — deux espaces de numérotation INDÉPENDANTS,
tous les deux stockés dans le même champ "order" (voir
config_writer.py::add_app/set_app_order/swap_app_order/reorder_games/
normalize_app_grid_slots) : pour une "app", c'est un numéro d'emplacement
de grille 0-7 ; pour un "game", une simple position de fin de liste.

Jaquette Steam (cover_path) : jamais écrite par l'app compagnon — c'est
main.py qui la récupère de façon asynchrone (services/steam_covers.py,
voir volet A). Un jeu nouvellement ajouté affiche donc le placeholder en
dégradé jusqu'à ce que le serveur la trouve et que ce fichier soit rouvert.
"""

import math
import subprocess
import tkinter.messagebox as messagebox
from pathlib import Path
from typing import Optional

import customtkinter as ctk
from PIL import Image
from tkinterdnd2 import DND_FILES

from companion_app import config_writer, icon_extract, theme
from companion_app.server_control import CREATE_NO_WINDOW, ServerController
from companion_app.toast import show_toast

PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent
ICON_DIR = PROJECT_ROOT / "assets" / "shortcut_icons"

APPS_GRID_SLOTS = config_writer.APPS_GRID_SLOTS  # 8
APPS_GRID_COLS = 8  # une seule ligne de 8, comme l'onglet Raccourcis de la tablette (avant le 2026-11-18 : grille 4×2)

# Palette + algorithme de sélection REPRIS À L'IDENTIQUE de shortcuts.js::
# PALETTE/hashStr/paletteFor (voir étape 7 du plan : "pas de 3e visuel" —
# un jeu sans jaquette doit afficher EXACTEMENT le même dégradé ici que sur
# la tablette, pas une approximation qui lui est propre). _js_hash_str
# réplique le hash JS (h = ((h<<5)-h+charCode)|0, simplifiable en
# 31*h+charCode sous wraparound 32 bits signé) — vérifié bit à bit contre
# la fonction JS réelle via node avant intégration.
_GAME_GRADIENT_PALETTE = [
    ("#3a3ea8", "#1c1f52"),
    ("#a542e0", "#4c1780"),
    ("#e08a2f", "#5c2c0a"),
    ("#2f7ee0", "#0a2a5c"),
    ("#d94f7a", "#5c0a2c"),
    ("#2fae7e", "#0a3d2a"),
]
_GAME_GRADIENT_ANGLE_DEG = 155  # même angle que le CSS : linear-gradient(155deg, c0, c1)


def _js_hash_str(s: str) -> int:
    h = 0
    for ch in s:
        h = (31 * h + ord(ch)) & 0xFFFFFFFF
        if h >= 0x80000000:
            h -= 0x100000000
    return abs(h)


def _gradient_colors_for(key: str) -> tuple:
    return _GAME_GRADIENT_PALETTE[_js_hash_str(key) % len(_GAME_GRADIENT_PALETTE)]


def _hex_to_rgb(hex_color: str) -> tuple:
    hex_color = hex_color.lstrip("#")
    return tuple(int(hex_color[i:i + 2], 16) for i in (0, 2, 4))


def _css_linear_gradient_image(width: int, height: int, angle_deg: float, c0_hex: str, c1_hex: str) -> Image.Image:
    """Reproduit le rendu de `background: linear-gradient(angle, c0, c1)`
    (convention CSS : 0° = vers le haut, augmente dans le sens horaire) —
    CTkFrame n'a pas d'équivalent natif, ce PNG généré à la volée (taille
    de la vignette, coût négligeable) est affiché via CTkImage à la place."""
    c0, c1 = _hex_to_rgb(c0_hex), _hex_to_rgb(c1_hex)
    theta = math.radians(angle_deg)
    dx, dy = math.sin(theta), -math.cos(theta)
    corners = [(0, 0), (width, 0), (0, height), (width, height)]
    projections = [px * dx + py * dy for px, py in corners]
    pmin, pmax = min(projections), max(projections)
    span = (pmax - pmin) or 1.0

    img = Image.new("RGB", (width, height))
    pixels = img.load()
    for y in range(height):
        for x in range(width):
            t = ((x * dx + y * dy) - pmin) / span
            t = 0.0 if t < 0 else (1.0 if t > 1 else t)
            pixels[x, y] = (
                round(c0[0] + (c1[0] - c0[0]) * t),
                round(c0[1] + (c1[1] - c0[1]) * t),
                round(c0[2] + (c1[2] - c0[2]) * t),
            )
    return img


def _confirm_and_delete_app(app: dict, location_label: str, on_change) -> None:
    """Suppression d'une app/jeu, PARTAGÉE entre la grille Apps et la liste
    Jeux (mêmes règles des deux côtés — étape 8 du plan) : avertit d'abord
    si l'entrée est référencée dans une ou plusieurs macros (liste leurs
    noms), puisque la supprimer sans le dire laisserait une étape
    "launch_app" orpheline (macros_tab.py l'affiche alors comme "(app
    supprimée)", jamais un crash, mais silencieusement dégradée — contraire
    au principe général du plan : jamais de comportement silencieux). Si
    l'utilisateur choisit de continuer malgré l'avertissement, l'étape
    correspondante est retirée de CES macros en même temps que l'entrée.
    Sans macro concernée : simple confirmation, comportement inchangé."""
    name = app.get("name", app.get("id", "?"))
    affected = config_writer.macros_referencing_app(app["id"])

    if affected:
        macro_names = ", ".join(f"« {m.get('name', m.get('id', '?'))} »" for m in affected)
        proceed = messagebox.askyesno(
            "Utilisée dans des macros",
            f"'{name}' est utilisée dans {len(affected)} macro(s) : {macro_names}.\n\n"
            "Continuer retirera aussi l'étape correspondante de ces macros.\n\n"
            "Continuer la suppression ?",
        )
        if not proceed:
            return
        config_writer.remove_app(app["id"])
        config_writer.strip_macro_references(app["id"])
        on_change()
        return

    if messagebox.askyesno(
        "Supprimer",
        f"Retirer '{name}' {location_label} ?\n(Ne désinstalle rien — seulement l'entrée dans Cockpit OS.)",
    ):
        config_writer.remove_app(app["id"])
        on_change()


def _launch_command(command: str) -> tuple:
    """Lance `command` directement depuis le compagnon — même mécanisme que
    core/shortcuts.py::_launch_app_by_id côté serveur (subprocess.Popen,
    shell=True, sans fenêtre console). Utilisé par le bouton "Tester"
    (étape 11 du plan) : contourne volontairement le serveur HTTP —
    fonctionne même serveur arrêté, pas d'aller-retour réseau pour un
    simple test local. Retourne (succès, message_erreur | None)."""
    try:
        subprocess.Popen(command, shell=True, creationflags=CREATE_NO_WINDOW)
        return True, None
    except OSError as e:
        return False, str(e)


def _resolve_asset_path(icon_path: Optional[str]) -> Optional[Path]:
    """"/assets/shortcut_icons/x.png" (chemin web, tel que stocké dans
    shortcuts_config.json) -> chemin disque réel. None si absent/introuvable."""
    if not icon_path:
        return None
    rel = icon_path.lstrip("/")
    if rel.startswith("assets/"):
        rel = rel[len("assets/"):]
    p = PROJECT_ROOT / "assets" / rel
    return p if p.exists() else None


def _build_drop_hint(parent: ctk.CTkFrame, text: str) -> ctk.CTkFrame:
    """Bannière de dépôt neutre, partagée par les sections Apps et Jeux
    (maquette compagnon-automotive-minimal.html : les deux zones de dépôt
    ont désormais le même traitement discret — fond SURFACE_2, bordure
    approximant le pointillé blanc translucide de la maquette, texte gris
    tertiaire). Purement indicatif : les cibles de dépôt réelles restent
    les cases/la liste elles-mêmes, pas cette bannière."""
    zone = ctk.CTkFrame(
        parent, corner_radius=theme.RADIUS_CARD, fg_color=theme.SURFACE_2,
        border_width=1, border_color=theme.EMPTY_SLOT_BORDER, height=48,
    )
    zone.grid_propagate(False)
    ctk.CTkLabel(zone, text=text, font=theme.font(12, "bold"), text_color=theme.TEXT_TERTIARY).pack(expand=True)
    return zone


def build(parent: ctk.CTkFrame, controller: ServerController) -> None:
    parent.grid_columnconfigure(0, weight=1)
    parent.grid_rowconfigure(0, weight=1)

    outer = ctk.CTkScrollableFrame(parent, fg_color="transparent")
    outer.grid(row=0, column=0, sticky="nsew")
    outer.grid_columnconfigure(0, weight=1)

    # ── Section Apps — un panneau (SURFACE_1) contenant titre, zone de
    # dépôt indicative, compteur et ligne fixe 1×8 ──────────────────────
    apps_panel = ctk.CTkFrame(outer, fg_color=theme.SURFACE_1, corner_radius=theme.RADIUS_PANEL)
    apps_panel.grid(row=0, column=0, sticky="ew", pady=(0, 16))
    apps_panel.grid_columnconfigure(0, weight=1)

    ctk.CTkLabel(apps_panel, text="Apps — ligne de l'onglet Raccourcis (de gauche à droite)", font=theme.font(14, "bold"), text_color=theme.TEXT_SECONDARY).grid(row=0, column=0, sticky="w", padx=20, pady=(18, 10))

    _build_drop_hint(apps_panel, "↓ Glisser un .exe ou un raccourci .lnk sur une case").grid(row=1, column=0, sticky="ew", padx=20, pady=(0, 10))

    apps_counter_label = ctk.CTkLabel(apps_panel, text="", font=theme.font(11), text_color=theme.TEXT_TERTIARY)
    apps_counter_label.grid(row=2, column=0, sticky="w", padx=20, pady=(0, 8))

    apps_grid_frame = ctk.CTkFrame(apps_panel, fg_color="transparent")
    apps_grid_frame.grid(row=3, column=0, sticky="ew", padx=20, pady=(0, 20))
    for c in range(APPS_GRID_COLS):
        apps_grid_frame.grid_columnconfigure(c, weight=1, uniform="appcol")

    def refresh_apps_grid() -> None:
        for w in apps_grid_frame.winfo_children():
            w.destroy()

        config_writer.normalize_app_grid_slots()
        app_entries = [a for a in config_writer.read_apps() if (a.get("type") or "app") != "game"]

        slots: list = [None] * APPS_GRID_SLOTS
        overflow = []
        for a in app_entries:
            o = a.get("order")
            if isinstance(o, int) and 0 <= o < APPS_GRID_SLOTS and slots[o] is None:
                slots[o] = a
            else:
                overflow.append(a)  # ne devrait plus arriver après normalize_app_grid_slots, sauf > 8 apps

        used_slots = sum(1 for s in slots if s is not None)
        apps_counter_label.configure(text=f"{used_slots}/{APPS_GRID_SLOTS} emplacements utilisés")

        rows_needed = -(-APPS_GRID_SLOTS // APPS_GRID_COLS)
        for r in range(rows_needed):
            apps_grid_frame.grid_rowconfigure(r, weight=1, uniform="approw")

        # Partagés par toutes les cases de CETTE passe de rendu (recréés à
        # chaque refresh_apps_grid — un glisser-déposer ne survit jamais à
        # un rafraîchissement, il se termine toujours avant) : `cells`
        # permet à une case de retrouver/restyler une AUTRE case pendant le
        # survol (glisser-déposer interne), `drag_state` porte l'état de
        # glisser en cours (aucune case n'a besoin de le connaître avant
        # qu'un glisser démarre réellement).
        cells: dict = {}
        drag_state: dict = {"active": False}
        for i in range(APPS_GRID_SLOTS):
            r, c = divmod(i, APPS_GRID_COLS)
            _build_app_slot(apps_grid_frame, slots[i], r, c, i, refresh_apps_grid, cells, drag_state)

        if overflow:
            # Situation de transition uniquement (config antérieure à la
            # grille à emplacements fixes, plus de 8 apps déjà présentes) —
            # signalé plutôt que silencieusement perdu ; la limite à 8 est
            # appliquée dès l'ajout à partir de l'étape 6.
            ctk.CTkLabel(
                apps_panel, text=f"⚠ {len(overflow)} app(s) au-delà des 8 emplacements (config antérieure) : "
                            + ", ".join(a.get("name", a.get("id", "?")) for a in overflow),
                font=theme.font(11), text_color=theme.WARNING, wraplength=700, justify="left",
            ).grid(row=4, column=0, sticky="w", padx=20, pady=(0, 16))

    # ── Section Jeux — un panneau (SURFACE_1) contenant titre, zone de
    # dépôt indicative (même style que la zone Apps ci-dessus — les deux
    # zones de dépôt partagent maintenant un traitement neutre unique, voir
    # _build_drop_hint) et liste libre réorganisable ────────────────────
    games_panel = ctk.CTkFrame(outer, fg_color=theme.SURFACE_1, corner_radius=theme.RADIUS_PANEL)
    games_panel.grid(row=1, column=0, sticky="ew")
    games_panel.grid_columnconfigure(0, weight=1)

    ctk.CTkLabel(games_panel, text="Jeux", font=theme.font(14, "bold"), text_color=theme.TEXT_SECONDARY).grid(row=0, column=0, sticky="w", padx=20, pady=(18, 10))

    games_list_frame = ctk.CTkFrame(games_panel, fg_color="transparent")
    games_list_frame.grid(row=2, column=0, sticky="ew", padx=20, pady=(0, 20))

    def refresh_games_list() -> None:
        for w in games_list_frame.winfo_children():
            w.destroy()
        games = sorted([a for a in config_writer.read_apps() if a.get("type") == "game"], key=lambda a: a.get("order", 0))
        if not games:
            ctk.CTkLabel(games_list_frame, text="Aucun jeu configuré", font=theme.font(12), text_color=theme.TEXT_TERTIARY).pack(pady=16)
            return
        for i, g in enumerate(games):
            _build_game_row(games_list_frame, g, i, len(games), refresh_games_list)

    # Zone de dépôt dédiée aux Jeux — persistante (contrairement aux cases
    # Apps, jamais reconstruite à chaque refresh : sa présence ne dépend pas
    # des données).
    _build_games_drop_zone(games_panel, refresh_games_list).grid(row=1, column=0, sticky="ew", padx=20, pady=(0, 10))

    refresh_apps_grid()
    refresh_games_list()


# ══════════════════════════════════════════════════════════════════════
# Section Apps — ligne fixe 1×8
# ══════════════════════════════════════════════════════════════════════

_DRAG_THRESHOLD_PX = 6  # tolérance avant qu'un appui soit considéré comme un glisser plutôt qu'un simple clic


def _has_free_slot(cells: dict) -> bool:
    """True s'il reste au moins une case vide dans la grille Apps — extrait
    de on_drop_occupied (voir _build_app_slot) pour rester testable sans
    passer par un vrai événement tkdnd (le simulateur de tests de ce
    fichier ne peut pas synthétiser %D, propre à l'extension tkdnd)."""
    return any(c.cockpit_app is None for c in cells.values())


def _find_slot_index(widget) -> Optional[int]:
    """Remonte la hiérarchie de widgets depuis `widget` (ce que winfo_containing
    renvoie peut être un label enfant, pas la case elle-même) jusqu'à
    trouver l'attribut cockpit_slot_index posé sur chaque case dans
    _build_app_slot. None si le curseur n'est au-dessus d'aucune case
    (relâché en dehors de la grille)."""
    w = widget
    while w is not None:
        idx = getattr(w, "cockpit_slot_index", None)
        if idx is not None:
            return idx
        w = getattr(w, "master", None)
    return None


def _apply_cell_rest_style(cell: ctk.CTkFrame, app: Optional[dict]) -> None:
    """Réapplique l'apparence "au repos" d'une case (vide ou remplie) —
    utilisé pour effacer la surbrillance de survol posée pendant un
    glisser-déposer interne."""
    if app is None:
        cell.configure(fg_color="transparent", border_width=2, border_color=theme.EMPTY_SLOT_BORDER)
    else:
        cell.configure(fg_color=theme.SURFACE_2, border_width=0, border_color=theme.EMPTY_SLOT_BORDER)


def _build_app_slot(grid_frame: ctk.CTkFrame, app: Optional[dict], row: int, col: int, slot_index: int, on_change, cells: dict, drag_state: dict) -> None:
    cell = ctk.CTkFrame(grid_frame, corner_radius=12, width=96, height=148)
    _apply_cell_rest_style(cell, app)
    cell.grid(row=row, column=col, sticky="nsew", padx=4, pady=6)
    cell.grid_propagate(False)

    # Posés directement sur l'objet widget (attributs Python arbitraires,
    # sans rapport avec Tk) — permet à _find_slot_index de retrouver la
    # case et son contenu depuis n'importe quel widget enfant, sans table
    # de correspondance séparée à tenir synchronisée.
    cell.cockpit_slot_index = slot_index
    cell.cockpit_app = app
    cells[slot_index] = cell

    if app is None:
        plus_label = ctk.CTkLabel(cell, text="+", font=theme.font(26), text_color=theme.TEXT_TERTIARY)
        plus_label.pack(expand=True, pady=(14, 0))
        hint_label = ctk.CTkLabel(cell, text="Glisser ici", font=theme.font(10), text_color=theme.TEXT_TERTIARY, wraplength=84)
        hint_label.pack(pady=(0, 12))

        def on_drop(event) -> None:
            paths = cell.tk.splitlist(event.data)
            if not paths:
                return
            path = paths[0]
            ext = Path(path).suffix.lower()
            if ext not in (".exe", ".lnk", ".url"):
                messagebox.showwarning("Format non supporté", f"'{Path(path).name}' n'est ni un .exe, ni un .lnk, ni un .url.")
                return
            _open_add_dialog(grid_frame, path, on_change, forced_type="app", forced_order=slot_index)

        # Glisser-déposer EXTERNE (fichier Windows, protocole OS tkdnd) —
        # uniquement sur les cases vides. Enregistré sur la case ET ses
        # labels enfants : tkinterdnd2 cible le widget exact sous le
        # curseur, pas son parent.
        for w in (cell, plus_label, hint_label):
            w.drop_target_register(DND_FILES)
            w.dnd_bind("<<Drop>>", on_drop)
        return

    # Badge SURFACE_1 derrière l'icône (maquette : .app-slot .ic), pour les
    # deux cas (vraie icône extraite ET repli générique 📦) — cohérence
    # visuelle même quand l'icône réelle n'a pas encore été extraite.
    icon_badge = ctk.CTkFrame(cell, fg_color=theme.SURFACE_1, corner_radius=theme.RADIUS_SMALL, width=48, height=48)
    icon_badge.pack(pady=(14, 6))
    icon_badge.pack_propagate(False)

    asset_path = _resolve_asset_path(app.get("icon_path"))
    icon_label = ctk.CTkLabel(icon_badge, text="", width=44, height=44)
    if asset_path:
        try:
            from PIL import Image
            img = Image.open(asset_path)
            ctk_img = ctk.CTkImage(light_image=img, dark_image=img, size=(36, 36))
            icon_label.configure(image=ctk_img)
        except Exception:
            icon_label.configure(text="📦", font=theme.font(22), text_color=theme.TEXT_PRIMARY)
    else:
        icon_label.configure(text="📦", font=theme.font(22), text_color=theme.TEXT_PRIMARY)
    icon_label.pack(expand=True)

    name_label = ctk.CTkLabel(
        cell, text=app.get("name", app.get("id", "?")), font=theme.font(11), text_color=theme.TEXT_SECONDARY,
        wraplength=84, justify="center",
    )
    name_label.pack(pady=(0, 30))

    def do_delete() -> None:
        _confirm_and_delete_app(app, "de la grille Apps", on_change)

    # Badge ✕ en overlay (place(), pas pack — ne doit pas perturber la
    # disposition icône/nom ci-dessus) : un widget séparé, pas dans la
    # boucle de bind() du glisser-déposer interne ci-dessous, donc son
    # clic ne déclenche jamais on_press/on_release de la case (chaque
    # widget Tk ne reçoit que les événements qui lui sont destinés, pas
    # ceux de ses enfants).
    delete_btn = ctk.CTkButton(
        cell, text="✕", width=20, height=20, corner_radius=10,
        fg_color=theme.DANGER_SOFT, hover_color=theme.DANGER_SOFT_HOVER, text_color=theme.DANGER,
        font=theme.font(10, "bold"), command=do_delete,
    )
    delete_btn.place(relx=1.0, rely=0.0, x=-6, y=6, anchor="ne")

    # Indicateur de chemin invalide (étape 10 du plan) — coin haut-GAUCHE
    # (le ✕ occupe déjà le haut-droit), discret, ne bloque rien : la tuile
    # reste cliquable/déplaçable normalement, seul un clic sur l'icône
    # elle-même explique le problème (voir command_path_exists — None
    # signifie "non vérifiable", ex. lancement par protocole .url, jamais
    # traité comme une alerte).
    if icon_extract.command_path_exists(app.get("command")) is False:
        def show_path_warning() -> None:
            messagebox.showwarning(
                "Chemin introuvable",
                f"'{app.get('name', app.get('id', '?'))}' pointe vers un emplacement qui n'existe plus :\n{app.get('command')}\n\n"
                "L'app reste dans la liste, mais son lancement échouera tant que le chemin n'est pas corrigé (renommer/déplacer un raccourci, réinstallation...).",
            )

        warn_label = ctk.CTkLabel(cell, text="⚠", font=theme.font(13, "bold"), text_color=theme.WARNING, width=18, height=18)
        warn_label.place(relx=0.0, rely=0.0, x=6, y=6, anchor="nw")
        warn_label.bind("<Button-1>", lambda e: show_path_warning())

    # Bouton "Tester" (étape 11 du plan) — coin bas-droit (seul coin encore
    # libre : ✕ en haut-droit, ⚠ éventuel en haut-gauche), lance `command`
    # directement depuis le compagnon via _launch_command.
    def do_test() -> None:
        command = app.get("command")
        if not command:
            messagebox.showwarning("Impossible de tester", f"'{app.get('name', app.get('id', '?'))}' n'a pas de commande de lancement configurée.")
            return
        ok, err = _launch_command(command)
        if ok:
            show_toast(cell.winfo_toplevel(), f"Lancement de « {app.get('name', app.get('id', '?'))} »…")
        else:
            messagebox.showwarning("Échec du lancement", f"Impossible de lancer '{app.get('name', app.get('id', '?'))}' :\n{err}")

    test_btn = ctk.CTkButton(
        cell, text="▶", width=20, height=20, corner_radius=10,
        fg_color=theme.SURFACE_1, hover_color=theme.ACCENT_HOVER, text_color=theme.ACCENT,
        font=theme.font(10, "bold"), command=do_test,
    )
    test_btn.place(relx=1.0, rely=1.0, x=-6, y=-6, anchor="se")

    # Dépôt de fichier EXTERNE sur une case déjà REMPLIE — jamais silencieux
    # (voir plan, étape 6) : contrairement à une case vide, on n'assigne
    # jamais automatiquement ici (une case remplie garde son contenu tant
    # que son ✕ n'a pas été cliqué), mais on prévient toujours plutôt que
    # de ne rien faire. Message différent selon qu'il reste ou non une case
    # libre ailleurs dans la grille (lu depuis `cells`, peuplé pour les 8
    # cases par le moment où un dépôt peut réellement survenir).
    def on_drop_occupied(event) -> None:
        paths = cell.tk.splitlist(event.data)
        if not paths:
            return
        path = paths[0]
        ext = Path(path).suffix.lower()
        if ext not in (".exe", ".lnk", ".url"):
            messagebox.showwarning("Format non supporté", f"'{Path(path).name}' n'est ni un .exe, ni un .lnk, ni un .url.")
            return
        if _has_free_slot(cells):
            messagebox.showinfo(
                "Case déjà occupée",
                "Cette case contient déjà une app.\nDéposez le fichier sur une case vide (avec un « + »), ou retirez d'abord celle-ci (✕).",
            )
        else:
            messagebox.showwarning(
                "Grille pleine",
                "Les 8 emplacements de la grille Apps sont déjà utilisés.\nRetirez une app (✕) avant d'en ajouter une nouvelle.",
            )

    for w in (cell, icon_badge, icon_label, name_label):
        w.drop_target_register(DND_FILES)
        w.dnd_bind("<<Drop>>", on_drop_occupied)

    # ── Glisser-déposer INTERNE (réorganisation entre cases) — événements
    # souris Tk standards, système totalement indépendant du tkdnd
    # ci-dessus (voir docstring du module). Uniquement sur les cases
    # REMPLIES (rien à faire glisser depuis une case vide). ──
    def on_press(event) -> None:
        drag_state.clear()
        drag_state.update(active=True, moved=False, source_slot=slot_index, source_app_id=app["id"], start_x=event.x_root, start_y=event.y_root, target_slot=None)

    def on_motion(event) -> None:
        if not drag_state.get("active"):
            return
        dx = abs(event.x_root - drag_state["start_x"])
        dy = abs(event.y_root - drag_state["start_y"])
        if not drag_state["moved"] and (dx > _DRAG_THRESHOLD_PX or dy > _DRAG_THRESHOLD_PX):
            drag_state["moved"] = True
            _apply_cell_rest_style(cell, app)
            cell.configure(border_width=2, border_color=theme.ACCENT)  # case source : "en cours de déplacement"
        if not drag_state["moved"]:
            return

        under = cell.winfo_containing(event.x_root, event.y_root)
        target_slot = _find_slot_index(under) if under is not None else None
        if target_slot == drag_state["source_slot"]:
            target_slot = None  # survoler sa propre case n'est pas une cible valide

        prev_target = drag_state.get("target_slot")
        if prev_target != target_slot:
            if prev_target is not None and prev_target in cells:
                _apply_cell_rest_style(cells[prev_target], cells[prev_target].cockpit_app)
            if target_slot is not None and target_slot in cells:
                cells[target_slot].configure(border_width=2, border_color=theme.ACCENT)
            drag_state["target_slot"] = target_slot

    def on_release(event) -> None:
        if not drag_state.get("active"):
            return
        was_moved = drag_state.get("moved")
        target_slot = drag_state.get("target_slot")
        source_app_id = drag_state.get("source_app_id")
        drag_state.clear()
        drag_state["active"] = False

        if not was_moved or target_slot is None:
            # Simple clic (pas de déplacement) ou relâché hors de toute
            # case valide : annule visuellement, rien à écrire.
            if cell.winfo_exists():
                _apply_cell_rest_style(cell, app)
            return

        target_cell = cells.get(target_slot)
        target_app = target_cell.cockpit_app if target_cell else None
        if target_app is None:
            config_writer.set_app_order(source_app_id, target_slot)
        else:
            config_writer.swap_app_order(source_app_id, target_app["id"])
        on_change()  # reconstruit toute la grille — efface aussi toute surbrillance résiduelle

    for w in (cell, icon_badge, icon_label, name_label):
        w.bind("<ButtonPress-1>", on_press)
        w.bind("<B1-Motion>", on_motion)
        w.bind("<ButtonRelease-1>", on_release)


# ══════════════════════════════════════════════════════════════════════
# Section Jeux — liste libre réorganisable (inchangée, juste déplacée ici)
# ══════════════════════════════════════════════════════════════════════

def _build_games_drop_zone(parent: ctk.CTkFrame, on_added) -> ctk.CTkFrame:
    """Zone de dépôt pour AJOUTER un jeu — pas de notion de case/emplacement
    ici (liste libre, contrairement à la grille Apps) : un seul dépôt
    accepté à la fois, toujours ajouté en fin de liste (order=None ->
    config_writer.add_app calcule automatiquement len(games) pour un
    "game", voir sa docstring). Même traitement visuel neutre que
    _build_drop_hint (maquette : les deux zones de dépôt, Apps et Jeux, ont
    désormais le même style discret) — pas réutilisable telle quelle car
    celle-ci doit rester une VRAIE cible de dépôt (drop_target_register),
    contrairement à la bannière purement indicative de la section Apps."""
    zone = ctk.CTkFrame(
        parent, corner_radius=theme.RADIUS_CARD, fg_color=theme.SURFACE_2,
        border_width=1, border_color=theme.EMPTY_SLOT_BORDER, height=48,
    )
    zone.grid_propagate(False)

    icon_label = ctk.CTkLabel(zone, text="↓", font=theme.font(14, "bold"), text_color=theme.TEXT_TERTIARY)
    icon_label.pack(side="left", padx=(18, 8), pady=10)
    hint_label = ctk.CTkLabel(zone, text="Glisser un jeu ici (.exe, .lnk, .url)", font=theme.font(12, "bold"), text_color=theme.TEXT_TERTIARY)
    hint_label.pack(side="left", pady=10)

    def on_drop(event) -> None:
        paths = zone.tk.splitlist(event.data)
        if not paths:
            return
        path = paths[0]
        ext = Path(path).suffix.lower()
        if ext not in (".exe", ".lnk", ".url"):
            messagebox.showwarning("Format non supporté", f"'{Path(path).name}' n'est ni un .exe, ni un .lnk, ni un .url.")
            return
        _open_add_dialog(parent, path, on_added, forced_type="game")

    for w in (zone, icon_label, hint_label):
        w.drop_target_register(DND_FILES)
        w.dnd_bind("<<Drop>>", on_drop)

    return zone


def _build_game_row(list_frame: ctk.CTkFrame, app: dict, index: int, total: int, on_change) -> None:
    row = ctk.CTkFrame(list_frame, fg_color=theme.SURFACE_2, corner_radius=theme.RADIUS_CARD)
    row.pack(fill="x", pady=4, padx=2)

    thumb_size = (36, 48)
    asset_path = _resolve_asset_path(app.get("cover_path"))
    thumb_holder = ctk.CTkFrame(row, width=thumb_size[0], height=thumb_size[1], corner_radius=6, fg_color=theme.SURFACE_1)
    thumb_holder.pack(side="left", padx=(10, 12), pady=10)
    thumb_holder.pack_propagate(False)

    thumb_img = None
    if asset_path:
        try:
            thumb_img = Image.open(asset_path)
        except Exception:
            thumb_img = None  # jaquette illisible -> repli sur le dégradé ci-dessous, jamais un 3e visuel
    if thumb_img is None:
        # Pas de jaquette Steam connue : même dégradé déterministe que la
        # tablette pour ce jeu (voir _gradient_colors_for), jamais une
        # couleur pleine simplifiée — c'est le seul autre état visuel prévu
        # (étape 7 du plan : "pas de 3e visuel").
        c0, c1 = _gradient_colors_for(app.get("id", ""))
        thumb_img = _css_linear_gradient_image(thumb_size[0], thumb_size[1], _GAME_GRADIENT_ANGLE_DEG, c0, c1)

    ctk_img = ctk.CTkImage(light_image=thumb_img, dark_image=thumb_img, size=thumb_size)
    ctk.CTkLabel(thumb_holder, image=ctk_img, text="").pack(expand=True, fill="both")

    info = ctk.CTkFrame(row, fg_color="transparent")
    info.pack(side="left", fill="both", expand=True, pady=8)
    ctk.CTkLabel(info, text=app.get("name", app.get("id", "?")), font=theme.font(14, "bold"), text_color=theme.TEXT_PRIMARY, anchor="w").pack(anchor="w")

    subtitle_row = ctk.CTkFrame(info, fg_color="transparent")
    subtitle_row.pack(anchor="w")
    ctk.CTkLabel(subtitle_row, text="🎮 Jeu", font=theme.font(11), text_color=theme.TEXT_TERTIARY, anchor="w").pack(side="left")

    # Indicateur de chemin invalide (étape 10 du plan) — discret, ne bloque
    # rien : accolé au sous-titre plutôt qu'en overlay (pas de coin libre
    # sur une ligne de liste comme sur une case de grille).
    if icon_extract.command_path_exists(app.get("command")) is False:
        def show_path_warning() -> None:
            messagebox.showwarning(
                "Chemin introuvable",
                f"'{app.get('name', app.get('id', '?'))}' pointe vers un emplacement qui n'existe plus :\n{app.get('command')}\n\n"
                "Le jeu reste dans la liste, mais son lancement échouera tant que le chemin n'est pas corrigé.",
            )

        warn_label = ctk.CTkLabel(subtitle_row, text=" ⚠ Chemin introuvable", font=theme.font(11, "bold"), text_color=theme.WARNING, anchor="w")
        warn_label.pack(side="left", padx=(6, 0))
        warn_label.bind("<Button-1>", lambda e: show_path_warning())

    def do_rename() -> None:
        _open_rename_dialog(list_frame, app, on_change)

    ctk.CTkButton(row, text="✎", width=32, fg_color=theme.SURFACE_1, hover_color=theme.SURFACE_2_HOVER, text_color=theme.TEXT_SECONDARY, command=do_rename).pack(side="left", padx=2)

    def do_test() -> None:
        command = app.get("command")
        if not command:
            messagebox.showwarning("Impossible de tester", f"'{app.get('name', app.get('id', '?'))}' n'a pas de commande de lancement configurée.")
            return
        ok, err = _launch_command(command)
        if ok:
            show_toast(row.winfo_toplevel(), f"Lancement de « {app.get('name', app.get('id', '?'))} »…")
        else:
            messagebox.showwarning("Échec du lancement", f"Impossible de lancer '{app.get('name', app.get('id', '?'))}' :\n{err}")

    ctk.CTkButton(row, text="▶", width=32, fg_color=theme.SURFACE_1, hover_color=theme.ACCENT_HOVER, text_color=theme.ACCENT, command=do_test).pack(side="left", padx=2)

    def do_up() -> None:
        if index == 0:
            return
        games = sorted([a for a in config_writer.read_apps() if a.get("type") == "game"], key=lambda a: a.get("order", 0))
        ids = [g["id"] for g in games]
        ids[index - 1], ids[index] = ids[index], ids[index - 1]
        config_writer.reorder_games(ids)
        on_change()

    def do_down() -> None:
        if index >= total - 1:
            return
        games = sorted([a for a in config_writer.read_apps() if a.get("type") == "game"], key=lambda a: a.get("order", 0))
        ids = [g["id"] for g in games]
        ids[index + 1], ids[index] = ids[index], ids[index + 1]
        config_writer.reorder_games(ids)
        on_change()

    ctk.CTkButton(row, text="▲", width=28, fg_color=theme.SURFACE_1, hover_color=theme.SURFACE_2_HOVER, text_color=theme.TEXT_SECONDARY, state="disabled" if index == 0 else "normal", command=do_up).pack(side="left", padx=1)
    ctk.CTkButton(row, text="▼", width=28, fg_color=theme.SURFACE_1, hover_color=theme.SURFACE_2_HOVER, text_color=theme.TEXT_SECONDARY, state="disabled" if index >= total - 1 else "normal", command=do_down).pack(side="left", padx=(1, 10))

    def do_delete() -> None:
        _confirm_and_delete_app(app, "de la liste", on_change)

    ctk.CTkButton(row, text="✕", width=32, fg_color=theme.DANGER_SOFT, hover_color=theme.DANGER_SOFT_HOVER, text_color=theme.DANGER, command=do_delete).pack(side="right", padx=10)


def _open_rename_dialog(parent: ctk.CTkBaseClass, app: dict, on_change) -> None:
    dlg = ctk.CTkToplevel(parent)
    dlg.title("Renommer")
    dlg.geometry("360x150")
    dlg.configure(fg_color=theme.SURFACE_1)
    dlg.transient(parent.winfo_toplevel())
    dlg.grab_set()

    ctk.CTkLabel(dlg, text="Nom affiché", font=theme.font(13, "bold"), text_color=theme.TEXT_PRIMARY).pack(anchor="w", padx=16, pady=(16, 4))
    entry = ctk.CTkEntry(dlg, fg_color=theme.SURFACE_2, text_color=theme.TEXT_PRIMARY)
    entry.insert(0, app.get("name", ""))
    entry.pack(fill="x", padx=16)

    def confirm() -> None:
        new_name = entry.get().strip()
        if new_name:
            config_writer.update_app(app["id"], name=new_name)
            on_change()
        dlg.destroy()

    btn_row = ctk.CTkFrame(dlg, fg_color="transparent")
    btn_row.pack(fill="x", padx=16, pady=16)
    ctk.CTkButton(btn_row, text="Annuler", fg_color=theme.SURFACE_2, hover_color=theme.SURFACE_2_HOVER, command=dlg.destroy).pack(side="left", expand=True, fill="x", padx=(0, 6))
    ctk.CTkButton(btn_row, text="Enregistrer", fg_color=theme.GRADIENT_MID, hover_color=theme.GRADIENT_MID_HOVER, command=confirm).pack(side="left", expand=True, fill="x", padx=(6, 0))


# ══════════════════════════════════════════════════════════════════════
# Dialogue d'ajout — commun aux deux sections (Apps : forced_type="app" +
# forced_order=<case> ; Jeux : forced_type="game", order calculé en fin de
# liste par config_writer.add_app).
# ══════════════════════════════════════════════════════════════════════

def _open_add_dialog(parent: ctk.CTkBaseClass, dropped_path: str, on_added, forced_type: Optional[str] = None, forced_order: Optional[int] = None) -> None:
    command, suggested_name, process_name = icon_extract.resolve_drop_info(dropped_path)

    dlg = ctk.CTkToplevel(parent)
    dlg.title("Ajouter")
    dlg.geometry("380x320" if forced_type else "380x360")
    dlg.configure(fg_color=theme.SURFACE_1)
    dlg.transient(parent.winfo_toplevel())
    dlg.grab_set()

    ctk.CTkLabel(dlg, text="Nom affiché", font=theme.font(13, "bold"), text_color=theme.TEXT_PRIMARY).pack(anchor="w", padx=16, pady=(16, 4))
    name_entry = ctk.CTkEntry(dlg, fg_color=theme.SURFACE_2, text_color=theme.TEXT_PRIMARY)
    name_entry.insert(0, suggested_name)
    name_entry.pack(fill="x", padx=16)

    type_var = ctk.StringVar(value="Jeu" if forced_type == "game" else "App rapide")
    if forced_type is None:
        ctk.CTkLabel(dlg, text="Type", font=theme.font(13, "bold"), text_color=theme.TEXT_PRIMARY).pack(anchor="w", padx=16, pady=(14, 4))
        ctk.CTkSegmentedButton(
            dlg, values=["App rapide", "Jeu"], variable=type_var,
            fg_color=theme.SURFACE_2, selected_color=theme.ACCENT, selected_hover_color=theme.ACCENT_HOVER,
            unselected_color=theme.SURFACE_2, text_color=theme.TEXT_PRIMARY,
        ).pack(fill="x", padx=16)

    ctk.CTkLabel(dlg, text=f"Commande : {command}", font=theme.font(11), text_color=theme.TEXT_TERTIARY, wraplength=340, justify="left").pack(anchor="w", padx=16, pady=(10, 0))

    status_label = ctk.CTkLabel(dlg, text="", font=theme.font(11), text_color=theme.TEXT_TERTIARY, wraplength=340, justify="left")
    status_label.pack(anchor="w", padx=16, pady=(8, 0))

    def confirm() -> None:
        name = name_entry.get().strip()
        if not name:
            status_label.configure(text="Le nom ne peut pas être vide.", text_color=theme.DANGER)
            return
        type_ = forced_type or ("game" if type_var.get() == "Jeu" else "app")
        process_names = [process_name] if process_name else []

        duplicates = config_writer.find_duplicate_entries(command, process_names)
        if duplicates:
            dup_names = ", ".join(f"« {d.get('name', d.get('id', '?'))} »" for d in duplicates)
            proceed = messagebox.askyesno(
                "Doublon détecté",
                f"Une entrée existante semble déjà correspondre à ce fichier : {dup_names}.\n\n"
                "Ajouter quand même une nouvelle entrée ?",
            )
            if not proceed:
                return

        entry = config_writer.add_app(name, command, type_, icon_path=None, process_names=process_names, order=forced_order)

        ok, err = icon_extract.extract_icon(dropped_path, ICON_DIR / f"{entry['id']}.png")
        if ok:
            config_writer.update_app(entry["id"], icon_path=f"/assets/shortcut_icons/{entry['id']}.png")
        else:
            # Signalé, jamais avalé en silence (voir plan, étape 8) — l'entrée
            # reste ajoutée avec repli sur l'icône générique côté tablette.
            messagebox.showwarning("Icône non extraite", f"'{name}' a été ajouté, mais son icône n'a pas pu être extraite :\n{err}\n\nUne icône générique sera affichée sur la tablette.")

        on_added()
        dlg.destroy()

    btn_row = ctk.CTkFrame(dlg, fg_color="transparent")
    btn_row.pack(fill="x", padx=16, pady=20, side="bottom")
    ctk.CTkButton(btn_row, text="Annuler", fg_color=theme.SURFACE_2, hover_color=theme.SURFACE_2_HOVER, command=dlg.destroy).pack(side="left", expand=True, fill="x", padx=(0, 6))
    ctk.CTkButton(btn_row, text="Ajouter", fg_color=theme.GRADIENT_MID, hover_color=theme.GRADIENT_MID_HOVER, command=confirm).pack(side="left", expand=True, fill="x", padx=(6, 0))
