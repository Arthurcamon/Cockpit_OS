"""Essai manuel (chantier combiné iPad, phase 2) : Le Mans Ultimate accepte-t-il les touches simulées ?

À LANCER SOI-MÊME, jeu ouvert, voiture en piste ou au garage (pas dans un menu) :
    python tests/manuel/essai_touches_lmu.py               # touche « h » (phares), les deux méthodes
    python tests/manuel/essai_touches_lmu.py --touche l    # autre touche (celle assignée dans LMU)
    python tests/manuel/essai_touches_lmu.py --mode scan   # une seule méthode : vk | scan | both

Déroulement : compte à rebours (basculez sur la fenêtre de LMU pendant ce temps), puis la touche est envoyée
avec la méthode 1, pause, puis avec la méthode 2. Regardez ce qui se passe dans le jeu (les phares s'allument ?).
  - Méthode « vk »   : touche virtuelle (comme pynput, utilisé aujourd'hui par l'onglet Remote).
  - Méthode « scan » : code de balayage matériel (SendInput + KEYEVENTF_SCANCODE). Beaucoup de jeux qui lisent le
                       clavier en DirectInput ignorent la méthode « vk » mais acceptent celle-ci.
Si le serveur Cockpit OS tourne (port 8000) et que le plugin SimHub est actif, le script lit aussi l'état des phares
dans la télémétrie avant / après chaque envoi (`headlightsOn`) pour confirmer automatiquement.

Ce script n'envoie QUE la touche demandée (appui 80 ms puis relâchement), rien d'autre, et uniquement sous Windows.
"""
import argparse
import ctypes
import json
import sys
import time
import urllib.request
from ctypes import wintypes

if sys.platform != "win32":
    sys.exit("Windows uniquement.")

user32 = ctypes.WinDLL("user32", use_last_error=True)
INPUT_KEYBOARD = 1
KEYEVENTF_KEYUP = 0x0002
KEYEVENTF_SCANCODE = 0x0008
MAPVK_VK_TO_VSC = 0


class KEYBDINPUT(ctypes.Structure):
    _fields_ = [("wVk", wintypes.WORD), ("wScan", wintypes.WORD), ("dwFlags", wintypes.DWORD),
                ("time", wintypes.DWORD), ("dwExtraInfo", ctypes.POINTER(ctypes.c_ulong))]


class _INPUTunion(ctypes.Union):
    _fields_ = [("ki", KEYBDINPUT), ("pad", ctypes.c_byte * 32)]


class INPUT(ctypes.Structure):
    _fields_ = [("type", wintypes.DWORD), ("u", _INPUTunion)]


def _send(vk: int, scan: int, flags: int) -> None:
    inp = INPUT(type=INPUT_KEYBOARD)
    inp.u.ki = KEYBDINPUT(wVk=vk, wScan=scan, dwFlags=flags, time=0, dwExtraInfo=None)
    if user32.SendInput(1, ctypes.byref(inp), ctypes.sizeof(INPUT)) != 1:
        print("   SendInput a échoué :", ctypes.get_last_error())


def vk_of(touche: str) -> int:
    code = user32.VkKeyScanW(ord(touche))
    if code == -1:
        sys.exit(f"Touche inconnue : {touche!r}")
    return code & 0xFF


def press(touche: str, mode: str, hold: float = 0.08) -> None:
    vk = vk_of(touche)
    scan = user32.MapVirtualKeyW(vk, MAPVK_VK_TO_VSC)
    if mode == "vk":
        _send(vk, 0, 0); time.sleep(hold); _send(vk, 0, KEYEVENTF_KEYUP)
    else:
        _send(0, scan, KEYEVENTF_SCANCODE); time.sleep(hold); _send(0, scan, KEYEVENTF_SCANCODE | KEYEVENTF_KEYUP)


def phares() -> str:
    """État des phares lu dans la télémétrie du serveur local (si disponible)."""
    try:
        with urllib.request.urlopen("http://127.0.0.1:8000/telemetry/latest", timeout=1) as r:
            d = json.loads(r.read().decode("utf-8") or "{}")
        v = d.get("headlightsOn")
        return "inconnu (pas de télémétrie)" if v is None else ("allumés" if v else "éteints")
    except Exception:
        return "inconnu (serveur ou télémétrie indisponible)"


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--touche", default="h", help="touche à envoyer (une lettre / un chiffre), défaut « h »")
    ap.add_argument("--mode", default="both", choices=["vk", "scan", "both"])
    ap.add_argument("--delai", type=int, default=6, help="secondes pour basculer sur LMU (défaut 6)")
    a = ap.parse_args()
    modes = ["vk", "scan"] if a.mode == "both" else [a.mode]

    print(f"Touche « {a.touche} », méthode(s) : {', '.join(modes)}.")
    print(f"Basculez sur la fenêtre de Le Mans Ultimate dans les {a.delai} secondes…")
    for s in range(a.delai, 0, -1):
        print(f"  {s}…", flush=True); time.sleep(1)
    for i, m in enumerate(modes):
        avant = phares()
        print(f"\n[{i + 1}] Méthode « {m} » : envoi de « {a.touche} »   (phares avant : {avant})", flush=True)
        press(a.touche, m)
        time.sleep(1.5)
        print(f"    phares après : {phares()}  →  le jeu a-t-il réagi ?", flush=True)
        if i < len(modes) - 1:
            time.sleep(2.5)
    print("\nTerminé. Notez quelle(s) méthode(s) ont fait réagir le jeu et transmettez-le.")


if __name__ == "__main__":
    main()
