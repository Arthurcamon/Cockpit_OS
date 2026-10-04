"""Serveur Fanatec, sous-étape C (enregistrement dans le profil) — tests SANS matériel.

Les profils .pws sont des fichiers d'essai au format réel (UTF-8 avec BOM, CRLF, tuning = une ligne de
JSON compact dans <TuningMenuProfile><JSON>, d'autres blocs <JSON> qui réutilisent les mêmes noms de clés,
CBP, SetupIDX, MaxTorqueOutput...) dans un dossier temporaire ; la base est le faux firmware commun.
Rien n'est écrit dans les vrais dossiers Fanatec.

  T6  seules les clés visées changent, BOM et CRLF conservés, aucun nouveau profil dans `settings`
  T7  (après un LOAD dans l'app, la base a les nouvelles valeurs : à faire sur le vrai matériel)
  T9  « revenir au profil » : la base est ramenée aux valeurs du .pws, un pas à la fois

Lancer :  python tests/test_fanatec_save.py
"""
import asyncio
import json
import os
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

TMP = Path(tempfile.mkdtemp(prefix="fanatec_save_test_"))
SETTINGS_DIR = TMP / "settings" / "11_2"            # les vrais profils sont dans des SOUS-DOSSIERS
SETTINGS_DIR.mkdir(parents=True)
(TMP / "xml").mkdir()
os.environ["FANATEC_DIR"] = str(TMP)
os.environ["FANATEC_BACKUP_DIR"] = str(TMP / "backups")

from _fanatec_fakes import FakeWS, World, report_from_display   # noqa: E402
from fanatec import hid_base, profile_writer, service as service_mod   # noqa: E402
from fanatec.hid_base import FanatecBase                        # noqa: E402
from fanatec.profile_writer import SaveError, save_profile      # noqa: E402
from fanatec.service import FanatecService                      # noqa: E402
from fanatec.settings import BY_KEY, SETTINGS, decode_report    # noqa: E402

service_mod.REOPEN_PERIOD_S = 0.0
hid_base.VERIFY_PERIOD_S = 0.01

failures = []


def check(cond, label):
    print(("  OK   " if cond else "  ÉCHEC ") + label)
    if not cond:
        failures.append(label)


BOM = b"\xef\xbb\xbf"
TUNING = {"IsInStandardMode": False, "SetupIDX": 1, "SEN": 253, "FF": 60, "BLI": 101, "FUL": 0, "DEA": 0, "DRI": 0,
          "NDP": 35, "NFR": 0, "NIN": 0, "INT": 3, "FEI": 80, "FOR": 100, "SPR": 0, "DPR": 100, "SHO": 0, "MPS": 0,
          "APM": 1, "BRF": 63, "CBP": 50, "FFS": 1, "BIL": 0, "ROT": 0, "MaxTorqueOutput": 0.0}
PROFILE_DISPLAY = {"sen": 2530, "ffb": 60, "ffs": "Peak", "ndp": 35, "nfr": 0, "nin": 0, "fei": 80, "for": 100,
                   "spr": 0, "dpr": 100, "int": 3, "brf": 63, "bli": 101}


def pws_bytes(tuning_json=None, **over):
    t = dict(TUNING)
    t.update(over)
    tj = tuning_json if tuning_json is not None else json.dumps(t, separators=(",", ":"))
    lines = ['<?xml version="1.0" encoding="utf-8"?>', '<FanatecProfile>',
             '  <Device>', '    <Name>Podium DD1</Name>',
             '    <JSON>{"FF":1,"SEN":5,"NDP":2,"Decoy":true}</JSON>',        # autre <JSON>, mêmes noms de clés
             '  </Device>', '  <Game><Name>LMU</Name></Game>',
             '  <TuningMenuProfile>', '    <JSON>' + tj + '</JSON>', '  </TuningMenuProfile>',
             '  <FFBProfile>', '    <JSON>{"FF":77,"NDP":9}</JSON>', '  </FFBProfile>',
             '</FanatecProfile>', '']
    return BOM + "\r\n".join(lines).encode("utf-8")


