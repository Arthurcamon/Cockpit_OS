"""S6 — Panneau Fanatec partagé : onglet Fanatec de l'iPad (768×921) et de l'app maître (1920×1200).

SÉCURITÉ : /ws/fanatec ET /ws sont remplacés par de FAUX serveurs (page.route_web_socket) : aucune commande n'atteint la
vraie base ni le vrai PC. Le test vérifie ce que le panneau affiche et ce qu'il enverrait.
"""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from playwright.sync_api import sync_playwright

from _common import BASE, OUT, TOKEN, check, finish
from fanatec.settings import public_table

errors, sent = [], []
TABLE = public_table()
VALS = {"sen": 900, "ffb": 60, "ffs": "Linear", "ndp": 35, "nfr": 10, "nin": 10, "for": 50, "spr": 50, "dpr": 50, "fei": 80, "int": 3, "brf": 63, "bli": 101}
PROF_VALS = dict(VALS)
fz = {"conn": None, "closed": 0, "opened": 0}


def make_state(**kw):
    st = {"type": "fanatec.state", "base": {"status": "connected", "name": "Podium DD1"}, "writable": True,
          "app": {"running": False, "blocking": False}, "lock": {"active": False}, "table": TABLE, "values": dict(VALS),
          "profile": {"file": "gt3.pws", "name": "GT3 profil", "method": "voiture", "sharedCount": 3, "values": dict(PROF_VALS)},
          "candidates": [{"file": "gt3.pws", "name": "GT3 profil", "sharedCount": 3}, {"file": "hy.pws", "name": "Hypercar", "sharedCount": 2}],
          "diffs": [], "car": {"name": "Porsche 963"}, "event": None, "eventSeq": 0, "lost": 0, "notes": []}
    st.update(kw)
    return st


STATE = make_state(base={"status": "absent", "name": "Podium DD1", "reason": "Aucune base détectée (test)"}, values=None, writable=False, profile=None, candidates=[], car=None)


def push(st):
    global STATE
    STATE = st
    fz["conn"].send(json.dumps(st))


def recompute_diffs():
    STATE["diffs"] = [k for k in VALS if STATE["profile"] and VALS[k] != STATE["profile"]["values"][k]]


def fake_fz(route):
    fz["conn"] = route
    fz["opened"] += 1
    route.on_close(lambda *a: fz.__setitem__("closed", fz["closed"] + 1))
    route.send(json.dumps(STATE))

    def on_msg(raw):
        m = json.loads(raw)
        sent.append(m)
        t = m.get("type")
        if t == "fanatec.set":
            VALS[m["key"]] = m["value"]
            STATE["values"] = dict(VALS)
            recompute_diffs()
            route.send(json.dumps(STATE))
            route.send(json.dumps({"type": "fanatec.result", "id": m["id"], "key": m["key"], "status": "ok"}))
        elif t == "fanatec.save":
            route.send(json.dumps({"type": "fanatec.saveResult", "id": m["id"], "status": "ok", "message": "Profil enregistré (test)"}))
        elif t == "fanatec.revert":
            route.send(json.dumps({"type": "fanatec.saveResult", "id": m["id"], "status": "ok", "message": "Retour au profil (test)"}))
    route.on_message(on_msg)


def fake_main(route):
    def on_msg(raw):
        m = json.loads(raw)
        if m.get("type") == "device.hello":
            route.send(json.dumps({"type": "race.state", "state": "standby", "age": 5, "event": None, "forced": None, "auto_switch": True, "switch": False}))
            route.send(json.dumps({"type": "device.welcome", "role": "slave", "master": True, "masters": 1, "slaves": 1}))
    route.on_message(on_msg)


def of(t, **kw):
    return [m for m in sent if m.get("type") == t and all(m.get(k) == v for k, v in kw.items())]


