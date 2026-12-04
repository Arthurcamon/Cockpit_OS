"""
Service Fanatec : boucle de lecture de la base et état diffusé à la page.

  • Lecture de la base toutes les POLL_PERIOD_S (500 ms), jamais plus vite.
  • Base absente ou débranchée : état « absente », nouvelle tentative
    d'ouverture toutes les REOPEN_PERIOD_S, reprise automatique sans redémarrer.
  • Identité vérifiée à la connexion (BaseType 0x06) ; sinon « lecture seule ».
  • Chargement d'un profil par l'app Fanatec = plusieurs réglages changent dans
    le même cycle : on relit alors liaisons et .pws et on ré-identifie le profil.
  • L'état n'est poussé aux pages que lorsqu'il change.

SOUS-ÉTAPE B : réglage en roulant. Commande « régler (réglage, valeur) » : un
appui = un pas = une écriture, en série (au plus une toutes les 250 ms, 5 en
file, les suivants ignorés). Chaque écriture est vérifiée par relecture (voir
hid_base.write_setting). Une relecture qui montre un changement inattendu pose
un VERROU : plus aucune écriture jusqu'à une réactivation manuelle depuis la
page, jamais de réparation automatique. Un chargement de profil par l'app
Fanatec abandonne les écritures encore en file.

SOUS-ÉTAPE C : « enregistrer » écrit dans le .pws les réglages de la base qui en
diffèrent (fanatec/profile_writer.py : sauvegarde, écriture atomique, relecture,
restauration en cas d'échec) ; « revenir au profil » ramène la base aux valeurs du
.pws, réglage par réglage, un pas à la fois, avec la même séquence que la sous-étape B.
"""

import asyncio
import datetime
import json
import os
import threading
import time
from pathlib import Path
from typing import Optional

from core.logger import get_logger
from fanatec import profile_writer
from fanatec import profiles as profiles_mod
from fanatec.hid_base import BASE_TYPE_DD1, BaseError, FanatecBase, WriteRefused
from fanatec.resolver import Resolution, resolve
from fanatec.settings import BY_KEY, SETTINGS, decode_report, public_table

logger = get_logger(__name__)

REVERT_KEY = '__revert__'      # tâche « revenir au profil » dans la file d'écriture
RAMP_KEY = '__ramp__'          # tâche « amener un réglage à une valeur, pas à pas » (D2b)
RAMP_KEYS = ('sen',)           # réglages qui l'acceptent : seulement la rotation (curseur de l'iPad)
RAMP_MAX_STEPS = 300           # garde-fou (toute la plage de SEN = 243 pas)
REVERT_MAX_STEPS = 400         # au-delà, « revenir au profil » est refusé
WRITE_QUEUE_MAX = 5            # appuis en attente ; les suivants sont ignorés
WRITE_MIN_GAP_S = 0.25         # au plus une écriture toutes les 250 ms
POLL_PERIOD_S = 0.5            # jamais plus vite
REOPEN_PERIOD_S = 2.0
LIBRARY_REFRESH_S = 10.0       # relecture périodique des .pws (nouveau profil posé par l'app)
TELEMETRY_MAX_AGE_S = 10.0     # au-delà, la voiture de la télémétrie n'est plus considérée comme actuelle
PROFILE_LOAD_MIN_CHANGES = 2   # réglages changés dans un même cycle = chargement de profil
APP_CHECK_PERIOD_S = 5.0       # la liste des processus n'est relue qu'à cette cadence
# Audit FAN-04 : l'application Fanatec ne doit pas parler à la base en même temps que nous. Le nom exact de son
# processus n'est pas connu (le spike cherchait « fana ») : liste de fragments de nom, modifiable sans toucher au code
# (FANATEC_APP_PROCESSES="fanalab,autre"). Par défaut : avertissement seulement ; FANATEC_BLOCK_WRITES_IF_APP=1
# refuse en plus toute écriture tant qu'elle tourne. Détection en lecture seule (psutil), rien n'est envoyé à la base.
APP_PROCESS_FRAGMENTS = tuple(f.strip().lower() for f in os.environ.get('FANATEC_APP_PROCESSES', 'fanalab').split(',') if f.strip())
BLOCK_WRITES_IF_APP = os.environ.get('FANATEC_BLOCK_WRITES_IF_APP', '').strip() == '1'
# Audit FAN-02 : méthodes d'identification qui reposent sur la télémétrie (non authentifiée, voir SEC-01 reporté).
TELEMETRY_METHODS = ('voiture', 'equipe')