def put(name, **over):
    path = SETTINGS_DIR / name
    path.write_bytes(pws_bytes(**over))
    return path


def write_bindings():
    rows = [("LMUBMWAAA", "LMU BMW M Hybrid V8.pws", "BMW M Hybrid V8 - Equipe A #1"),
            ("LMUPEUBBB", "LMU Peugeot 9X8.pws", "Peugeot 9X8 - Equipe B #2")]
    body = "".join(f'  <{t} Profile="{p}" CarName="{c}"/>\r\n' for t, p, c in rows)
    (TMP / "xml" / "ProfileCarsList_LMU.xml").write_text(
        '<?xml version="1.0" encoding="UTF-8"?>\r\n<ProfileName>\r\n' + body + '</ProfileName>\r\n', encoding="utf-8", newline="")


def pws_files():
    return sorted(str(p.relative_to(TMP)) for p in (TMP / "settings").rglob("*") if p.is_file())


def backups_of(stem):
    d = Path(os.environ["FANATEC_BACKUP_DIR"]) / stem
    return sorted(d.glob("*.pws.bak")) if d.is_dir() else []


def new_service(world):
    svc = FanatecService(base=FanatecBase(hid_module=world))
    svc.cycle()
    return svc


def tweak(world, svc, key, display):
    """Un réglage de la base change (un par cycle : plusieurs d'un coup = chargement de profil)."""
    world.report[BY_KEY[key].read_byte] = BY_KEY[key].to_byte(display)
    svc.cycle()


# ═══ Conversions vers le .pws ════════════════════════════════════════════════
print("\nAffiché -> .pws")
check(BY_KEY["sen"].to_pws(2530) == 253 and BY_KEY["sen"].to_pws(2510) == 251 and BY_KEY["sen"].to_pws(90) == 9,
      "SEN : degrés / 10, AUTO (2530) -> 253")
check(BY_KEY["for"].to_pws(90) == 90 and BY_KEY["ffb"].to_pws(62) == 62 and BY_KEY["fei"].to_pws(100) == 100,
      "FOR/SPR/DPR en %, FFB/FEI directs : identiques")
check(BY_KEY["ffs"].to_pws("Linear") == 0 and BY_KEY["ffs"].to_pws("Peak") == 1, "FFS : Linear 0 / Peak 1")
check(BY_KEY["sen"].to_pws(2505) is None and BY_KEY["ffb"].to_pws(True) is None, "valeur impossible : None")

# ═══ T6 — enregistrement ═════════════════════════════════════════════════════
print("\nT6 — enregistrement dans le profil")
bmw = put("LMU BMW M Hybrid V8.pws")
put("LMU Peugeot 9X8.pws", FF=55, NDP=20)
write_bindings()
original = bmw.read_bytes()

world = World(report_from_display(PROFILE_DISPLAY))
svc = new_service(world)
check(svc.state["profile"] and svc.state["profile"]["file"] == "LMU BMW M Hybrid V8.pws",
      "profil trouvé dans un SOUS-DOSSIER et identifié par l'état de la base")
check(svc.state["diffs"] == [], "départ : aucun écart")
files_before = pws_files()

tweak(world, svc, "ffb", 62)
tweak(world, svc, "ndp", 36)
tweak(world, svc, "sen", 2510)
check(sorted(svc.state["diffs"]) == ["ffb", "ndp", "sen"], "3 écarts : FFB, NDP, SEN")

res = svc.save_profile("LMU BMW M Hybrid V8.pws", ["ffb", "ndp", "sen"], 1)
check(res["status"] == "ok" and len(res["changes"]) == 3, f"enregistré : {res['message']}")

