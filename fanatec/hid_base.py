"""
Accès HID au Podium DD1 — SEUL propriétaire du périphérique dans le serveur.

Logique reprise du spike validé sur le matériel (fanatec_spike/fanatec_spike.py
et fanatec_write_spike.py::fresh_read), sans la réinventer :
  • collection col03 (rapports de 64 octets, report ID 0xFF) repérée par son
    chemin, comme le spike ;
  • file de lecture VIDÉE avant chaque requête (sinon on lit des rapports
    périmés) ; avec hidapi `read(n, 0)` est BLOQUANT, on vide avec 1 ms ;
  • requête de lecture `FF 03 02 00`, réponse = premier rapport `FF 03` ;
  • identité : `FF 08 01 FF`, `FF 08 02`, lecture `FF 08`, puis `FF 08 01 00`.

DEUX SEULS appels à `dev.write` dans tout le serveur :
  • `_send()` refuse toute trame qui n'est pas l'une des 4 trames de
    lecture/identité ci-dessous (liste blanche du spike) ;
  • `_write_tuning()` n'est appelé que par `write_setting()`, APRÈS
    `validate_write_frame()` : préfixe FF 03 00, octet 3 = octet 2 de la lecture,
    tous les octets identiques à la lecture sauf celui du réglage visé, valeur
    dans la plage, un seul pas d'écart avec la valeur actuelle.
Jamais envoyés : FF 03 01 (SELECT SETUP), FF 03 03 (SAVE), FF 03 04 (RESET),
FF 03 06 (TOGGLE), ni aucune trame col01, LED, ITM ou affichage.

Tous les accès sont sérialisés par un verrou : une lecture périodique et une
écriture ne peuvent pas s'entremêler.
"""

import threading
import time

from core.logger import get_logger

logger = get_logger(__name__)

try:
    import hid as _hid
except ImportError:                      # pip install hidapi
    _hid = None

VENDOR_ID = 0x0EB7
PRODUCT_ID_DD1 = 0x0006
BASE_TYPE_DD1 = 0x06
REPORT_LEN = 64
READ_TIMEOUT_S = 2.0
DRAIN_MAX = 200

FRAME_SYS_ENABLE = bytes([0xFF, 0x08, 0x01, 0xFF])
FRAME_SYS_REQUEST = bytes([0xFF, 0x08, 0x02])
FRAME_SYS_DISABLE = bytes([0xFF, 0x08, 0x01, 0x00])
FRAME_TUNING_READ = bytes([0xFF, 0x03, 0x02, 0x00])
ALLOWED_FRAMES = (FRAME_SYS_ENABLE, FRAME_SYS_REQUEST, FRAME_SYS_DISABLE, FRAME_TUNING_READ)

PREFIX_TUNING = bytes([0xFF, 0x03])
PREFIX_SYSTEM = bytes([0xFF, 0x08])
PREFIX_WRITE = bytes([0xFF, 0x03, 0x00])        # WRITE : FF 03 00 <octet 2 de la lecture> <lecture[3..62]>
FORBIDDEN_PREFIXES = (bytes([0xFF, 0x03, 0x01]),   # SELECT SETUP
                      bytes([0xFF, 0x03, 0x03]),   # SAVE
                      bytes([0xFF, 0x03, 0x04]),   # RESET
                      bytes([0xFF, 0x03, 0x06]))   # TOGGLE

VERIFY_READS = 3                 # relectures après une écriture
VERIFY_PERIOD_S = 0.3            # ... espacées de 300 ms (≈ 1 s au plus)


class BaseError(Exception):
    """Base absente, débranchée, ou réponse inattendue : le service repasse en « absente »."""


class WriteRefused(Exception):
    """Écriture refusée AVANT tout envoi à la base (valeur hors plage, pas trop grand, trame invalide...)."""

    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code = code


