"""Serveur Fanatec, sous-étape B (réglage en roulant) — tests SANS matériel.

Un faux firmware de Podium DD1 reçoit les trames WRITE, les applique comme le
vrai (appliquées à la relecture, sans accusé) et peut reproduire les cas
rencontrés sur le matériel : valeur ignorée (FEI à 91), effet visible avec du
retard, changement inattendu (anomalie). Rien n'est envoyé à une vraie base.

  T2  un pas sur chacun des 13 réglages, en + puis en −
  T3  FEI à 91 : ignoré par le firmware -> message, retour à la valeur réelle
  T4  anomalie simulée -> verrou, puis réactivation manuelle
  T8  chargement d'un profil par l'app pendant des modifications non enregistrées

Lancer :  python tests/test_fanatec_write.py
"""
import asyncio
import json
import os
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

TMP = Path(tempfile.mkdtemp(prefix="fanatec_write_test_"))
(TMP / "settings").mkdir()
(TMP / "xml").mkdir()
os.environ["FANATEC_DIR"] = str(TMP)

from fanatec import hid_base, service as service_mod            # noqa: E402
from fanatec.hid_base import (BaseError, FanatecBase, WriteRefused, build_write_frame,   # noqa: E402
                              validate_write_frame)
from fanatec.service import FanatecService                      # noqa: E402
from fanatec.settings import BY_KEY, SETTINGS, decode_report    # noqa: E402

service_mod.REOPEN_PERIOD_S = 0.0
hid_base.VERIFY_PERIOD_S = 0.01          # les tests ne perdent pas 300 ms par écriture (sauf le test de cadence)

failures = []


def check(cond, label):
    print(("  OK   " if cond else "  ÉCHEC ") + label)
    if not cond:
        failures.append(label)


from _fanatec_fakes import IDENT, FakeWS, World, hx, make_report   # noqa: E402  (faux firmware partagé avec test_fanatec_save.py)


def new_base(world):
    b = FanatecBase(hid_module=world)
    b.open()
    return b


def tuning_frames(world):
    return [f for _, f in world.tuning_writes]


# ═══ Garde-fous de validation ════════════════════════════════════════════════
print("\nValidation de trame (aucun envoi)")
base_rep = make_report()
ffb = BY_KEY["ffb"]
good = build_write_frame(base_rep, ffb, 61)
validate_write_frame(good, base_rep, ffb, 61)
check(good[:4] == bytes([0xFF, 0x03, 0x00, base_rep[2]]) and good[ffb.write_byte] == 61,
      "trame WRITE : FF 03 00, octet 3 = octet 2 de la lecture, FFB à l'octet 5")
check(all(good[k] == base_rep[k - 1] for k in range(4, 64) if k != ffb.write_byte),
      "tous les autres octets = lecture décalée d'un octet")


def refused(frame, label, code=None):
    try:
        validate_write_frame(frame, base_rep, ffb, 61)
        check(False, label)
    except WriteRefused as e:
        check(code is None or e.code == code, label)


for p in ("FF 03 01", "FF 03 03", "FF 03 04", "FF 03 06"):
    refused(bytes.fromhex(p.replace(" ", "")) + good[3:], f"préfixe {p} refusé", "forbidden")
refused(bytes([0xFF, 0x01, 0x00]) + good[3:], "préfixe LED/affichage FF 01 refusé")
refused(bytes([0xF8, 0x09, 0x00]) + good[3:], "trame col01 (F8 ...) refusée")
refused(good[:3] + bytes([0x09]) + good[4:], "octet 3 ≠ octet 2 de la lecture : refusé")
bad = bytearray(good)
bad[20] ^= 1
refused(bytes(bad), "un autre octet modifié : refusé")
refused(good[:63], "trame de 63 octets : refusée")

