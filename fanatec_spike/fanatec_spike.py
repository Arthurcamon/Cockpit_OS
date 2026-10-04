"""Fanatec Podium DD1 - spike de validation LECTURE SEULE (HID col03).

Dependance : pip install hidapi   (fournit `import hid`)

Sous-commandes : list | identify | read | watch [--seconds N]

Le SEUL point d'ecriture est send_report(); il refuse toute trame hors des
4 trames autorisees (voir ALLOWED_FRAMES).
"""
import argparse
import datetime
import os
import sys
import time

try:
    import hid
except ImportError:
    hid = None

VENDOR_ID = 0x0EB7
REPORT_LEN = 64
READ_TIMEOUT_TOTAL = 2.0  # secondes max pour trouver la reponse attendue
WATCH_PERIOD = 0.5        # jamais plus vite
WATCH_DEFAULT, WATCH_MAX = 300, 600

# --- Les 4 seules trames que ce script a le droit d'envoyer -----------------
FRAME_SYS_ENABLE = bytes([0xFF, 0x08, 0x01, 0xFF])
FRAME_SYS_REQUEST = bytes([0xFF, 0x08, 0x02])
FRAME_SYS_DISABLE = bytes([0xFF, 0x08, 0x01, 0x00])
FRAME_TUNING_READ = bytes([0xFF, 0x03, 0x02, 0x00])
ALLOWED_FRAMES = (FRAME_SYS_ENABLE, FRAME_SYS_REQUEST, FRAME_SYS_DISABLE, FRAME_TUNING_READ)

# Table des octets du rapport READ (FF 03 ...) mesuree sur le Podium DD1.
# Les offsets de la doc FanaBridge sont decales de 1 sur ce firmware : les
# donnees commencent a l'octet 2 (et non 3), il n'y a pas de devId.
# Nom avec * = confirme (watch + FanaLab) ; nom avec ? = deduit de la doc
# (octet reel = octet doc - 1), non confirme.
REPORT_FIELDS = {
    2: ("UserSetupIndex*", "numero de profil (doc : devId)"),
    3: ("SEN*", "angle de rotation, int8 : deg = 1270 + 10*v, 126 = AUTO (doc : UserSetupIndex)"),
    4: ("FFB*", "force feedback, % direct (doc : SEN)"),
    5: ("SHO?", "inconnu, constant 0x0A ; absent du menu FanaLab (doc : FF)"),
    6: ("BLI*", "brake level indicator (doc : SHO)"),
    7: ("FFS*", "FFB scale : 0=Linear, 1=Peak (doc : BLI)"),
    8: ("DEA?", "inconnu (doc : LIN)"),
    9: ("DRI?", "inconnu (doc : DEA)"),
    10: ("FOR*", "force effect strength, valeur = % / 10 (doc : DRI)"),
    11: ("SPR*", "spring effect strength, valeur = % / 10 (doc : FOR)"),
    12: ("DPR*", "damper effect strength, valeur = % / 10 (doc : SPR)"),
    13: ("NDP*", "natural damper, % direct (doc : DPR)"),
    14: ("NFR*", "natural friction, % direct (doc : NDP)"),
    15: ("BRF*", "brake force (doc : NFR)"),
    16: ("BRG?", "inconnu, souvent egal au BRF (doc : BRF)"),
    17: ("FEI*", "force effect intensity, direct (doc : BRG)"),
    18: ("MPS?", "inconnu (doc : FEI)"),
    19: ("ACP*", "analogue clutch paddles : 1=Clutch bite point, 2=Clutch/handbrake, 3=Brake/throttle, 4=Analogue axes (doc : MPS)"),
    20: ("INT*", "FFB interpolation filter, direct (doc : APM)"),
    21: ("NIN*", "natural inertia, % direct (doc : INT)"),
    22: ("FUL?", "inconnu (doc : NIN)"),
    23: ("BIL?", "inconnu (doc : FUL)"),
    24: ("ROT?", "inconnu (doc : BIL)"),
    25: ("?", "inconnu (doc : ROT)"),
}
BYTE_TO_FIELD = {o: name for o, (name, _) in REPORT_FIELDS.items()}


