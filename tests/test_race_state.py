"""S1 — État « course » (LIVE / ATTENTE) décidé par le serveur (docs/ipad/TRANSITIONS.md, T-10 à T-13, T-35, T-36).

  1. La machine d'état seule, avec une fausse horloge (précision à la milliseconde, aucun réseau) ;
  2. le serveur de test : instantané à la connexion, bascules diffusées, réglage « bascules automatiques »,
     forçage de diagnostic, diagnostic HTTP. Les trames sont postées sur /telemetry/ingest comme le fait le plugin.
"""
import asyncio
import copy
import json
import time
import urllib.request

import websockets

from _common import BASE, TOKEN, WS_BASE, check, finish
from core.race_state import CRITERIA, LIVE, STANDBY, RaceStateMachine, evaluate

TIRE = {"carcassTemp": 86.0, "wear": 94.0}
GOOD = {"tires": {c: dict(TIRE) for c in ("fl", "fr", "rl", "rr")},
        "session": {"trackName": "Bahrain", "timeOfDay": "14:32", "timeLeftSeconds": 13272, "type": "Race"},
        "fuel": {"maxCapacity": 110}, "speedKmh": 0, "rpm": 0}      # à l'arrêt, moteur coupé : reste cohérent


def variant(**path_values):
    d = copy.deepcopy(GOOD)
    for path, v in path_values.items():
        keys = path.split("__")
        cur = d
        for k in keys[:-1]:
            cur = cur[k]
        cur[keys[-1]] = v
    return d


# ── 1. Machine d'état, fausse horloge ─────────────────────────────────────────
ok, missing = evaluate(GOOD)
check(ok and missing == [], "trame complète, à l'arrêt moteur coupé (rpm 0, vitesse 0) : cohérente")
# Course au temps : au dernier tour le temps restant passe sous zéro (vu en jeu le 2026-12-04 : -0,2 puis -17,6 s)
for left in (-0.198, -17.6, -600):
    check(evaluate(variant(session__timeLeftSeconds=left))[0], f"temps restant {left} s (dernier tour, après l'arrivée) : toujours en course")
check(evaluate(variant(session__timeLeftSeconds=-3600))[1] == ["temps restant"], "très négatif (-1 h) : valeur sans sens, toujours refusée")

cases = {
    "pneus": variant(tires__rr__carcassTemp=0), "pneus (absent)": variant(tires__fl__carcassTemp=None),
    "circuit": variant(session__trackName=""), "heure de piste": variant(session__timeOfDay=None),
    "capacité du réservoir": variant(fuel__maxCapacity=0), "temps restant": variant(session__timeLeftSeconds=None),
}
for name, frame in cases.items():
    ok, missing = evaluate(frame)
    check(not ok and name.split(" (")[0] in missing, f"critère « {name} » manquant → incohérente ({missing})")
check(evaluate(variant(tires__fl__carcassTemp=345.0))[0], "carcasse reçue en kelvins (345 K = 72 °C) : cohérente")
check(not evaluate(variant(tires__fl__carcassTemp=-273.15))[0], "carcasse à 0 K (−273 °C) : incohérente")
check(not evaluate({})[0] and not evaluate(None)[0], "trame vide ou invalide : incohérente")

m = RaceStateMachine(0.25, 0.25)
check(m.state == STANDBY, "démarrage : ATTENTE (T-12)")
events = []
for ms in (0, 80, 160, 240):
    events.append(m.ingest(GOOD, ms / 1000))
check(events == [None] * 4 and m.state == STANDBY, f"cohérent depuis 240 ms : pas encore LIVE ({events})")
check(m.ingest(GOOD, 0.320) == LIVE and m.state == LIVE, "cohérent depuis 320 ms (≥ 250) : LIVE (T-10)")
check(m.ingest(GOOD, 0.400) is None, "trame suivante : pas de nouvel événement")

m = RaceStateMachine(0.25, 0.25)
m.ingest(GOOD, 0.0); t = m.ingest(GOOD, 0.250)
check(t == LIVE, "pile 250 ms de données cohérentes continues : LIVE")

# LIVE → ATTENTE : silence
m = RaceStateMachine(0.25, 0.25)
for ms in range(0, 400, 80):
    m.ingest(GOOD, ms / 1000)
