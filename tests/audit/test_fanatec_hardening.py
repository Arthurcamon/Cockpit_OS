"""AUDIT — Fanatec (phase 3, test n°9) : UNIQUEMENT la fausse base de tests/_fanatec_fakes.py. Aucune écriture HID réelle,
`hid` réel masqué. Complète test_fanatec*.py (35/84/52 contrôles) : fuzz de la liste blanche, types de valeurs,
saturation de la file, verrou d'anomalie, restauration du .pws, et le scénario FAN-02 (télémétrie non authentifiée).
"""
import asyncio
import datetime
import inspect
import json
import os
import random
import tempfile
from pathlib import Path

import _hermetic as H
from _hermetic import check, note, xfail

TMP = Path(tempfile.mkdtemp(prefix="fz_audit_"))
import atexit  # noqa: E402
import shutil  # noqa: E402
atexit.register(shutil.rmtree, str(TMP), True)    # aucun dossier temporaire laissé derrière le test
(TMP / "settings").mkdir()
(TMP / "xml").mkdir()
os.environ["FANATEC_DIR"] = str(TMP)
os.environ["FANATEC_BACKUP_DIR"] = str(TMP / "backups")
H.use_sandbox()
H.quiet()

from _fanatec_fakes import World, make_report  # noqa: E402
from fanatec import hid_base, profile_writer, service as service_mod  # noqa: E402
from fanatec.hid_base import ALLOWED_FRAMES, BaseError, FanatecBase, WriteRefused  # noqa: E402
from fanatec.service import FanatecService  # noqa: E402
from fanatec.settings import SETTINGS, decode_report  # noqa: E402

hid_base.VERIFY_PERIOD_S = 0.01
service_mod.REOPEN_PERIOD_S = 0.0
check(FanatecBase()._hid is None or FanatecBase()._hid.__class__.__module__ != "hid", "garde-fou : le module `hid` réel n'est pas utilisable (masqué), seule la fausse base l'est")

FORBIDDEN = [bytes([0xFF, 0x03, b]) for b in (0x01, 0x03, 0x04, 0x06)]


def new_base(world):
    b = FanatecBase(hid_module=world)
    b.open()
    return b


print("\n— Fuzz de la liste blanche : 4 000 trames aléatoires")
world = World(make_report())
base = new_base(world)
rnd = random.Random(20261029)
accepted = refused = 0
for i in range(4000):
    n = rnd.randint(1, 64)
    head = rnd.choice([b"\xff\x03", b"\xff\x08", b"\xf8", b"\x00", b"\xff", b"\xff\x03\x00", b"\xff\x03\x02", b""])
    body = bytes(rnd.choice([0, 0, 0, rnd.randint(0, 255)]) for _ in range(max(0, n - len(head))))
    frame = (head + body)[:64]
    try:
        base._send(frame)
        accepted += 1
    except BaseError:
        refused += 1
sent_frames = world.written
allowed_padded = {bytes(a).ljust(64, b"\x00") for a in ALLOWED_FRAMES}
check(all(bytes(f).ljust(64, b"\x00") in allowed_padded for f in sent_frames), f"seules les 4 trames de la liste blanche ont atteint la base ({accepted} acceptées / {refused} refusées)")
check(not any(bytes(f).startswith(p) for f in sent_frames for p in FORBIDDEN), "aucune trame FF 03 01/03/04/06 envoyée")
for pref in FORBIDDEN:
    try:
        base._send(pref + bytes(61))
        ok = False
    except BaseError:
        ok = True
    check(ok, f"trame {pref.hex(' ')} refusée explicitement")

print("\n— Valeurs de types et d'amplitudes inattendus : jamais d'écriture")
world = World(make_report())
base = new_base(world)
weird = [None, True, False, 1.5, float("nan"), float("inf"), "abc", "", [], {}, 10 ** 9, -1, -10 ** 9, 2 ** 70, b"1"]
unexpected = []
for s in SETTINGS:
    for v in weird:
        try:
            base.write_setting(s, v)
            unexpected.append((s.key, v, "accepté"))
        except WriteRefused:
            pass
        except BaseError as e:
            unexpected.append((s.key, v, f"BaseError {e}"))
        except Exception as e:                                           # noqa: BLE001
            unexpected.append((s.key, v, type(e).__name__))
check(not world.tuning_writes, f"13 réglages × {len(weird)} valeurs douteuses : aucune trame d'écriture envoyée")
check(not unexpected, f"toutes ces valeurs sont refusées par WriteRefused (aucune exception inattendue) : {unexpected[:3]}")
s_ffb = next(s for s in SETTINGS if s.key == "ffb")
cur = decode_report(base.read_tuning())["ffb"]
for bad in (cur + 2, cur - 2, cur + 40, 101, -1):
    try:
        base.write_setting(s_ffb, bad)
        ok = False
    except WriteRefused:
        ok = True
    check(ok, f"FFB {cur} → {bad} : refusé (un seul pas, plage 0..100)")