def sen_text(v):
    """SEN mesure : int8, degres = 1270 + 10 * int8, 126 (0x7E) = AUTO."""
    if v == 126:
        return "AUTO"
    return f"{1270 + 10 * (v - 256 if v > 127 else v)} deg"

# devices.md (BaseType, indice -> nom). Les codes WheelCode/Module restent bruts
# (devices.md ne donne pas la correspondance code numerique -> nom).
BASE_TYPES = {
    1: "CSWV2 (ClubSport Wheel Base V2)", 2: "CSWV25 (ClubSport Wheel Base V2.5)",
    3: "CSLE_1_0 (CSL Elite rev 1.0)", 4: "CSLE_1_1 (CSL Elite rev 1.1)",
    5: "CSLEPS4 (CSL Elite Base+ PS4)", 6: "PDD1 (Podium Wheel Base DD1)",
    7: "PDD1_PS4 (Podium DD1 PS4)", 8: "PDD2 (Podium Wheel Base DD2)",
    9: "GTDDPRO (GT DD PRO)", 10: "CSLDD (CSL DD)", 11: "CSDD (ClubSport DD)",
    12: "CSDDPlus (ClubSport DD+)", 13: "PDD25 (Podium DD)", 14: "PDD25PLUS (Podium DD+)",
    99: "CSWV1 (ClubSport Wheel Base V1)",
}
MODULES = {0x00: "aucun", 0x01: "PBME (Podium Button Module Endurance)",
           0x02: "PBMR (Podium Button Module Rally)"}


class SpikeError(Exception):
    """Echec d'une etape : on affiche le message et on s'arrete."""


class Tee:
    def __init__(self, path):
        self.f = open(path, "w", encoding="utf-8")

    def __call__(self, msg=""):
        print(msg)
        self.f.write(msg + "\n")
        self.f.flush()

    def close(self):
        self.f.close()


out = print  # remplace par Tee dans main()
quiet_send = False  # True en mode watch : pas d'echo "envoi" a chaque lecture


def hexline(data):
    return " ".join(f"{b:02X}" for b in data)


def dump64(data):
    for i in range(0, len(data), 16):
        out(f"  [{i:02d}-{min(i + 15, len(data) - 1):02d}] {hexline(data[i:i + 16])}")


# --- Unique point d'ecriture -------------------------------------------------
def send_report(dev, payload):
    payload = bytes(payload)
    if len(payload) > REPORT_LEN:
        raise SpikeError(f"send_report: payload trop long ({len(payload)} > {REPORT_LEN})")
    frame = payload.ljust(REPORT_LEN, b"\x00")
    ok = False
    for allowed in ALLOWED_FRAMES:
        if frame[:len(allowed)] == allowed and not any(frame[len(allowed):]):
            ok = True
            break
    if not ok:
        raise SpikeError(f"send_report: trame REFUSEE (non autorisee) : {hexline(frame[:16])} ...")
    if not quiet_send:
        out(f"  >> envoi 64 o : {hexline(frame[:8])} ...")
    n = dev.write(frame)
    if n == REPORT_LEN:
        return "64"
    out(f"  !! write(64 octets) a renvoye {n} (attendu {REPORT_LEN}) ; essai variante 65 octets (0xFF prefixe)")
    n2 = dev.write(bytes([0xFF]) + frame)
    if n2 < 0:
        raise SpikeError(f"ecriture impossible : write(64)={n}, write(65)={n2}")
    out(f"  !! variante 65 octets : write a renvoye {n2}")
    return "65"


# --- Enumeration / ouverture --------------------------------------------------
def require_hid():
    if hid is None:
        raise SpikeError("module `hid` introuvable. Installer : pip install hidapi")


