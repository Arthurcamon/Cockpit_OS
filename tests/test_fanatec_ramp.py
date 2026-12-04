"""D2b — Changement de rotation PAS À PAS (curseur de l'iPad) : tests SANS matériel (faux Podium DD1, tests/_fanatec_fakes.py).

Vérifie surtout la sécurité : un seul pas de 10° par écriture, cadence respectée, et arrêt immédiat (à la demande, écran parti,
anomalie, valeur changée au volant, profil rechargé, écritures bloquées). Rien n'est envoyé à une vraie base.

Lancer :  python tests/test_fanatec_ramp.py
"""
import asyncio
import os
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(Path(__file__).resolve().parent))

TMP = Path(tempfile.mkdtemp(prefix="fanatec_ramp_test_"))
(TMP / "settings").mkdir()
(TMP / "xml").mkdir()
os.environ["FANATEC_DIR"] = str(TMP)

from fanatec import hid_base, service as service_mod            # noqa: E402
from fanatec.hid_base import FanatecBase                        # noqa: E402
from fanatec.service import FanatecService                      # noqa: E402
from fanatec.settings import BY_KEY, decode_report              # noqa: E402
from _fanatec_fakes import FakeWS, World, make_report           # noqa: E402

service_mod.REOPEN_PERIOD_S = 0.0
hid_base.VERIFY_PERIOD_S = 0.01
SEN = BY_KEY["sen"]
failures = []


def check(cond, label):
    print(("OK   " if cond else "FAIL ") + label)
    if not cond:
        failures.append(label)


def of(ws, kind):
    return [m for m in ws.msgs if m.get("type") == kind]


class Rig:
    """Service + faux matériel + tâche d'écriture."""
    def __init__(self, sen=900, gap=0.02):
        service_mod.WRITE_MIN_GAP_S = gap
        self.world, self.ws = World(make_report(sen=SEN.to_byte(sen))), FakeWS()
        self.svc = FanatecService(base=FanatecBase(hid_module=self.world))
        self.svc.add_listener(self.ws)
        self.svc.cycle()

    async def __aenter__(self):
        self.svc._queue = asyncio.Queue(maxsize=service_mod.WRITE_QUEUE_MAX)
        self.task = asyncio.create_task(self.svc._writer())
        return self

    async def __aexit__(self, *a):
        self.task.cancel()

    def value(self):
        return decode_report(bytes(self.world.report))["sen"]

    def writes(self):
        return [SEN.from_byte(f[SEN.write_byte]) for _, f in self.world.tuning_writes]

    async def result(self, timeout=15.0):
        end = time.monotonic() + timeout
        while not of(self.ws, "fanatec.rampResult") and time.monotonic() < end:
            await asyncio.sleep(0.01)
        got = of(self.ws, "fanatec.rampResult")
        return got[-1] if got else {}

    async def wait_writes(self, n, timeout=10.0):
        end = time.monotonic() + timeout
        while len(self.world.tuning_writes) < n and time.monotonic() < end:
            await asyncio.sleep(0.005)