def run_panel(pg, root, prefix):
    """Scénario commun aux deux pages (root = sélecteur de l'hôte du panneau)."""
    ev = pg.evaluate
    vis = lambda sel: ev(f"(() => {{ const e = document.querySelector('{root} {sel}'); return !!e && !e.hidden && getComputedStyle(e).display !== 'none'; }})()")
    txt = lambda sel: ev(f"(document.querySelector('{root} {sel}')||{{}}).textContent")
    # 1. base absente
    check(vis(".fp-nobase") and not vis(".fp-groups") and not vis(".fp-foot"), f"{prefix} base absente : écran « Base non connectée », ni réglages ni boutons de profil")
    check("test" in (txt(".fp-nobase p") or ""), f"{prefix} la raison donnée par le serveur est affichée")
    check(txt("[data-r=state]") == "Non connectée", f"{prefix} pastille « Non connectée » ({txt('[data-r=state]')})")
    # 2. base connectée
    push(make_state()); pg.wait_for_timeout(250)
    check(vis(".fp-groups") and not vis(".fp-nobase") and vis(".fp-foot"), f"{prefix} base connectée : les réglages remplacent l'écran d'absence")
    n_items = ev(f"document.querySelectorAll('{root} .fp-it').length")
    n_groups = ev(f"document.querySelectorAll('{root} .fp-g').length")
    check(n_items == 13 and n_groups == 5, f"{prefix} 13 réglages en 5 groupes construits depuis la table du serveur ({n_items}/{n_groups})")
    check(txt("[data-v=ffb]") == "60" and txt("[data-u=ffb]") == "%" and txt("[data-v=sen]") == "900", f"{prefix} valeurs lues affichées (FFB 60 %, SEN 900)")
    check(txt("[data-v=bli]") == "OFF", f"{prefix} BLI au maximum = OFF")
    check(txt("[data-r=car]") == "Porsche 963" and txt("[data-r=profile]") == "GT3 profil", f"{prefix} voiture et profil identifiés")
    check("3 voitures" in txt("[data-r=shared]") and "télémétrie" in txt("[data-r=shared]"), f"{prefix} profil partagé et méthode d'identification dits")
    check(ev(f"document.querySelector('{root} [data-r=save]').getAttribute('aria-disabled')") == "true", f"{prefix} Enregistrer / Revenir grisés sans écart")
    # 3. un appui = un pas
    pg.click(f"{root} .fp-b[data-key=ffb][data-dir='1']"); pg.wait_for_timeout(200)
    st = of("fanatec.set", key="ffb")
    check(len(st) == 1 and st[0]["value"] == 61, f"{prefix} + sur FFB : un seul fanatec.set à 61 ({[s['value'] for s in st]})")
    check(txt("[data-v=ffb]") == "61" and ev(f"document.querySelector('{root} #fp-it-ffb').classList.contains('is-modified')"), f"{prefix} valeur 61 affichée et marquée modifiée")
    check("profil 60" in txt("[data-p=ffb]"), f"{prefix} valeur du profil rappelée")
    check(ev(f"document.querySelector('{root} [data-r=save]').getAttribute('aria-disabled')") == "false" and "1 modification" in txt("[data-r=msg]"), f"{prefix} 1 écart : Enregistrer actif, message d'écart")
    pg.click(f"{root} .fp-b[data-key=sen][data-dir='-1']"); pg.wait_for_timeout(150)
    check(of("fanatec.set", key="sen")[-1]["value"] == 890, f"{prefix} − sur SEN : pas de 10° (890)")
    # 4. bascule Linear / Peak
    pg.click(f"{root} .fp-b[data-key=ffs][data-opt=Peak]"); pg.wait_for_timeout(200)
    check(of("fanatec.set", key="ffs")[-1]["value"] == "Peak" and ev(f"document.querySelector('{root} .fp-b[data-key=ffs][data-opt=Peak]').classList.contains('is-selected')"), f"{prefix} FFS Peak envoyé et sélectionné")
    # 5. maintien enfoncé : plusieurs pas, pas de répétition sur SEN
    pg.locator(f"{root} .fp-b[data-key=ndp][data-dir='1']").scroll_into_view_if_needed(); pg.wait_for_timeout(100)
    box = ev(f"(() => {{ const r = document.querySelector('{root} .fp-b[data-key=ndp][data-dir=\"1\"]').getBoundingClientRect(); return [r.x + r.width / 2, r.y + r.height / 2]; }})()")
    before = len(of("fanatec.set", key="ndp"))
    pg.mouse.move(*box); pg.mouse.down(); pg.wait_for_timeout(1300); pg.mouse.up(); pg.wait_for_timeout(200)
    n = len(of("fanatec.set", key="ndp")) - before
    check(3 <= n <= 6, f"{prefix} maintien 1,3 s sur NDP +: plusieurs pas, 4 par seconde ({n})")
    pg.locator(f"{root} .fp-b[data-key=sen][data-dir='-1']").scroll_into_view_if_needed(); pg.wait_for_timeout(100)
    box = ev(f"(() => {{ const r = document.querySelector('{root} .fp-b[data-key=sen][data-dir=\"-1\"]').getBoundingClientRect(); return [r.x + r.width / 2, r.y + r.height / 2]; }})()")
    before = len(of("fanatec.set", key="sen"))
    pg.mouse.move(*box); pg.mouse.down(); pg.wait_for_timeout(1200); pg.mouse.up(); pg.wait_for_timeout(200)
    check(len(of("fanatec.set", key="sen")) - before == 1, f"{prefix} maintien sur SEN : un seul pas, aucune répétition")
    # 6. enregistrer dans le profil (confirmation qui liste les écarts, ack télémétrie)
    pg.click(f"{root} [data-r=save]"); pg.wait_for_timeout(200)
    rows = ev(f"document.querySelectorAll('{root} .fp-diff__row').length")
    check(vis("[data-r=confirm]") and rows == 4, f"{prefix} confirmation : les 4 écarts sont listés ({rows})")
    check("télémétrie" in txt("[data-r=ctext]") and "3 voitures" in txt("[data-r=ctext]"), f"{prefix} confirmation : avertit profil partagé + télémétrie non authentifiée")
    pg.click(f"{root} [data-r=cno]"); pg.wait_for_timeout(100)
    check(not of("fanatec.save") and not vis("[data-r=confirm]"), f"{prefix} Annuler : rien n'est envoyé")
    pg.click(f"{root} [data-r=save]"); pg.wait_for_timeout(150)
    pg.click(f"{root} [data-r=cok]"); pg.wait_for_timeout(300)
    sv = of("fanatec.save")
    check(len(sv) == 1 and sv[0]["file"] == "gt3.pws" and sorted(sv[0]["keys"]) == sorted(["ffb", "sen", "ffs", "ndp"]) and sv[0]["ack"] == "voiture", f"{prefix} fanatec.save {{file, keys, ack}} ({sv and sv[0]})")
    check("enregistré" in txt("[data-r=msg]"), f"{prefix} résultat de l'enregistrement affiché")
    # 7. revenir au profil
    pg.click(f"{root} [data-r=revert]"); pg.wait_for_timeout(150)
    pg.click(f"{root} [data-r=cok]"); pg.wait_for_timeout(300)
    rv = of("fanatec.revert")
    check(len(rv) == 1 and rv[0]["file"] == "gt3.pws" and rv[0]["ack"] == "voiture", f"{prefix} fanatec.revert {{file, ack}}")
    # 8. choix manuel du profil
    pg.click(f"{root} [data-r=pick]"); pg.wait_for_timeout(150)
    check(ev(f"document.querySelectorAll('{root} .fp-pi').length") == 2, f"{prefix} sélecteur de profil : 2 candidats")
    pg.locator(f"{root} .fp-pi").nth(1).click(); pg.wait_for_timeout(150)
    check(of("fanatec.profile.select", file="hy.pws") and not vis("[data-r=picker]"), f"{prefix} profil choisi à la main : fanatec.profile.select")
    # 9. écritures bloquées + déblocage
    push(make_state(lock={"active": True, "reason": "anomalie test"}, writable=False)); pg.wait_for_timeout(200)
    check(vis("[data-r=unlock]") and "bloquées" in txt("[data-r=msg]"), f"{prefix} verrou : message + bouton Débloquer")
    check(ev(f"document.querySelector('{root} .fp-b[data-key=ffb]').getAttribute('aria-disabled')") == "true", f"{prefix} verrou : boutons de réglage désactivés")
    n_set = len(of("fanatec.set"))
    pg.click(f"{root} .fp-b[data-key=ffb][data-dir='1']", force=True); pg.wait_for_timeout(150)
    check(len(of("fanatec.set")) == n_set, f"{prefix} verrou : un appui n'envoie rien")
    pg.click(f"{root} [data-r=unlock]"); pg.wait_for_timeout(150)
    check(of("fanatec.unlock"), f"{prefix} Débloquer : fanatec.unlock")
    # 10. app Fanatec ouverte, lecture seule
    push(make_state(app={"running": True, "blocking": True, "name": "FanaLab"})); pg.wait_for_timeout(200)
    check("FanaLab" in txt("[data-r=basesub]") and "désactivées" in txt("[data-r=msg]"), f"{prefix} app Fanatec ouverte : signalée, écritures désactivées")
    push(make_state(base={"status": "readonly", "name": "Base inconnue"})); pg.wait_for_timeout(200)
    check(vis(".fp-groups") and txt("[data-r=state]") == "Lecture seule", f"{prefix} lecture seule : réglages visibles mais bloqués")
    # 11. retour à l'absence
    push(make_state(base={"status": "absent", "name": "Podium DD1"}, values=None, writable=False, profile=None)); pg.wait_for_timeout(200)
    check(vis(".fp-nobase") and not vis(".fp-groups"), f"{prefix} base débranchée : retour à l'écran « Base non connectée »")