check(not world.tuning_writes, "toujours aucune écriture")

print("\n— File d'écriture : 5 en attente au plus ; verrou d'anomalie")
world = World(make_report())
svc = FanatecService(base=FanatecBase(hid_module=world), telemetry_source=lambda: None)
st = svc.cycle()
check(st["base"]["status"] == "connected", "base factice connectée")


async def queue_test():
    svc._queue = asyncio.Queue(maxsize=service_mod.WRITE_QUEUE_MAX)
    results = [svc.submit("ffb", 61, i) for i in range(8)]
    return results
res = asyncio.run(queue_test())
check([r is None for r in res].count(True) == 5 and [r["status"] for r in res if r].count("queue-full") == 3, "8 appuis rapides : 5 mis en file, 3 refusés « queue-full »")
check(svc.submit("inconnu", 1)["status"] == "refused" and svc.submit(["ffb"], 1)["status"] == "refused", "réglage inconnu ou clé de type liste → refusé sans exception")
world.anomaly = True
out = svc._do_write(1, "ffb", 61)
check(out["status"] == "anomaly" and svc._lock_reason, f"changement inattendu à la relecture → statut « anomaly » et verrou posé ({svc._lock_reason[:50]}…)")
n_before = len(world.tuning_writes)
world.anomaly = False
out2 = svc._do_write(2, "ffb", 62)
check(out2["status"] == "locked" and len(world.tuning_writes) == n_before, "verrou posé : plus aucune écriture, même si la base va mieux (réactivation manuelle seulement)")
check(svc.submit("ffb", 63, 3)["status"] == "locked", "submit refusé tant que le verrou est actif")
svc.unlock()
out3 = svc._do_write(4, "ffb", 62)
check(out3["status"] in ("ok", "ignored"), f"après unlock manuel, une écriture d'un pas repasse ({out3['status']})")
check(not any(bytes(f).startswith(p) for f in world.written for p in FORBIDDEN), "toujours aucune trame interdite côté base")

print("\n— Sauvegarde .pws : écriture atomique et restauration après échec simulé")
pws = TMP / "settings" / "Test.pws"
inner = dict(SEN=253, FF=60, FFS=1, NDP=35, NFR=0, NIN=0, INT=3, FEI=80, FOR=100, SPR=0, DPR=100, BRF=63, BLI=101, CBP=50)
xml = ('<?xml version="1.0" encoding="utf-8"?>\r\n<Profile>\r\n  <Device>DD1</Device>\r\n  <TuningMenuProfile>\r\n    <JSON>'
       + json.dumps(inner, separators=(",", ":")) + '</JSON>\r\n  </TuningMenuProfile>\r\n</Profile>\r\n')
pws.write_bytes(b"\xef\xbb\xbf" + xml.encode("utf-8"))
orig = pws.read_bytes()


def boom(*a, **k):
    raise profile_writer.SaveError("échec de vérification simulé")


try:
    profile_writer.save_profile(pws, {"FF": 70}, {"FF": ("FFB", 60, 70)}, "Test", _verify_hook=boom)
    check(False, "l'échec simulé doit lever SaveError")
except profile_writer.SaveError as e:
    check("restauré" in str(e), f"échec de vérification → SaveError « {str(e)[:60]}… »")
check(pws.read_bytes() == orig, "le .pws est restauré OCTET POUR OCTET après l'échec")
backups = list((TMP / "backups").rglob("*.pws.bak"))
check(len(backups) == 1 and backups[0].read_bytes() == orig, "une sauvegarde .pws.bak identique à l'original existe")
res = profile_writer.save_profile(pws, {"FF": 70}, {"FF": ("FFB", 60, 70)}, "Test")
check(res["status"] == "ok" and b'"FF":70' in pws.read_bytes() and pws.read_bytes().startswith(b"\xef\xbb\xbf") and not list((TMP / "settings").glob("*.cockpit-tmp")),
      "enregistrement nominal : valeur changée, BOM conservé, aucun fichier temporaire résiduel")

print("\n— FAN-07 : cadence d'écriture (au plus une toutes les 250 ms) avec les vraies attentes asyncio")
world = World(make_report(ffb=40))
svc3 = FanatecService(base=FanatecBase(hid_module=world), telemetry_source=lambda: None)
svc3.cycle()


