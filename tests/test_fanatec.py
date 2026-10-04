"""Serveur Fanatec, sous-étape A (lecture seule) — tests SANS matériel.

La base est remplacée par un faux module `hid` qui rejoue de VRAIS rapports,
copiés des journaux du spike (fanatec_spike/logs/, Podium DD1 du 01/10). Les
profils .pws et les liaisons sont des fichiers d'essai créés dans un dossier
temporaire, au format décrit dans le cadrage (UTF-8 avec BOM, CRLF, JSON
compact dans <TuningMenuProfile><JSON>).

Lancer :  python tests/test_fanatec.py
"""
import json
import os
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

TMP = Path(tempfile.mkdtemp(prefix="fanatec_test_"))
(TMP / "settings").mkdir()
(TMP / "xml").mkdir()
os.environ["FANATEC_DIR"] = str(TMP)

from fanatec import hid_base, service as service_mod            # noqa: E402
from fanatec.hid_base import BaseError, FanatecBase             # noqa: E402
from fanatec.profiles import load_library                       # noqa: E402
from fanatec.resolver import vehicle_tag                        # noqa: E402
from fanatec.service import FanatecService                      # noqa: E402
from fanatec.settings import SETTINGS, decode_report            # noqa: E402

service_mod.REOPEN_PERIOD_S = 0.0        # pas d'attente entre deux tentatives pendant les tests

failures = []


def check(cond, label):
    print(("  OK   " if cond else "  ÉCHEC ") + label)
    if not cond:
        failures.append(label)


def hx(s):
    return bytes.fromhex(s.replace(" ", "")).ljust(64, b"\x00")


# Rapports réels (fanatec_spike/logs/spike_2026-10-01_225715_read.txt et spike_*_identify.txt)
REAL_READ = hx("FF 03 02 7E 3C 00 65 01 00 00 0A 00 0A 23 00 3F 46 50 00 01 03 00")
REAL_IDENT = hx("FF 08 06 00 01 09 03 01 01 00 02 87 03 00 01 01 00 01 00 07 00 00 00 00 0C 03 06")


class FakeDevice:
    def __init__(self, world):
        self.w = world
        self.queue = [hx("FF 03 02 00 00"), hx("FF 01 02 03")]     # rapports périmés déjà en file

    def open_path(self, path):
        if not self.w.plugged:
            raise OSError("open failed")

    def close(self):
        self.w.closed += 1

    def write(self, frame):
        if not self.w.plugged:
            raise OSError("device disconnected")
        frame = bytes(frame)
        self.w.written.append(frame)
        if frame[:4] == bytes([0xFF, 0x03, 0x02, 0x00]):
            self.queue.append(self.w.report)
        elif frame[:3] == bytes([0xFF, 0x08, 0x02]):
            self.queue.append(self.w.ident)
        return len(frame)

    def read(self, n, timeout_ms=0):
        if not self.w.plugged:
            raise OSError("device disconnected")
        assert timeout_ms > 0, "read(n, 0) est bloquant avec hidapi : interdit"
        return list(self.queue.pop(0)) if self.queue else []


class FakeHid:
    """Faux module `hid` : une base DD1 qu'on peut débrancher."""

    def __init__(self):
        self.plugged, self.report, self.ident = True, REAL_READ, REAL_IDENT
        self.written, self.closed = [], 0

    def enumerate(self, vid, pid):
        if not self.plugged:
            return []
        return [{"path": b"\\\\?\\HID#VID_0EB7&PID_0006&Col01#x", "product_id": 6, "product_string": "DD1"},
                {"path": b"\\\\?\\HID#VID_0EB7&PID_0006&Col03#x", "product_id": 6, "product_string": "FANATEC Podium Wheel Base DD1"}]

    def device(self):
        return FakeDevice(self)


def write_pws(name, **tuning):
    base = dict(SEN=253, FF=60, FFS=1, NDP=35, NFR=0, NIN=0, INT=3, FEI=80, FOR=100, SPR=0, DPR=100, BRF=63, BLI=101, CBP=50)
    base.update(tuning)
    xml = ('<?xml version="1.0" encoding="utf-8"?>\r\n<Profile>\r\n  <Device>DD1</Device>\r\n'
           '  <TuningMenuProfile>\r\n    <JSON>' + json.dumps(base, separators=(",", ":")) + '</JSON>\r\n'
           '  </TuningMenuProfile>\r\n</Profile>\r\n')
    (TMP / "settings" / name).write_bytes(b"\xef\xbb\xbf" + xml.encode("utf-8"))


def write_bindings(rows):
    body = "".join(f'  <{tag} Profile="{prof}" CarName="{car}"/>\r\n' for tag, prof, car in rows)
    (TMP / "xml" / "ProfileCarsList_LMU.xml").write_text(
        '<?xml version="1.0" encoding="UTF-8"?>\r\n<ProfileName>\r\n' + body + '</ProfileName>\r\n', encoding="utf-8", newline="")


