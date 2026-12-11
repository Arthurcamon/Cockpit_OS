"""
Cockpit OS — État « course » (LIVE / ATTENTE), décidé UNE fois par le serveur pour toutes les tablettes.

Chantier docs/ipad/ — étape S1 ; schéma et décisions : docs/ipad/TRANSITIONS.md (T-10 à T-13, T-35, T-36, § 4 et § 5).

  ATTENTE → LIVE  : des données cohérentes, sans interruption, pendant ENTER_LIVE_S (500 ms).
  LIVE → ATTENTE  : aucune donnée cohérente pendant ENTER_STANDBY_S (1 s).
  Au démarrage du serveur : ATTENTE (la dernière trame mémorisée par /telemetry/latest n'existe qu'après une trame réelle).

« Données cohérentes » (validé par l'utilisateur le 2026-11-25) :
  les 4 pneus ont une température de carcasse > 0 °C, ET circuit, heure de piste, capacité du réservoir et temps
  restant sont présents. Ni le régime ni la vitesse : ils sont nuls au garage moteur coupé alors que la session tourne.

Cette machine n'a aucune dépendance réseau : l'horloge est injectée, ce qui permet de la tester à la milliseconde
(tests/test_race_state.py). La diffusion aux tablettes et la tâche périodique sont dans RaceStateService.
"""

import asyncio
import json
import os
import time
from pathlib import Path
from typing import Any, Callable, Optional

from core.logger import get_logger

logger = get_logger(__name__)

# Durées de bascule (les deux identiques, choix de l'utilisateur) : une constante chacune pour pouvoir les régler.
ENTER_LIVE_S = 0.500        # données cohérentes continues avant de passer LIVE (C2 : 250 → 500 ms, clignotements en essai réel)
ENTER_STANDBY_S = 1.000     # absence de données cohérentes avant ATTENTE (2026-12-04 : en pause, SimHub n'envoie que toutes les 0,52 s)
TICK_S = 0.050              # période de la tâche qui détecte le silence (aucune trame n'arrive pour le signaler)

LIVE, STANDBY = "live", "standby"
CRITERIA = ("pneus", "circuit", "heure de piste", "capacité du réservoir", "temps restant")
# S7 : champs optionnels du plugin (DataCorePlugin.GameRunning / GamePaused). Absents (ancien plugin) = ignorés.
CRIT_RUNNING, CRIT_PAUSED = "jeu lancé", "jeu en pause"
# Course au temps : le temps restant passe sous zéro au dernier tour ; toléré jusqu'à ce seuil (2026-12-04)
TIME_LEFT_MIN = -900


def _num(v: Any) -> Optional[float]:
    return float(v) if isinstance(v, (int, float)) and not isinstance(v, bool) and v == v and abs(v) != float("inf") else None


def _celsius(v: Any) -> Optional[float]:
    """Température de carcasse en °C. Le plugin convertit déjà les kelvins ; par prudence une valeur > 200 est lue
    comme des kelvins (aucun pneu ne dépasse 200 °C)."""
    n = _num(v)
    if n is None:
        return None
    return n - 273.15 if n > 200 else n


def evaluate(data: Any, pause_standby: bool = False) -> tuple[bool, list]:
    """(cohérent, critères manquants) pour une trame de télémétrie (dict issu de TelemetryIngestModel).
    S7 : `gameRunning` faux = incohérent ; `gamePaused` vrai = incohérent SEULEMENT si `pause_standby` (réglage, désactivé
    par défaut : la signification de GamePaused en piste est à vérifier avec le panneau de diagnostic)."""
    missing = []
    if not isinstance(data, dict):
        return False, list(CRITERIA)
    if data.get("gameRunning") is False:
        missing.append(CRIT_RUNNING)
    if pause_standby and data.get("gamePaused") is True:
        missing.append(CRIT_PAUSED)
    tires = data.get("tires") if isinstance(data.get("tires"), dict) else {}
    for corner in ("fl", "fr", "rl", "rr"):
        t = tires.get(corner) if isinstance(tires.get(corner), dict) else {}
        c = _celsius(t.get("carcassTemp"))
        if c is None or c <= 0:
            missing.append(CRITERIA[0])
            break
    session = data.get("session") if isinstance(data.get("session"), dict) else {}
    fuel = data.get("fuel") if isinstance(data.get("fuel"), dict) else {}
    if not (isinstance(session.get("trackName"), str) and session["trackName"].strip()):
        missing.append(CRITERIA[1])
    if not (isinstance(session.get("timeOfDay"), str) and session["timeOfDay"].strip()):
        missing.append(CRITERIA[2])
    cap = _num(fuel.get("maxCapacity"))
    if cap is None or cap <= 0:
        missing.append(CRITERIA[3])
    left = _num(session.get("timeLeftSeconds"))
    if left is None or left < TIME_LEFT_MIN:
        missing.append(CRITERIA[4])
    return not missing, missing