last = 0.320
check(m.state == LIVE, "LIVE établi")
check(m.tick(last + 0.249) is None and m.state == LIVE, "silence de 249 ms : toujours LIVE")
check(m.tick(last + 0.250) == STANDBY and m.state == STANDBY, "silence de 250 ms : ATTENTE (T-11, T-13)")
# retour : une seule trame cohérente ne suffit pas, il faut 250 ms continues
check(m.ingest(GOOD, 5.000) is None and m.state == STANDBY, "une trame cohérente isolée après le silence : reste en ATTENTE")
check(m.ingest(GOOD, 5.200) is None, "200 ms de données cohérentes : encore ATTENTE")
check(m.ingest(GOOD, 5.260) == LIVE, "260 ms de données cohérentes : LIVE")

# LIVE → ATTENTE : trames incohérentes (des trames arrivent mais ne sont plus bonnes)
m = RaceStateMachine(0.25, 0.25)
for ms in range(0, 400, 80):
    m.ingest(GOOD, ms / 1000)
bad = variant(tires__fl__carcassTemp=None)
check(m.ingest(bad, 0.400) is None and m.state == LIVE, "1re trame incohérente : LIVE (moins de 250 ms)")
check(m.ingest(bad, 0.480) is None, "incohérent depuis 160 ms : LIVE")
check(m.ingest(bad, 0.580) == STANDBY, "incohérent depuis 260 ms : ATTENTE")
check("pneus" in m.missing, f"critère manquant mémorisé pour le diagnostic ({m.missing})")

# Pas de clignotement : trames cohérentes / incohérentes en alternance ne passent jamais LIVE
m = RaceStateMachine(0.25, 0.25); states = []
for i in range(40):
    m.ingest(GOOD if i % 2 == 0 else bad, i * 0.080)
    states.append(m.state)
check(set(states) == {STANDBY}, "alternance cohérent / incohérent : jamais LIVE (pas de clignotement)")
# Un trou de plus de 250 ms entre deux trames cohérentes remet le compteur à zéro
m = RaceStateMachine(0.25, 0.25)
m.ingest(GOOD, 0.0); m.ingest(GOOD, 0.100); m.ingest(GOOD, 0.500)
check(m.state == STANDBY, "trou de 400 ms entre deux trames cohérentes : le compteur repart de zéro")

# Forçage (T-36)
m = RaceStateMachine(0.25, 0.25)
check(m.force(LIVE, 1.0) == LIVE and m.state == LIVE and m.forced == LIVE, "forcer LIVE sans données")
check(m.tick(9.0) is None and m.state == LIVE, "forcé : le silence ne le fait pas redescendre")
check(m.force(None, 9.1) == STANDBY and m.state == STANDBY, "retour à l'automatique : suit les données (ATTENTE)")
check(m.force(STANDBY, 9.2) is None and m.forced == STANDBY, "forcer ATTENTE alors qu'on y est : pas d'événement")
for ms in range(0, 400, 80):
    m.ingest(GOOD, 10 + ms / 1000)
check(m.state == STANDBY and m.natural == LIVE, "ATTENTE forcée : l'état naturel continue d'être calculé en dessous")
check(m.force(None, 11.0) == LIVE, "retour à l'automatique : LIVE aussitôt")
d = m.diagnostic(11.0)
check(d["enter_live_ms"] == 250 and d["enter_standby_ms"] == 250 and d["state"] == LIVE, f"diagnostic : durées 250 / 250 ms ({d['enter_live_ms']}/{d['enter_standby_ms']})")


# S7 : champs optionnels du plugin (GameRunning / GamePaused)
ok, miss = evaluate(variant(gameRunning=True, gamePaused=False))
check(ok, "S7 : jeu lancé et pas en pause : cohérent")
ok, miss = evaluate(variant(gameRunning=False))
check(not ok and "jeu lancé" in miss, f"S7 : jeu non lancé : incohérent ({miss})")
ok, miss = evaluate(variant(gamePaused=True))
check(ok, "S7 : jeu en pause, réglage désactivé (défaut) : reste cohérent")
ok, miss = evaluate(variant(gamePaused=True), pause_standby=True)
check(not ok and "jeu en pause" in miss, f"S7 : jeu en pause, réglage activé : incohérent ({miss})")
m = RaceStateMachine(0.25, 0.25); m.ingest(variant(gameRunning=True, gamePaused=True), 1.0)
d = m.diagnostic(1.0)
check(d["game_running"] is True and d["game_paused"] is True and d["pause_standby"] is False, "S7 : le diagnostic montre ce que le plugin envoie")
ok, miss = evaluate(GOOD, pause_standby=True)
check(ok, "S7 : ancien plugin (champs absents) : ignorés même avec le réglage activé")


