"""
Cockpit OS — Service d'entrée déportée (onglet Remote)
Traduit les événements souris/clavier reçus de la tablette (core/remote.py,
WebSocket /ws/remote) en entrées système réelles sur ce PC.

CHOIX DE LIBRAIRIE — pynput plutôt que pyautogui :
  pyautogui est pensé pour l'AUTOMATISATION D'INTERFACE (scripts, captures
  d'écran, reconnaissance d'image) : il impose par défaut un délai entre
  chaque appel (`PAUSE = 0.1s`, désactivable seulement en mutant un attribut
  GLOBAL du module) et un garde-fou "FAILSAFE" qui lève une exception dès que
  le curseur atteint un coin de l'écran — un comportement voulu pour arrêter
  un script qui dérape, mais qui casserait le pavé tactile dès que le doigt
  pousse le curseur dans un coin, et qu'on ne peut désactiver que
  globalement (`pyautogui.FAILSAFE = False`). Depuis le lot F de l'audit,
  core/websocket.py::_handle_game_action (Échap / Quitter) passe lui aussi par ce service.
  pynput expose directement `mouse.Controller().move(dx, dy)` — un delta
  relatif, exactement ce que le pavé tactile envoie, sans repasser par un
  calcul de position absolue — et un clavier à état réel (`press`/`release`
  séparés), nécessaire pour tenir une touche modificatrice pendant qu'une
  autre est tapée (Ctrl maintenu + lettre tapée, Alt+Tab...). Aucun délai ni
  garde-fou global : la latence tient au seul appel `SendInput` sous-jacent.
  Inconvénient assumé : pynput n'a pas de mode simulation "à vide" — sans lui
  installé (`pip install pynput`), ce service se met en repli inactif (voir
  AVAILABLE ci-dessous), comme services/windows_audio.py le fait pour pycaw.
"""

import platform
import threading
import time
from core.logger import get_logger

logger = get_logger(__name__)

IS_WINDOWS = platform.system() == "Windows"

try:
    from pynput import mouse as pynput_mouse
    from pynput import keyboard as pynput_keyboard
    from pynput.keyboard import Key, KeyCode
    PYNPUT_AVAILABLE = True
    logger.info("pynput chargé — contrôle souris/clavier déporté actif")
except ImportError as e:
    PYNPUT_AVAILABLE = False
    logger.warning(f"pynput non installé — onglet Remote inactif ({e}). Installer avec : pip install pynput")

# Séquences à plusieurs touches (Alt+Tab, Win+Shift+S...) : délai entre chaque
# étape d'appui/relâchement. Nécessaire pour que Windows enregistre bien
# l'ordre des touches (un envoi instantané des 4 événements peut arriver plus
# vite que ce que le sélecteur de tâches/le hook clavier ne traite) — valeur
# empirique basse (30 ms), imperceptible mais suffisante en pratique (usage
# similaire dans les scripts AutoHotkey/AutoIt pour ce même problème.
_STEP_DELAY_S = 0.03

# Durée pendant laquelle un clic reste ENFONCÉ. Un clic « appui + relâchement » envoyé
# d'un seul geste (comme pynput.click) dure quelques microsecondes : beaucoup de jeux
# (Le Mans Ultimate...) lisent l'état de la souris UNE fois par image, et ne voient
# alors jamais le bouton enfoncé — le clic est perdu. Une vraie souris maintient le
# bouton ~50-100 ms. 60 ms = au moins 3 images à 60 i/s, imperceptible dans les menus.
_CLICK_HOLD_S = 0.06


def _sleep_at_least(seconds: float) -> None:
    """time.sleep() sur Windows peut durer jusqu'à ~15 ms de MOINS que demandé (résolution du minuteur) :
    un clic « 60 ms » faisait parfois 47 ms. On boucle sur une horloge monotone pour garantir la durée."""
    deadline = time.monotonic() + seconds
    while True:
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            return
        time.sleep(min(remaining, 0.005))

# Touches nommées non imprimables du clavier virtuel (voir web/js/remote.js) —
# tap = appui+relâchement immédiat, une seule touche.
_NAMED_KEYS = {}
# Modificateurs : maintenus en état réel (key.down / key.up), tant que le
# doigt reste posé sur la touche côté tablette — voir remote.js pour le
# raisonnement complet (le clavier virtuel choisit lui-même le caractère
# majuscule/symbole à envoyer ; le VRAI Shift/Ctrl/Alt/Win est en plus
# maintenu ici pour rester compatible avec les combinaisons portant sur des
# touches nommées (Maj+Tab, Ctrl+lettre...) et les apps qui lisent l'état
# clavier brut).
_MODIFIER_KEYS = {}

