"""
Onglet Macros — créateur de séquences d'actions, réorganisation (▲/▼,
même choix que l'onglet Apps & Jeux), suppression, édition.

Types d'étape : UNIQUEMENT "launch_app" et "wait" — les deux seuls que
core/shortcuts.py::_run_macro_step sait réellement exécuter (vérifié dans
le code serveur avant d'écrire cet onglet). Ne jamais en proposer
d'autres dans l'interface : ça créerait une étape que le serveur ignore
silencieusement à l'exécution (voir le commentaire de _run_macro_step).
"""

import threading
import tkinter.messagebox as messagebox
from typing import Optional

import customtkinter as ctk
import httpx

from companion_app import config_writer, theme
from companion_app.server_control import ServerController
from companion_app.toast import show_toast
from config import settings

ICON_CHOICES = [
    ("Générique", None),
    ("Jauge", "icon-gauge"),
    ("Musique", "icon-music"),
    ("Jeu", "icon-gamepad"),
    ("Casque", "icon-headset"),
    ("Réglages", "icon-settings"),
    ("Dossier", "icon-folder"),
    ("Cube", "icon-cube"),
    ("Étincelle", "icon-spark"),
    ("Navigateur", "icon-browser"),
    ("Discord", "icon-discord"),
]
ICON_LABELS = [label for label, _ in ICON_CHOICES]
ICON_LABEL_TO_CLASS = dict(ICON_CHOICES)
ICON_CLASS_TO_LABEL = {v: k for k, v in ICON_CHOICES}

# Glyphes Unicode de repli pour l'aperçu de tuile côté compagnon — les
# vraies icônes de la tablette sont des SVG (web/js/shortcuts.js::APP_ICONS),
# non rendables directement dans un CTkLabel ; ces glyphes sont une
# approximation visuelle, pas une reproduction pixel-perfect.
ICON_CLASS_TO_GLYPH = {
    None: "◆",
    "icon-gauge": "◑",
    "icon-music": "♪",
    "icon-gamepad": "🎮",
    "icon-headset": "🎧",
    "icon-settings": "⚙",
    "icon-folder": "📁",
    "icon-cube": "⬡",
    "icon-spark": "✦",
    "icon-browser": "🌐",
    "icon-discord": "💬",
}


def build(parent: ctk.CTkFrame, controller: ServerController) -> None:
    parent.grid_columnconfigure(0, weight=1)
    parent.grid_rowconfigure(0, weight=1)

    # Un seul panneau (cohérent avec la hiérarchie panneau/carte des autres
    # onglets — voir compagnon-automotive-minimal.html) regroupant l'en-tête
    # et la liste, plutôt qu'un fond transparent posé directement sur le
    # fond de contenu de l'onglet.
    panel = ctk.CTkFrame(parent, fg_color=theme.SURFACE_1, corner_radius=theme.RADIUS_PANEL)
    panel.grid(row=0, column=0, sticky="nsew")
    panel.grid_columnconfigure(0, weight=1)
    panel.grid_rowconfigure(1, weight=1)

    header = ctk.CTkFrame(panel, fg_color="transparent")
    header.grid(row=0, column=0, sticky="ew", padx=20, pady=(18, 12))
    ctk.CTkLabel(header, text="Macros", font=theme.font(14, "bold"), text_color=theme.TEXT_SECONDARY).pack(side="left")

    list_frame = ctk.CTkScrollableFrame(panel, fg_color="transparent")
    list_frame.grid(row=1, column=0, sticky="nsew", padx=20, pady=(0, 20))

    def refresh_list() -> None:
        for child in list_frame.winfo_children():
            child.destroy()
        macros = sorted(config_writer.read_macros(), key=lambda m: m.get("order", 0))
        valid_app_ids = {a["id"] for a in config_writer.read_apps()}
        if not macros:
            ctk.CTkLabel(list_frame, text="Aucune macro configurée", font=theme.font(12), text_color=theme.TEXT_TERTIARY).pack(pady=16)
        else:
            for i, macro in enumerate(macros):
                _build_row(list_frame, macro, i, len(macros), refresh_list, controller, valid_app_ids)

    ctk.CTkButton(
        header, text="+ Nouvelle macro", fg_color=theme.GRADIENT_MID, hover_color=theme.GRADIENT_MID_HOVER,
        text_color=theme.TEXT_PRIMARY, font=theme.font(13, "bold"),
        command=lambda: _open_macro_dialog(parent, None, refresh_list),
    ).pack(side="right")

    refresh_list()