def fanatec_app_running() -> str:
    """Nom du premier processus dont le nom contient un fragment de APP_PROCESS_FRAGMENTS, sinon ''."""
    if not APP_PROCESS_FRAGMENTS:
        return ''
    try:
        import psutil
        for p in psutil.process_iter(['name']):
            name = (p.info.get('name') or '').lower()
            if any(f in name for f in APP_PROCESS_FRAGMENTS):
                return p.info.get('name') or name
    except Exception:                                  # noqa: BLE001 — détection facultative : jamais bloquante
        return ''
    return ''


async def wait_min_gap(last_end: float) -> None:
    """Attend jusqu'à ce que WRITE_MIN_GAP_S se soit écoulé depuis `last_end`. Audit FAN-07 : sous Windows,
    asyncio.sleep peut revenir jusqu'à ≈ 15 ms trop tôt ; on revérifie donc l'horloge après chaque attente."""
    while True:
        remaining = WRITE_MIN_GAP_S - (time.monotonic() - last_end)
        if remaining <= 0:
            return
        await asyncio.sleep(remaining)


def car_from_telemetry(data: Optional[dict]) -> dict:
    """Identité de la voiture telle que la télémétrie la donne AUJOURD'HUI.

    • `vehicle_name` (niveau 1) : champ `vehicleName` de la trame — il n'existe
      pas encore ; il sera utilisé tel quel le jour où le plugin l'enverra.
      C'est le SEUL endroit à adapter si le champ porte un autre nom.
    • `team` / `number` (niveau 2) : ligne du joueur dans `standings`
      (`teamName`, `vehicleNumber`), déjà envoyés par le plugin.
    Une trame trop ancienne (jeu fermé) est ignorée.
    """
    if not data:
        return {}
    try:
        ts = datetime.datetime.fromisoformat(str(data.get('timestamp')))
        now = datetime.datetime.now(ts.tzinfo) if ts.tzinfo else datetime.datetime.now()
        if abs((now - ts).total_seconds()) > TELEMETRY_MAX_AGE_S:
            return {}
    except (TypeError, ValueError):
        return {}
    car = {}
    if data.get('vehicleName'):
        car['vehicle_name'] = str(data['vehicleName'])
    for entry in data.get('standings') or []:
        if entry and entry.get('isPlayer'):
            if entry.get('teamName'):
                car['team'] = str(entry['teamName'])
            if entry.get('vehicleNumber'):
                car['number'] = str(entry['vehicleNumber'])
            break
    return car


