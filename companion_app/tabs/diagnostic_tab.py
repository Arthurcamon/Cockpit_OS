"""
Onglet Diagnostic — état « course » vu par le serveur (S7, 2026-11-25 ; docs/ipad/TRANSITIONS.md T-35, T-36).

Lit GET /api/race-state toutes les 500 ms : état (en direct / en attente), depuis quand, âge de la dernière trame,
critères de cohérence satisfaits ou manquants, ce que le plugin SimHub envoie (jeu lancé, jeu en pause).
Commandes : forcer « en direct » / « en attente » / automatique (simule la bascule sans jeu), bascules automatiques des
tablettes, « une pause du jeu met en attente » (désactivé par défaut). Rien n'est envoyé aux tablettes autrement que
par l'état du serveur : forcer revient à lui faire croire que le jeu est (ou n'est pas) là.
"""

import os
import threading

import customtkinter as ctk

from companion_app import api
from companion_app import theme
from companion_app.server_control import ServerController

POLL_MS = 500
# Critères de cohérence (core/race_state.py::CRITERIA) + champs facultatifs du plugin.
ALL_CRITERIA = ("pneus", "circuit", "heure de piste", "capacité du réservoir", "temps restant")
FORCE_LABELS = {"Automatique": "auto", "Forcer en direct": "live", "Forcer en attente": "standby"}
STATE_TEXT = {"live": "EN DIRECT", "standby": "EN ATTENTE"}


def criteria_rows(diag: dict) -> list:
    """[(libellé, ok, détail)] : une ligne par critère de cohérence + les deux champs du plugin."""
    missing = set(diag.get("missing") or [])
    rows = [(c, c not in missing, "") for c in ALL_CRITERIA]
    gr, gp = diag.get("game_running"), diag.get("game_paused")
    rows.append(("jeu lancé (plugin)", "jeu lancé" not in missing,
                 "non transmis" if gr is None else ("oui" if gr else "non")))
    paused_counts = bool(diag.get("pause_standby"))
    rows.append(("jeu en pause (plugin)", "jeu en pause" not in missing,
                 "non transmis" if gp is None else ("en pause" if gp else "pas en pause") + ("" if paused_counts else " — ignoré (réglage désactivé)")))
    return rows


def age_text(ms) -> str:
    if ms is None:
        return "aucune trame reçue"
    return f"il y a {ms} ms" if ms < 5000 else f"il y a {ms / 1000:.0f} s"


def recorder_text(st: dict) -> str:
    if st.get("recording"):
        sec = int(st.get("seconds") or 0)
        size = f"{(st.get('bytes') or 0) / 1e6:.1f}".replace(".", ",")
        text = f"Enregistrement · {sec // 60} min {sec % 60:02d} s · {size} Mo · {st.get('frames', 0)} trames"
        return text + (f" · {st['rejected']} REFUSÉES" if st.get("rejected") else "")
    if st.get("error"):
        return st["error"]
    return f"Dernier relevé : {st['file']}" if st.get("file") else "Aucun relevé"


def _api(method: str, path: str, **params):
    r = api.request(method, path, **params)
    r.raise_for_status()
    return r.json()