after = bmw.read_bytes()
text = original.decode("utf-8")
tline = next(l for l in text.split("\r\n") if "IsInStandardMode" in l)
expected = text.replace(tline, tline.replace('"SEN":253', '"SEN":251').replace('"FF":60', '"FF":62')
                        .replace('"NDP":35', '"NDP":36')).encode("utf-8")
check(after == expected, "le fichier = l'original, avec SEULEMENT SEN 253->251, FF 60->62, NDP 35->36 dans la ligne du tuning")
old_lines, new_lines = original.decode().split("\r\n"), after.decode().split("\r\n")
changed_lines = [i for i, (a, b) in enumerate(zip(old_lines, new_lines)) if a != b]
check(len(old_lines) == len(new_lines) and len(changed_lines) == 1 and "IsInStandardMode" in new_lines[changed_lines[0]],
      "une seule ligne du fichier a changé (autres <JSON> « FF »/« NDP » intacts)")
check(after.startswith(BOM) and after.count(b"\r\n") == original.count(b"\r\n") and after.count(b"\n") == original.count(b"\n"),
      "BOM et CRLF conservés (aucun LF isolé)")
tn = json.loads(after.decode("utf-8-sig").split("<JSON>")[2].split("</JSON>")[0])      # [1] = Device, [2] = tuning, [3] = FFBProfile
check(tn["CBP"] == 50 and tn["SetupIDX"] == 1 and tn["MaxTorqueOutput"] == 0.0 and tn["IsInStandardMode"] is False
      and list(tn) == list(TUNING), "CBP, SetupIDX, MaxTorqueOutput et l'ordre des clés inchangés")
check(pws_files() == files_before, "aucun nouveau profil dans `settings` (pas de fichier temporaire, pas de .bak)")
bk = backups_of("LMU BMW M Hybrid V8")
check(len(bk) == 1 and bk[0].read_bytes() == original and not str(bk[0]).startswith(str(TMP / "settings")),
      "sauvegarde = l'original octet pour octet, hors du dossier `settings`")
journal = [json.loads(l) for l in (Path(os.environ["FANATEC_BACKUP_DIR"]) / "journal.jsonl").read_text("utf-8").splitlines()]
check(len(journal) == 1 and journal[0]["profile"] == "LMU BMW M Hybrid V8"
      and {c["key"]: (c["pws_old"], c["pws_new"]) for c in journal[0]["changes"]} == {"SEN": ("253", "251"), "FF": ("60", "62"), "NDP": ("35", "36")},
      "journal : profil, réglage, ancienne et nouvelle valeur")
check(svc.state["diffs"] == [] and svc.state["profile"]["values"]["ffb"] == 62 and svc.state["profile"]["values"]["sen"] == 2510,
      "après l'enregistrement : plus d'écart, le profil affiché est à jour")

# ═══ Refus : rien n'est modifié ══════════════════════════════════════════════
print("\nRefus (profil et sauvegardes intacts)")
snapshot, nbk = bmw.read_bytes(), len(backups_of("LMU BMW M Hybrid V8"))
tweak(world, svc, "ffb", 63)


def untouched(label):
    check(bmw.read_bytes() == snapshot and len(backups_of("LMU BMW M Hybrid V8")) == nbk and pws_files() == files_before, label)


r = svc.save_profile("LMU BMW M Hybrid V8.pws", ["ndp"], 2)
check(r["status"] == "changed", "écarts affichés ≠ écarts réels : « changed »")
untouched("… profil non modifié, pas de sauvegarde inutile")
r = svc.save_profile("LMU Peugeot 9X8.pws", ["ffb"], 3)
check(r["status"] == "refused", "ce n'est pas le profil actif : refusé")
svc._lock_reason = "anomalie simulée"
r = svc.save_profile("LMU BMW M Hybrid V8.pws", ["ffb"], 4)
check(r["status"] == "locked", "verrou d'anomalie : l'enregistrement du .pws est bloqué aussi")
svc._lock_reason = ""
untouched("… profil toujours intact")
world.plugged = False
svc.cycle()
r = svc.save_profile("LMU BMW M Hybrid V8.pws", ["ffb"], 5)
check(r["status"] == "absent", "base débranchée : refusé")
world.plugged = True
svc.cycle()
untouched("… profil toujours intact")

