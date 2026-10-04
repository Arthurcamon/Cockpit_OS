"""Fanatec Podium DD1 - spike d'ECRITURE tres prudent (W0 / W1 / W2).

Sous-commandes :
  write-plan      W0 : lecture seule, aucun envoi d'ecriture
  write-identity  W1 : UNE trame WRITE = etat lu, strictement inchange
  write-field     W2/W3 : UNE trame WRITE modifiant UN champ de la liste blanche
  write-battery          phase 1 : un cran sur chaque champ de BATTERY_FIELDS (1 confirmation)
  write-battery-restore  phase 2 : remise aux valeurs d'origine (battery_state.json)

Par defaut TOUT est "a blanc". Il faut --execute + taper ECRIRE pour ecrire.
Ce fichier n'appelle dev.write qu'a UN endroit (send_tuning_write) ; les 4
trames de lecture passent par fanatec_spike.send_report (inchange).
Aucun watch ici, aucune boucle d'ecriture, aucune trame SAVE/RESET/TOGGLE/SELECT.
"""
import argparse
import datetime
import json
import os
import subprocess
import sys
import time

import fanatec_spike as fs

HERE = os.path.dirname(os.path.abspath(__file__))
LOG_DIR = os.path.join(HERE, "logs")
LOCK_PATH = os.path.join(LOG_DIR, "WRITE_LOCK")
W1_PASS_PATH = os.path.join(LOG_DIR, "W1_PASS.json")

WRITE_PREFIX = bytes([0xFF, 0x03, 0x00])
REPORT_LEN = fs.REPORT_LEN

# Liste blanche des champs ecrivables (W2 : INT ; W3 : FFB, NDP, NFR, NIN).
# read_byte = octet du rapport READ ; l'octet de la trame WRITE est read_byte + 1.
# FFB/NDP/NFR/NIN : encodage % direct (confirme en lecture), pas max 5 par ecriture.
WRITE_WHITELIST = {
    "INT": {"read_byte": 20, "min": 1, "max": 5, "max_step": 1},
    "FFB": {"read_byte": 4, "min": 10, "max": 100, "max_step": 5},
    "NDP": {"read_byte": 13, "min": 0, "max": 100, "max_step": 5},
    "NFR": {"read_byte": 14, "min": 0, "max": 100, "max_step": 5},
    "NIN": {"read_byte": 21, "min": 0, "max": 100, "max_step": 5},
    # Ajoutes pour la batterie (write-battery) : un cran a la fois.
    "FOR": {"read_byte": 10, "min": 0, "max": 10, "max_step": 1},   # valeur = % / 10
    "SPR": {"read_byte": 11, "min": 0, "max": 10, "max_step": 1},
    "DPR": {"read_byte": 12, "min": 0, "max": 10, "max_step": 1},
    "FEI": {"read_byte": 17, "min": 0, "max": 100, "max_step": 10},  # 91 ignore par la base : pas de 10
    "BRF": {"read_byte": 15, "min": 0, "max": 100, "max_step": 5},
    "BLI": {"read_byte": 6, "min": 0, "max": 101, "max_step": 1},  # echelle non verifiee (101 max observe)
    # Session 2 (write-battery --fields SEN,FFS,ACP), un cran a la fois :
    # SEN : int8 (signed), deg = 1270 + 10*v ; 126 = AUTO (jamais ecrit) ; min -22 = 1050 deg (plus bas observe)
    "SEN": {"read_byte": 3, "min": -22, "max": 125, "max_step": 1, "signed": True},
    "FFS": {"read_byte": 7, "min": 0, "max": 1, "max_step": 1},     # 0 = Linear, 1 = Peak
    "ACP": {"read_byte": 19, "min": 1, "max": 2, "max_step": 1},    # seules valeurs observees : 1, 2
}


def field_value(spec, byte):
    """Valeur logique d'un octet de champ (int8 pour les champs signes)."""
    return byte - 256 if spec.get("signed") and byte > 127 else byte

