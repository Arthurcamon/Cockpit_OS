"""
Cockpit OS — Button box du combiné iPad : envoi de touches au jeu en CODES DE BALAYAGE.

Chantier docs/ipad/ (phase 5). Le Mans Ultimate ignore les touches virtuelles (pynput) mais accepte les codes de
balayage matériels (SendInput + KEYEVENTF_SCANCODE) : essai du 2026-11-21, décision D7.

Sécurité :
  - seuls les boutons déclarés dans buttonbox_config.json (racine du projet) envoient une touche ;
  - une touche n'est envoyée que si un jeu configuré est lancé ET que sa fenêtre est au premier plan
    (sinon la frappe irait dans n'importe quelle autre fenêtre) ;
  - une touche maintenue (mode « hold », ex. démarreur) est relâchée au plus tard après HOLD_MAX_S secondes ;
  - variable d'environnement COCKPIT_KEYS_DRY_RUN=1 (serveur de test) : rien n'est tapé, les frappes sont
    seulement notées (journal + `dry_log`).
"""

import asyncio
import json
import os
import sys
import time
from pathlib import Path
from typing import Optional

from core.logger import get_logger

logger = get_logger(__name__)

# COCKPIT_BUTTONBOX_CONFIG : serveur de test, pour ne jamais écrire dans le vrai fichier de l'utilisateur
CONFIG_PATH = Path(os.environ.get("COCKPIT_BUTTONBOX_CONFIG") or Path(__file__).resolve().parent.parent / "buttonbox_config.json")
HOLD_MAX_S = 5.0          # relâchement de sécurité d'une touche maintenue
TAP_HOLD_S = 0.06         # durée d'un appui simple (le jeu doit voir la touche enfoncée au moins une image)
GAME_CACHE_S = 3.0        # le jeu et ses processus sont relus au plus toutes les 3 s (liste des processus coûteuse)

DEFAULT_BUTTONS = {
    "pit_limiter": {"key": "L"},
    "headlights": {"key": "H"},
    "wipers": {"key": "W"},
    "pit_request": {"key": "P"},
    "ffb_reset": {"key": "R"},
    "ignition": {"key": "I"},
    "starter": {"key": "S", "mode": "hold"},
    "escape": {"key": "Esc"},
    # Dash simplifié (2026-12-11) : réglages du siège, touche à choisir dans les Réglages (comme dans le jeu)
    "seat_fov_down": {"key": ""},
    "seat_fov_up": {"key": ""},
    "seat_back": {"key": ""},
    "seat_forward": {"key": ""},
    "seat_down": {"key": ""},
    "seat_up": {"key": ""},
}

# Touches nommées : (code de balayage « set 1 », touche étendue). Les lettres / chiffres passent d'abord par la
# disposition du clavier de Windows (AZERTY compris) ; ce tableau QWERTY ne sert que de repli.
_NAMED = {
    "esc": (0x01, False), "echap": (0x01, False), "échap": (0x01, False), "escape": (0x01, False),
    "enter": (0x1C, False), "entree": (0x1C, False), "entrée": (0x1C, False), "space": (0x39, False), "espace": (0x39, False),
    "tab": (0x0F, False), "backspace": (0x0E, False),
    "up": (0x48, True), "haut": (0x48, True), "down": (0x50, True), "bas": (0x50, True),
    "left": (0x4B, True), "gauche": (0x4B, True), "right": (0x4D, True), "droite": (0x4D, True),
    "home": (0x47, True), "end": (0x4F, True), "pageup": (0x49, True), "pagedown": (0x51, True),
    "insert": (0x52, True), "delete": (0x53, True), "suppr": (0x53, True),
    "shift": (0x2A, False), "ctrl": (0x1D, False), "alt": (0x38, False), "rctrl": (0x1D, True), "altgr": (0x38, True),
    **{f"f{i}": (0x3A + i, False) for i in range(1, 11)}, "f11": (0x57, False), "f12": (0x58, False),
    **{f"num{i}": (c, False) for i, c in zip(range(10), (0x52, 0x4F, 0x50, 0x51, 0x4B, 0x4C, 0x4D, 0x47, 0x48, 0x49))},
}
_QWERTY = dict(zip("1234567890", range(0x02, 0x0C)))
_QWERTY.update(zip("qwertyuiop", range(0x10, 0x1A)))
_QWERTY.update(zip("asdfghjkl", range(0x1E, 0x27)))
_QWERTY.update(zip("zxcvbnm", range(0x2C, 0x33)))

