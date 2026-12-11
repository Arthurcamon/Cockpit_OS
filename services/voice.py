"""Annonces vocales des alertes importantes de l'ingénieur (dash simplifié, phase 6, amélioration n° 10, 2026-12-11).

Voix de Windows (SAPI, par pywin32), parlée sur le PC dans un fil à part : l'ingénieur n'attend jamais la voix.
Ce qui est annoncé (Announcer) : un nouveau message rouge ou orange important (carburant critique, crevaison, dégâts, pénalité,
freins), la situation « Rentrez ce tour », les bandeaux limiteur oublié et pénalité ; une fois par alerte, jamais le même texte
deux fois en 30 s, et au plus une annonce toutes les 5 s (Voice).
Réglage « Annonces vocales » (Réglages de la Samsung) : data/voice_settings.json, activé par défaut ; COCKPIT_VOICE_SETTINGS pour
les tests. COCKPIT_VOICE_DRY_RUN : les annonces sont notées (journal, `spoken`) sans parler — posé par les tests.
"""
from __future__ import annotations

import json
import logging
import os
import queue
import threading
import time
from pathlib import Path
from typing import Callable, Optional

logger = logging.getLogger(__name__)

DEFAULT_SETTINGS = Path(__file__).resolve().parent.parent / "data" / "voice_settings.json"
GAP_SECONDS = 5.0           # au plus une annonce toutes les 5 s
REPEAT_SECONDS = 30.0       # le même texte n'est pas répété avant 30 s
IMPORTANT_KEYS = ("carburant", "crevaison", "degats", "penalite", "freins")
ALERT_LEVELS = ("red", "amber")
BANNERS = ("limiter", "penalty")


def _sapi_speaker() -> Callable[[str], None]:
    """Voix de Windows, en français si elle est installée. Créée dans le fil de la voix (COM)."""
    import pythoncom
    import win32com.client
    pythoncom.CoInitialize()
    sp = win32com.client.Dispatch("SAPI.SpVoice")
    try:
        for tok in sp.GetVoices():
            if str(tok.GetAttribute("Language") or "").upper().startswith("40C"):     # 40C = français (France)
                sp.Voice = tok
                break
    except Exception:
        pass
    return lambda text: sp.Speak(text)


class Voice:
    def __init__(self, settings_path: Optional[os.PathLike] = None, dry_run: Optional[bool] = None,
                 speaker: Optional[Callable[[str], None]] = None, gap: float = GAP_SECONDS) -> None:
        self.path = Path(settings_path or os.environ.get("COCKPIT_VOICE_SETTINGS") or DEFAULT_SETTINGS)
        self.dry_run = bool(os.environ.get("COCKPIT_VOICE_DRY_RUN")) if dry_run is None else dry_run
        self.speaker, self.gap = speaker, gap
        self.spoken: list = []                     # annonces notées (essai à blanc)
        self._queue: "queue.Queue[str]" = queue.Queue(maxsize=3)
        self._thread: Optional[threading.Thread] = None
        try:
            raw = json.loads(self.path.read_text(encoding="utf-8"))
            self.enabled = bool(raw.get("enabled", True)) if isinstance(raw, dict) else True
        except (OSError, ValueError):
            self.enabled = True

    def set_enabled(self, enabled: bool) -> None:
        self.enabled = bool(enabled)
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            self.path.write_text(json.dumps({"enabled": self.enabled}), encoding="utf-8")
        except OSError as e:
            logger.warning(f"Réglage des annonces vocales non enregistré : {e}")

    def say(self, text: str) -> bool:
        if not self.enabled or not text:
            return False
        if self.dry_run and self.speaker is None:
            self.spoken.append(text)
            logger.info(f"Annonce (à blanc) : {text}")
            return True
        if self._thread is None:
            self._thread = threading.Thread(target=self._run, name="voix", daemon=True)
            self._thread.start()
        try:
            self._queue.put_nowait(text)
        except queue.Full:
            return False
        return True

    def _run(self) -> None:
        speak, last = self.speaker, None
        if speak is None:
            try:
                speak = _sapi_speaker()
            except Exception as e:
                logger.warning(f"Voix de Windows indisponible : {e}")
                return
        while True:
            text = self._queue.get()
            if last is not None and time.monotonic() - last < self.gap:
                time.sleep(self.gap - (time.monotonic() - last))
            last = time.monotonic()
            try:
                speak(text)
                self.spoken.append(text)
            except Exception as e:
                logger.warning(f"Annonce impossible : {e}")


class Announcer:
    """Choisit, dans l'état de l'ingénieur, ce qui mérite d'être dit."""

    def __init__(self, voice: Voice, clock: Callable[[], float] = time.monotonic) -> None:
        self.voice, self.clock = voice, clock
        self._key = self._sit = self._banner = None
        self._said: dict = {}

    def _say(self, text: str) -> None:
        now = self.clock()
        if text and now - self._said.get(text, -1e9) >= REPEAT_SECONDS and self.voice.say(text):
            self._said[text] = now

    def on_state(self, state: Optional[dict]) -> None:
        state = state or {}
        m = state.get("message") or {}
        key = m.get("key") if m.get("key") in IMPORTANT_KEYS and m.get("level") in ALERT_LEVELS else None
        if key and key != self._key:
            self._say(m.get("title") or "")
        self._key = key
        sit = (state.get("situation") or {}).get("kind")
        if sit == "pit" and self._sit != "pit":
            self._say("Rentrez ce tour")
        self._sit = sit
        b = state.get("banner") or {}
        kind = b.get("kind") if b.get("kind") in BANNERS else None
        if kind and kind != self._banner:
            self._say(b.get("text") or "")
        self._banner = kind


voice = Voice()
announcer = Announcer(voice)