print("\nFormats inattendus : refus avant toute écriture")
amb = SETTINGS_DIR / "Ambigu.pws"
amb.write_bytes(pws_bytes(tuning_json=json.dumps(TUNING, separators=(",", ":"))[:-1] + ',"FF":9}'))
flt = SETTINGS_DIR / "Flottant.pws"
flt.write_bytes(pws_bytes(tuning_json=json.dumps(TUNING, separators=(",", ":")).replace('"FF":60', '"FF":60.0')))
nobk = SETTINGS_DIR / "SansTuning.pws"
nobk.write_bytes(BOM + b'<FanatecProfile>\r\n  <Game/>\r\n</FanatecProfile>\r\n')
for f, label in ((amb, "clé « FF » présente deux fois dans le tuning"), (flt, "valeur flottante « 60.0 »"), (nobk, "pas de bloc <TuningMenuProfile>")):
    before, n = f.read_bytes(), len(backups_of(f.stem))
    try:
        save_profile(f, {"FF": 62})
        ok = False
    except SaveError:
        ok = True
    check(ok and f.read_bytes() == before and len(backups_of(f.stem)) == n, f"{label} : refusé, fichier et sauvegardes intacts")
for p in (amb, flt, nobk):
    p.unlink()

print("\nÉchec de la vérification : restauration")
vic = put("Victime.pws")
vbytes = vic.read_bytes()


def faulty(path, raw, expected, changes):
    raise SaveError("vérification volontairement en échec")


try:
    save_profile(vic, {"FF": 62}, _verify_hook=faulty)
    msg = ""
except SaveError as e:
    msg = str(e)
check("restauré" in msg and vic.read_bytes() == vbytes, "relecture en échec -> profil restauré octet pour octet + erreur affichée")
check(len(backups_of("Victime")) == 1 and backups_of("Victime")[0].read_bytes() == vbytes, "… la sauvegarde existe toujours")
check(not list(SETTINGS_DIR.glob("*.cockpit-tmp")) and not list(SETTINGS_DIR.glob("*.tmp")), "… aucun fichier temporaire laissé")
vic.unlink()

print("\nSauvegardes : 10 gardées par profil")
cyc = put("Cyclique.pws")
for i in range(12):
    save_profile(cyc, {"FF": 61 if i % 2 == 0 else 60})
check(len(backups_of("Cyclique")) == 10, "12 enregistrements -> 10 sauvegardes")
cyc.unlink()


# ═══ Identification au démarrage ═════════════════════════════════════════════
print("\nIdentification : retentée tant qu'aucun profil n'est identifié")
for p in SETTINGS_DIR.glob("*.pws"):
    p.unlink()
put("LMU BMW M Hybrid V8.pws")
put("LMU Peugeot 9X8.pws", FF=55, NDP=20)

# S1 : au démarrage la base ne correspond à aucun profil (SEN 2520° au lieu d'AUTO), puis l'app corrige UN réglage
world = World(report_from_display({**PROFILE_DISPLAY, "sen": 2520}))
svc = new_service(world)
check(svc.state["profile"] is None, "au démarrage : aucun profil (SEN 2520° ≠ AUTO du profil)")
tweak(world, svc, "sen", 2530)                       # l'app remet SEN en AUTO : UN seul réglage change (pas un « chargement »)
check(svc.state["event"] == "" and svc.state["profile"] and svc.state["profile"]["file"] == "LMU BMW M Hybrid V8.pws"
      and svc.state["profile"]["method"] == "etat", "la base devient identique à BMW : profil identifié par l'état, sans redémarrer")