def _step_summary(step: dict) -> str:
    if step.get("type") == "launch_app":
        return f"Lancer « {step.get('app_id', '?')} »"
    if step.get("type") == "wait":
        return f"Attendre {step.get('seconds', 0)}s"
    return f"Étape inconnue ({step.get('type')})"


def _build_row(list_frame: ctk.CTkScrollableFrame, macro: dict, index: int, total: int, on_change, controller: ServerController, valid_app_ids: set) -> None:
    row = ctk.CTkFrame(list_frame, fg_color=theme.SURFACE_2, corner_radius=theme.RADIUS_CARD)
    row.pack(fill="x", pady=4, padx=2)

    ctk.CTkLabel(
        row, text=ICON_CLASS_TO_GLYPH.get(macro.get("icon_class"), "◆"), width=36, height=36, corner_radius=theme.RADIUS_SMALL,
        fg_color=theme.ACCENT_SOFT, text_color=theme.ACCENT, font=theme.font(16),
    ).pack(side="left", padx=(10, 8), pady=10)

    info = ctk.CTkFrame(row, fg_color="transparent")
    info.pack(side="left", fill="both", expand=True, padx=(0, 10), pady=10)
    steps = macro.get("steps", [])

    # Filet de sécurité complémentaire à l'alerte de suppression d'app côté
    # onglet Apps & Jeux — couvre le cas où une macro a été éditée à la main
    # ou l'app supprimée entre-temps sans que la macro n'ait été mise à jour.
    missing_ids = sorted({
        s.get("app_id") for s in steps
        if s.get("type") == "launch_app" and s.get("app_id") not in valid_app_ids
    })

    header_row = ctk.CTkFrame(info, fg_color="transparent")
    header_row.pack(anchor="w", fill="x")
    ctk.CTkLabel(header_row, text=macro.get("name", macro.get("id", "?")), font=theme.font(14, "bold"), text_color=theme.TEXT_PRIMARY, anchor="w").pack(side="left")
    step_count_text = f"{len(steps)} action{'s' if len(steps) != 1 else ''}"
    ctk.CTkLabel(header_row, text=f"  ·  {step_count_text}", font=theme.font(11), text_color=theme.TEXT_TERTIARY).pack(side="left")
    if missing_ids:
        warning_label = ctk.CTkLabel(
            header_row, text="  ⚠", font=theme.font(12, "bold"), text_color=theme.WARNING,
            cursor="hand2",
        )
        warning_label.pack(side="left")
        warning_label.bind(
            "<Button-1>",
            lambda _e: messagebox.showwarning(
                "Application manquante",
                f"Cette macro référence une ou plusieurs applications supprimées : {', '.join(missing_ids)}.\n"
                "Modifie ou retire l'étape correspondante (bouton ✎).",
            ),
        )

    summary = " → ".join(_step_summary(s) for s in steps) if steps else "Aucune étape"
    ctk.CTkLabel(info, text=summary, font=theme.font(11), text_color=theme.TEXT_TERTIARY, anchor="w", wraplength=440, justify="left").pack(anchor="w")

    ctk.CTkButton(
        row, text="✎", width=32, fg_color=theme.SURFACE_1, hover_color=theme.SURFACE_2_HOVER, text_color=theme.TEXT_SECONDARY,
        command=lambda: _open_macro_dialog(list_frame, macro, on_change),
    ).pack(side="left", padx=2)

    def move(delta: int) -> None:
        macros = sorted(config_writer.read_macros(), key=lambda m: m.get("order", 0))
        ids = [m["id"] for m in macros]
        j = index + delta
        if 0 <= j < len(ids):
            ids[index], ids[j] = ids[j], ids[index]
            config_writer.reorder_macros(ids)
            on_change()

    ctk.CTkButton(row, text="▲", width=28, fg_color=theme.SURFACE_1, hover_color=theme.SURFACE_2_HOVER, text_color=theme.TEXT_SECONDARY, state="disabled" if index == 0 else "normal", command=lambda: move(-1)).pack(side="left", padx=1)
    ctk.CTkButton(row, text="▼", width=28, fg_color=theme.SURFACE_1, hover_color=theme.SURFACE_2_HOVER, text_color=theme.TEXT_SECONDARY, state="disabled" if index >= total - 1 else "normal", command=lambda: move(1)).pack(side="left", padx=(1, 10))

    def do_delete() -> None:
        if messagebox.askyesno("Supprimer", f"Supprimer la macro '{macro.get('name')}' ?"):
            config_writer.remove_macro(macro["id"])
            on_change()

    ctk.CTkButton(row, text="✕", width=32, fg_color=theme.DANGER_SOFT, hover_color=theme.DANGER_SOFT_HOVER, text_color=theme.DANGER, command=do_delete).pack(side="right", padx=10)

    def do_test() -> None:
        if controller.state != "running":
            messagebox.showwarning("Serveur arrêté", "Démarre le serveur (onglet Serveur) avant de tester une macro.")
            return
        if missing_ids:
            messagebox.showerror(
                "Action invalide",
                f"Cette macro référence une ou plusieurs applications supprimées : {', '.join(missing_ids)}.\n"
                "Corrige l'étape correspondante (bouton ✎) avant de tester.",
            )
            return

        test_btn.configure(state="disabled", text="Test…")
        # Le serveur exécute la macro pas à pas et attend chaque "wait" avant
        # de répondre (voir core/shortcuts.py::run_scene) — le délai HTTP doit
        # donc couvrir au moins la somme des temps d'attente de la macro, pas
        # juste un aller-retour réseau classique.
        total_wait = sum(s.get("seconds", 0) for s in steps if s.get("type") == "wait")
        timeout = max(10.0, total_wait + 10.0)

        def run_bg() -> None:
            try:
                resp = httpx.post(
                    f"http://127.0.0.1:{settings.PORT}/shortcuts/scenes/{macro['id']}/run",
                    params={"token": settings.AUTH_TOKEN}, timeout=timeout,
                )
                resp.raise_for_status()
                list_frame.after(0, lambda: show_toast(list_frame.winfo_toplevel(), f"Macro « {macro.get('name')} » testée"))
            except Exception as e:
                # `e` est supprimée à la sortie du bloc except : on capture son texte AVANT que le lambda ne s'exécute.
                detail = str(e)
                list_frame.after(0, lambda: messagebox.showerror("Échec du test", f"La macro n'a pas pu être exécutée :\n{detail}"))
            finally:
                list_frame.after(0, lambda: test_btn.configure(state="normal", text="Tester"))

        threading.Thread(target=run_bg, daemon=True).start()

    test_btn = ctk.CTkButton(
        row, text="Tester", width=64, fg_color=theme.SURFACE_1, hover_color=theme.SURFACE_2_HOVER, text_color=theme.TEXT_SECONDARY,
        command=do_test,
    )
    test_btn.pack(side="right", padx=(10, 2))


