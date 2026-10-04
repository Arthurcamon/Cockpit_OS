"""Faux Podium DD1 partagé par les tests Fanatec (sous-étapes B et C) — aucun matériel.

Le faux firmware reçoit les trames WRITE, les applique comme le vrai (visibles à la
relecture, sans accusé) et peut reproduire les cas rencontrés sur le matériel :
valeur ignorée (FEI à 91), effet visible avec du retard, changement inattendu.
"""
import json
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from fanatec.settings import BY_KEY, SETTINGS   # noqa: E402


def hx(s):
    return bytes.fromhex(s.replace(" ", "")).ljust(64, b"\x00")


IDENT = hx("FF 08 06 00 01 09 03 01 01 00 02 87 03 00 01 01 00 01 00 07 00 00 00 00 0C 03 06")


def make_report(**by_key):
    """Rapport FF 03 avec des valeurs 'à mi-course' (octets bruts), surchargeables par clé."""
    r = bytearray(hx("FF 03 02"))
    mid = dict(sen=0, ffb=60, ffs=1, ndp=35, nfr=10, nin=10, **{"for": 5}, spr=5, dpr=5, fei=80, int=3, brf=63, bli=50)
    mid.update(by_key)
    for s in SETTINGS:
        r[s.read_byte] = mid[s.key]
    r[16], r[18], r[19] = 0x55, 0x00, 0x01                  # octets non gérés : jamais écrits
    return bytes(r)


def report_from_display(values: dict) -> bytes:
    """Rapport dont les réglages valent ces valeurs AFFICHÉES (ex. {'ffb': 62, 'ffs': 'Linear'})."""
    return make_report(**{k: BY_KEY[k].to_byte(v) for k, v in values.items()})


class World:
    """État du faux firmware + journal de tout ce qui est envoyé."""

    def __init__(self, report):
        self.report, self.ident = bytearray(report), IDENT
        self.plugged = True
        self.written = []                                    # toutes les trames reçues
        self.tuning_writes = []                              # (instant, trame) des FF 03 00
        self.ignore_fei_not_x10 = True                       # constaté sur le matériel : FEI 91 ignoré, 100 accepté
        self.anomaly = False                                 # une écriture change aussi un autre octet
        self.delay_reads = 0                                 # nombre de relectures qui montrent encore l'ancien état
        self._stale = 0
        self.old_report = bytes(report)

    # faux module hid
    def enumerate(self, vid, pid):
        return [{"path": b"\\\\?\\HID#VID_0EB7&PID_0006&Col03#x", "product_id": 6, "product_string": "DD1"}] if self.plugged else []

    def device(self):
        return Dev(self)


class Dev:
    def __init__(self, w):
        self.w, self.queue = w, []

    def open_path(self, path):
        pass

    def close(self):
        pass

    def write(self, frame):
        w, frame = self.w, bytes(frame)
        if not w.plugged:
            raise OSError("device disconnected")
        w.written.append(frame)
        if frame[:4] == bytes([0xFF, 0x03, 0x02, 0x00]):
            if w._stale > 0:
                w._stale -= 1
                self.queue.append(w.old_report)
            else:
                self.queue.append(bytes(w.report))
        elif frame[:3] == bytes([0xFF, 0x08, 0x02]):
            self.queue.append(w.ident)
        elif frame[:3] == bytes([0xFF, 0x03, 0x00]):         # WRITE : appliqué par le « firmware »
            w.tuning_writes.append((time.monotonic(), frame))
            w.old_report = bytes(w.report)
            for k in range(4, 64):
                new = frame[k]
                if k - 1 == BY_KEY["fei"].read_byte and w.ignore_fei_not_x10 and new % 10:
                    continue                                 # valeur ignorée sans erreur
                w.report[k - 1] = new
            if w.anomaly:
                w.report[40] ^= 0x01                         # autre chose change : anomalie
            w._stale = w.delay_reads
        return len(frame)

    def read(self, n, timeout_ms=0):
        assert timeout_ms > 0, "read(n, 0) est bloquant avec hidapi : interdit"
        if not self.w.plugged:
            raise OSError("device disconnected")
        return list(self.queue.pop(0)) if self.queue else []


class FakeWS:
    def __init__(self):
        self.msgs = []

    async def send_text(self, text):
        self.msgs.append(json.loads(text))

    def results(self):
        return [m for m in self.msgs if m.get("type") == "fanatec.result"]

    def saves(self):
        return [m for m in self.msgs if m.get("type") == "fanatec.saveResult"]
