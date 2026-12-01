"""AUDIT — performance de RÉFÉRENCE (phase 3, test n°12) : messages par seconde, octets par message et CPU du serveur
au repos / avec 1 client / avec abonnements / avec télémétrie ≈ 25 Hz. AUCUN seuil arbitraire : les chiffres sont
consignés (tests/.output/perf_baseline.json) pour servir de base de comparaison. Services en mode simulation
(modules Windows absents) : le coût réel des services Windows n'est pas représenté.
"""
import asyncio
import collections
import datetime
import json
import os
import time
import urllib.request
from pathlib import Path

import _hermetic as H
from _hermetic import check, note

H.use_sandbox()
import psutil  # noqa: E402
import websockets  # noqa: E402

DUR = float(os.environ.get("AUDIT_PERF_SECONDS", "8"))
srv = H.start_server()
root = psutil.Process(srv.pid)
cache = {}


def tree():
    out = []
    for q in [root] + root.children(recursive=True):
        out.append(cache.setdefault(q.pid, q))
    return out


def cpu_total_percent():
    tot = 0.0
    for q in tree():
        try:
            tot += q.cpu_percent(None)
        except Exception:                                      # noqa: BLE001
            pass
    return tot / (psutil.cpu_count() or 1)


def rss_mb():
    return sum(q.memory_info().rss for q in tree() if q.is_running()) / 1e6


async def client(topics, dur):
    stats = collections.defaultdict(lambda: [0, 0])
    async with websockets.connect(f"{H.WS_BASE}/ws?token={H.TOKEN}", max_size=None) as w:
        if topics:
            await w.send(json.dumps({"type": "subscribe", "topics": topics}))
        cpu_total_percent()
        end = time.time() + dur
        while time.time() < end:
            try:
                m = await asyncio.wait_for(w.recv(), 1)
            except asyncio.TimeoutError:
                continue
            t = json.loads(m).get("type", "?")
            stats[t][0] += 1
            stats[t][1] += len(m)
        return dict(stats), cpu_total_percent()


async def telemetry(dur):
    n = 0
    got = [0, 0]
    stop = time.time() + dur

    def post(i):
        f = {"timestamp": datetime.datetime.now().isoformat(), "gear": "4", "rpm": 7000 + i % 100, "speedKmh": 200.5,
             "standings": [{"position": k, "name": f"Pilote {k}", "gap": 1.2, "isPlayer": k == 0} for k in range(30)]}
        r = urllib.request.Request(H.BASE + "/telemetry/ingest", data=json.dumps(f).encode(), headers={"Content-Type": "application/json"}, method="POST")
        urllib.request.urlopen(r, timeout=3).read()

    async def sender():
        nonlocal n
        while time.time() < stop:
            t0 = time.time()
            await asyncio.to_thread(post, n)
            n += 1
            await asyncio.sleep(max(0, 0.04 - (time.time() - t0)))

    async def reader():
        async with websockets.connect(H.WS_BASE + "/ws/telemetry", max_size=None) as w:
            while time.time() < stop:
                try:
                    m = await asyncio.wait_for(w.recv(), 1)
                    got[0] += 1
                    got[1] += len(m)
                except asyncio.TimeoutError:
                    pass
    cpu_total_percent()
    await asyncio.gather(sender(), reader())
    return n, got, cpu_total_percent()


async def main():
    res = {"duree_par_scenario_s": DUR, "cpu_logiques": psutil.cpu_count()}
    await asyncio.sleep(3)
    cpu_total_percent()
    await asyncio.sleep(5)
    res["repos_sans_client"] = {"cpu_pct_total": round(cpu_total_percent(), 2)}
    for name, topics in (("1 client sans abonnement", []), ("abonné system", ["system"]), ("abonné apps", ["apps"]), ("abonné wifi", ["wifi"]), ("Setup (system+apps+wifi)", ["system", "apps", "wifi"])):
        stats, cpu = await client(topics, DUR)
        res[name] = {"cpu_pct_total": round(cpu, 2), "par_type": {t: {"msg_par_s": round(n / DUR, 2), "octets_par_msg": round(b / n), "Ko_par_s": round(b / DUR / 1024, 2)} for t, (n, b) in stats.items()}}
    n, got, cpu = await telemetry(DUR)
    res["telemetrie ≈ 25 Hz (30 pilotes)"] = {"cpu_pct_total": round(cpu, 2), "trames_envoyees_par_s": round(n / DUR, 1), "trames_recues_par_s": round(got[0] / DUR, 1),
                                               "octets_par_trame": round(got[1] / max(1, got[0])), "Ko_par_s": round(got[1] / DUR / 1024, 1)}
    res["memoire_serveur_Mo"] = round(rss_mb())
    return res


res = asyncio.run(main())
out = Path(os.environ.get("AUDIT_OUT", H.REAL_ROOT / "tests" / ".output")) / "perf_baseline.json"
out.parent.mkdir(parents=True, exist_ok=True)
out.write_text(json.dumps(res, ensure_ascii=False, indent=1), encoding="utf-8")
for k, v in res.items():
    note(f"{k} : {json.dumps(v, ensure_ascii=False)[:230]}")
tele = res["telemetrie ≈ 25 Hz (30 pilotes)"]
check(tele["trames_recues_par_s"] >= tele["trames_envoyees_par_s"] * 0.95, f"aucune trame perdue vers un client lecteur ({tele['trames_recues_par_s']}/{tele['trames_envoyees_par_s']} par s)")
check(res["repos_sans_client"]["cpu_pct_total"] < 5 and res["memoire_serveur_Mo"] < 400, f"serveur au repos : {res['repos_sans_client']['cpu_pct_total']} % du CPU total, {res['memoire_serveur_Mo']} Mo (garde-fou large, pas un seuil de performance)")
note(f"chiffres consignés dans {out}")
H.stop_server()
H.finish()