# ═══ T2 — un pas sur chacun des 13 réglages, en + puis en − ═══════════════════
print("\nT2 — un pas sur chaque réglage, en + puis en −")
world = World(make_report())
base = new_base(world)
for s in SETTINGS:
    start = base.read_tuning()
    cur = decode_report(start)[s.key]
    up = (s.options[0] if cur == s.options[1] else s.options[1]) if s.kind == "toggle" else cur + s.step
    for target, sens in ((up, "+"), (cur, "−")):
        before = base.read_tuning()
        out = base.write_setting(s, target)
        after = base.read_tuning()
        frame = tuning_frames(world)[-1]
        changed = [i for i in range(64) if before[i] != after[i]]
        ok = (out["status"] == "ok" and changed == [s.read_byte] and decode_report(after)[s.key] == target
              and frame[s.write_byte] == s.to_byte(target)
              and all(frame[k] == before[k - 1] for k in range(4, 64) if k != s.write_byte))
        check(ok, f"{s.abbr:<3} {sens} : {cur} -> {target} (octet lu {s.read_byte}, écrit {s.write_byte})"
                  if sens == "+" else f"{s.abbr:<3} {sens} : retour à {cur}")
check(len(world.tuning_writes) == 26, "26 écritures au total (13 réglages × 2), une trame chacune")
check(all(f[:3] == bytes([0xFF, 0x03, 0x00]) for f in tuning_frames(world)), "toutes les trames d'écriture commencent par FF 03 00")
check(not any(f[:3] in (bytes([0xFF, 0x03, 0x01]), bytes([0xFF, 0x03, 0x03]), bytes([0xFF, 0x03, 0x04]), bytes([0xFF, 0x03, 0x06]))
              for f in world.written), "aucune trame SELECT SETUP / SAVE / RESET / TOGGLE envoyée")

print("\nSEN : pas de 10°, AUTO jamais écrit")
world = World(make_report(sen=126))                           # AUTO
base = new_base(world)
sen = BY_KEY["sen"]
check(decode_report(base.read_tuning())["sen"] == 2530, "départ : SEN = AUTO")
check(base.write_setting(sen, 2520)["status"] == "ok" and decode_report(base.read_tuning())["sen"] == 2520,
      "AUTO -> 2520° : un pas (octet 126 -> 125)")
for bad_value, why in ((2530, "AUTO (jamais écrit)"), (2500, "pas de 20°"), (2525, "pas multiple de 10°"), (80, "sous 90°")):
    n = len(world.tuning_writes)
    try:
        base.write_setting(sen, bad_value)
        check(False, f"SEN {bad_value} refusé : {why}")
    except WriteRefused:
        check(len(world.tuning_writes) == n, f"SEN {bad_value} refusé sans rien envoyer : {why}")

print("\nRefus avant envoi")
world = World(make_report())
base = new_base(world)
for key, value, why in (("ffb", 62, "deux pas d'un coup"), ("ffb", 101, "hors plage"), ("for", 95, "pas multiple de 10"),
                        ("ffs", "Autre", "option inconnue"), ("ffb", 60, "déjà à cette valeur"), ("ffb", True, "booléen")):
    n = len(world.tuning_writes)
    try:
        base.write_setting(BY_KEY[key], value)
        check(False, f"{key} {value!r} refusé : {why}")
    except WriteRefused:
        check(len(world.tuning_writes) == n, f"{key} {value!r} refusé sans rien envoyer : {why}")

# ═══ Service : file, cadence, T3, T4, T8 ═════════════════════════════════════
def new_service(world, ws):
    svc = FanatecService(base=FanatecBase(hid_module=world))
    svc.add_listener(ws)
    svc.cycle()
    return svc


async def settle(svc, ws, n, timeout=8.0):
    """Attend n résultats."""
    end = time.monotonic() + timeout
    while len(ws.results()) < n and time.monotonic() < end:
        await asyncio.sleep(0.02)


async def start_writer(svc):
    svc._queue = asyncio.Queue(maxsize=service_mod.WRITE_QUEUE_MAX)
    return asyncio.create_task(svc._writer())


async def scenario_queue_and_pace():
    print("\nFile d'attente : 5 appuis au plus, une écriture toutes les 250 ms au plus")
    world, ws = World(make_report()), FakeWS()
    svc = new_service(world, ws)
    writer = await start_writer(svc)
    answers = [svc.submit("ffb", 60 + i, i) for i in range(1, 8)]   # 7 appuis d'un coup (jamais plus d'un pas d'écart entre deux)
    check(answers[:5] == [None] * 5 and all(a and a["status"] == "queue-full" for a in answers[5:]),
          "5 appuis acceptés, les suivants ignorés (« queue-full »)")
    await settle(svc, ws, 5)
    writer.cancel()
    res = ws.results()
    check([r["status"] for r in res] == ["ok"] * 5, "les 5 appuis en file sont écrits, un par un, confirmés")
    check(svc.state["values"]["ffb"] == 65, "FFB = 65 après 5 pas de +1")
    times = [t for t, _ in world.tuning_writes]
    gaps = [b - a for a, b in zip(times, times[1:])]
    check(len(times) == 5 and min(gaps) >= service_mod.WRITE_MIN_GAP_S,
          f"au moins 250 ms entre deux écritures (plus court : {min(gaps) * 1000:.0f} ms)")


