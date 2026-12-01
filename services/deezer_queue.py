"""
Cockpit OS — File d'attente musicale Deezer, SUR LE SERVEUR (partagée par la Samsung et l'iPad).

Chantier docs/ipad/ — étape S4 ; schéma : docs/ipad/TRANSITIONS.md § 3 bis (Q-01 à Q-07).

Avant S4, la file vivait dans le navigateur de la Samsung (`State.customQueue`, web/js/app-ws.js) : l'iPad ne la voyait pas.
Ici on reprend À L'IDENTIQUE sa logique de suivi (anciennes fonctions `handleCustomQueueState`, `playNextQueueTrack`,
`playPreviousQueueTrack`) :

  • lancer = jouer la piste choisie avec les 99 suivantes (source « queue_isolated » : Deezer enchaîne tout seul) ;
  • l'état média (`media.state`, lu toutes les secondes par la tâche de fond) sert à SUIVRE la lecture : titre attendu,
    recalage de l'index quand Deezer est passé tout seul au morceau suivant, fin de piste → on relance la suivante ;
  • titre inattendu → UNE tentative de reprise (morceau suivant), puis la file se désactive ;
  • garde de 500 ms contre les doubles déclenchements ; 3 s de grâce après chaque lancement ; titre « laissé derrière » ignoré
    jusqu'à 15 s.
Nouveauté (Q-07) : une lecture demandée HORS de la file (recherche, flow, favoris…) désactive la file tout de suite, au lieu
d'attendre que le suivi détecte un titre inattendu et « reprenne » la file par erreur.

C1 (2026-11-26) :
  • Deezer fermé : la file s'ARRÊTE (liste gardée) au lieu de lancer les pistes suivantes à la chaîne. Deux garde-fous :
    plus de titre pendant LOST_S, et aucun enchaînement automatique si Deezer ne tourne plus. Un enchaînement automatique
    ne (re)lance jamais l'application ; seul un geste de l'utilisateur le fait.
  • Aléatoire : quand la file est active, c'est ELLE qui mélange les pistes à venir (le réglage de Deezer n'avait aucun effet,
    la file imposant son ordre) ; le couper remet l'ordre d'origine à partir de la piste en cours.

Les clients envoient des pistes COMPACTES {id, title, artist, cover, duration}. Messages diffusés : `queue.state` (léger : actif,
index, total, piste en cours, 4 suivantes, version) à tous ; `queue.tracks` (liste complète) aux seuls abonnés du sujet « queue »
(message `subscribe`) et à la demande.

Sécurité des tests : COCKPIT_QUEUE_DRY_RUN=1 (serveur de test) → aucune commande n'est envoyée à Deezer, les lancements sont notés.
"""

import asyncio
import os
import random
import time
from typing import Any, Awaitable, Callable, Optional

from core.logger import get_logger

logger = get_logger(__name__)

BATCH = 100                 # pistes confiées d'un coup à Deezer (la piste choisie + 99)
NAV_GUARD_S = 0.5           # un seul « suivant / précédent » par 500 ms
GRACE_S = 3.0               # après un lancement, l'état média est ignoré (l'ancien titre transite encore)
LEFT_TITLE_WINDOW_S = 15.0  # le titre d'avant le lancement peut être rapporté jusqu'à 15 s
RECOVERY_WINDOW_S = 10.0    # un second titre inattendu dans les 10 s après une reprise désactive la file
END_MARGIN_S = 2.0          # fin de piste = position ≥ durée − 2 s
LOST_S = 10.0               # plus aucun titre pendant ce délai : Deezer est fermé (ou muet), la file s'arrête
MAX_TRACKS = 2000
UPCOMING = 4                # « À suivre » : pistes suivantes envoyées dans queue.state


def _dry_run() -> bool:
    return os.environ.get("COCKPIT_QUEUE_DRY_RUN") == "1"


def _norm(t: Any) -> str:
    return str(t or "").strip().lower()


def _same_title(a: str, b: str) -> bool:
    return bool(a) and bool(b) and (a == b or a in b or b in a)


