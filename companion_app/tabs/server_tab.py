"""
Onglet Serveur — lancement/arrêt/redémarrage de main.py (sans fenêtre
console), logs en direct, case "Lancer au démarrage de Windows", QR code
de connexion, liste des appareils connectés en lecture seule (la
révocation se fait depuis l'onglet Appareils connectés, étape 10), profils
de configuration (étape 13 : un profil couvre TOUT shortcuts_config.json —
apps, jeux ET macros — donc rattaché ici plutôt qu'à Apps & Jeux ou
Macros, voir config_profiles.py).

Limite connue : charger un profil réécrit shortcuts_config.json sur
disque, que le serveur (s'il tourne) détecte et recharge tout seul via son
polling mtime existant (core/shortcuts.py::reload_shortcuts_config_if_
changed) — mais les onglets Apps & Jeux/Macros de CE compagnon, eux, ne se
reconstruisent pas automatiquement (CTkTabview ne rappelle pas build_fn en
changeant d'onglet) : d'où l'invite à redémarrer le compagnon après un
chargement, plutôt que de prétendre à une synchronisation en direct qui
n'existe pas.

Hiérarchie visuelle (voir compagnon-automotive-minimal.html) : chaque
colonne est UN SEUL panneau (SURFACE_1, coins RADIUS_PANEL) qui regroupe
son contenu ; les éléments à l'intérieur (lignes de log, tuiles
d'appareil/profil...) sont des cartes SURFACE_2.
"""

import re
import threading
import tkinter.messagebox as messagebox
from datetime import datetime

import customtkinter as ctk
import httpx
import qrcode

from companion_app import config_profiles, net_utils, startup_shortcut, theme
from companion_app.server_control import ServerController
from companion_app.toast import show_toast
from config import settings, regenerate_auth_token

LOG_POLL_MS = 150
DEVICES_POLL_MS = 5000
MAX_LOG_LINES = 2000

# Masque le jeton dans toute ligne de log affichée (ex. requêtes d'accès
# uvicorn "GET /api/devices?token=xxxx...", ou la bannière de démarrage de
# main.py qui journalise le lien complet) — le jeton ne doit jamais
# apparaître en clair à l'écran, même si le processus serveur, lui,
# continue de le manipuler en clair pour l'authentification.
_TOKEN_IN_LOG_RE = re.compile(r"(token=)[^&\s\"']+")


def _mask_token(line: str) -> str:
    return _TOKEN_IN_LOG_RE.sub(r"\1••••••••", line)


# Requêtes de polling routinier (accès uvicorn, format
# `"GET /chemin?query HTTP/1.1" 200 OK`) qui noient le flux si affichées à
# chaque appel — masquées par défaut, sans case à cocher ni double buffer à
# maintenir : le flux affiché est simplement la version déjà filtrée.
_ROUTINE_LOG_RE = re.compile(r'"(?:GET|POST) (?:/api/devices)(?:\?[^\s"]*)? HTTP/')


def _is_routine_log(line: str) -> bool:
    return bool(_ROUTINE_LOG_RE.search(line))


# Détection du niveau à partir des deux formats de ligne qui transitent par
# stdout du sous-processus : le format pipe-delimited de core/logger.py
# ("AAAA-MM-JJ HH:MM:SS | NIVEAU   | nom | message") et le format natif
# d'uvicorn ("NIVEAU:     message").
_LEVEL_CORE_RE = re.compile(r"^\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2} \| (\w+)\s*\|")
_LEVEL_UVICORN_RE = re.compile(r"^(INFO|WARNING|ERROR|CRITICAL|DEBUG):")


def _log_tag(line: str) -> str | None:
    m = _LEVEL_CORE_RE.match(line) or _LEVEL_UVICORN_RE.match(line)
    if not m:
        return None
    level = m.group(1).upper()
    if level in ("ERROR", "CRITICAL"):
        return "log_error"
    if level == "WARNING":
        return "log_warning"
    return None