_IS_WINDOWS = sys.platform == "win32"


def _dry_run() -> bool:
    return os.environ.get("COCKPIT_KEYS_DRY_RUN") == "1" or not _IS_WINDOWS


def scancode_of(name: str) -> Optional[tuple[int, bool]]:
    """(code de balayage, étendue) d'une touche (« H », « Esc », « F5 », « up »…), None si inconnue."""
    n = str(name or "").strip().lower()
    if n in _NAMED:
        return _NAMED[n]
    if len(n) == 1:
        if _IS_WINDOWS:
            try:
                import ctypes
                user32 = ctypes.windll.user32
                code = user32.VkKeyScanW(ord(n))
                if code != -1:
                    scan = user32.MapVirtualKeyW(code & 0xFF, 0)     # MAPVK_VK_TO_VSC, selon la disposition active
                    if scan:
                        return scan, False
            except Exception as e:
                logger.debug(f"[ButtonBox] disposition clavier illisible pour {n!r} : {e}")
        if n in _QWERTY:
            return _QWERTY[n], False
    return None


def parse_combo(spec: str) -> Optional[list[tuple[int, bool]]]:
    """« ctrl+H » → [(ctrl), (H)] (modificateurs d'abord). None si une des touches est inconnue."""
    parts = [p for p in str(spec or "").split("+") if p.strip()]
    if not parts:
        return None
    codes = [scancode_of(p) for p in parts]
    return None if any(c is None for c in codes) else codes


# ── Touches acceptées depuis l'écran de réglage (C4) ───────────────────────────
# Le fichier édité à la main reste libre ; ce qui vient d'une tablette est limité à cette liste.
MODIFIERS = ("ctrl", "shift", "alt")
KEY_NAMES = (tuple("abcdefghijklmnopqrstuvwxyz0123456789")
             + tuple(f"f{i}" for i in range(1, 13)) + tuple(f"num{i}" for i in range(10))
             + ("esc", "enter", "space", "tab", "backspace", "up", "down", "left", "right",
                "home", "end", "pageup", "pagedown", "insert", "delete"))
# Raccourcis de Windows qui sortiraient du jeu ou le fermeraient
_FORBIDDEN_COMBOS = ({"alt", "f4"}, {"alt", "tab"}, {"alt", "esc"}, {"alt", "space"}, {"ctrl", "esc"}, {"ctrl", "alt", "delete"})
_PRETTY = {"esc": "Esc", "enter": "Enter", "space": "Space", "tab": "Tab", "backspace": "Backspace"}


def normalize_key(spec: str) -> tuple[Optional[str], str]:
    """(écriture normalisée, "") d'une touche acceptée (« H », « ctrl+H », « F5 »), sinon (None, raison)."""
    parts = [p.strip().lower() for p in str(spec or "").split("+")]
    if not parts or any(not p for p in parts):
        return None, "Touche vide"
    mods, key = parts[:-1], parts[-1]
    if key not in KEY_NAMES:
        return None, "Touche non acceptée"
    if any(m not in MODIFIERS for m in mods) or len(set(mods)) != len(mods) or len(mods) > 2:
        return None, "Modificateurs non acceptés (Ctrl, Maj, Alt ; deux au plus)"
    if any(combo <= set(parts) for combo in _FORBIDDEN_COMBOS):
        return None, "Ce raccourci appartient à Windows (il sortirait du jeu)"
    ordered = [m for m in MODIFIERS if m in mods]
    pretty = _PRETTY.get(key) or (key.upper() if len(key) == 1 or key[0] == "f" else key)
    return "+".join(ordered + [pretty]), ""


# ── Envoi bas niveau (SendInput) ───────────────────────────────────────────────

dry_log: list[dict] = []          # frappes notées en essai à blanc (les 100 dernières)

if _IS_WINDOWS:
    import ctypes
    from ctypes import wintypes

    class _KEYBDINPUT(ctypes.Structure):
        _fields_ = [("wVk", wintypes.WORD), ("wScan", wintypes.WORD), ("dwFlags", wintypes.DWORD),
                    ("time", wintypes.DWORD), ("dwExtraInfo", ctypes.POINTER(ctypes.c_ulong))]

    class _INPUTUNION(ctypes.Union):
        _fields_ = [("ki", _KEYBDINPUT), ("pad", ctypes.c_byte * 32)]

    class _INPUT(ctypes.Structure):
        _fields_ = [("type", wintypes.DWORD), ("u", _INPUTUNION)]

