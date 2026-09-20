"""
Cockpit OS — App compagnon : palette et thème CustomTkinter.

Système visuel "Automotive Minimal / Dark Cockpit", partagé avec la
tablette pour que les deux applications se ressemblent malgré des
technologies différentes. Référence : compagnon-automotive-minimal.html
(maquette dédiée, racine du projet) — les valeurs ci-dessous reprennent
EXACTEMENT le bloc "Onglet Raccourcis" de web/css/design-tokens.css
(préfixes --rc-/--notch-/--accent-2/--warn/--danger), pas le
--accent/--warning/--danger générique en haut de ce même fichier, qui
appartient à un système de couleurs plus ancien et différent.

Correspondance avec design-tokens.css :
  BG_APP          <- --bg-app / --surface-0      (#04050a)
  SURFACE_1       <- --rc-surface-1              (#12172a, panneaux)
  SURFACE_2       <- --rc-surface-2              (#232a44, cartes/tuiles)
  SURFACE_2_HOVER <- --rc-surface-2-hover        (#2b3452)
  TEXT_PRIMARY    <- --rc-text-primary           (#ffffff)
  TEXT_SECONDARY  <- --rc-text-secondary         (#a7b3cc)
  TEXT_TERTIARY   <- --rc-text-tertiary          (#626c85)
  ACCENT          <- --notch-blue                (#6f97ff)
  ACCENT_2        <- --accent-2                  (#a66fff)
  WARNING         <- --rc-warn                   (#ffab5c)
  DANGER          <- --rc-danger                 (#ff7a6b)
  SUCCESS         <- --rc-connected-dot          (#4ade95)

Les couleurs *_SOFT/*_BORDER (fonds/bordures translucides dans la
maquette, ex. rgba(111,151,255,0.16)) sont pré-mélangées ici en teintes
solides sur fond SURFACE_1 — CustomTkinter ne sait pas peindre de couleurs
alpha sur ses formes. De même, GRADIENT_MID approxime en une teinte
unique le dégradé bleu→violet (linear-gradient(120deg, --notch-blue,
--accent-2)) utilisé sur le bouton "Lancer" et l'interrupteur actif dans
la maquette : un vrai rendu dégradé demanderait un widget Canvas dédié
pour chaque bouton concerné, pour un gain visuel modeste sur un outil
utilitaire — même arbitrage que la décision de garder la barre de titre
Windows native plutôt qu'une fenêtre frameless.
"""

import customtkinter as ctk

# ── Fonds ────────────────────────────────────────────────────────────────
BG_APP = "#04050a"
SURFACE_1 = "#12172a"
SURFACE_2 = "#232a44"
SURFACE_2_HOVER = "#2b3452"

# ── Texte (hiérarchie à 3 niveaux) ───────────────────────────────────────
TEXT_PRIMARY = "#ffffff"
TEXT_SECONDARY = "#a7b3cc"
TEXT_TERTIARY = "#626c85"

# ── Accent bleu → violet ─────────────────────────────────────────────────
ACCENT = "#6f97ff"
ACCENT_2 = "#a66fff"
ACCENT_HOVER = "#5c82e6"
ACCENT_2_HOVER = "#8d5ed9"
GRADIENT_MID = "#8b83ff"        # approximation solide du dégradé bleu→violet
GRADIENT_MID_HOVER = "#726bdb"
ACCENT_SOFT = "#212b4c"         # approximation solide de rgba(111,151,255,0.16)
ACCENT_SOFT_HOVER = "#28365d"   # variante légèrement plus marquée, pour le survol
ACCENT_BORDER = "#2e3d6a"       # approximation solide de rgba(111,151,255,0.30)

# ── Avertissement (orange) ───────────────────────────────────────────────
WARNING = "#ffab5c"
WARNING_SOFT = "#362d32"        # approximation solide de rgba(255,171,92,0.15)
WARNING_SOFT_HOVER = "#463835"
WARNING_BORDER = "#594339"      # approximation solide de rgba(255,171,92,0.30)

# ── Danger (rouge-corail) ─────────────────────────────────────────────────
DANGER = "#ff7a6b"
DANGER_HOVER = "#e05f52"
DANGER_SOFT = "#3d2936"         # approximation solide de rgba(255,122,107,0.18)
DANGER_SOFT_HOVER = "#4d303a"
DANGER_BORDER = "#59353e"       # approximation solide de rgba(255,122,107,0.30)

# ── Statut ────────────────────────────────────────────────────────────────
SUCCESS = "#4ade95"

HAIRLINE = "#1c2238"  # approximation solide de rgba(255,255,255,0.06) sur SURFACE_1
EMPTY_SLOT_BORDER = "#2e3344"  # approximation solide de rgba(255,255,255,0.12) sur SURFACE_1 —
                                # bordure des cases vides / zones de dépôt. CTkFrame ne sait pas
                                # tracer de bordure pointillée (dashed) comme la maquette : trait
                                # plein, seule la teinte est reprise.

FONT_FAMILY = "Segoe UI"

# ── Rayons (échelle cohérente avec la tablette) ──────────────────────────
RADIUS_PANEL = 16  # panneaux principaux
RADIUS_CARD = 12   # cartes/tuiles à l'intérieur des panneaux
RADIUS_SMALL = 9   # badges, petits boutons (▲▼, ✕...)


def apply_theme() -> None:
    """À appeler une seule fois, avant toute création de widget."""
    ctk.set_appearance_mode("dark")
    # Thème couleur par défaut ("blue") gardé comme base — la plupart des
    # couleurs sont de toute façon fixées explicitement par composant
    # ci-dessous plutôt que via le système de thème JSON de CustomTkinter,
    # pour rester au plus près de la palette Cockpit OS sans avoir à
    # maintenir un fichier de thème séparé.
    ctk.set_default_color_theme("blue")


def font(size: int = 13, weight: str = "normal") -> ctk.CTkFont:
    """Raccourci pour une police cohérente à travers l'app (Segoe UI, comme
    le reste de Windows — pas de choix de police custom)."""
    return ctk.CTkFont(family=FONT_FAMILY, size=size, weight=weight)