# S2 : on identifie seulement tant que NOS écritures n'ont pas déplacé la base
world = World(report_from_display({**PROFILE_DISPLAY, "ffb": 61}))
svc = new_service(world)
check(svc.state["profile"] is None, "départ : FFB 61 ≠ 60, aucun profil")
res = svc._do_write(1, "ffb", 60)                    # une écriture de Cockpit ramène la base EXACTEMENT à BMW
svc.cycle()
check(res["status"] == "ok" and svc.state["profile"] is None,
      "après une écriture de Cockpit : pas d'identification par l'état (un état modifié ressemblerait à un profil par hasard)")

# S3 : reconnexion = nouvelle identification
world.plugged = False
svc.cycle()
world.plugged = True
svc.cycle()
check(svc.state["profile"] and svc.state["profile"]["file"] == "LMU BMW M Hybrid V8.pws",
      "base débranchée puis rebranchée : identifiée à la reconnexion")

# S4 : un profil déjà identifié ne change pas quand on modifie la base
tweak(world, svc, "ffb", 61)
tweak(world, svc, "ndp", 36)
check(svc.state["profile"]["file"] == "LMU BMW M Hybrid V8.pws" and sorted(svc.state["diffs"]) == ["ffb", "ndp"],
      "profil identifié conservé quand la base s'en éloigne (2 écarts)")

# S5 : choix manuel respecté
world = World(report_from_display({**PROFILE_DISPLAY, "ffb": 61}))
svc = new_service(world)
svc.select_profile("LMU Peugeot 9X8.pws")
tweak(world, svc, "ffb", 60)
check(svc.state["profile"]["file"] == "LMU Peugeot 9X8.pws" and svc.state["profile"]["method"] == "manuel",
      "un choix manuel n'est pas écrasé par l'identification automatique")

# ═══ Deux chargements de profil successifs : chacun a son propre « perdues » ═══
print("\nDeux chargements successifs (ex. Aston puis BMW) : « modifications perdues » propre à chaque chargement")
world = World(report_from_display(PROFILE_DISPLAY))
svc = new_service(world)
tweak(world, svc, "ffb", 62)
tweak(world, svc, "ndp", 36)
check(sorted(svc.state["diffs"]) == ["ffb", "ndp"] and svc.state["lost"] == 0, "2 modifications non enregistrées, aucune perte signalée")
# chargement 1 (un autre profil) : les 2 modifications sont perdues
world.report[BY_KEY["ffb"].read_byte], world.report[BY_KEY["ndp"].read_byte] = 55, 20
svc.cycle()
check(svc.state["eventSeq"] == 1 and svc.state["lost"] == 2, "1er chargement : 2 modifications perdues")
# chargement 2 (le profil BMW) : l'état d'avant était celui d'un profil, rien à perdre
world.report[BY_KEY["ffb"].read_byte], world.report[BY_KEY["ndp"].read_byte] = 60, 35
svc.cycle()
check(svc.state["eventSeq"] == 2 and svc.state["lost"] == 0 and svc.state["diffs"] == [],
      "2e chargement : 0 modification perdue (ce n'est pas le « 2 » du 1er chargement) et plus d'écart")