def _open_macro_dialog(parent, existing: Optional[dict], on_saved) -> None:
    is_edit = existing is not None
    apps = sorted(config_writer.read_apps(), key=lambda a: a.get("order", 0))
    app_names = [a["name"] for a in apps]
    app_name_to_id = {a["name"]: a["id"] for a in apps}
    app_id_to_name = {a["id"]: a["name"] for a in apps}

    # État local des étapes en cours d'édition — écrit dans la config
    # seulement au clic sur "Enregistrer".
    working_steps = [dict(s) for s in (existing.get("steps", []) if is_edit else [])]

    dlg = ctk.CTkToplevel(parent)
    dlg.title("Modifier la macro" if is_edit else "Nouvelle macro")
    dlg.geometry("460x640")
    dlg.configure(fg_color=theme.SURFACE_1)
    dlg.transient(parent.winfo_toplevel())
    dlg.grab_set()

    ctk.CTkLabel(dlg, text="Nom", font=theme.font(13, "bold"), text_color=theme.TEXT_PRIMARY).pack(anchor="w", padx=16, pady=(16, 4))
    name_entry = ctk.CTkEntry(dlg, fg_color=theme.SURFACE_2, text_color=theme.TEXT_PRIMARY)
    name_entry.insert(0, existing.get("name", "") if is_edit else "")
    name_entry.pack(fill="x", padx=16)

    ctk.CTkLabel(dlg, text="Icône", font=theme.font(13, "bold"), text_color=theme.TEXT_PRIMARY).pack(anchor="w", padx=16, pady=(12, 4))
    icon_var = ctk.StringVar(value=ICON_CLASS_TO_LABEL.get(existing.get("icon_class") if is_edit else None, "Générique"))
    ctk.CTkOptionMenu(
        dlg, values=ICON_LABELS, variable=icon_var, fg_color=theme.SURFACE_2, button_color=theme.SURFACE_2,
        button_hover_color=theme.SURFACE_2_HOVER, text_color=theme.TEXT_PRIMARY, dropdown_fg_color=theme.SURFACE_2,
    ).pack(fill="x", padx=16)

    # ── Aperçu live — reproduit la vraie tuile macro de la tablette
    # (icône à gauche sur fond accent-soft, nom à droite), voir
    # web/css/shortcuts.css .rc-macro-tile / .rc-macro-tile__icon.
    ctk.CTkLabel(dlg, text="Aperçu", font=theme.font(13, "bold"), text_color=theme.TEXT_PRIMARY).pack(anchor="w", padx=16, pady=(12, 4))
    preview_tile = ctk.CTkFrame(dlg, fg_color=theme.SURFACE_2, corner_radius=12)
    preview_tile.pack(fill="x", padx=16)
    preview_icon = ctk.CTkLabel(
        preview_tile, text="", width=46, height=46, corner_radius=10,
        fg_color=theme.ACCENT_SOFT, text_color=theme.ACCENT, font=theme.font(20),
    )
    preview_icon.pack(side="left", padx=14, pady=14)
    preview_name = ctk.CTkLabel(preview_tile, text="", font=theme.font(16, "normal"), text_color=theme.TEXT_PRIMARY)
    preview_name.pack(side="left", padx=(0, 14))

    def update_preview(*_args) -> None:
        preview_name.configure(text=name_entry.get().strip() or "Nom de la macro")
        icon_class = ICON_LABEL_TO_CLASS.get(icon_var.get())
        preview_icon.configure(text=ICON_CLASS_TO_GLYPH.get(icon_class, "◆"))

    name_entry.bind("<KeyRelease>", update_preview)
    icon_var.trace_add("write", update_preview)
    update_preview()

    # Tout ce qui suit doit rester visible même si la liste d'actions
    # devient longue : le gestionnaire pack() de Tk répartit l'espace dans
    # l'ordre des appels .pack(), pas selon la position visuelle finale. Un
    # widget "expand" (la liste d'actions ci-dessous) empaqueté avant
    # d'autres peut leur laisser zéro place et les pousser hors de la
    # fenêtre dès que le contenu dépasse la hauteur fixe du dialogue. On
    # réserve donc TOUT le reste (boutons Annuler/Enregistrer, statut,
    # boutons d'ajout d'étape) en premier — steps_frame, seul widget
    # "expand", est empaqueté en dernier et se contente de l'espace
    # restant grâce à son propre défilement interne.
    def confirm() -> None:
        name = name_entry.get().strip()
        if not name:
            status_label.configure(text="Le nom ne peut pas être vide.")
            return
        if not working_steps:
            status_label.configure(text="Ajoute au moins une action.")
            return
        icon_class = ICON_LABEL_TO_CLASS.get(icon_var.get())
        if is_edit:
            config_writer.update_macro(existing["id"], name=name, icon_class=icon_class, steps=working_steps)
        else:
            config_writer.add_macro(name, icon_class, working_steps)
        on_saved()
        dlg.destroy()

    btn_row = ctk.CTkFrame(dlg, fg_color="transparent")
    btn_row.pack(fill="x", padx=16, pady=16, side="bottom")
    ctk.CTkButton(btn_row, text="Annuler", fg_color=theme.SURFACE_2, hover_color=theme.SURFACE_2_HOVER, command=dlg.destroy).pack(side="left", expand=True, fill="x", padx=(0, 6))
    ctk.CTkButton(btn_row, text="Enregistrer", fg_color=theme.GRADIENT_MID, hover_color=theme.GRADIENT_MID_HOVER, command=confirm).pack(side="left", expand=True, fill="x", padx=(6, 0))

    status_label = ctk.CTkLabel(dlg, text="", font=theme.font(11), text_color=theme.DANGER)
    status_label.pack(anchor="w", padx=16, pady=(6, 0), side="bottom")

    def add_launch_step() -> None:
        default_app_id = apps[0]["id"] if apps else None
        working_steps.append({"type": "launch_app", "app_id": default_app_id})
        render_steps()

    def add_wait_step() -> None:
        working_steps.append({"type": "wait", "seconds": 2})
        render_steps()

    add_row = ctk.CTkFrame(dlg, fg_color="transparent")
    add_row.pack(fill="x", padx=16, pady=(8, 0), side="bottom")
    ctk.CTkButton(add_row, text="+ Lancer une app", fg_color=theme.SURFACE_2, hover_color=theme.SURFACE_2_HOVER, text_color=theme.TEXT_PRIMARY, command=add_launch_step).pack(side="left", expand=True, fill="x", padx=(0, 6))
    ctk.CTkButton(add_row, text="+ Attendre", fg_color=theme.SURFACE_2, hover_color=theme.SURFACE_2_HOVER, text_color=theme.TEXT_PRIMARY, command=add_wait_step).pack(side="left", expand=True, fill="x", padx=(6, 0))

    ctk.CTkLabel(dlg, text="Actions", font=theme.font(13, "bold"), text_color=theme.TEXT_PRIMARY).pack(anchor="w", padx=16, pady=(14, 4))

    steps_frame = ctk.CTkScrollableFrame(dlg, fg_color=theme.SURFACE_2, corner_radius=theme.RADIUS_CARD, height=220)
    steps_frame.pack(fill="both", expand=True, padx=16)

    def render_steps() -> None:
        for child in steps_frame.winfo_children():
            child.destroy()
        if not working_steps:
            ctk.CTkLabel(steps_frame, text="Aucune action — ajoute-en une ci-dessous", font=theme.font(11), text_color=theme.TEXT_TERTIARY).pack(pady=10)
        for i, step in enumerate(working_steps):
            _build_step_row(steps_frame, step, i, len(working_steps), app_names, app_name_to_id, app_id_to_name, working_steps, render_steps)

    render_steps()