async def scenario_t3_ignored():
    print("\nT3 — FEI à 91 : ignoré par le firmware")
    world, ws = World(make_report(fei=90)), FakeWS()
    svc = new_service(world, ws)
    writer = await start_writer(svc)
    check(svc.submit("fei", 91, "a") is None, "FEI 90 -> 91 : un pas, accepté en file (écart de 1 ≤ pas de 10)")
    await settle(svc, ws, 1)
    r = ws.results()[-1]
    check(r["status"] == "ignored" and "ignorée" in r["message"], f"verdict « ignorée par la base » : {r['message']!r}")
    check(svc.state["values"]["fei"] == 90 and svc.state["lock"]["active"] is False,
          "valeur réelle conservée (90), pas de verrou")
    check(svc.submit("fei", 100, "b") is None, "FEI 90 -> 100 : accepté")
    await settle(svc, ws, 2)
    check(ws.results()[-1]["status"] == "ok" and svc.state["values"]["fei"] == 100, "FEI 100 confirmé par relecture")
    writer.cancel()


async def scenario_t3_delay():
    print("\nEffet visible avec du retard (jusqu'à 3 relectures)")
    for delay, expect in ((1, "ok"), (2, "ok"), (3, "ignored")):
        world, ws = World(make_report()), FakeWS()
        world.delay_reads = delay
        svc = new_service(world, ws)
        writer = await start_writer(svc)
        svc.submit("ffb", 61, "x")
        await settle(svc, ws, 1)
        writer.cancel()
        check(ws.results()[-1]["status"] == expect, f"{delay} relecture(s) encore anciennes -> {expect}")


async def scenario_t4_anomaly():
    print("\nT4 — anomalie simulée : verrou, puis réactivation manuelle")
    world, ws = World(make_report()), FakeWS()
    world.anomaly = True
    svc = new_service(world, ws)
    writer = await start_writer(svc)
    svc.submit("ffb", 61, 1)
    await settle(svc, ws, 1)
    r = ws.results()[-1]
    st = svc.state
    check(r["status"] == "anomaly", "un autre octet a changé -> « anomaly »")
    check(st["lock"]["active"] and not st["writable"] and "FFB" in st["lock"]["reason"], f"verrou posé : {st['lock']['reason']!r}")
    n = len(world.tuning_writes)
    refus = svc.submit("ffb", 62, 2)
    check(refus and refus["status"] == "locked" and len(world.tuning_writes) == n, "toute nouvelle écriture refusée (« locked »), rien envoyé")
    check(len(world.tuning_writes) == 1 and not any(f[:3] != bytes([0xFF, 0x03, 0x00]) for _, f in world.tuning_writes),
          "aucune réparation automatique : une seule écriture, jamais de seconde trame")
    world.anomaly = False
    await asyncio.to_thread(svc.unlock)
    check(svc.state["lock"]["active"] is False and svc.state["writable"], "réactivation manuelle : écritures de nouveau possibles")
    check(svc.submit("ffb", 62, 3) is None, "écriture acceptée après réactivation")
    await settle(svc, ws, 2)
    check(ws.results()[-1]["status"] == "ok", "… et confirmée")
    writer.cancel()


# ═══ Cas particuliers du service ═════════════════════════════════════════════
async def scenario_states():
    print("\nBase absente / lecture seule")
    world, ws = World(make_report()), FakeWS()
    svc = new_service(world, ws)
    writer = await start_writer(svc)
    world.plugged = False
    svc.cycle()
    r = svc.submit("ffb", 61, 1)
    check(r and r["status"] == "absent", "base débranchée : écriture refusée (« absent »)")
    world.plugged = True
    world.ident = bytes([0xFF, 0x08, 0x08]) + IDENT[3:]
    svc.cycle()
    r = svc.submit("ffb", 61, 2)
    check(svc.state["base"]["status"] == "readonly" and r and r["status"] == "readonly" and not svc.state["writable"],
          "BaseType 0x08 : lecture seule, aucune écriture")
    check(svc.submit("inconnu", 1, 3)["status"] == "refused", "réglage inconnu refusé")
    writer.cancel()


