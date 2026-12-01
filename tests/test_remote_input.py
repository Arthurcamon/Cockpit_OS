"""Onglet Remote — clic gauche maintenu et traitement non bloquant — tests SANS clic réel.

Les contrôleurs pynput sont remplacés par des enregistreurs : aucun évènement n'est envoyé au PC.

Lancer :  python tests/test_remote_input.py
"""
import asyncio
import sys
import threading
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from core import remote as remote_mod                                   # noqa: E402
from services import remote_input as ri                                  # noqa: E402

failures = []


def check(cond, label):
    print(("  OK   " if cond else "  ÉCHEC ") + label)
    if not cond:
        failures.append(label)


class FakeMouse:
    def __init__(self, fail_press=False):
        self.events, self.fail_press = [], fail_press
        self._lock = threading.Lock()

    def press(self, button):
        if self.fail_press:
            raise OSError("press impossible")
        with self._lock:
            self.events.append((time.monotonic(), "press", button))

    def release(self, button):
        with self._lock:
            self.events.append((time.monotonic(), "release", button))


def new_service(mouse):
    svc = ri.RemoteInputService()
    svc._mouse = mouse
    return svc


print("\nClic gauche : le bouton reste enfoncé (jeux qui lisent la souris une fois par image)")
m = FakeMouse()
svc = new_service(m)
svc.click("left")
(t_press, k1, b1), (t_release, k2, b2) = m.events
held = t_release - t_press
check([k1, k2] == ["press", "release"] and b1 == b2 == ri.pynput_mouse.Button.left, "appui puis relâchement du bouton gauche")
check(held >= 0.05, f"bouton maintenu {held * 1000:.0f} ms (avant : quelques microsecondes)")
m2 = FakeMouse()
new_service(m2).click("right")
check(m2.events[0][2] == ri.pynput_mouse.Button.right, "clic droit : même traitement")

print("\nClics rapprochés : jamais entremêlés")
m3 = FakeMouse()
svc3 = new_service(m3)
threads = [threading.Thread(target=svc3.click, args=("left",)) for _ in range(3)]
for t in threads:
    t.start()
for t in threads:
    t.join()
kinds = [e[1] for e in m3.events]
check(kinds == ["press", "release"] * 3, "3 clics simultanés : press/release/press/release/press/release")

print("\nBouton jamais bloqué enfoncé")
m4 = FakeMouse(fail_press=True)
new_service(m4).click("left")
check([e[1] for e in m4.events] == ["release"], "appui impossible : le relâchement part quand même")


async def dispatch_not_blocking():
    print("\nWebSocket Remote : le clic ne bloque pas la boucle")
    mouse = FakeMouse()
    original = remote_mod.remote_input_service
    remote_mod.remote_input_service = new_service(mouse)
    try:
        t0 = time.monotonic()
        remote_mod._dispatch({"type": "mouse.click", "button": "left"})
        remote_mod._dispatch({"type": "ping"})                    # signe de vie : accepté, sans effet
        remote_mod._dispatch({"type": "mouse.move", "dx": 1, "dy": 1})   # ne doit pas lever d'exception
        returned = time.monotonic() - t0
        check(returned < 0.03, f"_dispatch rend la main en {returned * 1000:.1f} ms (le clic dure ~60 ms dans un thread)")
        await asyncio.sleep(0.2)
        check([e[1] for e in mouse.events] == ["press", "release"], "le clic a bien été exécuté après coup")
    finally:
        remote_mod.remote_input_service = original


asyncio.run(dispatch_not_blocking())

print()
if failures:
    print(f"{len(failures)} ÉCHEC(S) :")
    for f in failures:
        print("  -", f)
    sys.exit(1)
print("TOUS LES TESTS PASSENT")