# Batterie de test (phase 1) : champs dans cet ordre, un cran chacun. SEN, FFS, ACP exclus.
BATTERY_FIELDS = ["NDP", "NFR", "NIN", "FOR", "SPR", "DPR", "FEI", "BRF", "BLI"]
BATTERY_DELTA = {"FEI": 10}  # cran de test par champ (defaut 1)
BATTERY_STATE_PATH = os.path.join(LOG_DIR, "battery_state.json")

RECOVERY = """
CONSIGNES DE RECUPERATION
 1. Ne relance aucune commande d'ecriture (WRITE_LOCK l'en empeche).
 2. Eteins puis rallume la base (les reglages non sauvegardes en flash
    devraient revenir a l'etat d'avant - non garanti, a verifier).
 3. Rouvre FanaLab, compare avec ta capture / ton preset, reapplique le
    preset ou les valeurs par defaut si besoin.
 4. Lance `read` (fanatec_spike.py) et compare avec le backup_*.json horodate.
 5. Envoie le log complet (trame envoyee, lecture avant/apres, diff).
"""

_writes_done = 0  # garde "une seule ecriture par execution" (relevee par la batterie, bornee au plan)
_max_writes = 1


class Refusal(fs.SpikeError):
    """Refus propre AVANT toute ecriture (n'entraine pas de verrou)."""


def out(msg=""):
    fs.out(msg)


# --------------------------------------------------------------------------
# Validation et unique point d'ecriture
# --------------------------------------------------------------------------
def validate_tuning_frame(frame, baseline, allowed):
    """Leve fs.SpikeError au moindre ecart. Retourne la liste des octets READ modifies."""
    frame, baseline = bytes(frame), bytes(baseline)
    if len(frame) != REPORT_LEN:
        raise fs.SpikeError(f"validateur : longueur {len(frame)} != {REPORT_LEN}")
    if len(baseline) != REPORT_LEN or baseline[:2] != bytes([0xFF, 0x03]):
        raise fs.SpikeError("validateur : baseline invalide (pas une lecture FF 03 de 64 octets)")
    if frame[:3] != WRITE_PREFIX:
        raise fs.SpikeError(
            f"validateur : prefixe {fs.hexline(frame[:3])} refuse (seul FF 03 00 est autorise ; "
            "FF 03 01/03/04/06, col01, LED/ITM/CBP interdits)")
    for rb, spec in allowed.items():
        if spec not in WRITE_WHITELIST.values() or spec["read_byte"] != rb:
            raise fs.SpikeError(f"validateur : octet READ {rb} hors liste blanche")
    if frame[3] != baseline[2]:
        raise fs.SpikeError(f"validateur : frame[3]=0x{frame[3]:02X} != baseline[2]=0x{baseline[2]:02X}")
    changed = []
    for k in range(4, REPORT_LEN):
        rb = k - 1
        before, val = baseline[rb], frame[k]
        if rb in allowed:
            spec = allowed[rb]
            sval, sbefore = field_value(spec, val), field_value(spec, before)
            if not spec["min"] <= sval <= spec["max"]:
                raise fs.SpikeError(f"validateur : octet READ {rb} = {sval} hors plage [{spec['min']}..{spec['max']}]")
            if abs(sval - sbefore) > spec["max_step"]:
                raise fs.SpikeError(f"validateur : octet READ {rb} : pas {sbefore}->{sval} > {spec['max_step']}")
            if val != before:
                changed.append(rb)
        elif val != before:
            raise fs.SpikeError(f"validateur : octet READ {rb} modifie ({before}->{val}) hors liste blanche")
    return changed


def send_tuning_write(dev, frame, baseline, allowed_read_bytes):
    """SEUL point d'ecriture tuning. Valide tout, une seule ecriture par execution."""
    global _writes_done
    if os.path.exists(LOCK_PATH):
        raise Refusal(f"WRITE_LOCK present ({LOCK_PATH}) : ecriture refusee")
    if _writes_done >= _max_writes:
        raise fs.SpikeError(f"limite d'ecritures de cette execution atteinte ({_max_writes}) : refuse")
    validate_tuning_frame(frame, baseline, allowed_read_bytes)
    _writes_done += 1
    frame = bytes(frame)
    out(f"  >> ECRITURE 64 o : {fs.hexline(frame)}")
    n = dev.write(frame)
    if n != REPORT_LEN:
        raise fs.SpikeError(f"ecriture : write() a renvoye {n} (attendu {REPORT_LEN}) ; pas de variante 65 octets")
    return n