def validate_write_frame(frame: bytes, baseline: bytes, setting, target_byte: int) -> None:
    """Validation d'une trame WRITE avant envoi. Lève WriteRefused au moindre écart."""
    frame, baseline = bytes(frame), bytes(baseline)
    if len(frame) != REPORT_LEN or len(baseline) != REPORT_LEN or baseline[:2] != PREFIX_TUNING:
        raise WriteRefused('invalid-frame', "trame ou lecture de référence invalide")
    if any(frame.startswith(p) for p in FORBIDDEN_PREFIXES):
        raise WriteRefused('forbidden', "préfixe interdit (SELECT SETUP / SAVE / RESET / TOGGLE)")
    if frame[:3] != PREFIX_WRITE:
        raise WriteRefused('invalid-frame', f"préfixe {frame[:3].hex(' ')} refusé (seul FF 03 00 est autorisé)")
    if frame[3] != baseline[2]:
        raise WriteRefused('invalid-frame', "octet 3 différent de l'octet 2 de la lecture")
    for k in range(4, REPORT_LEN):
        if k == setting.write_byte:
            if frame[k] != target_byte:
                raise WriteRefused('invalid-frame', f"octet {k} : {frame[k]} au lieu de {target_byte}")
        elif frame[k] != baseline[k - 1]:
            raise WriteRefused('invalid-frame', f"octet {k} modifié hors du réglage visé")


def build_write_frame(baseline: bytes, setting, target_byte: int) -> bytes:
    f = bytearray(REPORT_LEN)
    f[0:3] = PREFIX_WRITE
    f[3] = baseline[2]
    f[4:REPORT_LEN] = baseline[3:REPORT_LEN - 1]        # l'octet 63 de la lecture n'est pas recopié
    f[setting.write_byte] = target_byte
    return bytes(f)


def _text(v):
    return v.decode(errors='replace') if isinstance(v, bytes) else (v or '')


