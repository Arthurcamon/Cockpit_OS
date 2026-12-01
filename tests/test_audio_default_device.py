"""Volume Windows — le contrôleur suit la sortie audio par défaut (casque Bluetooth) — tests SANS matériel.

De faux périphériques remplacent pycaw : on simule Windows qui change la sortie par défaut (un casque
Bluetooth se connecte) SANS passer par l'app, et on vérifie que le volume suit le nouvel appareil.

Lancer :  python tests/test_audio_default_device.py
"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from services import windows_audio as wa                         # noqa: E402

failures = []


def check(cond, label):
    print(("  OK   " if cond else "  ÉCHEC ") + label)
    if not cond:
        failures.append(label)


class FakeVol:
    def __init__(self, name, level):
        self.name, self.level, self.muted = name, level, False

    def GetMasterVolumeLevelScalar(self):
        return self.level

    def SetMasterVolumeLevelScalar(self, v, _ctx):
        self.level = v

    def GetMute(self):
        return self.muted

    def SetMute(self, m, _ctx):
        self.muted = m


class FakeIface:
    def __init__(self, vol):
        self.vol = vol

    def QueryInterface(self, _iid):
        return self.vol


class FakeDevice:
    def __init__(self, dev_id, vol):
        self.dev_id, self.vol, self.activations = dev_id, vol, 0

    def GetId(self):
        return self.dev_id

    def Activate(self, _iid, _ctx, _params):
        self.activations += 1
        return FakeIface(self.vol)


class FakeEnumerator:
    def __init__(self, default):
        self.default, self.fail = default, False

    def GetDefaultAudioEndpoint(self, flow, role):
        assert (flow, role) == (0, 1), "sortie par défaut = eRender / eMultimedia"
        if self.fail:
            raise OSError("sortie par défaut illisible")
        return self.default


SPEAKERS_ID = "{0.0.0.00000000}.{bfb5d33c-01b8-4664-9828-c9e79f391d7f}"
HEADSET_ID = "{0.0.0.00000000}.{682feda6-5fa3-4a96-8107-07366f5aabef}"
speakers = FakeDevice(SPEAKERS_ID, FakeVol("haut-parleurs", 0.40))
headset = FakeDevice(HEADSET_ID, FakeVol("casque", 0.17))
enum = FakeEnumerator(speakers)


class FakeAudioUtilities:
    @staticmethod
    def GetDeviceEnumerator():
        return enum

    @staticmethod
    def GetSpeakers():
        return speakers


wa.AudioUtilities = FakeAudioUtilities
svc = wa.WindowsAudioService()

print("\nLe contrôleur de volume suit la sortie par défaut")
vc = svc._get_volume_controller()
check(vc is speakers.vol and speakers.activations == 1, "au départ : contrôleur des haut-parleurs")
check(svc._get_volume_controller() is vc and speakers.activations == 1, "sortie inchangée : contrôleur réutilisé (pas de reconstruction à chaque appel)")

enum.default = headset                                   # Windows : le casque Bluetooth devient la sortie par défaut
vc2 = svc._get_volume_controller()
check(vc2 is headset.vol and headset.activations == 1, "casque connecté : le contrôleur est reconstruit sur le casque")
svc._with_volume_controller(lambda c: c.SetMasterVolumeLevelScalar(0.30, None))
check(headset.vol.level == 0.30 and speakers.vol.level == 0.40, "régler le volume agit sur le CASQUE, plus sur les haut-parleurs")
check(svc._with_volume_controller(lambda c: round(c.GetMasterVolumeLevelScalar(), 2)) == 0.30, "la lecture du volume vient du casque")
check(svc._default_output_endpoint_id == HEADSET_ID, "l'appareil par défaut réel est mémorisé")

enum.default = speakers                                  # casque déconnecté : retour aux haut-parleurs
check(svc._get_volume_controller() is speakers.vol, "casque déconnecté : retour au contrôleur des haut-parleurs")

print("\nSortie par défaut momentanément illisible")
enum.fail = True
check(svc._get_volume_controller() is speakers.vol, "avec un contrôleur en cache : on le garde plutôt que de tout casser")
svc._invalidate_volume_controller()
vc3 = svc._get_volume_controller()
check(vc3 is speakers.vol, "sans cache : repli sur GetSpeakers() (comportement d'avant)")
enum.fail = False

print("\nListe des appareils : l'appareil ACTIF est celui que Windows utilise réellement")
svc._cached_real_outputs = [
    {"id": r"SWD\MMDEVAPI" + "\\" + SPEAKERS_ID.upper(), "name": "5 - XV270 V (AMD High Definition Audio Device)", "active": False, "icon": "🔊"},
    {"id": r"SWD\MMDEVAPI" + "\\" + HEADSET_ID.upper(), "name": "Casque (3- WH-1000XM4)", "active": False, "icon": "🎧"},
]
svc._active_output_id = svc._cached_real_outputs[0]["id"]          # l'app croyait encore aux haut-parleurs
enum.default = headset
svc._invalidate_volume_controller()
svc._get_volume_controller()
actifs = {d["name"]: d["active"] for d in svc._get_output_devices_list()}
check(actifs == {"5 - XV270 V (AMD High Definition Audio Device)": False, "Casque (3- WH-1000XM4)": True},
      "casque par défaut : seul le casque est marqué actif (avant : l'app affichait toujours les haut-parleurs)")
enum.default = speakers
svc._get_volume_controller()
actifs = {d["name"]: d["active"] for d in svc._get_output_devices_list()}
check(actifs["5 - XV270 V (AMD High Definition Audio Device)"] and not actifs["Casque (3- WH-1000XM4)"],
      "casque déconnecté : les haut-parleurs redeviennent actifs")

print()
if failures:
    print(f"{len(failures)} ÉCHEC(S) :")
    for f in failures:
        print("  -", f)
    sys.exit(1)
print("TOUS LES TESTS PASSENT")
