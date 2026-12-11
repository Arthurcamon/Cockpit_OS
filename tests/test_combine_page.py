"""S3 — Combiné iPad (page /combine) à la taille utile de l'iPad (768 × 921) : deux modes, onglets du bas, état « course »
décidé par le serveur, onglet Course (données, cadran, nuit), écran d'attente animé, bascule automatique.
(docs/ipad/TRANSITIONS.md : T-01 à T-04, T-10, T-11, T-20, T-22, T-23, T-35.)

Vraie chaîne : le « maître » est une 2e page qui s'annonce sur /ws ; la télémétrie est postée sur /telemetry/ingest comme
le fait le plugin SimHub ; LIVE / ATTENTE est décidé par le serveur de test. Aucune commande n'est envoyée au PC.
"""
import copy
import json
import time
import urllib.request

from playwright.sync_api import sync_playwright

from _common import BASE, OUT, TOKEN, check, finish

errors, sent = [], []


def frame(tc=4, tc_max=None, lights=True, limiter=False, tod="14:32", ignition=True, starter=False, pit="NONE", arb=None, arb_raw=(4, 6)):
    elec = {"tc": tc, "tcSlip": 5, "tcCut": 3, "abs": 3, "brakeBias": 54.2, "brakeMigration": 2, "frontAntiSway": arb_raw[0], "rearAntiSway": arb_raw[1]}
    if tc_max is not None:
        elec["tcMax"] = tc_max
    if arb:
        elec.update(frontAntiSwayLabel=arb[0], rearAntiSwayLabel=arb[1])
    tire = {"carcassTemp": 86.0, "wear": 0.71, "temp": 80, "psi": 26}
    return {"timestamp": time.time(), "game": "LMU", "speedKmh": 0, "rpm": 0, "electronics": elec,
            "tires": {"fl": dict(tire, carcassTemp=345.15), "fr": tire, "rl": dict(tire, wear=0.96), "rr": dict(tire, carcassTemp=372.15)},
            "pitLimiterOn": limiter, "headlightsOn": lights, "wipersMode": 0, "engineRunning": True,
            "ignitionOn": ignition, "starterActive": starter, "pitState": pit, "fuel": {"maxCapacity": 110},
            "session": {"type": "Race", "trackName": "Bahrain", "timeOfDay": tod, "timeLeftSeconds": 13272}}


def api(path, method="GET"):
    sep = "&" if "?" in path else "?"
    r = urllib.request.Request(f"{BASE}{path}{sep}token={TOKEN}", method=method)
    return json.loads(urllib.request.urlopen(r).read())


def post(data):
    d = copy.deepcopy(data); d["timestamp"] = time.time()
    r = urllib.request.Request(BASE + "/telemetry/ingest", data=json.dumps(d).encode(), method="POST", headers={"Content-Type": "application/json"})
    urllib.request.urlopen(r).read()