_KEYEVENTF_EXTENDEDKEY, _KEYEVENTF_KEYUP, _KEYEVENTF_SCANCODE = 0x0001, 0x0002, 0x0008


def _send(codes: list[tuple[int, bool]], up: bool, spec: str) -> None:
    """Enfonce (up=False) ou relâche (up=True) les touches, dans l'ordre (relâche en ordre inverse)."""
    seq = list(reversed(codes)) if up else codes
    if _dry_run():
        dry_log.append({"t": time.time(), "key": spec, "up": up})
        del dry_log[:-100]
        logger.info(f"[ButtonBox] (essai à blanc) {'relâche' if up else 'enfonce'} {spec}")
        return
    for scan, ext in seq:
        flags = _KEYEVENTF_SCANCODE | (_KEYEVENTF_EXTENDEDKEY if ext else 0) | (_KEYEVENTF_KEYUP if up else 0)
        inp = _INPUT(type=1)
        inp.u.ki = _KEYBDINPUT(wVk=0, wScan=scan, dwFlags=flags, time=0, dwExtraInfo=None)
        if ctypes.windll.user32.SendInput(1, ctypes.byref(inp), ctypes.sizeof(_INPUT)) != 1:
            logger.warning(f"[ButtonBox] SendInput a échoué pour {spec}")


def _tap_sync(codes, spec) -> None:
    _send(codes, False, spec)
    time.sleep(TAP_HOLD_S)
    _send(codes, True, spec)


# ── Button box ──────────────────────────────────────────────────────────────────