# --------------------------------------------------------------------------
# Utilitaires
# --------------------------------------------------------------------------
def stamp():
    return datetime.datetime.now().strftime("%Y-%m-%d_%H%M%S")


def decode_readable(rep):
    """Liste de (nom, brut, texte) pour les champs confirmes/connus."""
    rows = []
    for octet in range(2, 26):
        name, _ = fs.REPORT_FIELDS[octet]
        v = rep[octet]
        if octet == 3:
            txt = fs.sen_text(v)
        elif octet in (4, 13, 14, 21):
            txt = f"{v} %"
        elif octet in (10, 11, 12):
            txt = f"{v * 10} %"
        elif octet == 7:
            txt = {0: "Linear", 1: "Peak"}.get(v, f"? ({v})")
        else:
            txt = f"{v} (brut)"
        rows.append((name, octet, v, txt))
    return rows


def show_decoded(rep):
    out(f"\n{'champ':<17}{'octet':>6}{'dec':>6}  lecture FanaLab-comparable")
    for name, octet, v, txt in decode_readable(rep):
        out(f"{name:<17}{octet:>6}{v:>6}  {txt}")


def fresh_read(dev):
    """Vide les rapports col03 en attente avant de demander une lecture : sans ca, une lecture
    peut renvoyer un rapport perime (reponse ou notification restee dans la file), ce qui
    faisait croire a un retard qui augmentait a chaque ecriture. Lecture seule."""
    drained = 0
    while drained < 200:
        stale = dev.read(REPORT_LEN, 1)  # 1 ms : timeout 0 = lecture BLOQUANTE avec hidapi
        if not stale:
            break
        drained += 1
    if drained:
        out(f"  ({drained} rapport(s) en attente ignore(s) avant la lecture)")
    return fs.do_tuning_read(dev)


def stable_read(dev):
    a = fresh_read(dev)
    time.sleep(0.5)
    b = fresh_read(dev)
    if a != b:
        diff = [i for i in range(REPORT_LEN) if a[i] != b[i]]
        out(f"  lectures differentes aux octets {diff}")
        raise Refusal("l'etat bouge (FanaLab ou autre le modifie ?), ne touche a rien")
    return b


def make_backup(rep):
    os.makedirs(LOG_DIR, exist_ok=True)
    base = os.path.join(LOG_DIR, f"backup_{stamp()}")
    path, n = base + ".json", 1
    while os.path.exists(path):  # ne jamais ecraser
        n += 1
        path = f"{base}_{n}.json"
    data = {
        "timestamp": datetime.datetime.now().isoformat(timespec="milliseconds"),
        "raw": list(rep),
        "raw_hex": fs.hexline(rep),
        "decoded": {f"{name}@{octet}": {"raw": v, "text": txt} for name, octet, v, txt in decode_readable(rep)},
    }
    with open(path, "x", encoding="utf-8") as f:
        json.dump(data, f, indent=2, ensure_ascii=False)
    out(f"backup ecrit : {path}")
    return path


def identity_frame(baseline):
    f = bytearray(REPORT_LEN)
    f[0], f[1], f[2] = 0xFF, 0x03, 0x00
    f[3] = baseline[2]
    for k in range(4, REPORT_LEN):
        f[k] = baseline[k - 1]
    return bytes(f)


def create_lock(reason):
    os.makedirs(LOG_DIR, exist_ok=True)
    with open(LOCK_PATH, "a", encoding="utf-8") as f:
        f.write(f"{datetime.datetime.now().isoformat(timespec='seconds')}  {reason}\n")
    out(f"\nVERROU cree : {LOCK_PATH}  (supprime-le a la main quand tu es sur)")
    out(RECOVERY)