async def cadence():
    """Pire cas réaliste : le minuteur de Windows (≈ 15,6 ms) peut faire revenir `asyncio.sleep` EN AVANCE.
    On simule une avance de 15 ms, de façon déterministe, pour ne pas dépendre du hasard de la machine."""
    real = asyncio.sleep

    async def early(d, *a, **k):
        return await real(max(0.0, d - 0.015))
    svc3._queue = asyncio.Queue(maxsize=50)
    for i in range(12):
        svc3._queue.put_nowait((i, "ffb", 41 + i, svc3._epoch))
    asyncio.sleep = early
    w = asyncio.create_task(svc3._writer())
    await real(0.25 * 12 + 1.5)
    asyncio.sleep = real
    w.cancel()
    await asyncio.gather(w, return_exceptions=True)


hid_base.VERIFY_PERIOD_S = 0.0           # écritures sans durée propre : l'intervalle mesuré est celui de l'attente asyncio seule (déterministe)
asyncio.run(cadence())
hid_base.VERIFY_PERIOD_S = 0.01
ts = [t for t, _ in world.tuning_writes]
gaps = [b - a for a, b in zip(ts, ts[1:])]
check(len(ts) == 12, f"les 12 appuis en file sont écrits, un par un ({len(ts)} écritures)")
note(f"intervalles entre écritures : min {min(gaps) * 1000:.0f} ms, médiane {sorted(gaps)[len(gaps) // 2] * 1000:.0f} ms, max {max(gaps) * 1000:.0f} ms (avance de 15 ms simulée sur chaque attente asyncio)")
check(min(gaps) >= 0.25, f"FAN-07 : au moins 250 ms entre deux écritures malgré une attente asyncio en avance de 15 ms : le plus court intervalle est {min(gaps) * 1000:.0f} ms")

print("\n— FAN-02 : identité de la voiture issue d'une télémétrie NON authentifiée (de bout en bout)")
for name, ff in (("LMU BMW M Hybrid V8.pws", 60), ("LMU Peugeot 9X8.pws", 55)):
    d = dict(inner, FF=ff)
    p = TMP / "settings" / name
    p.write_bytes(b"\xef\xbb\xbf" + xml.replace(json.dumps(inner, separators=(",", ":")), json.dumps(d, separators=(",", ":"))).encode("utf-8"))
(TMP / "xml" / "ProfileCarsList_LMU.xml").write_text(
    '<?xml version="1.0" encoding="UTF-8"?>\r\n<ProfileName>\r\n  <LMUPeugeotTotalEnergies202493LM Profile="LMU Peugeot 9X8.pws" CarName="Peugeot 9X8 - Peugeot TotalEnergies #93"/>\r\n</ProfileName>\r\n',
    encoding="utf-8", newline="")
(TMP / "settings" / "Test.pws").unlink()
# l'état de la base = BMW (FF 60) : le niveau 3 (état) désigne le BMW
world = World(make_report(ffb=60))
from fastapi.testclient import TestClient  # noqa: E402

from core.app import create_app  # noqa: E402
client = TestClient(create_app(), base_url="http://127.0.0.1")
svc2 = FanatecService(base=FanatecBase(hid_module=world), telemetry_source=service_mod._latest_telemetry)
svc2.cycle()
before = (svc2.state["profile"] or {}).get("file")
spoof = {"timestamp": datetime.datetime.now().astimezone().isoformat(), "standings": [{"isPlayer": True, "teamName": "Peugeot TotalEnergies", "vehicleNumber": "93"}]}
status = client.post("/telemetry/ingest", json=spoof).status_code          # SANS AUCUN TOKEN
svc2.cycle()
after = (svc2.state["profile"] or {}).get("file")
note(f"profil avant : {before} ; trame piégée postée sans token (HTTP {status}) ; profil après : {after}")
xfail("FAN-02", after == before, "une trame de télémétrie envoyée sans token fait changer le profil affiché/ciblé par « Enregistrer » et « Revenir » (lié à SEC-01, reporté)")
check(not world.tuning_writes, "l'usurpation ne provoque AUCUNE écriture matérielle par elle-même (il faut un appui de l'utilisateur)")

print("\n— FAN-02 (atténuation) : source affichée et accord explicite avant « Enregistrer » / « Revenir »")
prof2 = svc2.state["profile"]
check(prof2 and prof2["method"] == "equipe" and prof2.get("source") == "telemetry", f"le profil désigné par la télémétrie porte source = « telemetry » ({prof2 and prof2['method']}/{prof2 and prof2.get('source')})")
f2 = prof2["file"]