def _s(v):
    return v.decode(errors="replace") if isinstance(v, bytes) else v


def enumerate_fanatec():
    require_hid()
    return list(hid.enumerate(VENDOR_ID, 0))


def is_col03(d):
    return "col03" in _s(d["path"]).lower()


def open_col03(pid_filter=None):
    devs = enumerate_fanatec()
    if not devs:
        raise SpikeError(f"etape enumeration : aucun peripherique HID avec vendor_id 0x{VENDOR_ID:04X}")
    cands = [d for d in devs if is_col03(d) and (pid_filter is None or d["product_id"] == pid_filter)]
    if not cands:
        raise SpikeError("etape selection : aucune collection col03 trouvee (voir `list`)")
    if len({d["product_id"] for d in cands}) > 1:
        raise SpikeError("plusieurs PID avec col03 : relancer avec --pid 0xXXXX. Candidats : "
                         + ", ".join(f"0x{d['product_id']:04X}" for d in cands))
    d = cands[0]
    out(f"col03 retenue : PID=0x{d['product_id']:04X} {_s(d.get('product_string'))!r} path={_s(d['path'])}")
    dev = hid.device()
    try:
        dev.open_path(d["path"])
    except (OSError, IOError, ValueError) as e:
        raise SpikeError(f"etape ouverture (open_path) echouee : {e!r}")
    return dev


def read_until(dev, prefix, total=READ_TIMEOUT_TOTAL):
    """Lit les rapports jusqu'a en trouver un qui commence par `prefix`."""
    deadline = time.monotonic() + total
    while time.monotonic() < deadline:
        left_ms = max(1, int(min(0.25, deadline - time.monotonic()) * 1000))
        data = dev.read(REPORT_LEN, left_ms)
        if not data:
            continue
        data = bytes(data)
        if data[:len(prefix)] == prefix:
            return data
        out(f"  rapport ignore : {hexline(data[:16])}")
    raise SpikeError(f"etape lecture : timeout ({total}s) sans rapport {hexline(prefix)} (code retour read = liste vide)")


def do_tuning_read(dev):
    send_report(dev, FRAME_TUNING_READ)
    return read_until(dev, bytes([0xFF, 0x03]))


# --- Sous-commandes ------------------------------------------------------------
def cmd_list(args):
    devs = enumerate_fanatec()
    out(f"{len(devs)} interface(s) HID avec vendor_id 0x{VENDOR_ID:04X}")
    for d in devs:
        out("-" * 60)
        out(f"product_id       : 0x{d['product_id']:04X}")
        out(f"product_string   : {_s(d.get('product_string'))}")
        out(f"manufacturer     : {_s(d.get('manufacturer_string'))}")
        out(f"path             : {_s(d['path'])}")
        out(f"usage_page/usage : 0x{d.get('usage_page', 0):04X} / 0x{d.get('usage', 0):04X}")
        out(f"interface_number : {d.get('interface_number')}")
        out(f"col03 ?          : {'OUI' if is_col03(d) else 'non'}")
    if not any(is_col03(d) for d in devs):
        out("\nAucune col03 trouvee.")


def cmd_identify(args):
    dev = open_col03(args.pid)
    enabled = False
    try:
        send_report(dev, FRAME_SYS_ENABLE)
        enabled = True
        send_report(dev, FRAME_SYS_REQUEST)
        rep = read_until(dev, bytes([0xFF, 0x08]))
    finally:
        try:
            if enabled:
                send_report(dev, FRAME_SYS_DISABLE)
        finally:
            dev.close()
    out("\nRapport systeme FF 08 brut (64 octets) :")
    dump64(rep)
    b2, b3 = rep[2], rep[3]
    base = BASE_TYPES.get(b2, "inconnu") if b3 == 0 else "non fiable (octet 3 != 0x00)"
    out("\nDecodage :")
    out(f"  octet 2 (BaseType idx) = 0x{b2:02X} ({b2})  octet 3 = 0x{b3:02X}  -> {base}")
    out(f"  octet 0x18 (WheelCode) = 0x{rep[0x18]:02X}  (nom : voir devices.md, non mappe ici)")
    out(f"  octet 0x1F (Module)    = 0x{rep[0x1F]:02X}  -> {MODULES.get(rep[0x1F], 'inconnu')}")