def check_lock():
    if os.path.exists(LOCK_PATH):
        raise Refusal(f"WRITE_LOCK present : {LOCK_PATH}\n" + open(LOCK_PATH, encoding="utf-8").read())


def fanalab_processes():
    try:
        res = subprocess.run(["tasklist", "/FO", "CSV", "/NH"], capture_output=True, text=True, timeout=15)
    except (OSError, subprocess.SubprocessError) as e:
        out(f"  (tasklist indisponible : {e!r})")
        return None
    names = []
    for line in res.stdout.splitlines():
        parts = line.strip().strip('"').split('","')
        if parts and "fana" in parts[0].lower():
            names.append(parts[0])
    return names


def fanalab_check(execute):
    names = fanalab_processes()
    if names is None:
        out("Controle FanaLab impossible (tasklist). FERME FanaLab / l'app Fanatec avant W1 et W2.")
        return
    if names:
        out(f"Processus contenant 'fana' detectes : {', '.join(sorted(set(names)))}")
        out("ATTENTION : FanaLab / l'app Fanatec doit etre FERMEE pendant W1 et W2 (elle pourrait reecrire son etat).")
        if execute:
            if input("Ils tournent encore. Tape OUI pour continuer quand meme : ").strip() != "OUI":
                raise Refusal("annule (processus Fanatec encore actif)")
    else:
        out("Aucun processus contenant 'fana' detecte (nom exact inconnu : verifie a la main que FanaLab est fermee).")


def confirm_write(summary_lines):
    if not sys.stdin.isatty():
        raise Refusal("entree non interactive : --execute refuse")
    out("\n=== RESUME AVANT ECRITURE ===")
    for line in summary_lines:
        out("  " + line)
    if input("Tape exactement ECRIRE pour envoyer : ").strip() != "ECRIRE":
        raise Refusal("annule par l'utilisateur")


VERIFY_MAX_WAIT = 3.0  # secondes max avant de conclure qu'une ecriture n'est pas visible
VERIFY_PERIOD = 0.3


def read_after_write(dev, expected=None):
    """Relit toutes les 300 ms. Sans `expected` : 3 lectures (ancien comportement).
    Avec `expected` (64 octets attendus) : s'arrete des que la lecture correspond,
    puis confirme par une relecture ; sinon abandonne apres VERIFY_MAX_WAIT s
    (le diff est ensuite juge par l'appelant). Certains champs (ex. FOR) sont
    visibles avec plus de 0,9 s de retard."""
    reads, t0 = [], time.monotonic()
    if expected is None:
        for _ in range(3):
            time.sleep(VERIFY_PERIOD)
            reads.append(fresh_read(dev))
        if not (reads[0] == reads[1] == reads[2]):
            out("  ATTENTION : les 3 relectures different entre elles")
            for i, r in enumerate(reads):
                out(f"  relecture {i + 1} :")
                fs.dump64(r)
        return reads[-1]
    expected = bytes(expected)
    matched_at = None
    while time.monotonic() - t0 < VERIFY_MAX_WAIT:
        time.sleep(VERIFY_PERIOD)
        r = fresh_read(dev)
        reads.append(r)
        if r == expected:
            matched_at = time.monotonic() - t0
            time.sleep(VERIFY_PERIOD)  # confirmation de stabilite
            reads.append(fresh_read(dev))
            break
    if matched_at is not None:
        out(f"  ecriture visible apres ~{matched_at * 1000:.0f} ms ({len(reads)} lectures)")
        if reads[-1] != expected:
            out("  ATTENTION : l'etat a change apres la premiere lecture conforme")
    else:
        out(f"  ecriture NON visible apres {VERIFY_MAX_WAIT:.1f} s ({len(reads)} lectures)")
    return reads[-1]


def with_byte(base, read_byte, value):
    b = bytearray(base)
    b[read_byte] = value
    return bytes(b)