# ═══ T9 — revenir au profil ══════════════════════════════════════════════════
async def revert_scenarios():
    print("\nT9 — revenir au profil (un pas à la fois)")
    for p in SETTINGS_DIR.glob("*.pws"):
        p.unlink()
    put("LMU BMW M Hybrid V8.pws")                     # SEN = AUTO dans ce profil
    put("LMU Peugeot 9X8.pws", FF=55, NDP=20)
    world, ws = World(report_from_display(PROFILE_DISPLAY)), FakeWS()
    svc = new_service(world)
    svc.add_listener(ws)
    check(svc.state["profile"]["file"] == "LMU BMW M Hybrid V8.pws", "profil identifié")
    tweak(world, svc, "ffb", 70)           # 10 pas de 1
    tweak(world, svc, "fei", 100)          # 2 pas de 10
    tweak(world, svc, "ffs", "Linear")     # bascule
    tweak(world, svc, "sen", 2500)         # le profil dit AUTO : jamais écrit
    check(sorted(svc.state["diffs"]) == ["fei", "ffb", "ffs", "sen"], "4 écarts avec le profil")
    svc._queue = asyncio.Queue(maxsize=5)
    writer = asyncio.create_task(svc._writer())
    check(svc.submit_revert("LMU BMW M Hybrid V8.pws", 7) is None, "« revenir au profil » mis en file (une seule tâche)")
    for _ in range(400):
        if [m for m in ws.saves() if m.get("kind") == "revert"]:
            break
        await asyncio.sleep(0.05)
    writer.cancel()
    final = [m for m in ws.saves() if m.get("kind") == "revert"][-1]
    check(final["status"] == "ok" and final["done"] == final["total"] == 13, f"13 pas écrits (10 FFB + 2 FEI + 1 FFS) : {final['message']}")
    check(len(final["skipped"]) == 1 and "SEN" in final["skipped"][0] and "AUTO" in final["skipped"][0],
          f"SEN vers AUTO non écrit, signalé : {final['skipped'][0]}")
    now = decode_report(bytes(world.report))
    check(all(now[k] == PROFILE_DISPLAY[k] for k in now if k != "sen") and now["sen"] == 2500,
          "la base a les valeurs du profil (sauf SEN, laissé à 2500°)")
    check(len(world.tuning_writes) == 13 and all(f[:3] == bytes([0xFF, 0x03, 0x00]) for _, f in world.tuning_writes),
          "13 trames WRITE, toutes FF 03 00")
    state = bytearray(report_from_display({**PROFILE_DISPLAY, "ffb": 70, "fei": 100, "ffs": "Linear", "sen": 2500}))
    one_byte = True
    for _, f in world.tuning_writes:
        diff = [k for k in range(4, 64) if f[k] != state[k - 1]]
        one_byte &= len(diff) == 1
        for k in diff:
            state[k - 1] = f[k]
    check(one_byte, "chaque trame ne change qu'UN octet par rapport à l'état précédent")
    check(svc.state["lock"]["active"] is False, "pas de verrou")

    print("\nRevenir au profil : refus et abandon")
    r = svc.submit_revert("LMU Peugeot 9X8.pws", 8)
    check(r and r["status"] == "refused" and r["kind"] == "revert", "autre profil que l'actif : refusé")
    svc._lock_reason = "x"
    r = svc.submit_revert("LMU BMW M Hybrid V8.pws", 9)
    check(r and r["status"] == "locked", "verrou : refusé")
    svc._lock_reason = ""

    world2, ws2 = World(report_from_display(PROFILE_DISPLAY)), FakeWS()
    svc2 = new_service(world2)
    svc2.add_listener(ws2)
    tweak(world2, svc2, "ffb", 70)
    svc2._queue = asyncio.Queue(maxsize=5)
    writer2 = asyncio.create_task(svc2._writer())
    svc2.submit_revert("LMU BMW M Hybrid V8.pws", 10)
    svc2._epoch += 1                                    # l'app recharge un profil avant que ça commence
    await asyncio.sleep(0.8)
    writer2.cancel()
    last = [m for m in ws2.saves() if m.get("kind") == "revert"][-1]
    check(last["status"] == "dropped" and len(world2.tuning_writes) == 0, "profil rechargé par l'app : opération abandonnée, rien écrit")


asyncio.run(revert_scenarios())

print()
if failures:
    print(f"{len(failures)} ÉCHEC(S) :")
    for f in failures:
        print("  -", f)
    sys.exit(1)
print("TOUS LES TESTS PASSENT")
