"""
Cockpit OS — App compagnon PC (fenêtre principale).

Les 5 onglets (Serveur, Apps & Jeux, Macros, Appareils connectés, Diagnostic) sont implémentés. Comportement
system tray (étape 11) : fermer la fenêtre (✕) la minimise dans le tray
au lieu de quitter — seul "Quitter" depuis le menu du tray ferme
réellement l'app (voir companion_app/tray.py pour la confirmation avant
d'arrêter le serveur).

Un unique ServerController est créé ici et partagé entre tous les onglets
qui en ont besoin (Serveur pour le piloter) et le TrayIcon — personne d'autre ne doit créer son
propre ServerController, sous peine de piloter/lire un process différent
de celui réellement affiché dans l'onglet Serveur.
"""

import tkinter as tk

import customtkinter as ctk
from tkinterdnd2 import TkinterDnD

from companion_app import theme
from companion_app.server_control import ServerController
from companion_app.tray import TrayIcon
from companion_app.tabs import (
    server_tab,
    apps_games_tab,
    macros_tab,
    devices_tab,
    diagnostic_tab,
)

# Ordre des onglets : Serveur, Apps & Jeux, Macros, Appareils connectés
# (l'onglet Performance a été retiré le 2026-11-17). Chaque build_fn a la signature (parent,
# controller) — même les onglets qui n'utilisent pas encore le
# ServerController (Apps & Jeux, Macros), pour une signature uniforme.
TABS = [
    ("Serveur", server_tab.build),
    ("Apps & Jeux", apps_games_tab.build),
    ("Macros", macros_tab.build),
    ("Appareils connectés", devices_tab.build),
    ("Diagnostic", diagnostic_tab.build),     # S7 : état de course, forcer, bascules
]

def _restyle_tab_buttons(tabview: ctk.CTkTabview) -> None:
    """Force le texte de l'onglet actif en blanc et celui des onglets
    inactifs en gris tertiaire discret — CTkSegmentedButton applique sinon
    la même text_color à tous les boutons quel que soit l'état sélectionné.
    Même poids de police pour les deux états (maquette compagnon-automotive-
    minimal.html : la différence de couleur/fond suffit, pas besoin de gras
    différent en plus)."""
    active = tabview.get()
    for name, button in tabview._segmented_button._buttons_dict.items():
        button.configure(text_color=theme.TEXT_PRIMARY if name == active else theme.TEXT_TERTIARY)