def diff_report(before, after):
    diffs = [i for i in range(REPORT_LEN) if before[i] != after[i]]
    out("\nDIFF avant -> apres (octets de lecture) :")
    if not diffs:
        out("  aucune difference")
    for i in diffs:
        name = fs.BYTE_TO_FIELD.get(i, "?")
        out(f"  octet {i:02d} [{name}] : 0x{before[i]:02X} ({before[i]}) -> 0x{after[i]:02X} ({after[i]})")
    return diffs


# --------------------------------------------------------------------------
# W0 - write-plan
# --------------------------------------------------------------------------
def cmd_plan(args):
    if os.path.exists(LOCK_PATH):
        out(f"(info) WRITE_LOCK present : {LOCK_PATH}")
    dev = fs.open_col03(args.pid)
    try:
        base = stable_read(dev)
    finally:
        dev.close()
    out("\nLecture stable (2 lectures identiques) :")
    fs.dump64(base)
    make_backup(base)
    show_decoded(base)
    frame = identity_frame(base)
    changed = validate_tuning_frame(frame, base, {})
    out("\nTrame WRITE 'identite' (64 octets) :")
    fs.dump64(frame)
    out("\nCote a cote (ecriture[k] = lecture[k-1] pour k >= 4 : decalage d'un octet) :")
    shifted = bytes([0x00]) + base[:-1]
    for a in range(0, REPORT_LEN, 16):
        b = a + 15
        out(f"  READ         [{a:02d}-{b:02d}] {fs.hexline(base[a:b + 1])}")
        out(f"  READ decale  [{a:02d}-{b:02d}] {fs.hexline(shifted[a:b + 1])}")
        out(f"  WRITE        [{a:02d}-{b:02d}] {fs.hexline(frame[a:b + 1])}")
        out("")
    out(f"Validateur (allowed vide) : OK, octets modifies = {changed}")
    out(f"read[63] (non recopie) = 0x{base[63]:02X}" + ("  <-- NON NUL" if base[63] else "  (nul)"))
    spec = WRITE_WHITELIST["INT"]
    out(f"\nW2 modifierait l'octet de trame {spec['read_byte'] + 1} ; "
        f"INT courant lu a l'octet {spec['read_byte']} = {base[spec['read_byte']]} "
        f"(plage {spec['min']}..{spec['max']}, pas max {spec['max_step']})")
    fanalab_check(False)
    out("\nW0 termine : aucune trame d'ecriture envoyee.")


# --------------------------------------------------------------------------
# W1 - write-identity
# --------------------------------------------------------------------------
def cmd_identity(args):
    check_lock()
    if args.execute:
        fanalab_check(True)
    else:
        fanalab_check(False)
    dev = fs.open_col03(args.pid)
    try:
        base = stable_read(dev)
        make_backup(base)
        frame = identity_frame(base)
        validate_tuning_frame(frame, base, {})
        out("\nTrame identite qui serait envoyee :")
        fs.dump64(frame)
        if not args.execute:
            out("\nA BLANC : rien envoye. Relance avec --execute pour ecrire.")
            return
        confirm_write(["trame : WRITE identite (etat lu, strictement inchange)",
                       "octet modifie : aucun", f"FF 03 00 {baseline_dev(base)} ..."])
        send_tuning_write(dev, frame, base, {})
        after = read_after_write(dev, expected=base)
    finally:
        dev.close()
    out("\nLecture avant :")
    fs.dump64(base)
    out("Lecture apres :")
    fs.dump64(after)
    diffs = diff_report(base, after)
    if diffs:
        raise fs.SpikeError(f"W1 FAIL : {len(diffs)} octet(s) different(s) apres l'ecriture identite")
    with open(W1_PASS_PATH, "w", encoding="utf-8") as f:
        json.dump({"timestamp": datetime.datetime.now().isoformat(timespec="seconds"),
                   "backup": sorted(p for p in os.listdir(LOG_DIR) if p.startswith("backup_"))[-1]}, f, indent=2)
    out("\nW1 OK (64 octets identiques). Verifie dans FanaLab (rouverte) que rien n'a bouge avant W2.")


def baseline_dev(base):
    return f"{base[2]:02X}"