async def main():
    await scenario_queue_and_pace()
    await scenario_t3_ignored()
    await scenario_t3_delay()
    await scenario_t4_anomaly()
    await scenario_states()


# T8 a besoin de profils .pws : défini après les scénarios simples.
async def scenario_t8():
    print("\nT8 — l'app Fanatec charge un profil pendant des modifications non enregistrées")
    base_values = dict(SEN=253, FF=60, FFS=1, NDP=35, NFR=0, NIN=0, INT=3, FEI=80, FOR=100, SPR=0, DPR=100, BRF=63, BLI=101)

    def pws(name, **over):
        v = dict(base_values)
        v.update(over)
        xml = ('<?xml version="1.0" encoding="utf-8"?>\r\n<Profile>\r\n  <Device>DD1</Device>\r\n  <TuningMenuProfile>\r\n'
               '    <JSON>' + json.dumps(v, separators=(",", ":")) + '</JSON>\r\n  </TuningMenuProfile>\r\n</Profile>\r\n')
        (TMP / "settings" / name).write_bytes(b"\xef\xbb\xbf" + xml.encode("utf-8"))

    pws("LMU A.pws")
    pws("LMU B.pws", FF=50, NDP=20)
    (TMP / "xml" / "ProfileCarsList_LMU.xml").write_text(
        '<?xml version="1.0" encoding="UTF-8"?>\r\n<ProfileName>\r\n'
        '  <LMUAAA Profile="LMU A.pws" CarName="Voiture A - Equipe #1"/>\r\n'
        '  <LMUBBB Profile="LMU B.pws" CarName="Voiture B - Equipe #2"/>\r\n</ProfileName>\r\n', encoding="utf-8", newline="")

    rep = bytearray(hx("FF 03 02"))
    for s in SETTINGS:
        rep[s.read_byte] = s.to_byte(decode_report(hx("FF 03 02 7E 3C 00 65 01 00 00 0A 00 0A 23 00 3F 46 50 00 01 03"))[s.key])
    world, ws = World(bytes(rep)), FakeWS()
    svc = new_service(world, ws)
    svc.select_profile("LMU A.pws")
    writer = await start_writer(svc)
    check(svc.state["profile"]["file"] == "LMU A.pws" and svc.state["diffs"] == [], "départ : profil A, aucun écart")
    svc.submit("ffb", 61, 1)
    svc.submit("ndp", 36, 2)
    await settle(svc, ws, 2)
    check(sorted(svc.state["diffs"]) == ["ffb", "ndp"], "2 modifications non enregistrées (FFB, NDP)")
    n_written = len(world.tuning_writes)
    # 3 appuis en file ... puis l'app charge le profil B avant qu'ils soient écrits
    for i, (k, v) in enumerate((("ffb", 62), ("nfr", 1), ("nin", 1)), start=10):
        check(svc.submit(k, v, i) is None, f"appui {k} {v} mis en file")
    world.report[BY_KEY["ffb"].read_byte] = 50                    # LOAD : plusieurs réglages changent dans le même cycle
    world.report[BY_KEY["ndp"].read_byte] = 20
    svc.cycle()
    st = svc.state
    check(st["event"] == "profile-loaded" and st["eventSeq"] == 1, "chargement de profil détecté (événement + numéro)")
    check(st["lost"] == 2, "« 2 modifications non enregistrées perdues » signalé")
    check(st["profile"]["file"] == "LMU B.pws" and st["diffs"] == [], "profil B identifié, plus aucun écart (remise à zéro)")
    await settle(svc, ws, 5)
    writer.cancel()
    late = [r for r in ws.results() if r["id"] in (10, 11, 12)]
    check([r["status"] for r in late] == ["dropped"] * 3, "les 3 écritures en file sont abandonnées (« dropped »)")
    check(len(world.tuning_writes) == n_written, "aucune écriture envoyée à la base après le chargement")


async def run_all():
    await main()
    await scenario_t8()


asyncio.run(run_all())

print()
if failures:
    print(f"{len(failures)} ÉCHEC(S) :")
    for f in failures:
        print("  -", f)
    sys.exit(1)
print("TOUS LES TESTS PASSENT")