with sync_playwright() as p:
    browser = p.chromium.launch(channel="msedge", headless=True)
    api("/api/race-state/force?state=auto", "POST")
    api("/api/race-state/auto-switch?enabled=true", "POST")
    time.sleep(1.3)                                          # les tests précédents ont pu laisser LIVE : retombe en ATTENTE

    ipad = browser.new_page(viewport={"width": 768, "height": 921}, device_scale_factor=2, has_touch=True)
    ipad.on("pageerror", lambda e: errors.append("pageerror: " + str(e)))
    ipad.on("console", lambda m: errors.append("console.error: " + m.text + " " + str(m.location.get("url"))) if (m.type == "error" and "favicon" not in str(m.location.get("url"))) else None)

    def on_ws(ws):
        if ws.url.split("?")[0].endswith("/ws"):
            ws.on("framesent", lambda f: sent.append(json.loads(f)) if isinstance(f, str) and f.startswith("{") else None)
    ipad.on("websocket", on_ws)
    ev = ipad.evaluate

    def stream(seconds, f=None):
        f = f or frame()
        end = time.time() + seconds
        while time.time() < end:
            post(f)
            ipad.wait_for_timeout(80)

    mode = lambda: ev("Combine.state.mode")
    tab = lambda: ev("Combine.state.tab")

    # ── Jeton, maître absent (T-01) ──
    r = ipad.goto(f"{BASE}/combine")
    check(r.status == 403, f"/combine sans jeton refusé ({r.status})")
    errors.clear()
    ipad.goto(f"{BASE}/combine?token={TOKEN}")
    ipad.wait_for_timeout(1200)
    check(mode() == "wait", f"sans maître : mode MAÎTRE ABSENT ({mode()})")
    check(ev("getComputedStyle(document.getElementById('app')).display") == "none" and "maître" in ev("document.getElementById('wait-t').textContent"),
          "écran fixe « En attente du maître », barre d'onglets masquée")
    nav = ev("[...document.querySelectorAll('#nav [data-tab]')].map(b => b.textContent)")
    check(nav == ["Média", "Course", "Fanatec"], f"barre d'onglets construite depuis le registre : Média · Course · Fanatec ({nav})")
    ipad.screenshot(path=str(OUT / "combine_wait.png"))

    # ── Un maître arrive : mode ACTIF, onglet Média par défaut (T-02) ──
    master = browser.new_page()
    master.goto(f"{BASE}/api/health")
    master.evaluate(f"""() => new Promise(ok => {{ const w = new WebSocket('{BASE.replace('http', 'ws')}/ws?token={TOKEN}');
        window._m = w; w.onopen = () => {{ w.send(JSON.stringify({{type: 'device.hello', role: 'master'}})); ok(); }}; }})""")
    ipad.wait_for_timeout(800)
    check(mode() == "active" and tab() == "media", f"maître présent, pas de course : mode ACTIF, onglet Média ({mode()}, {tab()})")
    check(ev("getComputedStyle(document.getElementById('app')).display") == "flex" and ev("document.querySelector('#tab-media').classList.contains('on')"),
          "onglets + panneau Média affichés")
    check(ev("Combine.state.race.state") == "standby", "état course reçu du serveur : ATTENTE")
    ipad.screenshot(path=str(OUT / "combine_media.png"))

    # ── Navigation libre, barre toujours visible, aucune synchronisation avec la Samsung (T-20) ──
    n = len(sent)
    for t in ("course", "fanatec", "media"):
        ipad.tap(f"#nav [data-tab={t}]"); ipad.wait_for_timeout(150)
        check(tab() == t and ev(f"document.querySelector('#nav [data-tab={t}]').classList.contains('on')") and ev(f"document.getElementById('tab-{t}').classList.contains('on')"),
              f"toucher l'onglet {t} : panneau et barre à jour")
    check(not [m for m in sent[n:] if str(m.get("type", "")).startswith("scene.")], "changer d'onglet n'envoie aucun message à la Samsung")
    check(ev("getComputedStyle(document.getElementById('nav')).display") != "none", "barre d'onglets toujours visible")
    ipad.tap("#nav [data-tab=course]"); ipad.wait_for_timeout(200)
    check(ev("document.getElementById('hd').hidden"), "Course : pas d'en-tête (toute la hauteur pour la conduite)")

    # ── ATTENTE sur Course : écran animé ──
    check(ev("document.getElementById('tab-course').classList.contains('standby')") and ev("getComputedStyle(document.querySelector('.att')).display") == "flex",
          "onglet Course en ATTENTE : écran d'attente affiché")
    info = ev("['att-game','att-since','att-track'].map(i => document.getElementById(i).textContent)")
    check(info[0] == "Aucun jeu détecté" and info[1] != "--" and info[2] in ("--", "Bahrain")   # le serveur rejoue la dernière trame (« dernier circuit » connu)
          , f"écran d'attente : jeu / durée / circuit ({info})")
    anim = ev("[getComputedStyle(document.querySelector('.att-ring')).animationName, getComputedStyle(document.querySelector('.att-core i')).animationName]")
    check(anim == ["att-spin", "att-pulse"], f"écran d'attente animé ({anim})")
    heavy = ev("(() => { const bad = []; document.querySelectorAll('.att, .att *').forEach(e => { const c = getComputedStyle(e); if (c.filter !== 'none' || c.boxShadow !== 'none' || c.backdropFilter !== 'none') bad.push(e.className); }); return bad; })()")
    check(not heavy, f"animation légère : ni flou ni ombre ({heavy})")
    ipad.screenshot(path=str(OUT / "combine_attente.png"))

    # ── T-10 : données cohérentes → LIVE → bascule automatique sur Course (depuis Média) ──
    ipad.tap("#nav [data-tab=media]"); ipad.wait_for_timeout(150)
    stream(0.9)
    m = ev("""({tab: Combine.state.tab, live: Combine.raceLive(), standby: document.getElementById('tab-course').classList.contains('standby'),
        tyres: [...document.querySelectorAll('#tyres .ty')].map(e => [e.querySelector('.t .num').textContent, e.className]),
        wear: [...document.querySelectorAll('#tyres .w')].map(e => [e.querySelector('b').textContent.trim(), e.closest('.ty').classList.contains('worn')]),
        elec: Object.fromEntries([...document.querySelectorAll('#elec [data-e]')].map(e => [e.dataset.e, e.querySelector('.num').textContent])),
        zone: document.getElementById('zone').classList.contains('show-dial')})""")
    check(m["tab"] == "course" and m["live"] and not m["standby"], f"LIVE : l'iPad bascule tout seul sur Course ({m['tab']})")
    check(m["tyres"][0][0] == "72" and "cold" in m["tyres"][0][1] and m["tyres"][1][0] == "86" and m["tyres"][3][0] == "99" and "hot" in m["tyres"][3][1],
          f"pneus : 345 K → 72 °C froid, 86 °C, 372 K → 99 °C chaud ({m['tyres']})")
    check(m["wear"][1][0].startswith("71") and m["wear"][1][1], f"usure 71 % en ambre ({m['wear'][1]})")
    check(m["elec"] == {"abs": "3", "bb": "54.2", "bbm": "2", "tc": "4", "tcs": "5", "tcc": "3", "arbf": "4", "arbr": "6"}, f"électronique ({m['elec']})")
    check(not m["zone"], "pas de cadran sans changement")

    # Cadran de réglage 2 s (T-23)
    stream(0.4, frame(tc=4, tc_max=11)); stream(0.3, frame(tc=5, tc_max=11))
    dial = ev("[document.getElementById('zone').classList.contains('show-dial'), document.getElementById('dial-l').textContent, document.getElementById('dial-v').textContent, document.getElementById('dial-r').textContent]")
    check(dial[0] and dial[1] == "TC" and dial[2] == "5" and "sur 11" in dial[3], f"TC 4 → 5 : cadran « sur 11 » ({dial})")
    # Boutons à l'état réel, libellés ARB du jeu
    # Essai en jeu du 2026-12-11 : le libellé du jeu (« P16 ») reste celui du garage, le chiffre suit le réglage → le chiffre d'abord,
    # le libellé seulement pour 0 (barre détachée) ou sans chiffre
    stream(0.4, frame(tc=5, tc_max=11, limiter=True, ignition=False, starter=True, pit="REQUEST", arb=("P16", "Detached"), arb_raw=(14, 0)))
    d = ev("""({cls: Object.fromEntries([...document.querySelectorAll('.bbx [data-b]')].map(b => [b.dataset.b, b.className])),
        arb: [document.querySelector('[data-e=arbf] .num').textContent, document.querySelector('[data-e=arbr] .num').textContent]})""")
    check("amber" in d["cls"]["pit_limiter"] and "on" not in d["cls"]["ignition"].split() and "on" in d["cls"]["starter"].split() and "blue" in d["cls"]["pit_request"].split(),
          "boutons : limiteur ambre, contact coupé, démarreur actif, arrêt demandé bleu")
    check(d["arb"] == ["14", "Detached"], f"ARB : chiffre en direct, libellé du jeu pour une barre détachée ({d['arb']})")

    # Mise en page : tout tient dans 921 px, boutons ≥ 88 px, barre toujours visible
    stream(0.2)
    box = ev("""(() => { const b = document.querySelector('[data-b=escape]').getBoundingClientRect(), t = document.getElementById('nav').getBoundingClientRect();
        const n = document.querySelector('#nav .tab').getBoundingClientRect(); return [Math.round(b.height), Math.round(t.bottom), innerHeight, Math.round(n.height)]; })()""")
    check(box[1] <= box[2], f"rien ne dépasse en bas ({box[1]} ≤ {box[2]})")
    check(box[0] >= 80, f"boutons de la button box (3 × 4) ≥ 80 px à 921 de haut ({box[0]} px)")
    check(box[3] >= 84, f"boutons de la barre d'onglets ≥ 84 px ({box[3]} px)")
    check(ev("document.fonts.check('40px Doto') && document.fonts.check('20px \"Space Mono\"')"), "polices Doto et Space Mono chargées")

    # ── D3 : présentation de Course ──
    stream(2.6, frame(tc=5, tc_max=11, limiter=True, arb=("P4", "Detached")))   # en continu : le cadran de réglage se referme
    lim = ev("[document.getElementById('lim-l').textContent, document.querySelector('[data-b=pit_limiter]').classList.contains('amber')]")
    check(lim == ["activé", True], f"limiteur : orange et « activé », d'après le jeu ({lim})")
    cut = ev("""[...document.querySelectorAll('#elec .num, #elec .cap, .ty .num, .ty .lab, .bbx .btn, .bbx small')].filter(e => { if (!e.getClientRects().length) return false;
        const box = e.closest('#elec [data-e], .ty, .btn'); if (!box) return false; const r = e.getBoundingClientRect(), b = box.getBoundingClientRect();
        return r.right > b.right + .5 || r.bottom > b.bottom + .5 || r.left < b.left - .5; }).map(e => (e.textContent || '').trim().slice(0, 18))""")
    check(not cut, f"Course : aucun texte ne sort de sa case, même « Detached » ({cut})")
    style = ev("(() => { const b = document.querySelector('[data-b=ffb_reset]'), s = getComputedStyle(b), r = b.getBoundingClientRect(); return [s.borderTopWidth, Math.round(r.width), Math.round(r.height)]; })()")
    check(style[0] == "0px" and style[1] >= 230 and style[2] >= 80, f"boutons : fond plein sans contour, toujours grands ({style})")
    ipad.screenshot(path=str(OUT / "combine_course_d3.png"))
    # ── Électronique, style C (2026-12-04) ──
    grp = ev("""[...document.querySelectorAll('#elec section')].map(s => [s.id,
        [...s.querySelectorAll('[data-e]')].map(c => c.dataset.e + ':' + c.querySelector('.cap').textContent)])""")
    check(grp == [["el-tc", ["tc:TC", "tcs:SLIP", "tcc:CUT"]], ["el-brk", ["abs:ABS", "bb:BB", "bbm:MIG"]], ["el-arb", ["arbf:AV", "arbr:AR"]]],
          f"électronique en trois blocs ({grp})")
    h = ev("Math.round(document.getElementById('elec').getBoundingClientRect().height)")
    check(h == 118, f"bloc électronique : 118 px (dash simplifié) ({h})")
    sans_abs = frame(tc=5, tc_max=11)
    del sans_abs["electronics"]["abs"]
    stream(0.4, sans_abs)
    check(ev("document.querySelector('[data-e=abs]').hidden"), "catégorie inconnue, ABS non transmis : case masquée")
    stream(0.4, frame(tc=5, tc_max=11))
    check(ev("document.getElementById('lim-l').textContent.trim()") == "", "limiteur coupé : mention retirée")

    # ── Essuie-glaces (C2) ──
    for wm, label in ((1, "auto"), (2, "lent"), (3, "rapide"), (0, "arrêt")):
        stream(0.3, dict(frame(tc=5, tc_max=11), wipersMode=wm))
        got = ev("document.getElementById('wip-l').textContent")
        check(got == label, f"essuie-glace {wm} : « {label} » ({got})")

    # ── Mode nuit (T-22, manuel depuis C2) ──
    stream(0.9, frame(tc=5, tc_max=11, tod="22:09"))
    check(not ev("document.body.classList.contains('night')"), "22:09 sur la piste : le mode nuit ne s'active plus tout seul")
    ipad.tap("[data-b=night]"); ipad.wait_for_timeout(100)
    check(ev("document.body.classList.contains('night')") and ev("document.getElementById('night-l').textContent") == "activé", "bouton Mode nuit : activé")
    stream(0.9, frame(tc=5, tc_max=11, tod="12:00"))
    check(ev("document.body.classList.contains('night')") and ev("localStorage.getItem('combine_night')") == "1", "en plein jour sur la piste : le choix reste, et il est mémorisé")
    ipad.tap("[data-b=night]"); ipad.wait_for_timeout(100)
    check(not ev("document.body.classList.contains('night')"), "second appui : désactivé")
    ipad.tap("[data-b=night]")
    stream(0.9, frame(tc=5, tc_max=11, tod="22:09"))
    ipad.screenshot(path=str(OUT / "combine_night.png"))

    # ── T-11 : silence → ATTENTE : on reste sur l'onglet, valeurs remises à « — » ; navigation libre ──
    ipad.wait_for_timeout(1300)
    check(tab() == "course" and ev("document.getElementById('tab-course').classList.contains('standby')"), f"silence : écran d'attente sur Course, pas de changement d'onglet ({tab()})")
    check(ev("document.querySelector('#tyres .ty .t .num').textContent") == "—" and ev("document.querySelector('[data-e=tc] .num').textContent") == "—", "ATTENTE : valeurs remises à « — » (aucune donnée périmée)")
    check(ev("document.getElementById('att-track').textContent") == "Bahrain", "écran d'attente : dernier circuit rappelé")
    ipad.tap("#nav [data-tab=media]"); ipad.wait_for_timeout(150)
    check(tab() == "media", "en ATTENTE, on change d'onglet librement")

    # ── T-35 : bascules automatiques désactivées → LIVE sans changer d'onglet ──
    api("/api/race-state/auto-switch?enabled=false", "POST")
    stream(0.9)
    check(tab() == "media" and ev("Combine.raceLive()"), f"bascules désactivées : LIVE, mais l'iPad reste sur son onglet ({tab()})")
    ipad.wait_for_timeout(1300)
    api("/api/race-state/auto-switch?enabled=true", "POST")

    # ── Nouveau front montant → bascule de nouveau ──
    stream(0.9)
    check(tab() == "course", f"nouveau LIVE après une ATTENTE : bascule sur Course ({tab()})")
    ipad.wait_for_timeout(1300)

    # ── T-03 : le maître part → MAÎTRE ABSENT ; T-02 : il revient pendant LIVE → onglet Course ──
    master.close(); ipad.wait_for_timeout(800)
    check(mode() == "wait", f"maître parti : MAÎTRE ABSENT ({mode()})")
    api("/api/race-state/force?state=live", "POST")
    master = browser.new_page(); master.goto(f"{BASE}/api/health")
    master.evaluate(f"""() => new Promise(ok => {{ const w = new WebSocket('{BASE.replace('http', 'ws')}/ws?token={TOKEN}');
        window._m = w; w.onopen = () => {{ w.send(JSON.stringify({{type: 'device.hello', role: 'master'}})); ok(); }}; }})""")
    ipad.wait_for_timeout(800)
    check(mode() == "active" and tab() == "course", f"le maître revient pendant LIVE : onglet Course ({mode()}, {tab()})")
    api("/api/race-state/force?state=auto", "POST")
    master.close()
    browser.close()

api("/api/race-state/auto-switch?enabled=true", "POST")
api("/api/race-state/force?state=auto", "POST")
check(not errors, f"aucune erreur JS ({errors})")
finish()