class CompanionApp(ctk.CTk, TkinterDnD.DnDWrapper):
    """Hérite aussi de TkinterDnD.DnDWrapper : seule façon d'obtenir le
    glisser-déposer natif (tkinterdnd2) sur une fenêtre CustomTkinter — CTk
    n'est pas TkinterDnD.Tk, donc l'extension Tcl tkdnd doit être greffée
    manuellement sur l'interpréteur déjà créé par CTk.__init__ via
    TkinterDnD._require (voir onglet Apps & Jeux, étape 8, seul
    utilisateur du drag-and-drop pour l'instant)."""

    def __init__(self, controller: ServerController | None = None, startup: bool = False):
        super().__init__()
        self.TkdndVersion = TkinterDnD._require(self)

        self.title("Cockpit OS — Compagnon")
        # 820x560 laissait certains panneaux de l'onglet Serveur (colonne de
        # droite : QR + démarrage Windows + profils + appareils, empilés)
        # se faire couper en mode fenêtré — invisibles alors qu'ils
        # s'affichaient correctement en plein écran (bug signalé). Hauteur
        # minimale relevée à une valeur qui les fait tous tenir sans
        # défilement supplémentaire ; resizable() reste actif pour permettre
        # d'agrandir/maximiser, seul le RAPETISSEMENT en dessous de cette
        # taille est désormais impossible.
        self.geometry("980x860")
        self.minsize(980, 860)
        self.configure(fg_color=theme.BG_APP)

        # Contrôleur déjà créé (et serveur déjà lancé) par main.py en démarrage Windows ; sinon un neuf.
        self.server_controller = controller or ServerController()
        # Reprise en main d'une instance orpheline (voir ServerController.
        # reclaim_external_instance) AVANT de construire les onglets/le tray
        # — server_tab.py lit controller.state/log_queue via ses propres
        # boucles after() une fois construit, donc l'ordre exact n'a pas
        # d'importance pour lui, mais TrayIcon._build_menu() lit
        # controller.state une seule fois, à la construction (ligne
        # self.tray_icon = TrayIcon(...) plus bas) — il faut donc que
        # l'état "running" soit déjà en place avant cet instant pour que le
        # menu du tray affiche "Arrêter le serveur" dès le départ.
        if not self.server_controller.is_running and self.server_controller.reclaim_external_instance():
            self.server_controller.start()
        self._build_layout()

        # Tray : créé après le controller (a besoin de sa référence), puis
        # branché en retour sur le controller pour que le libellé Lancer/
        # Arrêter du menu reste synchronisé quel que soit l'endroit d'où le
        # démarrage/arrêt a été déclenché (onglet Serveur ou menu du tray).
        self.tray_icon = TrayIcon(self, self.server_controller)
        self.server_controller._on_state_change = lambda state: self.after(0, self.tray_icon.refresh_menu)
        self.tray_icon.start()

        # Fermer la fenêtre (✕) ferme réellement l'app — même chemin que
        # "Quitter" depuis le menu du tray (tray.py::TrayIcon.quit_app),
        # serveur arrêté sur confirmation compris. Ne doit plus se contenter
        # de masquer la fenêtre dans le tray : l'app ne doit pas continuer à
        # tourner en arrière-plan après un clic sur la croix.
        self.protocol("WM_DELETE_WINDOW", lambda: self.tray_icon.quit_app())

        # Démarrage avec Windows : fenêtre cachée, l'app vit dans le tray (« Afficher » la rouvre).
        if startup:
            self.withdraw()

    def _build_layout(self) -> None:
        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(2, weight=1)

        # ── Bandeau custom (sous la barre de titre Windows native — voir
        # compagnon-automotive-minimal.html) : logo (badge + losange
        # dégradé bleu/violet) + titre, fond SURFACE_1, séparation fine en
        # bas. Un losange rotatif ne se peint pas avec un CTkFrame — un
        # petit Canvas dessine directement un polygone en losange, moins de
        # code qu'une image PIL pré-rendue pour un seul badge de 30px.
        header = ctk.CTkFrame(self, fg_color=theme.SURFACE_1, corner_radius=0)
        header.grid(row=0, column=0, sticky="ew")

        badge = ctk.CTkFrame(header, fg_color=theme.SURFACE_2, corner_radius=9, width=30, height=30)
        badge.pack(side="left", padx=(26, 10), pady=16)
        badge.pack_propagate(False)
        mark = tk.Canvas(badge, width=30, height=30, bg=theme.SURFACE_2, highlightthickness=0, bd=0)
        mark.place(relx=0.5, rely=0.5, anchor="center")
        cx = cy = 15
        r = 8.5
        mark.create_polygon(cx, cy - r, cx + r, cy, cx, cy + r, cx - r, cy, fill=theme.GRADIENT_MID, outline="")

        ctk.CTkLabel(
            header, text="Cockpit OS — Compagnon", font=theme.font(16, "bold"), text_color=theme.TEXT_PRIMARY,
        ).pack(side="left")

        hairline = ctk.CTkFrame(self, fg_color=theme.HAIRLINE, height=1, corner_radius=0)
        hairline.grid(row=1, column=0, sticky="ew")

        # ── Barre d'onglets + contenu ────────────────────────────────────
        # fg_color de la CTkTabview = fond DERRIÈRE les onglets, c'est-à-dire
        # la zone de contenu (BG_APP dans la maquette, pas SURFACE_1) —
        # l'onglet actif (fond BG_APP) s'y fond ainsi visuellement, exactement
        # comme .content{background:var(--surface-0)} + .tab.active{background:
        # var(--surface-0)} dans la maquette. Les panneaux (SURFACE_1) et
        # cartes (SURFACE_2) à l'intérieur de chaque onglet sont posés par
        # chaque tab_*.py individuellement.
        tabview = ctk.CTkTabview(
            self,
            fg_color=theme.BG_APP,
            segmented_button_fg_color=theme.SURFACE_1,
            segmented_button_selected_color=theme.BG_APP,
            segmented_button_selected_hover_color=theme.BG_APP,
            segmented_button_unselected_color=theme.SURFACE_1,
            segmented_button_unselected_hover_color=theme.SURFACE_2,
            segmented_button_font=theme.font(13, "bold"),
            text_color=theme.TEXT_PRIMARY,
            corner_radius=10,
            command=lambda: _restyle_tab_buttons(tabview),
        )
        tabview.grid(row=2, column=0, sticky="nsew", padx=16, pady=16)

        for name, build_fn in TABS:
            tab_frame = tabview.add(name)
            tab_frame.configure(fg_color=theme.BG_APP)
            build_fn(tab_frame, self.server_controller)

        # CTkSegmentedButton n'a qu'une seule couleur de texte pour tous les
        # onglets, quel que soit l'état sélectionné — on retouche donc
        # directement les boutons internes pour que seul l'onglet actif
        # reste blanc, les autres passant en gris tertiaire discret.
        # _restyle_tab_buttons() ne se redéclenche qu'au clic (command du
        # segmented button) ; appelé une fois ici pour peindre correctement
        # l'onglet sélectionné par défaut au démarrage.
        _restyle_tab_buttons(tabview)


def run(controller: ServerController | None = None, startup: bool = False) -> None:
    theme.apply_theme()
    app = CompanionApp(controller=controller, startup=startup)
    app.mainloop()