class FanatecService:
    def __init__(self, base: Optional[FanatecBase] = None, telemetry_source=None, app_probe=None):
        self.base = base or FanatecBase()
        self._app_probe = app_probe or fanatec_app_running   # -> nom du processus de l'app Fanatec, ou ''
        self._app_name = ''
        self._app_at = -APP_CHECK_PERIOD_S
        self._telemetry_source = telemetry_source      # fonction -> dernière trame (ou None)
        self._library = profiles_mod.Library()
        self._library_at = 0.0
        self._status = 'absent'                        # 'absent' | 'connected' | 'readonly'
        self._reason = ''
        self._next_open_at = 0.0
        self._report: Optional[bytes] = None
        self._values: Optional[dict] = None
        self._resolution = Resolution()
        self._manual_file: Optional[str] = None
        self._car: dict = {}
        self._event = ''                               # dernier événement notable (affiché sur la page)
        self._dirty_by_us = False                      # une écriture de Cockpit a déplacé la base depuis la dernière identification
        self._event_seq = 0                            # +1 à chaque événement notable (la page s'en sert)
        self._lost = 0                                 # modifications non enregistrées perdues au dernier chargement
        self._lock_reason = ''                         # verrou d'anomalie : non vide = écritures bloquées
        self._ramp: Optional[dict] = None              # changement pas à pas en attente ou en cours (D2b)
        self._ramp_cancel = ''                         # non vide = arrêt demandé (la raison)
        self._epoch = 0                                # +1 à chaque chargement de profil : les écritures en file d'avant sont abandonnées
        self._queue: Optional[asyncio.Queue] = None    # créée dans run()
        self._state: dict = self._build_state()
        self._listeners: set = set()
        self._needs_resolve = False
        self._car_now: dict = {}
        self._mutex = threading.Lock()              # un cycle, une écriture et un choix manuel ne se chevauchent pas

    # ── État publié ──────────────────────────────────────────────────────────
    def _build_state(self) -> dict:
        res, lib = self._resolution, self._library
        prof = res.profile
        diffs = []
        if prof and self._values:
            diffs = [k for k, v in self._values.items() if prof.values.get(k) is not None and prof.values[k] != v]
        car_label = self._car.get('vehicle_name') or ' #'.join(
            x for x in (self._car.get('team'), self._car.get('number')) if x) or None
        return {
            'type': 'fanatec.state',
            'base': {'status': self._status, 'name': 'Podium DD1', 'reason': self._reason},
            'writable': self._status == 'connected' and not self._lock_reason and not self._app_block_reason(),
            'app': {'running': bool(self._app_name), 'name': self._app_name, 'blocking': BLOCK_WRITES_IF_APP},
            'lock': {'active': bool(self._lock_reason), 'reason': self._lock_reason},
            'table': public_table(),
            'values': self._values,
            'profile': None if not prof else {
                'file': prof.file, 'name': prof.name, 'method': res.method, 'level': res.level,
                'source': 'telemetry' if res.method in TELEMETRY_METHODS else ('manual' if res.method == 'manuel' else 'base'),
                'sharedCount': lib.cars_using(prof.file), 'values': prof.values,
            },
            'candidates': [{'file': f, 'name': lib.profiles[f].name, 'sharedCount': lib.cars_using(f)}
                           for f in res.candidates if f in lib.profiles],
            'diffs': diffs,
            'car': {'name': car_label},
            'event': self._event,
            'eventSeq': self._event_seq,
            'lost': self._lost,
            'notes': lib.errors[:5],
        }

    @property
    def state(self) -> dict:
        return self._state

    def _app_block_reason(self) -> str:
        """Non vide = écritures refusées parce que l'application Fanatec tourne (option FANATEC_BLOCK_WRITES_IF_APP)."""
        if BLOCK_WRITES_IF_APP and self._app_name:
            return f"l'application Fanatec est ouverte ({self._app_name}) : fermez-la avant d'écrire"
        return ''

    def _needs_ack(self, ack) -> str:
        """Audit FAN-02 : un profil identifié d'après la télémétrie ne s'écrit / ne s'applique qu'avec l'accord
        explicite de la page, qui renvoie la méthode qu'elle a affichée. Vide = accord valable."""
        method = self._resolution.method
        if method in TELEMETRY_METHODS and ack != method:
            return "profil identifié d'après la télémétrie (non authentifiée) : confirmation requise"
        return ''

    # ── Cycle de lecture (dans un thread : les appels HID sont bloquants) ────
    def _reload_library(self) -> None:
        self._library = profiles_mod.load_library()
        self._library_at = time.monotonic()

    def _resolve(self) -> None:
        self._resolution = resolve(self._library, self._car, self._values, self._manual_file)

    def _refresh_profile_only(self) -> None:
        """Relecture périodique des fichiers : met à jour les valeurs du profil déjà
        identifié et la liste des candidats, SANS relancer l'identification par
        l'état de la base (valable seulement juste après un chargement)."""
        self._reload_library()
        cur = self._resolution.profile
        candidates = resolve(self._library, self._car, None, None).candidates
        fresh = None
        if cur:
            fresh = next((p for f, p in self._library.profiles.items() if f.lower() == cur.file.lower()), None)
        if fresh:
            self._resolution = Resolution(fresh, self._resolution.method, self._resolution.level, candidates)
        else:
            self._resolution = Resolution(None, '', 0, candidates)      # aucun profil, ou fichier disparu

    def _go_absent(self, reason: str) -> None:
        if self._status != 'absent':
            logger.info(f"Base Fanatec absente : {reason}")
        self.base.close()
        self._status, self._reason = 'absent', reason
        self._report = self._values = None
        self._next_open_at = time.monotonic() + REOPEN_PERIOD_S

    def _try_open(self) -> bool:
        if time.monotonic() < self._next_open_at:
            return False
        try:
            self.base.open()
            ident = self.base.identify()
        except BaseError as e:
            self._go_absent(str(e))
            return False
        if ident.get('base_type') == BASE_TYPE_DD1:
            self._status, self._reason = 'connected', ''
        else:
            self._status = 'readonly'
            self._reason = f"identité inattendue (BaseType {ident.get('base_type')!r}, attendu 0x06)"
        logger.info(f"Base Fanatec ouverte ({self._status}) {self._reason}")
        self._reload_library()
        self._manual_file = None
        self._event = ''
        self._needs_resolve = True
        return True

    def cycle(self) -> dict:
        """Un cycle : (ré)ouverture si besoin, lecture, détection, état."""
        with self._mutex:
            return self._cycle()

    def _cycle(self) -> dict:
        if time.monotonic() - self._app_at >= APP_CHECK_PERIOD_S:
            self._app_at = time.monotonic()
            name = self._app_probe() or ''
            if name != self._app_name:
                logger.info(f"Application Fanatec {'détectée (' + name + ')' if name else 'fermée'}")
            self._app_name = name
        self._car_now = car_from_telemetry(self._telemetry_source() if self._telemetry_source else None)
        if not self.base.is_open and not self._try_open():
            self._state = self._build_state()
            return self._state
        try:
            report = self.base.read_tuning()
        except BaseError as e:
            self._go_absent(str(e))
            self._state = self._build_state()
            return self._state

        values = decode_report(report)
        need = self._needs_resolve
        self._needs_resolve = False
        if self._values is not None:
            changed = [k for k in values if values[k] != self._values[k]]
            if len(changed) >= PROFILE_LOAD_MIN_CHANGES:
                # L'app Fanatec vient de charger un profil : on repart de zéro.
                logger.info(f"Chargement de profil détecté ({len(changed)} réglages changés)")
                self._lost = len((self._state or {}).get('diffs') or [])   # modifications non enregistrées d'avant CE chargement
                self._epoch += 1                       # les écritures encore en file sont abandonnées
                self._event_seq += 1
                self._reload_library()
                self._manual_file = None
                self._event = 'profile-loaded'
                need = True
        if self._car_now != self._car:
            self._car = self._car_now
            need = True
        self._report, self._values = report, values
        if need:
            self._dirty_by_us = False                  # nouvelle connexion ou chargement : l'état vient d'un profil, pas de nos réglages
            self._resolve()
        else:
            if time.monotonic() - self._library_at > LIBRARY_REFRESH_S:
                self._refresh_profile_only()
            if self._resolution.profile is None and not self._manual_file and not self._dirty_by_us:
                # Pas encore de profil (par ex. l'état de la base ne correspondait pas encore au démarrage, puis
                # l'app l'a corrigé réglage par réglage) : on retente l'identification par l'état à chaque cycle,
                # tant que NOS écritures n'ont pas déplacé la base (sinon un état modifié pourrait ressembler,
                # par hasard, à un autre profil). Même critère exigeant : un seul profil identique sur les 13 réglages.
                self._resolve()
        self._state = self._build_state()
        return self._state

    # ── Choix manuel (niveau 4) ──────────────────────────────────────────────
    def select_profile(self, file: Optional[str]) -> None:
        """Choix fait sur la page. Ne touche ni à la base ni à aucun fichier."""
        with self._mutex:
            self._manual_file = file or None
            self._reload_library()
            self._resolve()
            self._event = ''
            self._state = self._build_state()

    # ── Écriture (sous-étape B) ──────────────────────────────────────────────
    @staticmethod
    def _result(cid, key, status: str, message: str = '', **extra) -> dict:
        return {'type': 'fanatec.result', 'id': cid, 'key': key, 'status': status, 'message': message, **extra}

    def submit(self, key, value, cid=None) -> Optional[dict]:
        """Met un pas en file (appelé depuis la boucle asynchrone). Retourne None si accepté ;
        sinon un résultat immédiat (refusé, verrouillé, file pleine...)."""
        s = BY_KEY.get(key) if isinstance(key, str) else None
        if s is None:
            return self._result(cid, key, 'refused', "réglage inconnu")
        if self._ramp:
            return self._result(cid, key, 'busy', "changement de rotation en cours : attendre la fin ou l'arrêter")
        if self._lock_reason:
            return self._result(cid, key, 'locked', f"écritures bloquées : {self._lock_reason}")
        if self._status == 'absent':
            return self._result(cid, key, 'absent', "base Fanatec non détectée")
        if self._status != 'connected':
            return self._result(cid, key, 'readonly', "lecture seule : base non reconnue comme un Podium DD1")
        if self._app_block_reason():
            return self._result(cid, key, 'app-open', self._app_block_reason())
        if self._queue is None:
            return self._result(cid, key, 'refused', "service d'écriture non démarré")
        if self._queue.full():
            return self._result(cid, key, 'queue-full', "trop d'appuis en attente, ignoré")
        self._queue.put_nowait((cid, key, value, self._epoch))
        return None

    def unlock(self) -> None:
        """Réactivation manuelle des écritures, depuis la page. Jamais automatique."""
        with self._mutex:
            if self._lock_reason:
                logger.warning(f"Verrou d'écriture Fanatec levé à la main (raison : {self._lock_reason})")
            self._lock_reason = ''
            self._state = self._build_state()

    def _do_write(self, cid, key, value) -> dict:
        """Une écriture + vérification (dans un thread : les appels HID sont bloquants)."""
        s = BY_KEY[key]
        with self._mutex:
            if self._lock_reason:
                return self._result(cid, key, 'locked', f"écritures bloquées : {self._lock_reason}")
            if self._status != 'connected':
                return self._result(cid, key, 'absent', "base Fanatec non détectée")
            if self._app_block_reason():
                return self._result(cid, key, 'app-open', self._app_block_reason())
            try:
                out = self.base.write_setting(s, value)
                self._dirty_by_us = True               # une trame est partie : l'état n'est plus celui d'un chargement
            except WriteRefused as e:
                status = 'noop' if e.code == 'noop' else 'refused'
                return self._result(cid, key, status, str(e), code=e.code)
            except BaseError as e:
                self._go_absent(str(e))
                self._state = self._build_state()
                return self._result(cid, key, 'error', f"base injoignable : {e}")
            after = out['after']
            self._report, self._values = after, decode_report(after)
            status = out['status']
            if status == 'anomaly':
                self._lock_reason = (f"changement inattendu après l'écriture de {s.abbr} "
                                     f"(octets {out['diff']}) — vérifier la base avant de réactiver")
                logger.error(f"ANOMALIE Fanatec : {self._lock_reason} ; écritures bloquées")
                msg = self._lock_reason
            elif status == 'ignored':
                msg = f"{s.abbr} : valeur {value!r} ignorée par la base"
                logger.info(msg)
            else:
                msg = ''
                logger.info(f"Fanatec {s.abbr} -> {value!r} confirmé par relecture")
            self._state = self._build_state()
            return self._result(cid, key, status, msg, value=self._values.get(key))

    # ── Enregistrer dans le profil / revenir au profil (sous-étape C) ────────
    @staticmethod
    def _save_result(cid, status: str, message: str, **extra) -> dict:
        return {'type': 'fanatec.saveResult', 'id': cid, 'status': status, 'message': message, **extra}

    def save_profile(self, file, keys, cid=None, ack=None) -> dict:
        """Écrit dans le .pws les réglages de la base qui en diffèrent. `keys` = les écarts que la page
        a montrés à l'utilisateur : si l'état a changé depuis, on refuse (on relit tout, on ne devine pas)."""
        with self._mutex:
            if self._lock_reason:
                return self._save_result(cid, 'locked', f"écritures bloquées : {self._lock_reason}")
            if self._status != 'connected':
                return self._save_result(cid, 'absent', "base Fanatec non connectée")
            if self._app_block_reason():
                return self._save_result(cid, 'app-open', self._app_block_reason())
            prof = self._resolution.profile
            if not prof or not prof.path or not isinstance(file, str) or prof.file.lower() != file.lower():
                return self._save_result(cid, 'refused', "le profil actif n'est plus celui affiché")
            if self._needs_ack(ack):
                return self._save_result(cid, 'confirm', self._needs_ack(ack))
            if not isinstance(keys, list) or not keys or not all(isinstance(k, str) for k in keys):
                return self._save_result(cid, 'refused', "aucun écart à enregistrer")
            try:
                report = self.base.read_tuning()
            except BaseError as e:
                self._go_absent(str(e))
                self._state = self._build_state()
                return self._save_result(cid, 'error', f"base injoignable : {e}")
            values = decode_report(report)
            fresh = profiles_mod.read_profile(Path(prof.path))      # le fichier tel qu'il est MAINTENANT
            if fresh.error:
                return self._save_result(cid, 'error', f"profil illisible : {fresh.error}")
            diffs = [s.key for s in SETTINGS if fresh.values.get(s.key) is not None and fresh.values[s.key] != values[s.key]]
            if set(keys) != set(diffs):
                self._report, self._values = report, values
                self._state = self._build_state()
                return self._save_result(cid, 'changed', "les écarts ont changé depuis l'affichage : vérifie et recommence")
            changes, labels = {}, {}
            for k in diffs:
                s = BY_KEY[k]
                v = s.to_pws(values[k])
                if v is None:
                    return self._save_result(cid, 'refused', f"{s.abbr} : valeur {values[k]!r} non enregistrable")
                changes[s.pws_key] = v
                labels[s.pws_key] = (s.abbr, fresh.values[k], values[k])
            try:
                out = profile_writer.save_profile(prof.path, changes, labels, prof.name)
            except profile_writer.SaveError as e:
                logger.error(f"Enregistrement dans {prof.file} refusé/échoué : {e}")
                return self._save_result(cid, 'error', str(e))
            self._report, self._values = report, values
            self._reload_library()
            self._refresh_profile_only()
            self._state = self._build_state()
            shown = [{'key': k, 'old': fresh.values[k], 'new': values[k]} for k in diffs]
            return self._save_result(cid, 'ok', f"{len(diffs)} réglage(s) enregistré(s) dans {prof.name}",
                                     changes=shown, backup=out['backup'], file=prof.file)

    def submit_revert(self, file, cid=None, ack=None) -> Optional[dict]:
        """« Revenir au profil » : mis dans la même file d'écriture (une seule tâche)."""
        prof = self._resolution.profile
        if self._ramp:
            return self._save_result(cid, 'busy', "changement de rotation en cours : attendre la fin ou l'arrêter", kind='revert')
        if self._lock_reason:
            return self._save_result(cid, 'locked', f"écritures bloquées : {self._lock_reason}", kind='revert')
        if self._status != 'connected':
            return self._save_result(cid, 'absent', "base Fanatec non connectée", kind='revert')
        if self._app_block_reason():
            return self._save_result(cid, 'app-open', self._app_block_reason(), kind='revert')
        if not prof or not isinstance(file, str) or prof.file.lower() != file.lower():
            return self._save_result(cid, 'refused', "le profil actif n'est plus celui affiché", kind='revert')
        if self._needs_ack(ack):
            return self._save_result(cid, 'confirm', self._needs_ack(ack), kind='revert')
        if self._queue is None or self._queue.full():
            return self._save_result(cid, 'queue-full', "trop d'opérations en attente", kind='revert')
        self._queue.put_nowait((cid, REVERT_KEY, prof.file, self._epoch))
        return None

    def _plan_revert(self, file) -> dict:
        """Pas à écrire pour ramener la base aux valeurs du profil : un pas d'écart à la fois,
        réglage par réglage. SEN vers AUTO n'est pas écrit (AUTO n'est jamais écrit)."""
        with self._mutex:
            prof = self._resolution.profile
            if not prof or prof.file.lower() != str(file).lower():
                return {'error': "le profil actif n'est plus celui affiché"}
            try:
                values = decode_report(self.base.read_tuning())
            except BaseError as e:
                self._go_absent(str(e))
                self._state = self._build_state()
                return {'error': f"base injoignable : {e}"}
            steps, skipped = [], []
            for s in SETTINGS:
                target, cur = prof.values.get(s.key), values[s.key]
                if target is None or target == cur:
                    continue
                if s.kind == 'toggle':
                    steps.append((s.key, target))
                    continue
                if not s.writable_range_ok(target) or s.to_byte(target) is None:
                    skipped.append(f"{s.abbr} : {'AUTO' if s.key == 'sen' and target > s.maximum else target} "
                                   "ne s'écrit pas depuis ici, à régler dans l'app Fanatec")
                    continue
                n = cur
                while n != target:
                    nxt = n + s.step if target > n else n - s.step
                    if (target > n and nxt > target) or (target < n and nxt < target):
                        nxt = target
                    steps.append((s.key, nxt))
                    n = nxt
            if len(steps) > REVERT_MAX_STEPS:
                return {'error': f"trop de pas à écrire ({len(steps)} > {REVERT_MAX_STEPS}) : à faire dans l'app Fanatec"}
            return {'steps': steps, 'skipped': skipped, 'profile': prof.name}

    async def _run_revert(self, cid, file, epoch, last_end: float) -> float:
        plan = await asyncio.to_thread(self._plan_revert, file)
        if 'error' in plan:
            await self.broadcast_json(self._save_result(cid, 'error', plan['error'], kind='revert'))
            return time.monotonic()
        steps, total, done = plan['steps'], len(plan['steps']), 0
        status, message = 'ok', ''
        for key, value in steps:
            if epoch != self._epoch:
                status, message = 'dropped', "profil rechargé par l'app Fanatec : opération abandonnée"
                break
            if self._lock_reason:
                status, message = 'locked', f"écritures bloquées : {self._lock_reason}"
                break
            await wait_min_gap(last_end)
            res = await asyncio.to_thread(self._do_write, None, key, value)
            last_end = time.monotonic()
            await self.broadcast_json(res)
            await self.broadcast()
            if res['status'] != 'ok':
                status, message = 'stopped', f"arrêt après {done}/{total} pas : {res['message'] or res['status']}"
                break
            done += 1
        if status == 'ok':
            message = (f"base ramenée au profil {plan['profile']} ({done} pas)" if total else
                       f"base déjà identique au profil {plan['profile']}")
        await self.broadcast_json(self._save_result(cid, status, message, kind='revert', done=done, total=total,
                                                    skipped=plan['skipped']))
        return last_end

    # ── Changement pas à pas vers une valeur (D2b : curseur de rotation) ─────
    # La protection « un seul pas à la fois » de hid_base.write_setting reste entière : on l'appelle une fois par pas, avec
    # la même cadence que les autres écritures. Arrêt : à la demande, si l'écran demandeur s'en va, si un pas n'est pas
    # confirmé, si les écritures sont bloquées, si l'app recharge un profil ou si la valeur change autrement (au volant).
    @staticmethod
    def _ramp_result(cid, status: str, message: str, **extra) -> dict:
        return {'type': 'fanatec.rampResult', 'id': cid, 'status': status, 'message': message, **extra}

    def ramp_message(self) -> dict:
        r = self._ramp
        if not r:
            return {'type': 'fanatec.ramp', 'active': False}
        return {'type': 'fanatec.ramp', 'active': True, **{k: r[k] for k in ('key', 'from', 'target', 'value', 'done', 'total')}}

    def submit_ramp(self, key, target, cid=None, owner=None) -> Optional[dict]:
        """Met le changement en file. Retourne None si accepté, sinon un refus immédiat."""
        s = BY_KEY.get(key) if isinstance(key, str) else None
        if s is None or key not in RAMP_KEYS:
            return self._ramp_result(cid, 'refused', "ce réglage ne se change pas de cette façon")
        if self._lock_reason:
            return self._ramp_result(cid, 'locked', f"écritures bloquées : {self._lock_reason}")
        if self._status != 'connected':
            return self._ramp_result(cid, 'absent', "base Fanatec non connectée")
        if self._app_block_reason():
            return self._ramp_result(cid, 'app-open', self._app_block_reason())
        if self._ramp or self._queue is None or self._queue.qsize():
            return self._ramp_result(cid, 'busy', "une autre opération est en cours")
        if not s.writable_range_ok(target) or (s.maximum - target) % s.step:
            return self._ramp_result(cid, 'refused', f"{s.abbr} : valeur {target!r} impossible "
                                                     f"({s.minimum}..{s.maximum}, par pas de {s.step})")
        current = (self._values or {}).get(key)
        if not isinstance(current, int):
            return self._ramp_result(cid, 'refused', f"{s.abbr} : valeur actuelle inconnue")
        if current == target:
            return self._ramp_result(cid, 'noop', f"{s.abbr} vaut déjà {target}")
        # depuis AUTO (au-dessus du maximum), le premier pas rejoint le maximum
        total = (1 + (s.maximum - target) // s.step) if current > s.maximum else -(-abs(current - target) // s.step)
        if total > RAMP_MAX_STEPS:
            return self._ramp_result(cid, 'refused', f"trop de pas ({total})")
        self._ramp_cancel = ''
        self._ramp = {'key': key, 'from': current, 'target': target, 'value': current, 'done': 0, 'total': total, 'owner': owner}
        self._queue.put_nowait((cid, RAMP_KEY, None, self._epoch))
        return None

    def cancel_ramp(self, reason: str = "arrêté à la demande") -> bool:
        if not self._ramp:
            return False
        self._ramp_cancel = self._ramp_cancel or reason
        return True

    async def _run_ramp(self, cid, epoch, last_end: float) -> float:
        r = self._ramp
        if not r:
            return last_end
        key, target = r['key'], r['target']
        s = BY_KEY[key]
        status, message, expected = 'ok', '', None

        def stop_reason():
            if self._ramp_cancel:
                return 'cancelled', self._ramp_cancel
            if epoch != self._epoch:
                return 'dropped', "profil rechargé par l'app Fanatec"
            if self._lock_reason:
                return 'locked', f"écritures bloquées : {self._lock_reason}"
            if self._status != 'connected' or not isinstance((self._values or {}).get(key), int):
                return 'stopped', "base Fanatec non connectée"
            if expected is not None and self._values[key] != expected:
                return 'stopped', "la valeur a changé en dehors de cette opération"
            return None

        try:
            await self.broadcast_json(self.ramp_message())
            while True:
                halt = stop_reason()
                if halt:
                    status, message = halt
                    break
                current = self._values[key]
                if current == target:
                    break
                if r['done'] >= RAMP_MAX_STEPS:
                    status, message = 'stopped', "trop de pas"
                    break
                if current > s.maximum:
                    nxt = s.maximum
                else:
                    nxt = min(current + s.step, target) if target > current else max(current - s.step, target)
                await wait_min_gap(last_end)
                halt = stop_reason()                       # « Arrêter » pendant l'attente : le pas suivant ne part pas
                if halt:
                    status, message = halt
                    break
                res = await asyncio.to_thread(self._do_write, None, key, nxt)
                last_end = time.monotonic()
                if res['status'] != 'ok':
                    status, message = 'stopped', res.get('message') or res['status']
                    await self.broadcast_json(res)
                    await self.broadcast()
                    break
                expected = nxt
                r['value'], r['done'] = nxt, r['done'] + 1
                await self.broadcast()
                await self.broadcast_json(self.ramp_message())
        except Exception:
            status, message = 'error', "erreur interne"
            logger.exception("Changement pas à pas en erreur")
        finally:
            value = (self._values or {}).get(key)
            done, total = r['done'], r['total']
            self._ramp, self._ramp_cancel = None, ''
        if status == 'ok':
            text = f"{s.abbr} réglé sur {target} ({done} pas)"
        else:
            text = f"{s.abbr} : arrêt à {value} après {done}/{total} pas — {message}"
        logger.info(f"Fanatec pas à pas : {text}")
        await self.broadcast_json(self.ramp_message())
        await self.broadcast_json(self._ramp_result(cid, status, text, key=key, value=value, target=target, done=done, total=total))
        return last_end

    async def _writer(self) -> None:
        """Écritures en série : une à la fois, au plus une toutes les WRITE_MIN_GAP_S."""
        last_end = 0.0
        while True:
            cid, key, value, epoch = await self._queue.get()
            try:
                if key == REVERT_KEY:
                    last_end = await self._run_revert(cid, value, epoch, last_end)
                    await self.broadcast()
                    continue
                if key == RAMP_KEY:
                    last_end = await self._run_ramp(cid, epoch, last_end)
                    await self.broadcast()
                    continue
                if epoch != self._epoch:
                    res = self._result(cid, key, 'dropped', "profil rechargé par l'app Fanatec : modification abandonnée")
                elif self._lock_reason:
                    res = self._result(cid, key, 'locked', f"écritures bloquées : {self._lock_reason}")
                else:
                    await wait_min_gap(last_end)
                    res = await asyncio.to_thread(self._do_write, cid, key, value)
                last_end = time.monotonic()
                await self.broadcast_json(res)
                await self.broadcast()
            except asyncio.CancelledError:
                raise
            except Exception:
                logger.exception("Écriture Fanatec en erreur")
                await self.broadcast_json(self._result(cid, key, 'error', "erreur interne"))

    # ── Boucle asynchrone + diffusion ────────────────────────────────────────
    def add_listener(self, ws) -> None:
        self._listeners.add(ws)

    def remove_listener(self, ws) -> None:
        self._listeners.discard(ws)
        if self._ramp and ws is not None and self._ramp.get('owner') is ws:      # plus de bouton « Arrêter » sous la main
            self.cancel_ramp("l'écran qui l'a demandé a quitté l'onglet Fanatec")

    async def broadcast_json(self, obj: dict) -> None:
        text = json.dumps(obj)
        for ws in list(self._listeners):
            try:
                await ws.send_text(text)
            except Exception:
                self._listeners.discard(ws)

    async def broadcast(self) -> None:
        await self.broadcast_json(self._state)

    async def run(self) -> None:
        """Tâche de fond du serveur."""
        self._queue = asyncio.Queue(maxsize=WRITE_QUEUE_MAX)
        writer = asyncio.create_task(self._writer())
        try:
            await self._read_loop()
        finally:
            writer.cancel()

    async def _read_loop(self) -> None:
        last = None
        while True:
            started = time.monotonic()
            try:
                state = await asyncio.to_thread(self.cycle)
                snapshot = json.dumps(state, sort_keys=True)
                if snapshot != last:
                    last = snapshot
                    await self.broadcast()
            except asyncio.CancelledError:
                self.base.close()
                raise
            except Exception:
                logger.exception("Cycle Fanatec en erreur")
            await asyncio.sleep(max(0.0, POLL_PERIOD_S - (time.monotonic() - started)))


def _latest_telemetry():
    from core.telemetry import telemetry_manager
    return telemetry_manager.latest_telemetry


fanatec_service = FanatecService(telemetry_source=_latest_telemetry)