class RaceStateMachine:
    """Deux états, bascule avec durée. `now` est toujours passé par l'appelant (secondes, horloge monotone)."""

    def __init__(self, enter_live_s: float = ENTER_LIVE_S, enter_standby_s: float = ENTER_STANDBY_S):
        self.enter_live_s = enter_live_s
        self.enter_standby_s = enter_standby_s
        self.natural = STANDBY              # état déduit des données
        self.forced: Optional[str] = None   # forçage de diagnostic (T-36) : LIVE, STANDBY ou None (automatique)
        self.state = STANDBY                # état effectif = forcé, sinon naturel
        self.since_wall = time.time()
        self.last_frame_at: Optional[float] = None
        self.last_coherent_at: Optional[float] = None
        self.coherent_since: Optional[float] = None
        self.missing: list = list(CRITERIA)
        self.frames = 0
        self.pause_standby = False          # S7 : une pause du jeu compte comme « pas de données » (réglage)
        self.game_running = None            # dernières valeurs reçues du plugin (None = champ absent)
        self.game_paused = None

    # ── Entrées ──
    def ingest(self, data: Any, now: float) -> Optional[str]:
        """Une trame arrive. Retourne le nouvel état effectif s'il vient de changer, sinon None."""
        coherent, self.missing = evaluate(data, self.pause_standby)
        if isinstance(data, dict):
            self.game_running, self.game_paused = data.get("gameRunning"), data.get("gamePaused")
        self.last_frame_at = now
        self.frames += 1
        if coherent:
            # « Continu » = pas plus d'un délai d'écart entre deux trames cohérentes
            if self.coherent_since is None or (self.last_coherent_at is not None and now - self.last_coherent_at > self.enter_standby_s):
                self.coherent_since = now
            self.last_coherent_at = now
        else:
            self.coherent_since = None
        return self._step(now)

    def tick(self, now: float) -> Optional[str]:
        """Appelé périodiquement : détecte le silence."""
        return self._step(now)

    def force(self, state: Optional[str], now: float) -> Optional[str]:
        if state not in (LIVE, STANDBY, None):
            raise ValueError("état forcé inconnu")
        self.forced = state
        return self._apply(now)

    # ── Calcul ──
    def _step(self, now: float) -> Optional[str]:
        if self.natural == STANDBY:
            if self.coherent_since is not None and now - self.coherent_since >= self.enter_live_s:
                self.natural = LIVE
        else:
            if self.last_coherent_at is None or now - self.last_coherent_at >= self.enter_standby_s:
                self.natural = STANDBY
                self.coherent_since = None
        return self._apply(now)

    def _apply(self, now: float) -> Optional[str]:
        effective = self.forced or self.natural
        if effective == self.state:
            return None
        self.state = effective
        self.since_wall = time.time()
        return effective

    # ── Sorties ──
    def diagnostic(self, now: float) -> dict:
        def age(t):
            return None if t is None else round((now - t) * 1000)
        return {
            "state": self.state, "natural": self.natural, "forced": self.forced,
            "since_seconds": round(time.time() - self.since_wall, 1),
            "last_frame_age_ms": age(self.last_frame_at), "last_coherent_age_ms": age(self.last_coherent_at),
            "missing": list(self.missing), "frames": self.frames,
            "game_running": self.game_running, "game_paused": self.game_paused, "pause_standby": self.pause_standby,
            "enter_live_ms": round(self.enter_live_s * 1000), "enter_standby_ms": round(self.enter_standby_s * 1000),
        }


# ── Réglage « bascules automatiques » (T-35), mémorisé côté serveur ─────────────────────────────

def _settings_path() -> Path:
    custom = os.environ.get("COCKPIT_RACE_SETTINGS")     # tests : fichier à part, jamais les vrais réglages
    return Path(custom) if custom else Path(__file__).resolve().parent.parent / "data" / "race_state_settings.json"