def _build_step_row(steps_frame, step: dict, index: int, total: int, app_names: list, app_name_to_id: dict, app_id_to_name: dict, working_steps: list, on_change) -> None:
    row = ctk.CTkFrame(steps_frame, fg_color=theme.SURFACE_1, corner_radius=6)
    row.pack(fill="x", pady=3, padx=4)

    if step.get("type") == "launch_app":
        ctk.CTkLabel(row, text="Lancer", font=theme.font(12), text_color=theme.TEXT_SECONDARY).pack(side="left", padx=(10, 6))
        current_name = app_id_to_name.get(step.get("app_id"), "(app supprimée)")
        var = ctk.StringVar(value=current_name)

        def on_pick(choice: str) -> None:
            step["app_id"] = app_name_to_id.get(choice)

        if app_names:
            ctk.CTkOptionMenu(
                row, values=app_names, variable=var, command=on_pick, width=180,
                fg_color=theme.SURFACE_2, button_color=theme.SURFACE_2, button_hover_color=theme.SURFACE_2_HOVER,
                text_color=theme.TEXT_PRIMARY, dropdown_fg_color=theme.SURFACE_2,
            ).pack(side="left", padx=4, pady=6)
        else:
            ctk.CTkLabel(row, text="Aucune app configurée (onglet Apps & Jeux)", font=theme.font(11), text_color=theme.TEXT_TERTIARY).pack(side="left", padx=4)
    else:
        ctk.CTkLabel(row, text="Attendre", font=theme.font(12), text_color=theme.TEXT_SECONDARY).pack(side="left", padx=(10, 6))
        seconds_entry = ctk.CTkEntry(row, width=60, fg_color=theme.SURFACE_2, text_color=theme.TEXT_PRIMARY)
        seconds_entry.insert(0, str(step.get("seconds", 0)))
        seconds_entry.pack(side="left", pady=6)
        ctk.CTkLabel(row, text="s", font=theme.font(12), text_color=theme.TEXT_SECONDARY).pack(side="left", padx=(4, 4))

        def on_seconds_change(_event=None) -> None:
            try:
                step["seconds"] = max(0, int(float(seconds_entry.get())))
            except ValueError:
                pass
        seconds_entry.bind("<FocusOut>", on_seconds_change)
        seconds_entry.bind("<Return>", on_seconds_change)

    def move(delta: int) -> None:
        j = index + delta
        if 0 <= j < len(working_steps):
            working_steps[index], working_steps[j] = working_steps[j], working_steps[index]
            on_change()

    ctk.CTkButton(row, text="▲", width=24, fg_color=theme.SURFACE_2, hover_color=theme.SURFACE_2_HOVER, text_color=theme.TEXT_SECONDARY, state="disabled" if index == 0 else "normal", command=lambda: move(-1)).pack(side="right", padx=1, pady=6)
    ctk.CTkButton(row, text="▼", width=24, fg_color=theme.SURFACE_2, hover_color=theme.SURFACE_2_HOVER, text_color=theme.TEXT_SECONDARY, state="disabled" if index >= total - 1 else "normal", command=lambda: move(1)).pack(side="right", padx=1, pady=6)

    def do_remove() -> None:
        working_steps.pop(index)
        on_change()

    ctk.CTkButton(row, text="✕", width=24, fg_color=theme.DANGER_SOFT, hover_color=theme.DANGER_SOFT_HOVER, text_color=theme.DANGER, command=do_remove).pack(side="right", padx=(6, 4), pady=6)