def tolerant(fn, *a, **k):                                           # le code d'avant le lot H n'a pas le paramètre `ack` : TypeError = pas d'accord exigé
    try:
        return fn(*a, **k)
    except TypeError as e:
        return {"status": "TypeError (paramètre ack inconnu)", "message": str(e)}


pws_before = {x.name: x.read_bytes() for x in (TMP / "settings").glob("*.pws")}
r1 = svc2.save_profile(f2, list(svc2.state["diffs"]), 90)
r2 = tolerant(svc2.save_profile, f2, list(svc2.state["diffs"]), 91, ack="etat")
r3 = svc2.submit_revert(f2, 92)
r4 = tolerant(svc2.submit_revert, f2, 93, ack="manuel")
check([r1["status"], r2["status"], r3["status"], r4["status"]] == ["confirm"] * 4, f"enregistrer / revenir sans accord, ou avec un accord de la mauvaise méthode → « confirm » ({[r1['status'], r2['status'], r3['status'], r4['status']]})")
check({x.name: x.read_bytes() for x in (TMP / "settings").glob("*.pws")} == pws_before and not world.tuning_writes, "aucun .pws modifié, aucune trame vers la base")
keys2 = list(svc2.state["diffs"])
r5 = tolerant(svc2.save_profile, f2, keys2, 94, ack="equipe")
check(r5["status"] == "ok", f"avec l'accord de la méthode affichée (« equipe »), l'enregistrement a lieu ({r5['status']}: {r5['message'][:50]})")

print("\n— FAN-04 : détection de l'application Fanatec en cours d'exécution")
src = "".join(inspect.getsource(m) for m in (service_mod, hid_base))
check("process_iter" in src, "FAN-04 : le service détecte le processus de l'application Fanatec (psutil.process_iter, lecture seule)")
saved_frag = service_mod.APP_PROCESS_FRAGMENTS
service_mod.APP_PROCESS_FRAGMENTS = ("python",)                      # le processus de ce test lui-même joue le rôle de l'application
check("python" in service_mod.fanatec_app_running().lower(), "détection réelle : un processus dont le nom contient le fragment est trouvé")
service_mod.APP_PROCESS_FRAGMENTS = ("zzz-processus-inexistant",)
check(service_mod.fanatec_app_running() == "", "aucun processus correspondant → chaîne vide")
service_mod.APP_PROCESS_FRAGMENTS = saved_frag

probe_calls = []
app_state = {"name": ""}


def probe():
    probe_calls.append(1)
    return app_state["name"]


world = World(make_report(ffb=40))
svc4 = FanatecService(base=FanatecBase(hid_module=world), telemetry_source=lambda: None, app_probe=probe)
st = svc4.cycle()
check(st["app"] == {"running": False, "name": "", "blocking": False} and st["writable"], "application absente : « app.running » faux, base réglable")
svc4.cycle(); svc4.cycle()
check(len(probe_calls) == 1, f"la liste des processus n'est relue qu'une fois par période de 5 s ({len(probe_calls)} lecture pour 3 cycles)")
app_state["name"] = "FanaLab.exe"
svc4._app_at = -1e9                                                   # force la relecture au prochain cycle
st = svc4.cycle()
check(st["app"]["running"] and st["app"]["name"] == "FanaLab.exe", "application détectée : « app.running » vrai et nom publié")
check(st["writable"] and not st["lock"]["active"], "par défaut : avertissement seulement, la base reste réglable (option de blocage désactivée)")
check(not world.tuning_writes, "la détection n'envoie aucune trame")
service_mod.BLOCK_WRITES_IF_APP = True
try:
    st = svc4.cycle()
    check(st["app"]["blocking"] and not st["writable"], "option de blocage active + application ouverte : « writable » faux")
    res = svc4.submit("ffb", 41, 1)
    check(res and res["status"] == "app-open", f"submit refusé « app-open » ({res and res['status']})")
    out = svc4._do_write(2, "ffb", 41)
    check(out["status"] == "app-open" and not world.tuning_writes, "écriture directe refusée aussi, aucune trame envoyée")
    rs = svc4.save_profile("x.pws", ["ffb"], 3)
    rr = svc4.submit_revert("x.pws", 4)
    check(rs["status"] == "app-open" and rr["status"] == "app-open", "enregistrer / revenir refusés « app-open »")
    app_state["name"] = ""
    svc4._app_at = -1e9
    st = svc4.cycle()
    check(st["writable"] and not st["app"]["running"], "application fermée : les écritures sont de nouveau possibles")
finally:
    service_mod.BLOCK_WRITES_IF_APP = False
check(not any(bytes(f).startswith(pf) for f in world.written for pf in FORBIDDEN), "FAN-04 : toujours aucune trame interdite côté base")

H.finish()