class ButtonBox:
    def __init__(self):
        self._config_mtime: Optional[float] = None
        self._buttons: dict[str, dict] = dict(DEFAULT_BUTTONS)
        self._game_cache: tuple[float, Optional[dict], set[int]] = (0.0, None, set())
        self._held: dict[str, tuple[list, str, asyncio.Task]] = {}   # bouton → (codes, touche, relâchement auto)

    # Configuration (relue si le fichier a changé)
    def buttons(self) -> dict[str, dict]:
        try:
            mtime = CONFIG_PATH.stat().st_mtime
        except OSError:
            return self._buttons
        if mtime != self._config_mtime:
            self._config_mtime = mtime
            try:
                data = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
                buttons = data.get("buttons") or {}
                clean = {}
                for bid, b in buttons.items():
                    if isinstance(b, dict) and isinstance(b.get("key"), str) and b["key"].strip():
                        clean[str(bid)] = {"key": b["key"].strip(), "mode": "hold" if b.get("mode") == "hold" else "tap"}
                self._buttons = clean
                logger.info(f"[ButtonBox] correspondance chargée : {len(clean)} boutons ({CONFIG_PATH.name})")
            except Exception as e:
                logger.error(f"[ButtonBox] {CONFIG_PATH.name} illisible, correspondance précédente conservée : {e}")
        return self._buttons

    def public_config(self) -> dict:
        """Correspondance envoyée à l'iPad (lettres affichées sur les boutons)."""
        return {"type": "buttonbox.config",
                "buttons": {k: {"key": v["key"], "mode": v.get("mode", "tap")} for k, v in self.buttons().items()}}

    # Changement d'une touche depuis la Samsung (C4)
    async def set_key(self, button: str, key: str) -> tuple[bool, str]:
        if button not in DEFAULT_BUTTONS and button not in self.buttons():
            return False, "Bouton inconnu"
        spec, reason = normalize_key(key)
        if spec is None:
            return False, reason
        if parse_combo(spec) is None:
            return False, "Cette touche n'existe pas sur le clavier du PC"
        await self.release_all()                     # rien ne doit rester enfoncé sous l'ancienne touche
        try:
            await asyncio.to_thread(self._write_key, button, spec)
        except (OSError, ValueError) as e:
            logger.error(f"[ButtonBox] écriture de {CONFIG_PATH.name} impossible : {e}")
            return False, f"Écriture de {CONFIG_PATH.name} impossible"
        self._config_mtime = None                    # relecture au prochain accès
        logger.info(f"[ButtonBox] {button} → {spec}")
        return True, ""

    def _write_key(self, button: str, spec: str) -> None:
        """Modifie une seule touche en gardant le reste du fichier (aide, modes). Un fichier illisible n'est pas écrasé."""
        if CONFIG_PATH.exists():
            data = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
            if not isinstance(data, dict):
                raise ValueError("contenu inattendu")
        else:
            data = {"buttons": {k: dict(v) for k, v in DEFAULT_BUTTONS.items()}}
        buttons = data.setdefault("buttons", {})
        entry = buttons.get(button) if isinstance(buttons.get(button), dict) else dict(DEFAULT_BUTTONS.get(button, {}))
        entry["key"] = spec
        buttons[button] = entry
        tmp = CONFIG_PATH.with_name(CONFIG_PATH.name + ".tmp")
        tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        tmp.replace(CONFIG_PATH)

    def settings_message(self) -> dict:
        """Pour l'écran de réglage : chaque bouton, sa touche, son mode et sa touche d'origine."""
        current = self.buttons()
        ids = list(DEFAULT_BUTTONS) + [k for k in current if k not in DEFAULT_BUTTONS]
        return {"type": "buttonbox.settings", "buttons": [
            {"id": i, "key": (current.get(i) or {}).get("key", ""), "mode": (current.get(i) or {}).get("mode", "tap"),
             "default": DEFAULT_BUTTONS.get(i, {}).get("key", "")} for i in ids]}

    # Le jeu est-il au premier plan ?
    async def _game_foreground(self, retried: bool = False) -> tuple[bool, str]:
        from core import shortcuts
        now = time.monotonic()
        at, running, pids = self._game_cache
        fresh = now - at > GAME_CACHE_S
        if fresh:
            running, pids = await asyncio.to_thread(shortcuts.running_game_pids_sync)
            self._game_cache = (now, running, pids)
        if not running:
            if not fresh and not retried:          # jeu peut-être lancé depuis la dernière lecture
                self._game_cache = (0.0, None, set())
                return await self._game_foreground(retried=True)
            return False, "Aucun jeu lancé"
        fg = shortcuts.foreground_pid_sync()
        if fg is None or fg not in pids:
            # La fenêtre a pu changer de processus (relance du jeu) : une relecture immédiate avant de refuser
            if not fresh and not retried:
                self._game_cache = (0.0, None, set())
                return await self._game_foreground(retried=True)
            return False, f"{running.get('name', 'Le jeu')} n'est pas au premier plan"
        return True, ""

    async def press(self, button: str, action: str) -> tuple[bool, str]:
        """action = "down" (doigt posé) ou "up" (doigt levé). Retourne (envoyé, raison du refus)."""
        cfg = self.buttons().get(button)
        if cfg is None or not cfg.get("key"):
            return False, "Aucune touche choisie (Réglages)"
        hold = cfg.get("mode") == "hold"
        if action == "up":
            if hold:
                await self._release(button)
            return True, ""
        codes = parse_combo(cfg["key"])
        if codes is None:
            return False, f"Touche inconnue dans {CONFIG_PATH.name} : {cfg['key']}"
        ok, reason = await self._game_foreground()
        if not ok:
            return False, reason
        if hold:
            if button in self._held:
                return True, ""                  # déjà enfoncée
            await asyncio.to_thread(_send, codes, False, cfg["key"])
            task = asyncio.get_running_loop().create_task(self._auto_release(button))
            self._held[button] = (codes, cfg["key"], task)
        else:
            await asyncio.to_thread(_tap_sync, codes, cfg["key"])
        return True, ""

    async def _auto_release(self, button: str) -> None:
        await asyncio.sleep(HOLD_MAX_S)
        logger.warning(f"[ButtonBox] {button} maintenu plus de {HOLD_MAX_S:.0f} s : relâché par sécurité")
        await self._release(button, from_timer=True)

    async def _release(self, button: str, from_timer: bool = False) -> None:
        held = self._held.pop(button, None)
        if not held:
            return
        codes, spec, task = held
        if not from_timer:
            task.cancel()
        await asyncio.to_thread(_send, codes, True, spec)

    async def release_all(self) -> None:
        """iPad déconnecté : rien ne doit rester enfoncé."""
        for button in list(self._held):
            await self._release(button)


button_box = ButtonBox()