# Durées par défaut : 500 ms pour passer en direct, 1 s pour passer en attente (2026-12-04)
m = RaceStateMachine()
check(m.enter_live_s == 0.5 and m.enter_standby_s == 1.0, f"durées par défaut : 500 ms / 1 s ({m.enter_live_s}/{m.enter_standby_s})")
m.ingest(GOOD, 0.0)
for ms in (100, 200, 300, 400):
    m.ingest(GOOD, ms / 1000)
check(m.state == STANDBY and m.ingest(GOOD, 0.500) == LIVE, "LIVE seulement après 500 ms de données cohérentes")
check(m.tick(1.499) is None and m.tick(1.500) == STANDBY, "ATTENTE seulement après 1 s de silence")
m = RaceStateMachine()
for k in range(3):
    m.ingest(GOOD, k * 0.2)
m.ingest(GOOD, 0.5)
seen = []
for k in range(1, 20):                      # jeu en pause : une trame toutes les 0,52 s (relevé en jeu)
    seen.append(m.tick(0.5 + k * 0.52 - 0.01))
    seen.append(m.ingest(GOOD, 0.5 + k * 0.52))
check(m.state == LIVE and set(seen) == {None}, "pause du jeu : aucun passage en attente")


# ── 2. Serveur de test ────────────────────────────────────────────────────────
def api(path, method="GET"):
    sep = "&" if "?" in path else "?"
    r = urllib.request.Request(f"{BASE}{path}{sep}token={TOKEN}", method=method)
    return json.loads(urllib.request.urlopen(r).read())


def post_frame(frame):
    f = copy.deepcopy(frame)
    f["timestamp"] = time.time()
    r = urllib.request.Request(BASE + "/telemetry/ingest", data=json.dumps(f).encode(), method="POST", headers={"Content-Type": "application/json"})
    urllib.request.urlopen(r).read()


async def drain(ws, seconds=0.5):
    out, end = [], time.time() + seconds
    while time.time() < end:
        try:
            out.append(json.loads(await asyncio.wait_for(ws.recv(), timeout=max(0.05, end - time.time()))))
        except asyncio.TimeoutError:
            break
    return [m for m in out if m.get("type") == "race.state"]


async def stream(seconds, frame=GOOD, every=0.08):
    end = time.time() + seconds
    while time.time() < end:
        await asyncio.to_thread(post_frame, frame)
        await asyncio.sleep(every)