def cmd_read(args):
    dev = open_col03(args.pid)
    try:
        rep = do_tuning_read(dev)
    finally:
        dev.close()
    out("\nReponse READ brute (64 octets) :")
    dump64(rep)
    out(f"\n{'champ':<15}{'octet':>6}{'dec':>6}{'hex':>6}  description")
    for octet in range(2, 26):
        name, desc = REPORT_FIELDS[octet]
        v = rep[octet]
        extra = f"  => {sen_text(v)}" if octet == 3 else ""
        out(f"{name:<15}{octet:>6}{v:>6}{'0x%02X' % v:>6}  {desc}{extra}")
    out("\n(* = confirme sur le materiel ; ? = deduit de la doc avec decalage -1, non confirme)")


def cmd_watch(args):
    global quiet_send
    quiet_send = True
    secs = min(max(args.seconds, 1), WATCH_MAX)
    if args.seconds > WATCH_MAX:
        out(f"--seconds plafonne a {WATCH_MAX}")
    dev = open_col03(args.pid)
    try:
        prev = do_tuning_read(dev)
        out("\nEtat initial :")
        dump64(prev)
        out(f"\nSurveillance {secs}s (Ctrl+C pour arreter). Change dans FanaLab ; le script n'ecrit rien.")
        start = time.monotonic()
        nxt = start + WATCH_PERIOD
        try:
            while time.monotonic() - start < secs:
                time.sleep(max(0.0, nxt - time.monotonic()))
                nxt += WATCH_PERIOD
                cur = do_tuning_read(dev)
                ts = datetime.datetime.now().strftime("%H:%M:%S.%f")[:-3]
                for i in range(REPORT_LEN):
                    if cur[i] != prev[i]:
                        name = BYTE_TO_FIELD.get(i, "?")
                        extra = f"  ({sen_text(prev[i])} -> {sen_text(cur[i])})" if i == 3 else ""
                        out(f"{ts}  octet {i:02d}  0x{prev[i]:02X} ({prev[i]}) -> 0x{cur[i]:02X} ({cur[i]})  [{name}]{extra}")
                prev = cur
        except KeyboardInterrupt:
            out("\nArret (Ctrl+C).")
        out("Fin de la surveillance.")
    finally:
        dev.close()


def main():
    global out
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    for name, fn in (("list", cmd_list), ("identify", cmd_identify), ("read", cmd_read), ("watch", cmd_watch)):
        p = sub.add_parser(name)
        p.set_defaults(fn=fn)
        if name != "list":
            p.add_argument("--pid", type=lambda s: int(s, 0), default=None, help="product id (ex: 0x0006)")
        if name == "watch":
            p.add_argument("--seconds", type=int, default=WATCH_DEFAULT, help=f"defaut {WATCH_DEFAULT}, max {WATCH_MAX}")
    args = ap.parse_args()

    log_dir = os.path.join(os.path.dirname(os.path.abspath(__file__)), "logs")
    os.makedirs(log_dir, exist_ok=True)
    stamp = datetime.datetime.now().strftime("%Y-%m-%d_%H%M%S")
    tee = Tee(os.path.join(log_dir, f"spike_{stamp}_{args.cmd}.txt"))
    out = tee
    try:
        out(f"# fanatec_spike {args.cmd} - {stamp}")
        args.fn(args)
    except SpikeError as e:
        out(f"\nECHEC : {e}")
        sys.exit(1)
    except (OSError, IOError) as e:
        out(f"\nECHEC (erreur HID/OS) : {e!r}")
        sys.exit(1)
    finally:
        tee.close()


if __name__ == "__main__":
    main()