def _load_settings() -> dict:
    try:
        d = json.loads(_settings_path().read_text(encoding="utf-8"))
        return d if isinstance(d, dict) else {}
    except (OSError, ValueError):
        return {}


def _save_settings(**changes) -> None:
    p = _settings_path()
    try:
        p.parent.mkdir(parents=True, exist_ok=True)
        d = _load_settings()
        d.update(changes)
        p.write_text(json.dumps(d), encoding="utf-8")
    except OSError as e:
        logger.warning(f"Réglage de l'état course non enregistré : {e}")


def load_auto_switch() -> bool:
    return bool(_load_settings().get("auto_switch", True))


def save_auto_switch(enabled: bool) -> None:
    _save_settings(auto_switch=bool(enabled))


def load_pause_standby() -> bool:
    return bool(_load_settings().get("pause_standby", False))


def _voice_enabled() -> bool:
    """Réglage « Annonces vocales » (services/voice.py), renvoyé aux tablettes avec l'état de course (phase 6)."""
    try:
        from services.voice import voice
        return bool(voice.enabled)
    except Exception:
        return False


class RaceStateService:
    """Colle la machine au serveur : ingestion des trames, tâche de silence, diffusion `race.state`."""

    def __init__(self, clock: Callable[[], float] = time.monotonic):
        self.clock = clock
        self.machine = RaceStateMachine()
        self.auto_switch = load_auto_switch()
        self.machine.pause_standby = load_pause_standby()
        self._broadcast: Optional[Callable[[dict], Any]] = None
        self._summary: Optional[Callable[[], Any]] = None     # phase 6 : bilan de la dernière séance (core/engineer.py)

    def set_broadcaster(self, fn: Callable[[dict], Any]) -> None:
        self._broadcast = fn

    def set_summary_provider(self, fn: Callable[[], Any]) -> None:
        self._summary = fn

    def _summary_now(self) -> Any:
        try:
            return self._summary() if self._summary else None
        except Exception:
            return None

    def message(self, event: Optional[str] = None) -> dict:
        """`event` = « live » / « standby » quand l'état vient de changer (front), None pour un simple instantané.
        `switch` = les écrans doivent changer d'écran tout seuls (front montant + réglage activé)."""
        m = self.machine
        # `age` = secondes depuis le début de l'état : les horloges des tablettes ne sont pas synchronisées avec le PC
        return {"type": "race.state", "state": m.state, "since": round(m.since_wall, 3), "age": round(time.time() - m.since_wall, 1), "event": event,
                "forced": m.forced, "auto_switch": self.auto_switch, "switch": event == LIVE and self.auto_switch, "summary": self._summary_now(), "voice": _voice_enabled()}

    async def _publish(self, new_state: Optional[str]) -> None:
        if new_state is None:
            return
        logger.info(f"État course → {new_state.upper()} (manque : {', '.join(self.machine.missing) or 'rien'})")
        if self._broadcast:
            await self._broadcast(self.message(new_state))

    async def on_frame(self, data: Any) -> None:
        await self._publish(self.machine.ingest(data, self.clock()))

    async def run(self) -> None:
        """Tâche de fond : détecte le silence (aucune trame n'arrive pour le signaler)."""
        while True:
            try:
                await self._publish(self.machine.tick(self.clock()))
            except asyncio.CancelledError:
                raise
            except Exception as e:
                logger.error(f"Erreur dans la tâche d'état course : {e}")
            await asyncio.sleep(TICK_S)

    async def force(self, state: Optional[str]) -> None:
        new = self.machine.force(state, self.clock())
        if new is not None:
            await self._publish(new)
        elif self._broadcast:
            await self._broadcast(self.message(None))      # l'état n'a pas changé mais « forcé » oui : instantané

    async def set_auto_switch(self, enabled: bool) -> None:
        self.auto_switch = bool(enabled)
        save_auto_switch(self.auto_switch)
        if self._broadcast:
            await self._broadcast(self.message(None))

    def set_pause_standby(self, enabled: bool) -> None:
        self.machine.pause_standby = bool(enabled)
        _save_settings(pause_standby=bool(enabled))

    def diagnostic(self) -> dict:
        d = self.machine.diagnostic(self.clock())
        d["auto_switch"] = self.auto_switch
        return d


race_state = RaceStateService()