async def server():
    api("/api/race-state/force?state=auto", "POST")
    api("/api/race-state/auto-switch?enabled=true", "POST")
    await asyncio.sleep(1.4)                                    # les tests précédents ont pu laisser LIVE : retombe en ATTENTE
    diag = api("/api/race-state")
    check(diag["state"] == STANDBY and diag["forced"] is None, f"diagnostic : ATTENTE au repos ({diag['state']})")
    check(set(diag["missing"]) <= set(CRITERIA) and diag["enter_live_ms"] == 500, f"diagnostic : critères manquants listés ({diag['missing']})")

    url = f"{WS_BASE}/ws?token={TOKEN}"
    async with websockets.connect(url) as sam, websockets.connect(url) as ipad:
        snap = await drain(sam, 0.6); await drain(ipad, 0.3)
        check(snap and snap[0]["state"] == STANDBY and snap[0]["event"] is None and snap[0]["switch"] is False, f"instantané ATTENTE à la connexion ({snap[:1]})")
        await sam.send(json.dumps({"type": "device.hello", "role": "master"}))
        await ipad.send(json.dumps({"type": "device.hello", "role": "slave"}))
        await drain(sam, 0.3); await drain(ipad, 0.3)

        # T-10 : données cohérentes → LIVE sur les deux tablettes
        t0 = time.time()
        await stream(0.8)
        a, b = await drain(sam, 0.05), await drain(ipad, 0.02)
        live = [m for m in a if m["event"] == "live"]
        check(live and live[0]["state"] == LIVE and live[0]["switch"] is True, f"données cohérentes : événement LIVE avec switch=true ({live[:1]})")
        check([m for m in b if m["event"] == "live"], "l'iPad reçoit le même événement")
        check(len([m for m in a if m["event"] == "live"]) == 1, "un seul événement LIVE (pas de répétition à chaque trame)")
        check(api("/api/race-state")["state"] == LIVE, "diagnostic : LIVE")

        # T-11 : silence → ATTENTE, sans autre message
        a, b = await drain(sam, 1.4), await drain(ipad, 0.1)
        sb = [m for m in a + b if m["event"] == "standby"]
        check(len(sb) == 2 and all(m["switch"] is False for m in sb), f"silence : événement ATTENTE sur les deux tablettes ({len(sb)})")
        check(all("summary" in m for m in sb), "phase 6 : le message race.state porte le bilan de la dernière séance")

        # Trames incohérentes (pneus absents) : jamais LIVE
        await stream(0.9, variant(tires__fl__carcassTemp=None))
        a = await drain(sam, 0.2)
        check(not [m for m in a if m["event"] == "live"], "trames sans température de pneu : pas de LIVE")
        diag = api("/api/race-state")
        check("pneus" in diag["missing"] and diag["frames"] > 5, f"diagnostic : « pneus » manquant ({diag['missing']})")

        # T-35 : bascules automatiques désactivées → LIVE sans switch
        await sam.send(json.dumps({"type": "race.auto_switch", "enabled": False}))
        a = await drain(sam, 0.4)
        check(a and a[-1]["auto_switch"] is False and a[-1]["event"] is None, f"réglage diffusé à tous (auto_switch=false) ({a[-1:]})")
        await drain(ipad, 0.1)
        await stream(0.9)
        a = await drain(sam, 0.2)
        live = [m for m in a if m["event"] == "live"]
        check(live and live[0]["switch"] is False, "bascules désactivées : LIVE signalé mais switch=false")
        await asyncio.sleep(1.4); await drain(sam, 0.3); await drain(ipad, 0.2)
        await ipad.send(json.dumps({"type": "race.auto_switch", "enabled": True}))
        err = [m for m in await _all(ipad) if m.get("type") == "error"]
        check(err and "maître" in err[0]["message"], f"l'iPad ne peut pas régler les bascules ({err[:1]})")
        await sam.send(json.dumps({"type": "race.auto_switch", "enabled": "oui"}))
        err = [m for m in await _all(sam) if m.get("type") == "error"]
        check(err and "enabled" in err[0]["message"], "valeur non booléenne refusée")
        await sam.send(json.dumps({"type": "race.auto_switch", "enabled": True}))
        await drain(sam, 0.3); await drain(ipad, 0.2)

        # T-36 : forçage
        api("/api/race-state/force?state=live", "POST")
        a = await drain(sam, 0.3)
        check([m for m in a if m["event"] == "live" and m["forced"] == LIVE], "forcer LIVE : événement diffusé, forced=live")
        await asyncio.sleep(1.4)
        check(api("/api/race-state")["state"] == LIVE, "forcé LIVE : le silence ne redescend pas")
        api("/api/race-state/force?state=auto", "POST")
        a = await drain(sam, 0.3)
        check([m for m in a if m["event"] == "standby" and m["forced"] is None], "retour à l'automatique : ATTENTE (pas de données)")
        try:
            api("/api/race-state/force?state=nimporte", "POST"); bad_ok = True
        except Exception:
            bad_ok = False
        check(not bad_ok, "forçage avec un état inconnu refusé (422)")

        # S7 : pause du jeu
        d = api("/api/race-state/pause-standby?enabled=true", "POST")
        check(d["pause_standby"] is True, "S7 : réglage « pause = attente » activé")
        await stream(0.8, variant(gameRunning=True, gamePaused=True))
        await drain(sam, 0.2)
        d = api("/api/race-state")
        check(d["state"] == STANDBY and "jeu en pause" in d["missing"] and d["game_paused"] is True, f"S7 : trames en pause → ATTENTE ({d['state']}, {d['missing']})")
        api("/api/race-state/pause-standby?enabled=false", "POST")
        await stream(0.8, variant(gameRunning=True, gamePaused=True))
        check(api("/api/race-state")["state"] == LIVE, "S7 : réglage désactivé → la pause ne met plus en attente")
        await asyncio.sleep(1.4); await drain(sam, 0.3)

        # Demande d'instantané
        await ipad.send(json.dumps({"type": "race.state.request"}))
        check(await drain(ipad, 0.4), "race.state.request : instantané renvoyé")


async def _all(ws, seconds=0.5):
    out, end = [], time.time() + seconds
    while time.time() < end:
        try:
            out.append(json.loads(await asyncio.wait_for(ws.recv(), timeout=max(0.05, end - time.time()))))
        except asyncio.TimeoutError:
            break
    return out


asyncio.run(server())
finish()