# ═══ T1 — décodage des 13 valeurs (rapport réel du spike) ═══════════════════
print("\nT1 — les 13 valeurs décodées depuis un rapport réel")
vals = decode_report(REAL_READ)
expected = {"sen": 2530, "ffb": 60, "ffs": "Peak", "ndp": 35, "nfr": 0, "nin": 0, "for": 100, "spr": 0,
            "dpr": 100, "fei": 80, "int": 3, "brf": 63, "bli": 101}
for s in SETTINGS:
    print(f"       {s.abbr:<4} octet {s.read_byte:>2} = {REAL_READ[s.read_byte]:>3}  ->  {vals[s.key]}{s.unit}")
check(vals == expected, "13 valeurs conformes au rapport (SEN AUTO, FFS Peak, FOR/DPR 100 %, BLI OFF)")
check(decode_report(hx("FF 03 02 7D"))["sen"] == 2520 and decode_report(hx("FF 03 02 EA"))["sen"] == 1050,
      "SEN : octet 125 -> 2520°, octet 0xEA (int8 -22) -> 1050°")

# ═══ Accès HID : liste blanche, file vidée, identité ═════════════════════════
print("\nAccès HID")
world = FakeHid()
base = FanatecBase(hid_module=world)
base.open()
ident = base.identify()
rep = base.read_tuning()
check(ident["base_type"] == 0x06, "identité : BaseType 0x06 (Podium DD1)")
check(rep == REAL_READ, "lecture : rapport FF 03 obtenu malgré des rapports périmés en file")
check([w[:4].hex(" ") for w in world.written] == ["ff 08 01 ff", "ff 08 02 00", "ff 08 01 00", "ff 03 02 00"],
      "seules les 4 trames de lecture/identité ont été envoyées")
for bad in ("FF 03 00", "FF 03 01", "FF 03 03", "FF 03 04", "FF 03 06", "FF 03 02 01", "01 02"):
    try:
        base._send(hx(bad))
        refused = False
    except BaseError:
        refused = True
    check(refused, f"trame {bad} refusée")
check(len(world.written) == 4, "aucune trame refusée n'a atteint la base")

# ═══ Profils et liaisons ═════════════════════════════════════════════════════
print("\nProfils .pws et liaisons")
write_pws("LMU BMW M Hybrid V8.pws")
write_pws("LMU Peugeot 9X8.pws", FF=55, NDP=20)
write_pws("LMU GT3.pws", SEN=54, FF=70, FFS=0)
(TMP / "settings" / "Casse.pws").write_bytes(b"\xef\xbb\xbf<Profile></Profile>")
write_bindings([
    ("LMUBMWMTeamWRT202415LM", "LMU BMW M Hybrid V8.pws", "BMW M Hybrid V8 - BMW M Team WRT #15"),
    ("LMUBMWMTeamWRT202420LM", "LMU BMW M Hybrid V8.pws", "BMW M Hybrid V8 - BMW M Team WRT #20"),
    ("LMUPeugeotTotalEnergies202493LM", "LMU Peugeot 9X8.pws", "Peugeot 9X8 - Peugeot TotalEnergies #93"),
    ("LMUPeugeotTotalEnergies202494LM", "LMU Peugeot 9X8.pws", "Peugeot 9X8 - Peugeot TotalEnergies #94"),
])
lib = load_library()
check(lib.profiles["LMU BMW M Hybrid V8.pws"].values == expected, ".pws lu (BOM, CRLF) : mêmes valeurs que la base")
check(lib.profiles["LMU GT3.pws"].values["sen"] == 540 and lib.profiles["LMU GT3.pws"].values["ffs"] == "Linear",
      ".pws : SEN 54 -> 540°, FFS 0 -> Linear")
check(bool(lib.profiles["Casse.pws"].error) and any("Casse.pws" in e for e in lib.errors), "profil illisible signalé, sans planter")
check(lib.cars_using("LMU BMW M Hybrid V8.pws") == 2, "2 voitures partagent le profil BMW")
check(vehicle_tag("BMW M Team WRT 2024 #15:LM") == "LMUBMWMTeamWRT202415LM", "balise du niveau 1")

# ═══ Service : identification du profil ══════════════════════════════════════
print("\nIdentification du profil (service complet, faux matériel)")
telemetry = {"data": None}
world = FakeHid()
svc = FanatecService(base=FanatecBase(hid_module=world), telemetry_source=lambda: telemetry["data"])
st = svc.cycle()
check(st["base"]["status"] == "connected" and st["values"] == expected, "base connectée, 13 valeurs dans l'état")
check(st["writable"] is True and st["lock"]["active"] is False,
      "sous-étape B : base connectée et sans verrou -> réglable (les écritures sont testées dans test_fanatec_write.py)")
check(st["profile"] and st["profile"]["file"] == "LMU BMW M Hybrid V8.pws" and st["profile"]["method"] == "etat"
      and st["profile"]["level"] == 3, "niveau 3 : profil identifié par l'état de la base")
