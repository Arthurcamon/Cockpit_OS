"""
Cockpit OS — App compagnon : toast de confirmation discret.

Overlay unique par fenêtre, positionné en bas de la fenêtre principale, qui
affiche un message bref puis disparaît automatiquement. Pas d'animation de
fondu (CustomTkinter ne facilite pas les transitions d'opacité sur
Windows) — juste un style simple, cohérent avec le thème sombre + accent
bleu de l'app, à l'image du pattern de toast déjà utilisé côté tablette
(voir UI.showToast dans web/js/app-ui-core.js).
"""

import customtkinter as ctk

from companion_app import theme

_DURATION_MS = 2500


def show_toast(root: ctk.CTk, message: str) -> None:
    """Affiche `message` dans un toast flottant en bas de `root`. `root`
    doit être la fenêtre de plus haut niveau (ex. parent.winfo_toplevel()
    appelé depuis un onglet) — un seul toast est réutilisé par fenêtre."""
    label = getattr(root, "_cockpit_toast_label", None)
    hide_job = getattr(root, "_cockpit_toast_job", None)
    if hide_job is not None:
        root.after_cancel(hide_job)

    if label is None or not label.winfo_exists():
        label = ctk.CTkLabel(
            root, text="", font=theme.font(12, "bold"), text_color=theme.TEXT_PRIMARY,
            fg_color=theme.SURFACE_2, corner_radius=8,
        )
        root._cockpit_toast_label = label

    label.configure(text=f"  {message}  ")
    label.place(relx=0.5, rely=0.97, anchor="s")
    label.lift()

    root._cockpit_toast_job = root.after(_DURATION_MS, label.place_forget)