class FanatecBase:
    def __init__(self, hid_module=None):
        self._hid = hid_module if hid_module is not None else _hid   # injectable pour les tests
        self._dev = None
        self._lock = threading.Lock()
        self.info = {}

    @property
    def available(self) -> bool:
        return self._hid is not None

    @property
    def is_open(self) -> bool:
        return self._dev is not None

    # ── Ouverture / fermeture ────────────────────────────────────────────────
    def open(self) -> dict:
        """Ouvre la collection col03 du DD1. Lève BaseError si elle est absente."""
        with self._lock:
            self._close_locked()
            if self._hid is None:
                raise BaseError("module `hid` introuvable (pip install hidapi)")
            try:
                devs = list(self._hid.enumerate(VENDOR_ID, 0))
            except Exception as e:
                raise BaseError(f"énumération HID impossible : {e!r}")
            cands = [d for d in devs
                     if 'col03' in _text(d.get('path')).lower() and d.get('product_id') == PRODUCT_ID_DD1]
            if not cands:
                raise BaseError("aucune collection col03 du Podium DD1 (VID 0EB7, PID 0006)")
            d = cands[0]
            dev = self._hid.device()
            try:
                dev.open_path(d['path'])
            except Exception as e:
                raise BaseError(f"ouverture de col03 impossible : {e!r}")
            self._dev = dev
            self.info = {'pid': d.get('product_id'), 'product': _text(d.get('product_string'))}
            return self.info

    def close(self) -> None:
        with self._lock:
            self._close_locked()

    def _close_locked(self) -> None:
        if self._dev is not None:
            try:
                self._dev.close()
            except Exception:
                pass
            self._dev = None

    # ── Unique point d'envoi ─────────────────────────────────────────────────
    def _send(self, payload: bytes) -> None:
        frame = bytes(payload).ljust(REPORT_LEN, b'\x00')
        if not any(frame[:len(a)] == a and not any(frame[len(a):]) for a in ALLOWED_FRAMES):
            raise BaseError("trame REFUSÉE (hors liste blanche lecture/identité) : "
                            + ' '.join(f'{b:02X}' for b in frame[:8]))
        try:
            n = self._dev.write(frame)
        except Exception as e:
            raise BaseError(f"envoi impossible : {e!r}")
        if n != REPORT_LEN:
            raise BaseError(f"envoi : write() a renvoyé {n} (attendu {REPORT_LEN})")

    def _drain(self) -> None:
        for _ in range(DRAIN_MAX):
            try:
                stale = self._dev.read(REPORT_LEN, 1)    # 1 ms : un timeout de 0 serait bloquant
            except Exception as e:
                raise BaseError(f"lecture impossible : {e!r}")
            if not stale:
                return

    def _read_until(self, prefix: bytes) -> bytes:
        deadline = time.monotonic() + READ_TIMEOUT_S
        while time.monotonic() < deadline:
            left_ms = max(1, int(min(0.25, deadline - time.monotonic()) * 1000))
            try:
                data = self._dev.read(REPORT_LEN, left_ms)
            except Exception as e:
                raise BaseError(f"lecture impossible : {e!r}")
            if data and bytes(data[:len(prefix)]) == prefix:
                data = bytes(data)
                if len(data) != REPORT_LEN:
                    raise BaseError(f"rapport de {len(data)} octets (attendu {REPORT_LEN})")
                return data
        raise BaseError("aucune réponse de la base dans le délai")

    def _write_tuning(self, frame: bytes) -> None:
        """Second et dernier appel à `dev.write` : uniquement depuis `write_setting`, trame déjà validée."""
        try:
            n = self._dev.write(bytes(frame))
        except Exception as e:
            raise BaseError(f"écriture impossible : {e!r}")
        if n != REPORT_LEN:
            raise BaseError(f"écriture : write() a renvoyé {n} (attendu {REPORT_LEN})")

    def _read_fresh_locked(self) -> bytes:
        self._drain()
        self._send(FRAME_TUNING_READ)
        return self._read_until(PREFIX_TUNING)

    # ── Opérations publiques (sérialisées) ───────────────────────────────────
    def write_setting(self, setting, new_display) -> dict:
        """Un pas d'un réglage. Séquence : lecture fraîche, trame construite depuis cette lecture,
        validation, écriture, relecture (jusqu'à VERIFY_READS fois, ≈ 1 s), verdict :
          'ok'       seul l'octet visé a changé et vaut la cible ;
          'ignored'  la base n'a rien changé (valeur ignorée par le firmware) ;
          'anomaly'  autre chose a changé : à traiter par un verrou, jamais de réparation.
        Lève WriteRefused (rien envoyé) ou BaseError (base absente/débranchée)."""
        with self._lock:
            if self._dev is None:
                raise BaseError("base non ouverte")
            baseline = self._read_fresh_locked()
            cur = setting.from_byte(baseline[setting.read_byte])
            target = setting.to_byte(new_display)
            if target is None or not setting.writable_range_ok(new_display):
                raise WriteRefused('range', f"{setting.abbr} : valeur {new_display!r} hors plage "
                                            f"({setting.minimum}..{setting.maximum})")
            if target == baseline[setting.read_byte]:
                raise WriteRefused('noop', f"{setting.abbr} vaut déjà {new_display!r}")
            if setting.kind != 'toggle' and abs(new_display - cur) > setting.step:
                raise WriteRefused('step', f"{setting.abbr} : un seul pas à la fois ({cur} -> {new_display})")
            frame = build_write_frame(baseline, setting, target)
            validate_write_frame(frame, baseline, setting, target)
            self._write_tuning(frame)

            expected = bytearray(baseline)
            expected[setting.read_byte] = target
            expected = bytes(expected)
            last = baseline
            for _ in range(VERIFY_READS):
                time.sleep(VERIFY_PERIOD_S)
                last = self._read_fresh_locked()
                if last == expected:
                    return {'status': 'ok', 'before': baseline, 'after': last, 'frame': frame}
                if last != baseline:
                    diff = [i for i in range(REPORT_LEN) if last[i] != baseline[i]]
                    return {'status': 'anomaly', 'before': baseline, 'after': last, 'frame': frame, 'diff': diff}
            return {'status': 'ignored', 'before': baseline, 'after': last, 'frame': frame}

    def read_tuning(self) -> bytes:
        """Lecture fraîche des réglages : 64 octets commençant par FF 03."""
        with self._lock:
            if self._dev is None:
                raise BaseError("base non ouverte")
            self._drain()
            self._send(FRAME_TUNING_READ)
            return self._read_until(PREFIX_TUNING)

    def identify(self) -> dict:
        """Rapport d'identité. `base_type` vaut None si le rapport n'est pas fiable."""
        with self._lock:
            if self._dev is None:
                raise BaseError("base non ouverte")
            self._drain()
            enabled = False
            try:
                self._send(FRAME_SYS_ENABLE)
                enabled = True
                self._send(FRAME_SYS_REQUEST)
                rep = self._read_until(PREFIX_SYSTEM)
            finally:
                if enabled:                       # rend la base comme on l'a trouvée
                    try:
                        self._send(FRAME_SYS_DISABLE)
                    except BaseError:
                        pass
            return {'base_type': rep[2] if rep[3] == 0 else None, 'wheel_code': rep[0x18], 'module': rep[0x1F]}