# --------------------------------------------------------------------------
# W2 - write-field INT
# --------------------------------------------------------------------------
def cmd_field(args):
    check_lock()
    if not os.path.exists(W1_PASS_PATH):
        raise Refusal("W1_PASS.json absent : lance d'abord W1 (write-identity) avec succes")
    spec = WRITE_WHITELIST.get(args.field)
    if spec is None:
        raise Refusal(f"champ {args.field} hors liste blanche")
    n, m = args.expect_current, args.value
    if not spec["min"] <= m <= spec["max"]:
        raise Refusal(f"valeur {m} hors plage [{spec['min']}..{spec['max']}]")
    if abs(m - n) > spec["max_step"]:
        raise Refusal(f"|{m} - {n}| > pas max {spec['max_step']}")
    if m == n:
        raise Refusal("valeur identique a la valeur courante attendue : rien a ecrire")
    fanalab_check(args.execute)
    rb = spec["read_byte"]
    dev = fs.open_col03(args.pid)
    try:
        base = stable_read(dev)
        make_backup(base)
        show_decoded(base)
        if base[rb] != n:
            raise Refusal(f"{args.field} lu = {base[rb]} != --expect-current {n} : compare a FanaLab, ne touche a rien")
        frame = bytearray(identity_frame(base))
        frame[rb + 1] = m
        frame = bytes(frame)
        validate_tuning_frame(frame, base, {rb: spec})
        out(f"\nTrame qui serait envoyee (octet {rb + 1} : {n} -> {m}) :")
        fs.dump64(frame)
        if not args.execute:
            out("\nA BLANC : rien envoye. Relance avec --execute pour ecrire.")
            return
        confirm_write([f"champ : {args.field} (octet READ {rb}, octet trame {rb + 1})",
                       f"avant -> apres : {n} -> {m}", "trame : " + fs.hexline(frame[:8]) + " ..."])
        send_tuning_write(dev, frame, base, {rb: spec})
        after = read_after_write(dev, expected=with_byte(base, rb, m))
    finally:
        dev.close()
    out("\nLecture avant :")
    fs.dump64(base)
    out("Lecture apres :")
    fs.dump64(after)
    diffs = diff_report(base, after)
    if diffs != [rb] or after[rb] != m:
        raise fs.SpikeError(f"W2 FAIL : attendu uniquement octet {rb} = {m}, obtenu diff {diffs}")
    out(f"\nW2 OK. Valeur d'origine : {n}. Backup : dans {LOG_DIR} (backup_*.json le plus recent).")
    out(f'Pour remettre (PowerShell) : & "{sys.executable}" "{os.path.abspath(__file__)}" '
        f"write-field {args.field} --expect-current {m} --value {n} --execute")


# --------------------------------------------------------------------------
# Batterie : phase 1 (write-battery) et phase 2 (write-battery-restore)
# --------------------------------------------------------------------------
def save_state(state):
    tmp = BATTERY_STATE_PATH + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(state, f, indent=2)
    os.replace(tmp, BATTERY_STATE_PATH)


def apply_steps(dev, base, steps, state=None, mark=None):
    """Ecrit chaque etape (champ, valeur) une par une, en verifiant chaque relecture.
    Toute anomalie leve fs.SpikeError (verrou en mode execute) : on ne corrige rien."""
    global _max_writes
    _max_writes = len(steps)
    for idx, (field, new) in enumerate(steps, 1):
        spec = WRITE_WHITELIST[field]
        rb = spec["read_byte"]
        old = base[rb]
        out(f"\n--- etape {idx}/{len(steps)} : {field} (octet {rb}) {old} -> {new}")
        frame = bytearray(identity_frame(base))
        frame[rb + 1] = new
        frame = bytes(frame)
        send_tuning_write(dev, frame, base, {rb: spec})
        after = read_after_write(dev, expected=with_byte(base, rb, new))
        diffs = diff_report(base, after)
        if diffs != [rb] or after[rb] != new:
            raise fs.SpikeError(
                f"etape {idx} ({field}) FAIL : attendu uniquement octet {rb} = {new}, obtenu diff {diffs}. "
                "Les etapes precedentes restent appliquees (voir battery_state.json).")
        if state is not None and mark is not None:
            mark(state, idx - 1)
        base = after
    return base