# ── Boutons Lancer/Redémarrer/Arrêter — même hiérarchie de gravité que les
# Actions Système de la tablette (verrouiller/veille neutres, avertissement
# orange, destructeur rouge-corail). "Lancer" n'a pas de variante
# désactivée native côté CTkButton (pas de fg_color propre à l'état
# disabled) : poll_state() réapplique donc explicitement ces styles selon
# l'état réel du serveur plutôt que de compter sur state="disabled" seul.
_BTN_START_ACTIVE = {"fg_color": theme.GRADIENT_MID, "hover_color": theme.GRADIENT_MID_HOVER, "text_color": theme.TEXT_PRIMARY}
_BTN_START_DISABLED = {"fg_color": theme.SURFACE_2, "hover_color": theme.SURFACE_2, "text_color": theme.TEXT_TERTIARY}


def build(parent: ctk.CTkFrame, controller: ServerController) -> None:
    last_seen_state = {"value": controller.state}

    parent.grid_columnconfigure(0, weight=3)
    parent.grid_columnconfigure(1, weight=1)
    parent.grid_rowconfigure(0, weight=1)

    # ── Colonne gauche : un seul panneau (état/contrôles + logs) ────────────
    left = ctk.CTkFrame(parent, fg_color=theme.SURFACE_1, corner_radius=theme.RADIUS_PANEL)
    left.grid(row=0, column=0, sticky="nsew", padx=(0, 12))
    left.grid_columnconfigure(0, weight=1)
    left.grid_rowconfigure(1, weight=1)

    control_row = ctk.CTkFrame(left, fg_color="transparent")
    control_row.grid(row=0, column=0, sticky="ew", padx=22, pady=(20, 14))

    status_dot = ctk.CTkLabel(control_row, text="●", font=theme.font(16), text_color=theme.TEXT_TERTIARY, width=20)
    status_dot.pack(side="left", padx=(4, 4))
    status_label = ctk.CTkLabel(control_row, text="Arrêté", font=theme.font(14, "bold"), text_color=theme.TEXT_SECONDARY)
    status_label.pack(side="left", padx=(0, 20))

    def make_button(text, command, **style):
        return ctk.CTkButton(
            control_row, text=text, command=command,
            font=theme.font(13, "bold"), width=110, corner_radius=theme.RADIUS_CARD,
            **style,
        )

    def on_start() -> None:
        controller.start()
        show_toast(parent.winfo_toplevel(), "Lancement du serveur…")

    def on_restart() -> None:
        controller.restart()
        show_toast(parent.winfo_toplevel(), "Redémarrage du serveur…")

    def on_stop() -> None:
        controller.stop()
        show_toast(parent.winfo_toplevel(), "Arrêt du serveur…")

    btn_start = make_button("Lancer", on_start, **_BTN_START_ACTIVE)
    btn_restart = make_button(
        "Redémarrer", on_restart,
        fg_color=theme.WARNING_SOFT, hover_color=theme.WARNING_SOFT_HOVER, text_color=theme.WARNING,
        border_width=1, border_color=theme.WARNING_BORDER,
    )
    btn_stop = make_button(
        "Arrêter", on_stop,
        fg_color=theme.DANGER_SOFT, hover_color=theme.DANGER_SOFT_HOVER, text_color=theme.DANGER,
        border_width=1, border_color=theme.DANGER_BORDER,
    )
    for b in (btn_start, btn_restart, btn_stop):
        b.pack(side="left", padx=4)

    logs_box = ctk.CTkTextbox(
        left, fg_color=theme.SURFACE_2, text_color=theme.TEXT_TERTIARY,
        font=ctk.CTkFont(family="Consolas", size=12), corner_radius=theme.RADIUS_CARD, wrap="none",
    )
    logs_box.grid(row=1, column=0, sticky="nsew", padx=22)
    logs_box.configure(state="disabled")
    logs_box.tag_config("log_warning", foreground=theme.WARNING)
    logs_box.tag_config("log_error", foreground=theme.DANGER)
    logs_box.tag_config("search_hit", background=theme.ACCENT_SOFT)
    logs_box.tag_raise("search_hit")

    def append_log(line: str) -> None:
        if _is_routine_log(line):
            return
        line = _mask_token(line)
        tag = _log_tag(line)
        logs_box.configure(state="normal")
        logs_box.insert("end", line + "\n", tag)
        # Purge des lignes les plus anciennes au-delà de MAX_LOG_LINES —
        # une session serveur en voiture peut tourner des heures, pas de
        # croissance mémoire non bornée pour un simple visualiseur de logs.
        line_count = int(logs_box.index("end-1c").split(".")[0])
        if line_count > MAX_LOG_LINES:
            logs_box.delete("1.0", f"{line_count - MAX_LOG_LINES}.0")
        logs_box.see("end")
        logs_box.configure(state="disabled")
        if search_var.get():
            on_search()

    # ── Outils sur les logs : effacer, copier tout, rechercher ─────────────
    log_tools_row = ctk.CTkFrame(left, fg_color="transparent")
    log_tools_row.grid(row=2, column=0, sticky="ew", padx=22, pady=(10, 20))

    def clear_logs() -> None:
        logs_box.configure(state="normal")
        logs_box.delete("1.0", "end")
        logs_box.configure(state="disabled")

    log_tools_feedback = ctk.CTkLabel(log_tools_row, text="", font=theme.font(11), text_color=theme.ACCENT)

    def copy_all_logs() -> None:
        content = logs_box.get("1.0", "end-1c")
        logs_box.clipboard_clear()
        logs_box.clipboard_append(content)
        log_tools_feedback.configure(text="Copié !")
        logs_box.after(1500, lambda: log_tools_feedback.configure(text=""))

    ctk.CTkButton(
        log_tools_row, text="Effacer", command=clear_logs, width=90, corner_radius=theme.RADIUS_SMALL,
        fg_color=theme.SURFACE_2, hover_color=theme.SURFACE_2_HOVER, text_color=theme.TEXT_SECONDARY, font=theme.font(12, "bold"),
    ).pack(side="left", padx=(0, 6))
    ctk.CTkButton(
        log_tools_row, text="Copier tout", command=copy_all_logs, width=100, corner_radius=theme.RADIUS_SMALL,
        fg_color=theme.SURFACE_2, hover_color=theme.SURFACE_2_HOVER, text_color=theme.TEXT_SECONDARY, font=theme.font(12, "bold"),
    ).pack(side="left", padx=(0, 6))
    log_tools_feedback.pack(side="left", padx=(0, 10))

    search_var = ctk.StringVar()
    ctk.CTkEntry(
        log_tools_row, textvariable=search_var, placeholder_text="Rechercher dans les logs...",
        fg_color=theme.SURFACE_2, text_color=theme.TEXT_PRIMARY, font=theme.font(12), corner_radius=theme.RADIUS_SMALL,
    ).pack(side="left", fill="x", expand=True)

    def on_search(*_args) -> None:
        logs_box.tag_remove("search_hit", "1.0", "end")
        query = search_var.get()
        if not query:
            return
        start = "1.0"
        while True:
            pos = logs_box.search(query, start, stopindex="end", nocase=True)
            if not pos:
                break
            line_no = pos.split(".")[0]
            logs_box.tag_add("search_hit", f"{line_no}.0", f"{line_no}.end")
            start = f"{line_no}.end+1c"

    search_var.trace_add("write", on_search)

    # ── Colonne droite : QR code, démarrage Windows, profils, appareils ────
    right = ctk.CTkFrame(parent, fg_color="transparent")
    right.grid(row=0, column=1, sticky="nsew")
    right.grid_columnconfigure(0, weight=1)

    qr_card = ctk.CTkFrame(right, fg_color=theme.SURFACE_1, corner_radius=theme.RADIUS_PANEL)
    qr_card.grid(row=0, column=0, sticky="ew", pady=(0, 12))
    ctk.CTkLabel(qr_card, text="Connexion tablette", font=theme.font(13, "bold"), text_color=theme.TEXT_SECONDARY).pack(anchor="w", padx=16, pady=(16, 8))

    def _build_qr_image(url: str) -> ctk.CTkImage:
        qr_pil = qrcode.make(url, border=2).get_image().convert("RGB")
        return ctk.CTkImage(light_image=qr_pil, dark_image=qr_pil, size=(170, 170))

    # Conteneur mutable (plutôt qu'une simple variable locale) car
    # regenerate_token() doit pouvoir la mettre à jour depuis une fonction
    # imbriquée, et copy_link() doit toujours lire la valeur courante.
    conn = {"url": f"http://{net_utils.get_local_ip()}:{settings.PORT}/?token={settings.AUTH_TOKEN}"}

    qr_image_label = ctk.CTkLabel(qr_card, image=_build_qr_image(conn["url"]), text="")
    qr_image_label.pack(padx=16, pady=(0, 14))

    def copy_link() -> None:
        # Le lien complet (avec le vrai jeton) ne va que dans le
        # presse-papier — jamais affiché en clair à l'écran (point 1).
        qr_card.clipboard_clear()
        qr_card.clipboard_append(conn["url"])
        show_toast(parent.winfo_toplevel(), "Lien copié !")

    qr_actions = ctk.CTkFrame(qr_card, fg_color="transparent")
    qr_actions.pack(fill="x", padx=16, pady=(0, 16))
    ctk.CTkButton(
        qr_actions, text="📋 Copier le lien", command=copy_link,
        fg_color=theme.SURFACE_2, hover_color=theme.SURFACE_2_HOVER,
        text_color=theme.TEXT_PRIMARY, font=theme.font(12, "bold"), corner_radius=theme.RADIUS_SMALL,
    ).pack(side="left", expand=True, fill="x", padx=(0, 6))

    def regenerate_token() -> None:
        # Le token n'est revérifié par le serveur qu'à la connexion (HTTP :
        # à chaque requête ; WebSocket : seulement à l'ouverture). Le
        # changer en mémoire ne coupe donc rien tant que le process serveur
        # tourne encore avec l'ancien token chargé — seul un redémarrage du
        # sous-processus (qui relit le fichier token et referme les sockets
        # existantes) déconnecte réellement les appareils actifs.
        if controller.state == "running":
            message = "Régénérer le token ?\nTous les appareils actuellement connectés seront déconnectés (le serveur redémarre)."
        else:
            message = "Régénérer le token ?\nLe lien et le QR code actuels deviendront invalides."
        if not messagebox.askyesno("Régénérer le token", message):
            return
        regenerate_auth_token()
        conn["url"] = f"http://{net_utils.get_local_ip()}:{settings.PORT}/?token={settings.AUTH_TOKEN}"
        qr_image_label.configure(image=_build_qr_image(conn["url"]))
        show_toast(parent.winfo_toplevel(), "Token régénéré")
        if controller.state == "running":
            controller.restart()

    ctk.CTkButton(
        qr_actions, text="↻ Régénérer", command=regenerate_token,
        fg_color=theme.DANGER_SOFT, hover_color=theme.DANGER_SOFT_HOVER, text_color=theme.DANGER,
        border_width=1, border_color=theme.DANGER_BORDER, font=theme.font(12, "bold"), corner_radius=theme.RADIUS_SMALL,
    ).pack(side="left", expand=True, fill="x", padx=(6, 0))

    # ── Lancer au démarrage de Windows ──────────────────────────────────────
    startup_var = ctk.BooleanVar(value=startup_shortcut.is_enabled())
    # Raccourci créé avant « compagnon + serveur » : recréé avec l'argument --startup (même emplacement).
    try:
        if startup_shortcut.is_outdated():
            startup_shortcut.enable()
    except Exception as e:
        append_log(f"--- Mise à jour du raccourci de démarrage impossible : {e} ---")

    def on_toggle_startup() -> None:
        try:
            if startup_var.get():
                startup_shortcut.enable()
            else:
                startup_shortcut.disable()
        except Exception as e:
            # Ne jamais échouer silencieusement (ex: droits insuffisants sur
            # le dossier Démarrage) — remet la case dans son état réel et
            # affiche l'erreur.
            startup_var.set(startup_shortcut.is_enabled())
            append_log(f"--- Échec de la mise à jour du raccourci de démarrage : {e} ---")

    startup_card = ctk.CTkFrame(right, fg_color=theme.SURFACE_1, corner_radius=theme.RADIUS_PANEL)
    startup_card.grid(row=1, column=0, sticky="ew", pady=(0, 12))
    startup_row = ctk.CTkFrame(startup_card, fg_color="transparent")
    startup_row.pack(fill="x", padx=16, pady=14)
    startup_text = ctk.CTkFrame(startup_row, fg_color="transparent")
    startup_text.pack(side="left")
    ctk.CTkLabel(startup_text, text="Lancer avec Windows", font=theme.font(13, "bold"), text_color=theme.TEXT_PRIMARY, anchor="w").pack(anchor="w")
    ctk.CTkLabel(startup_text, text="Compagnon et serveur démarrent ensemble, en arrière-plan", font=theme.font(11), text_color=theme.TEXT_TERTIARY, anchor="w").pack(anchor="w")
    ctk.CTkSwitch(
        startup_row, text="", variable=startup_var, command=on_toggle_startup, width=40,
        fg_color=theme.SURFACE_2, progress_color=theme.GRADIENT_MID,
        button_color=theme.TEXT_PRIMARY, button_hover_color=theme.TEXT_PRIMARY,
    ).pack(side="right")

    # ── Profils de configuration ─────────────────────────────────────────
    def _format_saved_at(iso_str: str) -> str:
        try:
            return datetime.fromisoformat(iso_str).strftime("%d/%m/%Y %H:%M")
        except (ValueError, TypeError):
            return iso_str or "?"

    def _build_profile_row(list_frame: ctk.CTkFrame, profile: dict, on_change) -> None:
        prow = ctk.CTkFrame(list_frame, fg_color=theme.SURFACE_2, corner_radius=10)
        prow.pack(fill="x", pady=3)
        info = ctk.CTkFrame(prow, fg_color="transparent")
        info.pack(side="left", fill="both", expand=True, padx=8, pady=6)
        ctk.CTkLabel(info, text=profile["name"], font=theme.font(12, "bold"), text_color=theme.TEXT_PRIMARY, anchor="w").pack(anchor="w")
        ctk.CTkLabel(info, text=_format_saved_at(profile["saved_at"]), font=theme.font(10), text_color=theme.TEXT_TERTIARY, anchor="w").pack(anchor="w")

        def do_load() -> None:
            if not messagebox.askyesno(
                "Charger le profil",
                f"Charger le profil '{profile['name']}' ?\n\n"
                "La configuration actuelle (apps, jeux, macros) sera entièrement remplacée par celle de ce profil. "
                "Enregistre d'abord la configuration actuelle en profil si tu veux pouvoir y revenir.",
            ):
                return
            ok = config_profiles.load_profile(profile["path"])
            if ok:
                show_toast(parent.winfo_toplevel(), f"Profil « {profile['name']} » chargé — redémarre le compagnon pour que les onglets Apps & Jeux / Macros l'affichent")
            else:
                messagebox.showwarning("Échec du chargement", f"Le profil '{profile['name']}' est introuvable ou corrompu.")
            on_change()

        ctk.CTkButton(
            prow, text="Charger", command=do_load, width=70, corner_radius=theme.RADIUS_SMALL,
            fg_color=theme.GRADIENT_MID, hover_color=theme.GRADIENT_MID_HOVER, text_color=theme.TEXT_PRIMARY, font=theme.font(11, "bold"),
        ).pack(side="right", padx=8)

    profiles_card = ctk.CTkFrame(right, fg_color=theme.SURFACE_1, corner_radius=theme.RADIUS_PANEL)
    profiles_card.grid(row=2, column=0, sticky="ew", pady=(0, 12))
    ctk.CTkLabel(profiles_card, text="Profils de configuration", font=theme.font(13, "bold"), text_color=theme.TEXT_SECONDARY).pack(anchor="w", padx=16, pady=(14, 8))

    # "Enregistrer sous..." est empaqueté ICI, en side="bottom", AVANT la
    # liste extensible ci-dessous — même bug que la fenêtre de macro
    # (voir _open_macro_dialog) : pack() répartit l'espace dans l'ordre des
    # appels, pas selon la position visuelle finale. La liste
    # (fill="both", expand=True) packée en premier pouvait absorber toute
    # la hauteur disponible dans une fenêtre non maximisée et pousser ce
    # bouton hors champ (invisible en mode fenêtré, visible seulement en
    # plein écran — signalé après coup). Le réserver en premier garantit
    # qu'il reste toujours visible ; la liste se contente du reste grâce à
    # son propre défilement interne. La commande est un lambda car
    # open_save_profile_dialog n'est défini que plus bas dans le code.
    ctk.CTkButton(
        profiles_card, text="Enregistrer sous...", command=lambda: open_save_profile_dialog(),
        fg_color=theme.SURFACE_2, hover_color=theme.SURFACE_2_HOVER, text_color=theme.TEXT_PRIMARY,
        font=theme.font(12, "bold"), corner_radius=theme.RADIUS_SMALL,
    ).pack(fill="x", padx=12, pady=(0, 14), side="bottom")

    profiles_list = ctk.CTkScrollableFrame(profiles_card, fg_color="transparent", height=120)
    profiles_list.pack(fill="both", expand=True, padx=12, pady=(0, 4))

    def refresh_profiles_list() -> None:
        for w in profiles_list.winfo_children():
            w.destroy()
        profiles = config_profiles.list_profiles()
        if not profiles:
            ctk.CTkLabel(profiles_list, text="Aucun profil enregistré", font=theme.font(11), text_color=theme.TEXT_TERTIARY).pack(pady=8)
            return
        for prof in profiles:
            _build_profile_row(profiles_list, prof, refresh_profiles_list)

    def open_save_profile_dialog() -> None:
        dlg = ctk.CTkToplevel(parent)
        dlg.title("Enregistrer un profil")
        dlg.geometry("360x160")
        dlg.configure(fg_color=theme.SURFACE_1)
        dlg.transient(parent.winfo_toplevel())
        dlg.grab_set()

        ctk.CTkLabel(dlg, text="Nom du profil", font=theme.font(13, "bold"), text_color=theme.TEXT_PRIMARY).pack(anchor="w", padx=16, pady=(16, 4))
        name_entry = ctk.CTkEntry(dlg, fg_color=theme.SURFACE_2, text_color=theme.TEXT_PRIMARY)
        name_entry.pack(fill="x", padx=16)
        status_label = ctk.CTkLabel(dlg, text="", font=theme.font(11), text_color=theme.TEXT_TERTIARY, wraplength=320, justify="left")
        status_label.pack(anchor="w", padx=16, pady=(8, 0))

        def confirm() -> None:
            name = name_entry.get().strip()
            if not name:
                status_label.configure(text="Le nom ne peut pas être vide.", text_color=theme.DANGER)
                return
            existing = config_profiles.find_profile_by_name(name)
            if existing and not messagebox.askyesno(
                "Profil existant",
                f"Un profil nommé '{name}' existe déjà.\nL'écraser avec la configuration actuelle ?",
            ):
                return
            config_profiles.save_profile(name, overwrite_path=existing)
            refresh_profiles_list()
            show_toast(parent.winfo_toplevel(), f"Profil « {name} » enregistré")
            dlg.destroy()

        btn_row = ctk.CTkFrame(dlg, fg_color="transparent")
        btn_row.pack(fill="x", padx=16, pady=16, side="bottom")
        ctk.CTkButton(btn_row, text="Annuler", fg_color=theme.SURFACE_2, hover_color=theme.SURFACE_2_HOVER, command=dlg.destroy).pack(side="left", expand=True, fill="x", padx=(0, 6))
        ctk.CTkButton(btn_row, text="Enregistrer", fg_color=theme.GRADIENT_MID, hover_color=theme.GRADIENT_MID_HOVER, command=confirm).pack(side="left", expand=True, fill="x", padx=(6, 0))

    refresh_profiles_list()

    # ── Appareils connectés (lecture seule) ─────────────────────────────────
    devices_card = ctk.CTkFrame(right, fg_color=theme.SURFACE_1, corner_radius=theme.RADIUS_PANEL)
    devices_card.grid(row=3, column=0, sticky="nsew")
    right.grid_rowconfigure(3, weight=1)
    ctk.CTkLabel(devices_card, text="Appareils connectés", font=theme.font(13, "bold"), text_color=theme.TEXT_SECONDARY).pack(anchor="w", padx=16, pady=(14, 8))
    devices_list = ctk.CTkScrollableFrame(devices_card, fg_color="transparent")
    devices_list.pack(fill="both", expand=True, padx=12, pady=(0, 12))
    devices_empty_label = ctk.CTkLabel(devices_list, text="Serveur arrêté", font=theme.font(12), text_color=theme.TEXT_TERTIARY)
    devices_empty_label.pack(pady=8)

    def render_devices(devices: list[dict] | None, error: str | None = None) -> None:
        for child in devices_list.winfo_children():
            child.destroy()
        if error:
            ctk.CTkLabel(devices_list, text=error, font=theme.font(12), text_color=theme.TEXT_TERTIARY).pack(pady=8)
            return
        if not devices:
            ctk.CTkLabel(devices_list, text="Aucun appareil connecté", font=theme.font(12), text_color=theme.TEXT_TERTIARY).pack(pady=8)
            return
        for d in devices:
            row = ctk.CTkFrame(devices_list, fg_color=theme.SURFACE_2, corner_radius=10)
            row.pack(fill="x", pady=3)
            ctk.CTkLabel(row, text=d.get("ip", "?"), font=theme.font(12, "bold"), text_color=theme.TEXT_PRIMARY).pack(side="left", padx=10, pady=8)
            secs = d.get("connected_seconds", 0)
            mins, s = divmod(int(secs), 60)
            duration = f"{mins}m{s:02d}s" if mins else f"{s}s"
            ctk.CTkLabel(row, text=duration, font=theme.font(11), text_color=theme.TEXT_TERTIARY).pack(side="right", padx=10)

    def fetch_devices_bg() -> None:
        """Appel HTTP bloquant — toujours en thread de fond, jamais sur le
        thread Tkinter. Le résultat est ramené sur le thread principal via
        .after(0, ...), seul thread autorisé à toucher les widgets."""
        try:
            resp = httpx.get(
                f"http://127.0.0.1:{settings.PORT}/api/devices",
                params={"token": settings.AUTH_TOKEN}, timeout=3.0,
            )
            resp.raise_for_status()
            devices = resp.json()
            parent.after(0, lambda: render_devices(devices))
        except Exception:
            parent.after(0, lambda: render_devices(None, error="Appareils indisponibles"))

    # ── Boucles de rafraîchissement (thread principal uniquement) ──────────
    def poll_logs() -> None:
        while not controller.log_queue.empty():
            append_log(controller.log_queue.get())
        parent.after(LOG_POLL_MS, poll_logs)

    def poll_state() -> None:
        state = controller.state
        if state != last_seen_state["value"]:
            last_seen_state["value"] = state
            running = state == "running"
            status_dot.configure(text_color=theme.SUCCESS if running else theme.TEXT_TERTIARY)
            status_label.configure(text="En cours" if running else "Arrêté")
            btn_start.configure(state="disabled" if running else "normal", **(_BTN_START_DISABLED if running else _BTN_START_ACTIVE))
            btn_restart.configure(state="normal" if running else "disabled")
            btn_stop.configure(state="normal" if running else "disabled")
            if not running:
                render_devices(None, error="Serveur arrêté")
        parent.after(200, poll_state)

    def poll_devices() -> None:
        if controller.state == "running":
            threading.Thread(target=fetch_devices_bg, daemon=True).start()
        parent.after(DEVICES_POLL_MS, poll_devices)

    # État initial des boutons (serveur arrêté au lancement de l'app)
    btn_restart.configure(state="disabled")
    btn_stop.configure(state="disabled")

    parent.after(LOG_POLL_MS, poll_logs)
    parent.after(200, poll_state)
    parent.after(DEVICES_POLL_MS, poll_devices)