def compact(t: Any) -> Optional[dict]:
    """Piste compacte {id, title, artist, cover, duration} depuis un objet Deezer ou déjà compact. None si inutilisable."""
    if not isinstance(t, dict) or t.get("id") in (None, "", 0):
        return None
    artist = t.get("artist")
    if isinstance(artist, dict):
        artist = artist.get("name")
    cover = t.get("cover")
    album = t.get("album")
    if not cover and isinstance(album, dict):
        cover = album.get("cover_small") or album.get("cover")
    dur = t.get("duration")
    return {"id": t["id"], "title": str(t.get("title") or "")[:200], "artist": str(artist or "")[:120],
            "cover": str(cover or "")[:300], "duration": dur if isinstance(dur, (int, float)) and not isinstance(dur, bool) else 0}


class DeezerQueueService:
    def __init__(self, clock: Callable[[], float] = time.monotonic, player: Any = None):
        self.clock = clock
        self._player = player               # services.deezer_player.deezer_player_service (importé à l'usage si None)
        self._lock = asyncio.Lock()
        self._broadcast: Optional[Callable[..., Awaitable]] = None
        self.tracks: list = []
        self.index = 0
        self.active = False
        self.source: Optional[dict] = None
        self.version = 0                    # +1 à chaque changement de la LISTE
        self.state_version = 0              # +1 à chaque changement d'état (index, activité)
        # Suivi de la lecture (ex-State.* du navigateur)
        self.last_play_at = 0.0
        self.transition_triggered = False
        self.launch_seen = -1.0
        self.left_title = ""
        self.last_media_title = ""
        self.seen_expected = False
        self.last_recovery_at = 0.0
        self.last_nav_at = 0.0
        self.lost_since: Optional[float] = None
        self.dry_log: list = []
        self.dry_alive = True               # essais : « Deezer tourne-t-il ? »
        # Aléatoire géré par la file
        self.shuffle = False
        self._ordered: list = []            # ordre d'origine (mêmes objets), pour le remettre
        self._rng = random.Random()

    def set_broadcaster(self, fn: Callable[..., Awaitable]) -> None:
        self._broadcast = fn

    # ── Messages ──
    def state_message(self) -> dict:
        cur = self.tracks[self.index] if self.active and 0 <= self.index < len(self.tracks) else None
        up = self.tracks[self.index + 1:self.index + 1 + UPCOMING] if self.active else []
        return {"type": "queue.state", "active": self.active, "index": self.index, "total": len(self.tracks),
                "version": self.version, "state_version": self.state_version, "source": self.source, "shuffle": self.shuffle,
                "current": cur, "upcoming": up}

    def tracks_message(self) -> dict:
        return {"type": "queue.tracks", "version": self.version, "index": self.index, "active": self.active, "tracks": self.tracks}

    async def get_current_state(self) -> dict:
        """Utilisé par `subscribe` (sujet « queue ») : liste complète renvoyée tout de suite à l'abonné."""
        return self.tracks_message()

    async def _publish(self, list_changed: bool = False) -> None:
        self.state_version += 1
        if list_changed:
            self.version += 1
        if not self._broadcast:
            return
        await self._broadcast(self.state_message())
        if list_changed:
            await self._broadcast(self.tracks_message(), topic="queue")

    def decorate(self, state: Any) -> Any:
        """État média envoyé aux écrans : quand la file est active, le bouton « aléatoire » reflète SON mode."""
        if self.active and isinstance(state, dict) and state.get("type") == "media.state":
            return dict(state, shuffle=self.shuffle)
        return state

    async def _alive(self) -> bool:
        """Deezer tourne-t-il ? (Faux lecteur des tests : `is_running` s'il existe, sinon oui.)"""
        if self._player is not None:
            fn = getattr(self._player, "is_running", None)
            return True if fn is None else bool(fn())
        if _dry_run():
            return self.dry_alive
        from services.deezer_player import _deezer_running
        return await asyncio.to_thread(_deezer_running)

    async def _suspend(self, reason: str) -> None:
        """Arrête de suivre la lecture sans rien lancer. La liste est gardée : toucher une piste relance."""
        self.active = False
        self.lost_since = None
        logger.info(f"[File] {reason} : file arrêtée (liste gardée)")
        await self._publish()

    # ── Lecture ──
    async def _play(self, auto: bool = False) -> dict:
        """Joue la piste courante avec les suivantes (source « queue_isolated »). Retourne la réponse du service Deezer."""
        t = self.tracks[self.index]
        ids = [x["id"] for x in self.tracks[self.index:self.index + BATCH]]
        self.transition_triggered = False
        self.last_play_at = self.clock()
        self.lost_since = None
        if _dry_run():
            self.dry_log.append({"track_id": t["id"], "title": t["title"], "ids": ids, "index": self.index})
            del self.dry_log[:-200]
            logger.info(f"[File] (essai à blanc) lecture {self.index + 1}/{len(self.tracks)} : {t['title']}")
            return {"type": "deezer.player.launched", "dry_run": True, "title": t["title"]}
        player = self._player
        if player is None:
            from services.deezer_player import deezer_player_service as player
        try:
            res = await player.play_track(track_id=t["id"], title=t["title"], source="queue_isolated", queue_track_ids=ids,
                                          auto_launch=not auto)          # un enchaînement automatique ne (re)lance jamais Deezer
        except Exception as e:
            logger.exception("[File] lecture impossible")
            res = {"type": "deezer.player.error", "message": f"Erreur de lecture : {e}"}
        logger.info(f"[File] lecture {self.index + 1}/{len(self.tracks)} : {t['title']} → {res.get('type')}")
        return res

    async def _play_and_publish(self, reply: Optional[Callable] = None, list_changed: bool = False, auto: bool = False) -> None:
        await self._publish(list_changed)
        res = await self._play(auto)
        if res.get("type") == "deezer.player.error" and self._broadcast and reply is None:
            await self._broadcast(res)                   # enchaînement automatique sans demandeur : tout le monde est prévenu
        elif reply:
            await reply(res)

    # ── Commandes (verrou : le suivi et les clients ne se marchent pas dessus) ──
    async def start(self, tracks: list, index: int = 0, source: Optional[dict] = None, reply: Optional[Callable] = None) -> bool:
        """Q-01 : remplace la file et joue la piste `index`."""
        items = [c for c in (compact(t) for t in (tracks or [])[:MAX_TRACKS]) if c]
        if not items:
            return False
        async with self._lock:
            self.tracks = items
            self.index = index if isinstance(index, int) and 0 <= index < len(items) else 0
            self.active = True
            self.source = source if isinstance(source, dict) else None
            self.last_recovery_at = 0.0
            self.last_nav_at = self.clock()
            self._ordered = []
            if self.shuffle:                                  # le mode aléatoire reste choisi d'une liste à l'autre
                self._mix_upcoming()
            await self._play_and_publish(reply, list_changed=True)
        return True

    async def next(self, reply: Optional[Callable] = None) -> bool:
        """Q-03 : piste suivante. False si la file est inactive ou si l'appel est écarté (garde de 500 ms)."""
        async with self._lock:
            return await self._next_locked(reply)

    async def _next_locked(self, reply: Optional[Callable] = None, auto: bool = False) -> bool:
        if not self.active or not self.tracks:
            return False
        now = self.clock()
        if self.last_nav_at and now - self.last_nav_at < NAV_GUARD_S:
            logger.info("[File] « suivant » écarté (double déclenchement)")
            return True                                  # la file est active : l'appel est traité comme déjà fait
        self.last_nav_at = now
        self.index += 1
        if self.index >= len(self.tracks):                # Q-05
            self.index = len(self.tracks) - 1
            self.active = False
            logger.info("[File] fin de la file d'attente")
            await self._publish()
            return True
        await self._play_and_publish(reply, auto=auto)
        return True

    # ── Aléatoire ──
    def _mix_upcoming(self) -> None:
        """Mélange les pistes APRÈS la piste en cours (ordre d'origine mémorisé)."""
        self._ordered = list(self.tracks)
        tail = self.tracks[self.index + 1:]
        before = list(tail)
        self._rng.shuffle(tail)
        if len(tail) > 1 and tail == before:                  # le hasard a rendu le même ordre : on décale
            tail.append(tail.pop(0))
        self.tracks[self.index + 1:] = tail

    async def toggle_shuffle(self) -> bool:
        """Bouton « aléatoire » quand la file est active. False sinon (la commande va alors au lecteur, comme avant)."""
        async with self._lock:
            if not self.active or not self.tracks:
                return False
            if not self.shuffle:
                self.shuffle = True
                self._mix_upcoming()
            else:
                self.shuffle = False
                current = self.tracks[self.index]
                rank = {id(t): i for i, t in enumerate(self._ordered)}
                # tri stable : les pistes ajoutées pendant l'aléatoire (sans rang) passent à la fin, dans leur ordre
                self.tracks = sorted(self.tracks, key=lambda t: rank.get(id(t), len(rank)))
                self.index = next((i for i, t in enumerate(self.tracks) if t is current), 0)
                self._ordered = []
            logger.info(f"[File] aléatoire {'activé' if self.shuffle else 'désactivé'}")
            await self._publish(list_changed=True)
            return True

    async def previous(self, reply: Optional[Callable] = None) -> bool:
        async with self._lock:
            if not self.active or not self.tracks:
                return False
            now = self.clock()
            if self.last_nav_at and now - self.last_nav_at < NAV_GUARD_S:
                return True
            self.last_nav_at = now
            self.index = max(0, self.index - 1)           # au début : relance la première piste
            await self._play_and_publish(reply)
            return True

    async def jump(self, index: int, reply: Optional[Callable] = None) -> bool:
        """Q-06 « jouer à partir d'ici »."""
        async with self._lock:
            if not self.tracks or not isinstance(index, int) or not 0 <= index < len(self.tracks):
                return False
            self.index = index
            self.active = True
            self.last_nav_at = self.clock()
            await self._play_and_publish(reply)
            return True

    async def add(self, tracks: list, position: str = "end") -> int:
        """Q-06 : ajoute des pistes à la fin (ou juste après la piste en cours). La lecture n'est pas coupée."""
        items = [c for c in (compact(t) for t in (tracks or [])) if c]
        async with self._lock:
            room = MAX_TRACKS - len(self.tracks)
            items = items[:max(0, room)]
            if not items:
                return 0
            at = min(self.index + 1, len(self.tracks)) if (position == "next" and self.tracks) else len(self.tracks)
            self.tracks[at:at] = items
            await self._publish(list_changed=True)
            return len(items)

    async def remove(self, index: int, reply: Optional[Callable] = None) -> bool:
        """Q-06 : retire une piste. Retirer celle qui joue lance la suivante (ou arrête la file s'il n'y en a plus)."""
        async with self._lock:
            if not isinstance(index, int) or not 0 <= index < len(self.tracks):
                return False
            was_current = self.active and index == self.index
            del self.tracks[index]
            if index < self.index:
                self.index -= 1
            if not self.tracks:
                self.active, self.index = False, 0
                await self._publish(list_changed=True)
            elif was_current:
                if self.index >= len(self.tracks):
                    self.index, self.active = len(self.tracks) - 1, False
                    await self._publish(list_changed=True)
                else:
                    self.last_nav_at = self.clock()
                    await self._play_and_publish(reply, list_changed=True)
            else:
                await self._publish(list_changed=True)
            return True

    async def move(self, src: int, dst: int) -> bool:
        """Q-06 : déplace une piste ; l'index suit la piste en cours, la lecture n'est pas coupée."""
        async with self._lock:
            n = len(self.tracks)
            if not (isinstance(src, int) and isinstance(dst, int) and 0 <= src < n and 0 <= dst < n) or src == dst:
                return False
            cur = self.tracks[self.index]["id"] if self.active and self.index < n else None
            t = self.tracks.pop(src)
            self.tracks.insert(dst, t)
            if cur is not None:
                for i, x in enumerate(self.tracks):
                    if x["id"] == cur:
                        self.index = i
                        break
            await self._publish(list_changed=True)
            return True

    async def clear(self) -> None:
        """Q-06 : vide la file. La musique en cours continue de jouer (rien n'est coupé)."""
        async with self._lock:
            self.tracks, self.index, self.active, self.source = [], 0, False, None
            self._ordered = []
            await self._publish(list_changed=True)

    async def note_external_play(self, source: str = "") -> None:
        """Q-07 : une lecture a été demandée hors de la file (recherche, flow, favoris, playlist directe) : la file se désactive."""
        async with self._lock:
            if not self.active:
                return
            self.active = False
            logger.info(f"[File] lecture hors file ({source or 'autre source'}) : file désactivée")
            await self._publish()

    # ── Suivi de la lecture (ex-handleCustomQueueState) ──
    async def on_media_state(self, state: dict) -> None:
        if not self.active or not self.tracks or not isinstance(state, dict):
            return
        async with self._lock:
            await self._follow_locked(state)

    async def _follow_locked(self, state: dict) -> None:
        if not self.active or not self.tracks:
            return
        now = self.clock()
        if now - self.last_play_at <= GRACE_S:                       # période de grâce post-lancement
            return
        if not 0 <= self.index < len(self.tracks):
            self.active = False
            await self._publish()
            return
        expected = self.tracks[self.index]
        cur, exp = _norm(state.get("title")), _norm(expected["title"])
        if not cur:                                                  # plus de lecteur (Deezer fermé) ou titre momentanément absent
            if self.lost_since is None:
                self.lost_since = now
            elif now - self.lost_since >= LOST_S:
                await self._suspend("Deezer ne donne plus de titre")
            return                                                   # jamais une « fin de piste »
        self.lost_since = None
        nxt = self.tracks[self.index + 1] if self.index + 1 < len(self.tracks) else None
        nxt_title = _norm(nxt["title"]) if nxt else ""

        # Titre « laissé derrière » : Windows peut rapporter encore l'ancien titre plusieurs secondes après le lancement
        if self.launch_seen != self.last_play_at:
            self.launch_seen = self.last_play_at
            self.left_title = self.last_media_title
            self.seen_expected = False
        self.last_media_title = cur
        is_expected_now = _same_title(cur, exp)
        if is_expected_now:
            self.seen_expected = True
        if (not self.seen_expected and not is_expected_now and _same_title(cur, self.left_title)
                and now - self.last_play_at < LEFT_TITLE_WINDOW_S):
            return

        if cur and exp:
            if is_expected_now:
                if self.last_recovery_at > 0:
                    logger.info("[File] titre attendu retrouvé, reprise réussie")
                    self.last_recovery_at = 0.0
            else:
                if nxt_title and _same_title(cur, nxt_title):         # Q-04 : Deezer est passé tout seul au morceau suivant
                    logger.info(f"[File] morceau suivant détecté en lecture : recalage de l'index sur {self.index + 1}")
                    self.index += 1
                    self.transition_triggered = False
                    self.last_play_at = now
                    self.last_recovery_at = 0.0
                    await self._publish()
                else:
                    if self.last_recovery_at > 0 and now - self.last_recovery_at < RECOVERY_WINDOW_S:
                        logger.info("[File] titre inattendu persistant après une reprise : file désactivée")
                        self.active = False
                        self.last_recovery_at = 0.0
                        await self._publish()
                        return
                    if not await self._alive():
                        await self._suspend("Deezer est fermé")
                        return
                    logger.info(f"[File] titre inattendu « {state.get('title')} » (attendu « {expected['title']} ») : tentative de reprise")
                    self.last_recovery_at = now
                    await self._next_locked(auto=True)
                    return

        if not self.transition_triggered:                              # Q-02 : fin de piste
            duration, position = state.get("duration") or 0, state.get("position") or 0
            finished = state.get("status") in ("stopped", "ended") or (duration > 0 and position >= duration - END_MARGIN_S)
            if finished:
                if not await self._alive():
                    await self._suspend("Deezer est fermé")
                    return
                self.transition_triggered = True
                logger.info(f"[File] fin de piste « {expected['title']} » : enchaînement automatique")
                await self._next_locked(auto=True)


deezer_queue = DeezerQueueService()