def cmd_battery(args):
    fields = [f.strip().upper() for f in args.fields.split(",") if f.strip()]
    bad = [f for f in fields if f not in WRITE_WHITELIST]
    if bad or not fields or len(set(fields)) != len(fields):
        raise Refusal(f"--fields invalide ({bad or 'vide/doublons'}) ; champs possibles : {sorted(WRITE_WHITELIST)}")
    check_lock()
    if not os.path.exists(W1_PASS_PATH):
        raise Refusal("W1_PASS.json absent : lance d'abord W1 (write-identity) avec succes")
    if os.path.exists(BATTERY_STATE_PATH):
        raise Refusal(f"{BATTERY_STATE_PATH} existe : lance write-battery-restore d'abord (ou verifie l'etat)")
    fanalab_check(args.execute)
    dev = fs.open_col03(args.pid)
    try:
        base = stable_read(dev)
        backup = make_backup(base)
        show_decoded(base)
        steps = []
        for f in fields:
            spec = WRITE_WHITELIST[f]
            rb = spec["read_byte"]
            v = field_value(spec, base[rb])
            if not spec["min"] <= v <= spec["max"]:
                raise Refusal(f"{f} lu = {v} hors plage [{spec['min']}..{spec['max']}] "
                              "(SEN en AUTO ? passe-le en valeur fixe dans FanaLab) : ne touche a rien")
            d = BATTERY_DELTA.get(f, 1)
            nv = v + d if v + d <= spec["max"] else v - d
            if nv < spec["min"]:
                raise Refusal(f"{f} : aucune valeur voisine valide pour {v}")
            steps.append((f, nv & 0xFF))  # octet brut (complement a 2 pour SEN)
        out("\nPLAN phase 1 (un cran par champ, dans cet ordre) :")
        for f, nv in steps:
            rb = WRITE_WHITELIST[f]["read_byte"]
            extra = f"   ({fs.sen_text(base[rb])} -> {fs.sen_text(nv)})" if f == "SEN" else ""
            out(f"  {f:<4} octet {rb:>2} : {base[rb]:>3} -> {nv:>3}{extra}")
        for f, nv in steps:  # pre-validation de toutes les trames, sans ecrire
            spec = WRITE_WHITELIST[f]
            fr = bytearray(identity_frame(base))
            fr[spec["read_byte"] + 1] = nv
            validate_tuning_frame(bytes(fr), base, {spec["read_byte"]: spec})
        if not args.execute:
            out("\nA BLANC : rien envoye. Relance avec --execute pour ecrire.")
            return
        confirm_write([f"{len(steps)} ecritures, une par champ, dans l'ordre du plan ci-dessus",
                       "arret + verrou a la premiere anomalie ; aucune auto-restauration",
                       f"backup : {backup}"])
        state = {"timestamp": datetime.datetime.now().isoformat(timespec="seconds"),
                 "backup": backup, "raw_before": list(base), "status": "phase1_started",
                 "steps": [{"field": f, "read_byte": WRITE_WHITELIST[f]["read_byte"],
                            "before": base[WRITE_WHITELIST[f]["read_byte"]], "after": nv, "applied": False}
                           for f, nv in steps]}
        save_state(state)

        def mark(st, i):
            st["steps"][i]["applied"] = True
            save_state(st)
        final = apply_steps(dev, base, steps, state, mark)
    finally:
        dev.close()
    state["status"] = "phase1_applied"
    save_state(state)
    out("\nPHASE 1 OK : tous les champs ont ete modifies et relus.")
    out("Rouvre FanaLab et verifie que chaque champ affiche la nouvelle valeur :")
    for s in state["steps"]:
        out(f"  {s['field']:<4} {s['before']} -> {s['after']}")
    out("\nFerme FanaLab, puis phase 2 (remise a l'etat d'origine) :")
    out(f'& "{sys.executable}" "{os.path.abspath(__file__)}" write-battery-restore --execute')