if PYNPUT_AVAILABLE:
    _NAMED_KEYS = {
        "enter": Key.enter,
        "backspace": Key.backspace,
        "tab": Key.tab,
        "capslock": Key.caps_lock,
        "up": Key.up,
        "down": Key.down,
        "left": Key.left,
        "right": Key.right,
        "esc": Key.esc,
    }
    _MODIFIER_KEYS = {
        "ctrl": Key.ctrl,
        "alt": Key.alt,
        "altgr": Key.alt_gr,
        "shift": Key.shift,
        "win": Key.cmd,
    }


class RemoteInputService:
    """
    Service unique (une seule souris/un seul clavier réels à piloter) —
    instancié une fois, partagé par toutes les connexions /ws/remote.
    Mouvements/clics/molette et taps de touche sont directs (appels ctypes
    quasi instantanés) ; les
    raccourcis à plusieurs touches passent par un thread (les délais entre
    étapes ne doivent pas bloquer la boucle asyncio — même logique que
    services/windows_audio.py::_run_windows_audio_command_sync).
    """

    def __init__(self):
        self._mouse = pynput_mouse.Controller() if PYNPUT_AVAILABLE else None
        self._keyboard = pynput_keyboard.Controller() if PYNPUT_AVAILABLE else None
        self._held: set = set()  # touches nommées actuellement maintenues (key.down sans key.up reçu)
        self._lock = threading.Lock()
        self._click_lock = threading.Lock()  # un clic = appui, attente, relâchement : jamais deux clics entremêlés

    # ── Souris ───────────────────────────────────────────────────────────────

    def move(self, dx: float, dy: float) -> None:
        if not PYNPUT_AVAILABLE:
            return
        try:
            self._mouse.move(dx, dy)
        except Exception as e:
            logger.debug(f"remote mouse.move: {e}")

    def click(self, button: str) -> None:
        """Clic maintenu _CLICK_HOLD_S (voir plus haut). BLOQUANT pendant ce délai : à appeler
        depuis un thread (core/remote.py le fait via run_in_executor), jamais depuis la boucle asyncio."""
        if not PYNPUT_AVAILABLE:
            return
        btn = {"right": pynput_mouse.Button.right, "middle": pynput_mouse.Button.middle}.get(button, pynput_mouse.Button.left)
        with self._click_lock:
            try:
                self._mouse.press(btn)
                _sleep_at_least(_CLICK_HOLD_S)
            except Exception as e:
                logger.debug(f"remote mouse.press: {e}")
            finally:
                try:
                    self._mouse.release(btn)       # toujours relâché, même si l'appui a échoué
                except Exception as e:
                    logger.debug(f"remote mouse.release: {e}")

    def scroll(self, dy: int) -> None:
        if not PYNPUT_AVAILABLE:
            return
        try:
            self._mouse.scroll(0, dy)
        except Exception as e:
            logger.debug(f"remote mouse.scroll: {e}")

    # ── Clavier — caractères (injection Unicode) ──────────────────────────────
    # keyboard.type() envoie le caractère Unicode exact demandé, indépendamment
    # de la disposition clavier active sur ce PC (AZERTY ou non) : le clavier
    # virtuel choisit déjà lui-même, côté tablette, le bon caractère à
    # afficher/envoyer (minuscule/majuscule, symbole/chiffre) — voir remote.js.

    def type_char(self, char: str) -> None:
        if not PYNPUT_AVAILABLE or not char:
            return
        try:
            self._keyboard.type(char)
        except Exception as e:
            logger.debug(f"remote key.tap char: {e}")

    # ── Clavier — touches nommées (tap = appui+relâchement immédiat) ─────────

    def tap_named(self, name: str) -> None:
        if not PYNPUT_AVAILABLE:
            return
        key = _NAMED_KEYS.get(name)
        if key is None:
            return
        try:
            self._keyboard.press(key)
            self._keyboard.release(key)
        except Exception as e:
            logger.debug(f"remote key.tap named={name}: {e}")

    # ── Clavier — modificateurs maintenus ─────────────────────────────────────

    def modifier_down(self, name: str) -> None:
        if not PYNPUT_AVAILABLE:
            return
        key = _MODIFIER_KEYS.get(name)
        if key is None or name in self._held:
            return  # déjà maintenue : ignore (évite un double press à l'identique)
        try:
            self._keyboard.press(key)
            with self._lock:
                self._held.add(name)
        except Exception as e:
            logger.debug(f"remote key.down {name}: {e}")

    def modifier_up(self, name: str) -> None:
        if not PYNPUT_AVAILABLE:
            return
        key = _MODIFIER_KEYS.get(name)
        if key is None or name not in self._held:
            return
        try:
            self._keyboard.release(key)
        except Exception as e:
            logger.debug(f"remote key.up {name}: {e}")
        finally:
            with self._lock:
                self._held.discard(name)

    def release_all_held(self) -> None:
        """Filet de sécurité : relâche tout modificateur resté enfoncé — appelé
        à la déconnexion du WebSocket et par le filet d'inactivité (voir
        core/remote.py) pour qu'une tablette qui perd le réseau en tenant Ctrl
        ne laisse jamais la touche bloquée enfoncée sur ce PC."""
        if not PYNPUT_AVAILABLE:
            return
        with self._lock:
            held = list(self._held)
            self._held.clear()
        for name in held:
            key = _MODIFIER_KEYS.get(name)
            if key is None:
                continue
            try:
                self._keyboard.release(key)
            except Exception as e:
                logger.debug(f"remote release_all_held {name}: {e}")

    @property
    def has_held_modifiers(self) -> bool:
        return bool(self._held)

    # ── Raccourcis (séquence de touches atomique, un seul message réseau) ────
    # Un raccourci = UNE combinaison cohérente envoyée d'un bloc par le
    # frontend (voir remote.js), jamais reconstruite à partir de deux
    # messages down/up séparés dont l'ordre d'arrivée réseau n'est pas
    # garanti — c'est justement ce que demandait le prompt pour Alt+Tab.

    def run_shortcut(self, name: str) -> None:
        if not PYNPUT_AVAILABLE:
            return
        try:
            if name == "alt_tab":
                self._combo(Key.alt, Key.tab)
            elif name == "win":
                self._tap(Key.cmd)
            elif name == "escape":
                self._tap(Key.esc)
            elif name == "screenshot":
                # Win+Maj+S : ouvre l'outil de capture (Snipping/Capture d'écran),
                # plus utile qu'un simple Impr. écran (copie silencieuse, sans
                # retour visuel) pour un usage déporté sans écran de contrôle.
                self._combo(Key.cmd, Key.shift, KeyCode.from_char("s"))
            elif name == "ctrl_alt_del":
                self._ctrl_alt_del()
            elif name == "close_window":
                self._combo(Key.alt, Key.f4)
            elif name == "show_desktop":
                self._combo(Key.cmd, KeyCode.from_char("d"))
            elif name == "copy":
                self._combo(Key.ctrl, KeyCode.from_char("c"))
            elif name == "paste":
                self._combo(Key.ctrl, KeyCode.from_char("v"))
        except Exception as e:
            logger.warning(f"remote shortcut {name}: {e}")

    def _tap(self, key) -> None:
        self._keyboard.press(key)
        time.sleep(_STEP_DELAY_S)
        self._keyboard.release(key)

    def _combo(self, *keys) -> None:
        """Maintient chaque touche dans l'ordre, puis relâche dans l'ordre
        inverse — comportement d'une vraie combinaison au clavier."""
        pressed = []
        try:
            for k in keys:
                self._keyboard.press(k)
                pressed.append(k)
                time.sleep(_STEP_DELAY_S)
        finally:
            for k in reversed(pressed):
                self._keyboard.release(k)
                time.sleep(_STEP_DELAY_S)

    def _ctrl_alt_del(self) -> None:
        """LIMITE WINDOWS CONNUE, PAS UN BUG DE CE CODE : depuis Windows
        Vista, le vrai Ctrl+Alt+Suppr (écran de sécurité/verrouillage) ne peut
        PAS être simulé par un `SendInput` classique (c'est précisément ce que
        Windows empêche, pour qu'un logiciel ne puisse pas usurper cet écran
        sécurisé) — envoyer Ctrl+Alt+Suppr comme les autres raccourcis ne
        ferait donc rigoureusement rien. La seule voie possible est l'API
        `SendSAS` (sas.dll), et seulement si la stratégie de registre
        `HKLM\\SOFTWARE\\Microsoft\\Windows\\CurrentVersion\\Policies\\System
        \\SoftwareSASGeneration` l'autorise pour les apps ordinaires — une
        stratégie de SÉCURITÉ système, que ce programme n'active pas et ne
        doit pas activer lui-même (voir la discussion avec l'utilisateur).
        On tente l'appel en best effort : sans cette stratégie, il ne fait
        simplement rien d'observable, sans planter."""
        if not IS_WINDOWS:
            return
        try:
            import ctypes
            ctypes.windll.user32.SendSAS(False)
        except Exception as e:
            logger.debug(f"remote ctrl_alt_del (SendSAS indisponible sans la stratégie SoftwareSASGeneration) : {e}")


remote_input_service = RemoteInputService()