def build(parent: ctk.CTkFrame, controller: ServerController) -> None:
    parent.grid_columnconfigure(0, weight=1)
    parent.grid_rowconfigure(0, weight=1)
    panel = ctk.CTkScrollableFrame(parent, fg_color=theme.SURFACE_1, corner_radius=theme.RADIUS_PANEL)   # défile si la fenêtre est basse
    panel.grid(row=0, column=0, sticky="nsew")
    panel.grid_columnconfigure(0, weight=1)

    ctk.CTkLabel(panel, text="État de course (tablettes)", font=theme.font(14, "bold"), text_color=theme.TEXT_SECONDARY).grid(row=0, column=0, sticky="w", padx=20, pady=(18, 8))

    top = ctk.CTkFrame(panel, fg_color=theme.SURFACE_2, corner_radius=theme.RADIUS_CARD)
    top.grid(row=1, column=0, sticky="ew", padx=20, pady=(0, 10))
    state_lbl = ctk.CTkLabel(top, text="—", font=theme.font(22, "bold"), text_color=theme.TEXT_PRIMARY)
    state_lbl.pack(anchor="w", padx=16, pady=(12, 0))
    since_lbl = ctk.CTkLabel(top, text="", font=theme.font(12), text_color=theme.TEXT_TERTIARY)
    since_lbl.pack(anchor="w", padx=16)
    frame_lbl = ctk.CTkLabel(top, text="", font=theme.font(12), text_color=theme.TEXT_SECONDARY)
    frame_lbl.pack(anchor="w", padx=16, pady=(0, 12))

    crit = ctk.CTkFrame(panel, fg_color=theme.SURFACE_2, corner_radius=theme.RADIUS_CARD)
    crit.grid(row=2, column=0, sticky="ew", padx=20, pady=(0, 10))
    ctk.CTkLabel(crit, text="Données cohérentes ?", font=theme.font(12, "bold"), text_color=theme.TEXT_SECONDARY).pack(anchor="w", padx=16, pady=(10, 4))
    crit_labels = []
    for _ in range(len(ALL_CRITERIA) + 2):
        lb = ctk.CTkLabel(crit, text="", font=theme.font(12), anchor="w", justify="left")
        lb.pack(anchor="w", padx=16)
        crit_labels.append(lb)
    ctk.CTkFrame(crit, height=8, fg_color="transparent").pack()

    ctl = ctk.CTkFrame(panel, fg_color=theme.SURFACE_2, corner_radius=theme.RADIUS_CARD)
    ctl.grid(row=3, column=0, sticky="ew", padx=20, pady=(0, 10))
    ctk.CTkLabel(ctl, text="Forcer l'état (essai sans jeu)", font=theme.font(12, "bold"), text_color=theme.TEXT_SECONDARY).pack(anchor="w", padx=16, pady=(10, 4))
    force_seg = ctk.CTkSegmentedButton(ctl, values=list(FORCE_LABELS), font=theme.font(12))
    force_seg.pack(anchor="w", padx=16, pady=(0, 10))
    auto_var = ctk.BooleanVar(value=True)
    pause_var = ctk.BooleanVar(value=False)
    status = ctk.CTkLabel(ctl, text="", font=theme.font(11), text_color=theme.TEXT_TERTIARY)

    def call(path, **params):
        def bg():
            try:
                _api("POST", path, **params)
                err = ""
            except Exception:
                err = "Commande non transmise (serveur arrêté ?)"
            parent.after(0, lambda: status.configure(text=err))
        threading.Thread(target=bg, daemon=True).start()

    force_seg.configure(command=lambda label: call("/api/race-state/force", state=FORCE_LABELS[label]))
    ctk.CTkSwitch(ctl, text="Bascules automatiques des tablettes (l'iPad passe sur Course, la Samsung sur Le Mans Ultimate)", variable=auto_var,
                  command=lambda: call("/api/race-state/auto-switch", enabled=str(auto_var.get()).lower()),
                  font=theme.font(12), text_color=theme.TEXT_PRIMARY).pack(anchor="w", padx=16, pady=2)
    ctk.CTkSwitch(ctl, text="Une pause du jeu met les tablettes en attente (à vérifier avec le diagnostic ci-dessus)", variable=pause_var,
                  command=lambda: call("/api/race-state/pause-standby", enabled=str(pause_var.get()).lower()),
                  font=theme.font(12), text_color=theme.TEXT_PRIMARY).pack(anchor="w", padx=16, pady=2)
    status.pack(anchor="w", padx=16, pady=(4, 10))

    # ── Boîte noire : relevés de séance pour le diagnostic (core/recorder.py) ──
    box = ctk.CTkFrame(panel, fg_color=theme.SURFACE_2, corner_radius=theme.RADIUS_CARD)
    box.grid(row=4, column=0, sticky="ew", padx=20, pady=(0, 16))
    ctk.CTkLabel(box, text="Boîte noire (relevés de séance)", font=theme.font(12, "bold"), text_color=theme.TEXT_SECONDARY).pack(anchor="w", padx=16, pady=(10, 2))
    rec_lbl = ctk.CTkLabel(box, text="—", font=theme.font(12), text_color=theme.TEXT_PRIMARY)
    rec_lbl.pack(anchor="w", padx=16)
    rec = {"recording": False, "folder": ""}
    rec_auto = ctk.BooleanVar(value=True)
    ctk.CTkSwitch(box, text="Enregistrer tout seul quand le jeu est en direct", variable=rec_auto,
                  command=lambda: call("/api/recorder/auto", enabled=str(rec_auto.get()).lower()),
                  font=theme.font(12), text_color=theme.TEXT_PRIMARY).pack(anchor="w", padx=16, pady=4)
    row = ctk.CTkFrame(box, fg_color="transparent")
    row.pack(anchor="w", padx=16, pady=4)
    rec_btn = ctk.CTkButton(row, text="Démarrer le relevé", width=170, font=theme.font(12),
                            command=lambda: call("/api/recorder/stop" if rec["recording"] else "/api/recorder/start"))
    rec_btn.pack(side="left")

    def open_folder():
        folder = rec.get("folder")
        if folder and os.path.isdir(folder):
            os.startfile(folder)

    ctk.CTkButton(row, text="Ouvrir le dossier", width=140, font=theme.font(12), fg_color=theme.SURFACE_1, command=open_folder).pack(side="left", padx=8)
    ctk.CTkLabel(box, text="Les relevés contiennent les noms des pilotes : ils restent sur ce PC.", font=theme.font(11),
                 text_color=theme.TEXT_TERTIARY).pack(anchor="w", padx=16, pady=(0, 10))

    def render_recorder(st):
        rec.update(recording=bool(st.get("recording")), folder=st.get("folder") or "")
        rec_lbl.configure(text=recorder_text(st), text_color=theme.DANGER if st.get("error") or st.get("rejected") else theme.TEXT_PRIMARY)
        rec_btn.configure(text="Arrêter le relevé" if rec["recording"] else "Démarrer le relevé")
        rec_auto.set(bool(st.get("auto", True)))

    def render(diag, error=None):
        if error or diag is None:
            state_lbl.configure(text=error or "—", text_color=theme.TEXT_TERTIARY)
            since_lbl.configure(text="")
            frame_lbl.configure(text="")
            for lb in crit_labels:
                lb.configure(text="")
            return
        live = diag.get("state") == "live"
        forced = diag.get("forced")
        state_lbl.configure(text=STATE_TEXT.get(diag.get("state"), "—") + ("  (forcé)" if forced else ""),
                            text_color=theme.SUCCESS if live else theme.WARNING)
        since_lbl.configure(text=f"depuis {diag.get('since_seconds', 0):.0f} s · bascule après {diag.get('enter_live_ms')} ms de données cohérentes, "
                                 f"{diag.get('enter_standby_ms')} ms sans")
        frame_lbl.configure(text=f"Dernière trame : {age_text(diag.get('last_frame_age_ms'))} · dernière trame cohérente : "
                                 f"{age_text(diag.get('last_coherent_age_ms'))} · {diag.get('frames', 0)} trames reçues")
        for lb, (name, ok, detail) in zip(crit_labels, criteria_rows(diag)):
            lb.configure(text=("✔  " if ok else "✘  ") + name + (f" — {detail}" if detail else ""),
                         text_color=theme.SUCCESS if ok else theme.DANGER)
        force_seg.set({v: k for k, v in FORCE_LABELS.items()}[forced or "auto"])
        auto_var.set(bool(diag.get("auto_switch")))
        pause_var.set(bool(diag.get("pause_standby")))

    def fetch_bg():
        try:
            diag = _api("GET", "/api/race-state")
            parent.after(0, lambda: render(diag))
        except Exception:
            parent.after(0, lambda: render(None, error="Serveur arrêté ou injoignable"))
            return
        try:
            st = _api("GET", "/api/recorder")
            parent.after(0, lambda: render_recorder(st))
        except Exception:                       # serveur d'avant la boîte noire : à redémarrer
            parent.after(0, lambda: rec_lbl.configure(text="Redémarrez le serveur pour activer la boîte noire"))

    busy = threading.Event()          # un serveur lent ne doit pas empiler les appels

    def fetch_once():
        try:
            fetch_bg()
        finally:
            busy.clear()

    def poll():
        if controller.state != "running":
            render(None, error="Serveur arrêté")
        elif not busy.is_set():
            busy.set()
            threading.Thread(target=fetch_once, daemon=True).start()

    api.poll_while_visible(parent, POLL_MS, poll)