def cmd_battery_restore(args):
    check_lock()
    if not os.path.exists(BATTERY_STATE_PATH):
        raise Refusal("battery_state.json absent : rien a restaurer")
    with open(BATTERY_STATE_PATH, encoding="utf-8") as f:
        state = json.load(f)
    applied = [s for s in state["steps"] if s["applied"]]
    if not applied:
        raise Refusal("aucune etape appliquee dans battery_state.json : rien a restaurer")
    fanalab_check(args.execute)
    dev = fs.open_col03(args.pid)
    try:
        base = stable_read(dev)
        make_backup(base)
        bad = [s for s in applied if base[s["read_byte"]] != s["after"]]
        if bad:
            raise Refusal("valeurs differentes de celles attendues apres la phase 1 : "
                          + ", ".join(f"{s['field']} lu={base[s['read_byte']]} attendu={s['after']}" for s in bad))
        steps = [(s["field"], s["before"]) for s in applied]
        out("\nPLAN phase 2 (remise aux valeurs d'origine) :")
        for s in applied:
            out(f"  {s['field']:<4} octet {s['read_byte']:>2} : {s['after']:>3} -> {s['before']:>3}")
        for f, v in steps:
            spec = WRITE_WHITELIST[f]
            fr = bytearray(identity_frame(base))
            fr[spec["read_byte"] + 1] = v
            validate_tuning_frame(bytes(fr), base, {spec["read_byte"]: spec})
        if not args.execute:
            out("\nA BLANC : rien envoye. Relance avec --execute pour ecrire.")
            return
        confirm_write([f"{len(steps)} ecritures de restauration, dans l'ordre du plan ci-dessus",
                       "arret + verrou a la premiere anomalie"])
        final = apply_steps(dev, base, steps)
    finally:
        dev.close()
    orig = bytes(state["raw_before"])
    diffs = [i for i in range(REPORT_LEN) if orig[i] != final[i]]
    out("\nComparaison finale avec l'etat d'avant la phase 1 :")
    out("  identique" if not diffs else "  differences aux octets " + str(diffs))
    done = os.path.join(LOG_DIR, f"battery_state_restored_{stamp()}.json")
    os.replace(BATTERY_STATE_PATH, done)
    out(f"\nPHASE 2 OK. Etat range dans {done}")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    for name, fn in (("write-plan", cmd_plan), ("write-identity", cmd_identity), ("write-field", cmd_field),
                     ("write-battery", cmd_battery), ("write-battery-restore", cmd_battery_restore)):
        p = sub.add_parser(name)
        p.set_defaults(fn=fn)
        p.add_argument("--pid", type=lambda s: int(s, 0), default=None)
        if name != "write-plan":
            p.add_argument("--execute", action="store_true", help="ecrire pour de vrai (+ confirmation ECRIRE)")
        if name == "write-battery":
            p.add_argument("--fields", default=",".join(BATTERY_FIELDS),
                           help="champs de la batterie, separes par des virgules (defaut : session 1)")
        if name == "write-field":
            # les champs signes (SEN) ne passent que par la batterie
            p.add_argument("field", choices=sorted(k for k, s in WRITE_WHITELIST.items() if not s.get("signed")))
            p.add_argument("--expect-current", type=int, required=True)
            p.add_argument("--value", type=int, required=True)
    args = ap.parse_args()
    args.execute = getattr(args, "execute", False)

    os.makedirs(LOG_DIR, exist_ok=True)
    tee = fs.Tee(os.path.join(LOG_DIR, f"spike_{stamp()}_{args.cmd}.txt"))
    fs.out = tee
    code = 0
    try:
        out(f"# fanatec_write_spike {args.cmd} execute={args.execute} - {stamp()}")
        args.fn(args)
    except Refusal as e:
        out(f"\nREFUS (rien envoye) : {e}")
        code = 2
    except (fs.SpikeError, OSError, IOError) as e:
        out(f"\nECHEC : {e}")
        if args.execute:
            create_lock(str(e))
        code = 1
    finally:
        tee.close()
    sys.exit(code)


if __name__ == "__main__":
    main()