async def main():
    print("\nTrajet normal, dans les deux sens")
    async with Rig(900, gap=0.25) as r:
        check(r.value() == 900, f"départ à 900 ({r.value()})")
        check(r.svc.submit_ramp("sen", 860, 1, owner=r.ws) is None, "demande acceptée")
        res = await r.result()
        check(res.get("status") == "ok" and r.value() == 860 and res["done"] == 4 and res["total"] == 4, f"900 → 860 : 4 pas, confirmé ({res.get('message')})")
        check(r.writes() == [890, 880, 870, 860], f"une écriture par pas de 10°, jamais de saut ({r.writes()})")
        gaps = [b[0] - a[0] for a, b in zip(r.world.tuning_writes, r.world.tuning_writes[1:])]
        check(min(gaps) >= 0.25, f"cadence : au moins 250 ms entre deux écritures ({min(gaps):.3f} s)")
        progress = [m for m in of(r.ws, "fanatec.ramp") if m["active"]]
        check([m["value"] for m in progress] == [900, 890, 880, 870, 860] and all(m["from"] == 900 and m["target"] == 860 for m in progress), "progression diffusée à chaque pas")
        check(of(r.ws, "fanatec.ramp")[-1]["active"] is False and r.svc.ramp_message() == {"type": "fanatec.ramp", "active": False}, "fin : plus aucun changement actif")
        r.ws.msgs.clear()
        r.svc.submit_ramp("sen", 900, 2, owner=r.ws)
        res = await r.result()
        check(res.get("status") == "ok" and r.value() == 900 and r.writes()[-4:] == [870, 880, 890, 900], "retour 860 → 900 par pas")

    print("\nArrêt à la demande")
    async with Rig(900, gap=0.05) as r:
        r.svc.submit_ramp("sen", 540, 1, owner=r.ws)
        await r.wait_writes(3)
        check(r.svc.cancel_ramp() is True, "arrêt demandé pendant le trajet")
        res = await r.result()
        n = len(r.world.tuning_writes)
        await asyncio.sleep(0.5)
        check(res.get("status") == "cancelled" and len(r.world.tuning_writes) == n and 3 <= n <= 4, f"plus aucune écriture après l'arrêt ({n} pas sur 36)")
        check(r.value() == res.get("value") == 900 - 10 * n, f"la base garde la dernière valeur atteinte ({r.value()})")
        check(r.svc.cancel_ramp() is False and r.svc.submit("sen", r.value() - 10, 9) is None, "ensuite, les réglages ordinaires reprennent")

    print("\nÉcran demandeur parti")
    async with Rig(900, gap=0.05) as r:
        other = FakeWS()
        r.svc.add_listener(other)
        owner = FakeWS()
        r.svc.add_listener(owner)
        r.svc.submit_ramp("sen", 540, 1, owner=owner)
        await r.wait_writes(2)
        r.svc.remove_listener(other)
        await r.wait_writes(4)
        check(r.svc.ramp_message()["active"], "un AUTRE écran qui part n'arrête rien")
        r.svc.remove_listener(owner)
        res = await r.result()
        n = len(r.world.tuning_writes)
        await asyncio.sleep(0.4)
        check(res.get("status") == "cancelled" and "quitté" in res.get("message", "") and len(r.world.tuning_writes) == n < 36, f"l'écran demandeur quitte l'onglet : arrêt ({n} pas)")

    print("\nPendant un changement, le reste attend")
    async with Rig(900, gap=0.05) as r:
        r.svc.submit_ramp("sen", 800, 1, owner=r.ws)
        await r.wait_writes(1)
        a = r.svc.submit("ffb", 61, 2)
        b = r.svc.submit_ramp("sen", 700, 3, owner=r.ws)
        c = r.svc.submit_revert("x.pws", 4)
        check(a and a["status"] == "busy" and b and b["status"] == "busy" and c and c["status"] == "busy", f"réglage, second changement et retour au profil refusés ({a and a['status']}, {b and b['status']}, {c and c['status']})")
        await r.result()
        check(r.value() == 800 and decode_report(bytes(r.world.report))["ffb"] == 60, "seule la rotation a changé")
    async with Rig(900) as r:
        r.svc._queue.put_nowait((1, "ffb", 61, r.svc._epoch))          # un appui encore en file
        b = r.svc.submit_ramp("sen", 700, 2)
        check(b and b["status"] == "busy", "des appuis en attente : changement refusé")

    print("\nValeurs et situations refusées (aucune écriture)")
    async with Rig(900) as r:
        for key, target, why in (("ffb", 70, "réglage autre que la rotation"), ("inconnu", 5, "réglage inconnu"), ("sen", 545, "hors des pas de 10°"),
                                 ("sen", 80, "sous le minimum"), ("sen", 2530, "AUTO"), ("sen", "540", "texte"), ("sen", True, "booléen"), ("sen", None, "vide")):
            res = r.svc.submit_ramp(key, target, 1)
            check(bool(res) and res["status"] == "refused", f"refusé : {why}")
        res = r.svc.submit_ramp("sen", 900, 1)
        check(res and res["status"] == "noop", "valeur déjà atteinte : rien à faire")
        r.svc._lock_reason = "essai"
        res = r.svc.submit_ramp("sen", 800, 1)
        check(res and res["status"] == "locked", "écritures bloquées : refusé")
        r.svc._lock_reason = ""
        r.svc._status = "readonly"
        res = r.svc.submit_ramp("sen", 800, 1)
        check(res and res["status"] == "absent", "base non réglable : refusé")
        check(not r.world.tuning_writes, "aucune trame envoyée à la base")

    print("\nArrêts de sécurité en cours de route")
    async with Rig(900, gap=0.1) as r:
        r.svc.submit_ramp("sen", 540, 1, owner=r.ws)
        await r.wait_writes(2)
        await asyncio.sleep(0.04)
        r.world.report[SEN.read_byte] = SEN.to_byte(1000)               # réglage changé au volant
        r.svc.cycle()
        res = await r.result()
        n = len(r.world.tuning_writes)
        await asyncio.sleep(0.3)
        check(res.get("status") == "stopped" and len(r.world.tuning_writes) == n and r.value() == 1000, f"valeur changée au volant : arrêt, rien n'est réécrit par-dessus ({res.get('message')})")
    async with Rig(900, gap=0.1) as r:
        r.svc.submit_ramp("sen", 540, 1, owner=r.ws)
        await r.wait_writes(2)
        await asyncio.sleep(0.04)
        r.world.report[SEN.read_byte] = SEN.to_byte(1000)               # changé sans que la lecture périodique l'ait vu
        res = await r.result()
        n = len(r.world.tuning_writes)
        check(res.get("status") == "stopped" and r.value() == 1000, f"changement non encore lu : le pas suivant est refusé par la protection « un seul pas » ({n} écritures)")
    async with Rig(900, gap=0.05) as r:
        r.svc.submit_ramp("sen", 540, 1, owner=r.ws)
        await r.wait_writes(2)
        r.world.anomaly = True
        res = await r.result()
        n = len(r.world.tuning_writes)
        await asyncio.sleep(0.3)
        check(res.get("status") == "stopped" and r.svc._lock_reason and len(r.world.tuning_writes) == n < 8, f"anomalie : arrêt et écritures verrouillées ({n} pas)")
    async with Rig(900, gap=0.1) as r:
        r.svc.submit_ramp("sen", 540, 1, owner=r.ws)
        await r.wait_writes(2)
        r.svc._epoch += 1                                               # l'app Fanatec recharge un profil
        res = await r.result()
        check(res.get("status") == "dropped" and len(r.world.tuning_writes) <= 3, f"profil rechargé : abandon ({res.get('message')})")
    async with Rig(900, gap=0.1) as r:
        r.svc.submit_ramp("sen", 540, 1, owner=r.ws)
        await r.wait_writes(2)
        r.world.plugged = False
        res = await r.result()
        check(res.get("status") in ("stopped",) and len(r.world.tuning_writes) <= 3 and not r.svc.ramp_message()["active"], f"base débranchée : arrêt ({res.get('message')})")


asyncio.run(main())
print("RESULTAT:", "TOUT OK" if not failures else f"{len(failures)} ECHEC(S)")
sys.exit(1 if failures else 0)