with sync_playwright() as p:
    browser = p.chromium.launch(channel="msedge", headless=True)

    # ── iPad ──
    pg = browser.new_page(viewport={"width": 768, "height": 921}, device_scale_factor=2, has_touch=True)
    pg.on("pageerror", lambda e: errors.append("pageerror: " + str(e)))
    pg.on("console", lambda m: errors.append("console.error: " + m.text) if (m.type == "error" and "favicon" not in str(m.location.get("url"))) else None)
    pg.route_web_socket("**/ws?**", fake_main)
    pg.route_web_socket("**/ws/fanatec?**", fake_fz)
    pg.goto(f"{BASE}/combine?token={TOKEN}")
    pg.wait_for_timeout(1200)
    check(fz["opened"] == 0, "iPad : la socket Fanatec n'est PAS ouverte tant que l'onglet n'est pas affiché")
    pg.evaluate("Combine.selectTab('fanatec')"); pg.wait_for_timeout(600)
    check(fz["opened"] == 1, "iPad : onglet Fanatec affiché → une socket /ws/fanatec ouverte")
    run_panel(pg, "#fp-ipad", "iPad :")
    push(make_state()); pg.wait_for_timeout(250)
    pg.screenshot(path=str(OUT / "combine_fanatec.png"))
    box = pg.evaluate("(() => { const n = document.getElementById('nav').getBoundingClientRect(), b = document.querySelector('#fp-ipad .fp-body').getBoundingClientRect(), f = document.querySelector('#fp-ipad .fp-foot').getBoundingClientRect(); return [Math.round(n.top), Math.round(b.bottom), Math.round(f.bottom), innerHeight, Math.round(n.bottom)]; })()")
    check(box[2] <= box[0] and box[4] <= box[3], f"iPad : le panneau ne passe pas sous la barre d'onglets ({box})")
    scroll = pg.evaluate("(() => { const b = document.querySelector('#fp-ipad .fp-body'); return [b.scrollHeight > b.clientHeight, getComputedStyle(b).overflowY]; })()")
    check(scroll[0] and scroll[1] == "auto", f"iPad : la liste des 13 réglages défile ({scroll})")
    pg.evaluate("Combine.selectTab('media')"); pg.wait_for_timeout(500)
    check(fz["closed"] >= 1, "iPad : quitter l'onglet Fanatec ferme la socket")
    opened = fz["opened"]
    pg.evaluate("Combine.selectTab('fanatec')"); pg.wait_for_timeout(500)
    check(fz["opened"] == opened + 1, "iPad : revenir sur l'onglet rouvre la socket")
    pg.close()

    # ── App maître ──
    sent.clear(); fz["opened"] = fz["closed"] = 0
    STATE = make_state(base={"status": "absent", "name": "Podium DD1", "reason": "Aucune base détectée (test)"}, values=None, writable=False, profile=None, candidates=[], car=None)
    for k in VALS: VALS[k] = PROF_VALS[k]
    pm = browser.new_page(viewport={"width": 1920, "height": 1200})
    pm.on("pageerror", lambda e: errors.append("pageerror(m): " + str(e)))
    pm.on("console", lambda m: errors.append("console.error(m): " + m.text) if (m.type == "error" and "favicon" not in str(m.location.get("url")) and "ws" not in m.text.lower()) else None)
    pm.route_web_socket("**/ws/fanatec?**", fake_fz)
    pm.goto(f"{BASE}/?token={TOKEN}")
    pm.wait_for_timeout(1500)
    check(fz["opened"] == 0, "maître : la socket Fanatec n'est pas ouverte avant l'affichage de l'onglet")
    pm.click('.tab-nav__btn[data-tab="fanatec"]'); pm.wait_for_timeout(900)
    check(fz["opened"] == 1, "maître : onglet Fanatec affiché → socket ouverte")
    run_panel(pm, "#fp-master", "maître :")
    push(make_state()); pm.wait_for_timeout(250)
    pm.screenshot(path=str(OUT / "master_fanatec.png"))
    cols = pm.evaluate("getComputedStyle(document.querySelector('#fp-master .fp-groups')).gridTemplateColumns.split(' ').length")
    check(cols == 2, f"maître : réglages sur 2 colonnes en grand écran ({cols})")
    over = pm.evaluate("(() => { const t = document.querySelector('#tab-fanatec'), f = document.querySelector('#fp-master .fp-foot').getBoundingClientRect(), r = t.getBoundingClientRect(); return [Math.round(f.bottom), Math.round(r.bottom), innerHeight]; })()")
    check(over[0] <= over[2], f"maître : le panneau tient dans la fenêtre ({over})")
    pm.click('.tab-nav__btn[data-tab="deezer"]'); pm.wait_for_timeout(500)
    check(fz["closed"] >= 1, "maître : quitter l'onglet ferme la socket")
    check(not [m for m in sent if str(m.get("type", "")).startswith(("game.", "wifi.", "bluetooth."))], "aucune commande système envoyée")
    browser.close()

check(not errors, f"aucune erreur JS ({errors})")
finish()