check(st["profile"]["sharedCount"] == 2 and st["diffs"] == [], "2 voitures, aucun écart")

# Deux profils identiques -> le niveau 3 ne tranche pas -> choix manuel
write_pws("Copie.pws")
world.report = REAL_READ[:4] + bytes([55]) + REAL_READ[5:13] + bytes([20]) + REAL_READ[14:]   # l'app charge « Peugeot »
st = svc.cycle()
check(st["event"] == "profile-loaded" and st["profile"]["file"] == "LMU Peugeot 9X8.pws",
      "chargement de profil détecté (2 réglages changés) -> ré-identifié : Peugeot")
world.report = REAL_READ                                                                      # retour à l'état BMW = Copie
st = svc.cycle()
check(st["profile"] is None and len(st["candidates"]) == 4, "2 profils identiques : niveau 3 ambigu -> aucun profil, 4 candidats (le fichier illisible est écarté)")
svc.select_profile("Copie.pws")
st = svc.state
check(st["profile"]["file"] == "Copie.pws" and st["profile"]["method"] == "manuel" and st["profile"]["level"] == 4,
      "niveau 4 : choix manuel pris en compte")

# Une modification isolée (1 réglage) n'est PAS un chargement : le profil reste, l'écart apparaît
world.report = REAL_READ[:4] + bytes([62]) + REAL_READ[5:]
st = svc.cycle()
check(st["profile"]["file"] == "Copie.pws" and st["diffs"] == ["ffb"] and st["values"]["ffb"] == 62
      and st["profile"]["values"]["ffb"] == 60, "1 réglage modifié : profil conservé, écart FFB 62 (profil 60)")
os.remove(TMP / "settings" / "Copie.pws")

# Niveaux 1 et 2 (identité de la voiture dans la télémétrie)
import datetime                                                                              # noqa: E402
now = datetime.datetime.now().astimezone().isoformat()
telemetry["data"] = {"timestamp": now, "standings": [{"isPlayer": True, "teamName": "Peugeot TotalEnergies", "vehicleNumber": "93"}]}
st = svc.cycle()
check(st["profile"]["file"] == "LMU Peugeot 9X8.pws" and st["profile"]["method"] == "equipe" and st["car"]["name"] == "Peugeot TotalEnergies #93",
      "niveau 2 : équipe + numéro de la télémétrie -> profil Peugeot (alors que la base ressemble au BMW)")
telemetry["data"] = {"timestamp": now, "vehicleName": "BMW M Team WRT 2024 #15:LM", "standings": []}
st = svc.cycle()
check(st["profile"]["file"] == "LMU BMW M Hybrid V8.pws" and st["profile"]["method"] == "voiture", "niveau 1 : nom exact du véhicule -> balise exacte")
telemetry["data"] = {"timestamp": "2026-01-01T00:00:00+00:00", "vehicleName": "BMW M Team WRT 2024 #15:LM"}
st = svc.cycle()
check(st["car"]["name"] is None, "trame de télémétrie périmée ignorée (pas de voiture)")

# ═══ T10 — base débranchée puis rebranchée ═══════════════════════════════════
print("\nT10 — base débranchée puis rebranchée")
telemetry["data"] = None
world.report = REAL_READ
svc.cycle()
world.plugged = False
st = svc.cycle()
check(st["base"]["status"] == "absent" and st["values"] is None, "débranchée : état « absente », plus aucune valeur")
st = svc.cycle()
check(st["base"]["status"] == "absent", "toujours absente au cycle suivant (pas de plantage)")
world.plugged = True
st = svc.cycle()
check(st["base"]["status"] == "connected" and st["values"] == expected and st["profile"]["method"] == "etat",
      "rebranchée : reprise automatique, valeurs et profil retrouvés sans redémarrage")

# Identité inattendue -> lecture seule
world2 = FakeHid()
world2.ident = hx("FF 08 08 00")
st = FanatecService(base=FanatecBase(hid_module=world2)).cycle()
check(st["base"]["status"] == "readonly" and st["values"] == expected, "BaseType 0x08 : « lecture seule », valeurs quand même lues")

# hidapi absent
st = FanatecService(base=FanatecBase(hid_module=None) if hid_base._hid is None else FanatecBase(hid_module=type("NoHid", (), {"enumerate": lambda *a: []})())).cycle()
check(st["base"]["status"] == "absent", "aucune base : état « absente »")

sent = [w[:3].hex(" ") for w in world.written + world2.written]
check(all(f in ("ff 08 01", "ff 08 02", "ff 03 02") for f in sent), f"sur tout le test : uniquement des trames de lecture/identité ({len(sent)} envois)")

print("\n" + ("TOUS LES TESTS PASSENT" if not failures else f"{len(failures)} ÉCHEC(S) : " + " | ".join(failures)))
sys.exit(1 if failures else 0)
