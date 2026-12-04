"""S6 — Panneau Fanatec partagé : onglet Fanatec de l'iPad (768×921) et de l'app maître (1920×1200).

SÉCURITÉ : /ws/fanatec ET /ws sont remplacés par de FAUX serveurs (page.route_web_socket) : aucune commande n'atteint la
vraie base ni le vrai PC. Le test vérifie ce que le panneau affiche et ce qu'il enverrait.
"""
import asyncio
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import websockets
from playwright.sync_api import sync_playwright

from _common import BASE, OUT, TOKEN, WS_BASE, check, finish
from fanatec.settings import public_table

errors, sent = [], []
FAV_FILE = OUT / "fanatec_favorites.json"
TABLE = public_table()
VALS = {"sen": 900, "ffb": 60, "ffs": "Linear", "ndp": 35, "nfr": 10, "nin": 10, "for": 50, "spr": 50, "dpr": 50, "fei": 80, "int": 3, "brf": 63, "bli": 101}
PROF_VALS = dict(VALS)
fz = {"conn": None, "closed": 0, "opened": 0}
FAVS = []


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
    route.send(json.dumps({"type": "fanatec.favorites", "keys": list(FAVS)}))

    def on_msg(raw):
        m = json.loads(raw)
        sent.append(m)
        t = m.get("type")
        if t == "fanatec.favorites.set":
            wanted = set(FAVS) | {m["key"]} if m["on"] else set(FAVS) - {m["key"]}
            FAVS[:] = [d["key"] for d in TABLE if d["key"] in wanted]
            route.send(json.dumps({"type": "fanatec.favorites", "keys": list(FAVS)}))
        elif t == "fanatec.set":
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


def ramp_msg(active, value=900, target=540, done=0, total=36):
    return {"type": "fanatec.ramp", "active": active, **({"key": "sen", "from": 900, "target": target, "value": value, "done": done, "total": total} if active else {})}


def slider_checks(pg, root, prefix, ev, vis, txt):
    """D2b : curseur de rotation (iPad). Choisir n'écrit rien ; Appliquer envoie UN message ; Arrêter."""
    sen = root + " #fp-it-sen"
    pg.locator(sen).scroll_into_view_if_needed(); pg.wait_for_timeout(200)
    check(ev(f"document.querySelectorAll('{root} .fp-slider').length") == 1 and vis("#fp-it-sen .fp-slider") and not vis("#fp-it-sen .fp-ramp"), f"{prefix} un seul curseur, sur SEN ; rien à appliquer au départ")
    X = "([sel, v]) => { const r = document.querySelector(sel + ' .fp-rail').getBoundingClientRect(); const pct = v <= 1080 ? (v - 90) / 990 * 75 : 75 + (v - 1080) / 1440 * 25; return [r.x + r.width * pct / 100, r.y + 20]; }"
    at = lambda v: pg.evaluate(X, [sen, v])
    pick = lambda: txt("#fp-it-sen .fp-ramp-t")
    sent_now = lambda: (len(of("fanatec.set")), len(of("fanatec.ramp")))
    before = sent_now()
    x0, y0 = at(900); x1, _ = at(540)
    pg.mouse.move(x0, y0); pg.mouse.down(); pg.mouse.move(x1, y0, steps=12); pg.wait_for_timeout(150)
    mid = pick()
    pg.mouse.up(); pg.wait_for_timeout(250)
    check(mid == "Nouvelle valeur : 540°" and pick() == "Nouvelle valeur : 540°" and sent_now() == before, f"{prefix} glisser le curseur : 540° proposé, RIEN n'est envoyé ({pick()}, {sent_now()})")
    small = txt("#fp-it-sen .fp-ramp-s")
    check("rien n'est encore écrit" in small and "36 pas" in small and "22 s" in small, f"{prefix} nombre de pas et durée annoncés ({small})")
    check(txt("[data-v=sen]") == "900", f"{prefix} la valeur affichée reste celle de la base")
    pg.screenshot(path=str(OUT / "combine_fanatec_sen.png"))
    pg.click(f"{sen} [data-ramp=no]"); pg.wait_for_timeout(150)
    check(not vis("#fp-it-sen .fp-ramp") and sent_now() == before, f"{prefix} Annuler : proposition effacée, rien envoyé")
    # toucher la règle, puis un pas à la main efface la proposition
    x, y = at(720); pg.mouse.click(x, y); pg.wait_for_timeout(200)
    check(pick() == "Nouvelle valeur : 720°" and sent_now() == before, f"{prefix} toucher la règle : 720° proposé, rien envoyé ({pick()})")
    pg.click(f"{sen} .fp-b[data-dir='-1']"); pg.wait_for_timeout(250)
    check(not vis("#fp-it-sen .fp-ramp") and len(of("fanatec.ramp")) == before[1], f"{prefix} un appui sur − abandonne la proposition")
    VALS.update(PROF_VALS)                     # la fausse base a bien reçu ce pas : on la remet à zéro
    push(make_state()); pg.wait_for_timeout(200)
    # extrémités
    x, y = at(900); pg.mouse.move(x, y); pg.mouse.down(); pg.mouse.move(x - 2000, y, steps=5); pg.mouse.up(); pg.wait_for_timeout(150)
    low = pick()
    x, y = at(900); pg.mouse.move(x, y); pg.mouse.down(); pg.mouse.move(x + 2000, y, steps=5); pg.mouse.up(); pg.wait_for_timeout(150)
    check(low.endswith("90°") and pick().endswith("2520°"), f"{prefix} bornes : 90° et 2520° ({low} / {pick()})")
    pg.click(f"{sen} [data-ramp=no]"); pg.wait_for_timeout(100)
    # geste vertical (défilement) : rien
    pg.evaluate("""sel => { const t = document.querySelector(sel + ' .fp-rail'), r = t.getBoundingClientRect();
        const ev = (type, y) => t.dispatchEvent(new PointerEvent(type, { bubbles: true, pointerId: 9, clientX: r.x + 100, clientY: y, button: 0 }));
        ev('pointerdown', r.y + 10); ev('pointermove', r.y - 60); ev('pointercancel', r.y - 60); }""", sen)
    pg.wait_for_timeout(200)
    check(not vis("#fp-it-sen .fp-ramp"), f"{prefix} geste de défilement sur le curseur : aucune valeur proposée")
    # Appliquer → un seul message
    x, y = at(540); pg.mouse.click(x, y); pg.wait_for_timeout(150)
    pg.click(f"{sen} [data-ramp=go]"); pg.wait_for_timeout(200)
    ramps = of("fanatec.ramp")
    check(len(ramps) == before[1] + 1 and ramps[-1]["key"] == "sen" and ramps[-1]["target"] == 540 and len(of("fanatec.set")) == before[0] + 1,
          f"{prefix} Appliquer : un seul fanatec.ramp (540), aucun pas envoyé par l'iPad ({ramps[-1:]})")
    check(ev(f"document.querySelector('{sen} [data-ramp=go]').disabled"), f"{prefix} « Appliquer » ne peut pas être envoyé deux fois")
    # progression envoyée par le PC
    push(make_state(values=dict(VALS, sen=760), diffs=["sen"]))
    fz["conn"].send(json.dumps(ramp_msg(True, 760, 540, 14, 36))); pg.wait_for_timeout(250)
    check(pick() == "En cours : 760° → 540°" and vis("#fp-it-sen [data-ramp=stop]") and not vis("#fp-it-sen [data-ramp=go]"), f"{prefix} en cours : progression et bouton Arrêter ({pick()})")
    w = ev(f"parseInt(document.querySelector('{sen} .fp-prog u').style.width, 10)")
    check(w == 39, f"{prefix} barre de progression 14/36 ({w} %)")
    off = ev(f"[...document.querySelectorAll('{root} .fp-b')].every(b => b.getAttribute('aria-disabled') === 'true')")
    check(off and ev(f"document.querySelector('{root} [data-r=save]').getAttribute('aria-disabled')") == "true" and ev(f"document.querySelector('{root} [data-r=revert]').getAttribute('aria-disabled')") == "true",
          f"{prefix} pendant le changement : réglages, Enregistrer et Revenir bloqués")
    check(vis("[data-r=rampstop]") and "SEN en cours de changement" in txt("[data-r=msg]"), f"{prefix} « Arrêter » aussi dans la ligne de message (visible depuis toute vue)")
    n = len(of("fanatec.set"))
    pg.click(f"{root} #fp-it-ffb .fp-b[data-dir='1']", force=True); pg.wait_for_timeout(150)
    check(len(of("fanatec.set")) == n, f"{prefix} un appui pendant le changement n'envoie rien")
    pg.screenshot(path=str(OUT / "combine_fanatec_sen_encours.png"))
    pg.click(f"{root} .fp-view[data-view=fav]"); pg.wait_for_timeout(150)
    pg.click(f"{root} [data-r=rampstop]"); pg.wait_for_timeout(150)
    check(len(of("fanatec.ramp.cancel")) == 1, f"{prefix} Arrêter (ligne de message) : fanatec.ramp.cancel")
    pg.click(f"{sen} [data-ramp=stop]"); pg.wait_for_timeout(150)
    check(len(of("fanatec.ramp.cancel")) == 2, f"{prefix} Arrêter (carte SEN) : fanatec.ramp.cancel")
    fz["conn"].send(json.dumps(ramp_msg(False)))
    fz["conn"].send(json.dumps({"type": "fanatec.rampResult", "id": 1, "status": "cancelled", "message": "SEN : arrêt à 760 après 14/36 pas (essai)"}))
    pg.wait_for_timeout(300)
    check(not vis("#fp-it-sen .fp-ramp") and not vis("[data-r=rampstop]") and "arrêt à 760" in txt("[data-r=msg]"), f"{prefix} arrêté : résultat affiché, commandes rendues")
    check(ev(f"document.querySelector('{root} #fp-it-ffb .fp-b').getAttribute('aria-disabled')") == "false", f"{prefix} les réglages redeviennent actifs")
    pg.click(f"{root} .fp-view[data-view=all]"); pg.wait_for_timeout(150)
    push(make_state()); pg.wait_for_timeout(200)


def views_checks(pg, root, prefix, ev, vis, txt):
    """D2a : deux vues, favoris, appui sûr (propre à l'iPad). Se termine sur la vue « Tous les réglages »."""
    shown = lambda: ev(f"[...document.querySelectorAll('{root} .fp-it')].filter(e => e.offsetParent).map(e => e.dataset.key)")
    on_view = lambda: ev(f"[...document.querySelectorAll('{root} .fp-view.is-on')].map(b => b.dataset.view)")
    check(ev("!document.getElementById('hd').hidden && document.getElementById('hd-title').textContent === 'Fanatec' && !document.getElementById('hd-fzstate').hidden"), f"{prefix} en-tête « Fanatec » avec la pastille d'état")
    pill = ev("(() => { const s = getComputedStyle(document.getElementById('hd-fzstate')); return [s.borderTopStyle, s.borderTopColor, Math.round(document.getElementById('hd-fzstate').getBoundingClientRect().height)]; })()")
    check(pill == ["solid", "rgb(47, 210, 122)", 36], f"{prefix} pastille « Connectée » : contour vert ({pill})")
    check(on_view() == ["fav"] and vis(".fp-nofav") and not shown(), f"{prefix} première ouverture : vue Favoris, « Aucun favori » expliqué")
    pg.click(f"{root} [data-r=goall]"); pg.wait_for_timeout(200)
    check(on_view() == ["all"] and len(shown()) == 13, f"{prefix} « Voir tous les réglages » : les 13 réglages")
    width = ev(f"Math.min(...[...document.querySelectorAll('{root} .fp-it')].map(e => Math.round(e.getBoundingClientRect().width)))")
    check(width >= 700, f"{prefix} une ligne par réglage sur toute la largeur ({width} points)")
    small = ev(f"[...document.querySelectorAll('{root} .fp-b, {root} .fp-star, {root} .fp-view, {root} .fp-act')].filter(e => {{ const r = e.getBoundingClientRect(); return e.offsetParent && (r.width < 47.5 || r.height < 47.5); }}).length")
    check(small == 0, f"{prefix} cibles ≥ 48 points")

    # Appui sûr : un doigt qui glisse (défilement) n'écrit rien
    js_rect = "sel => { const r = document.querySelector(sel).getBoundingClientRect(); return [r.x + r.width / 2, r.y + r.height / 2]; }"

    def centre(sel):
        pg.locator(sel).scroll_into_view_if_needed(); pg.wait_for_timeout(150)
        return pg.evaluate(js_rect, sel)
    plus = root + " .fp-b[data-key=ffb][data-dir='1']"
    x, y = centre(plus)
    n = len(of("fanatec.set"))
    pg.mouse.move(x, y); pg.mouse.down(); pg.wait_for_timeout(80)
    check(len(of("fanatec.set")) == n, f"{prefix} doigt posé : rien n'est encore envoyé")
    pg.mouse.move(x, y - 40, steps=5); pg.wait_for_timeout(700); pg.mouse.up(); pg.wait_for_timeout(200)
    check(len(of("fanatec.set")) == n, f"{prefix} le doigt glisse puis se relève : aucun réglage envoyé, même après 700 ms")
    pg.mouse.move(x, y); pg.mouse.down(); pg.mouse.move(x, y - 30, steps=3); pg.mouse.move(x, y, steps=3); pg.mouse.up(); pg.wait_for_timeout(150)
    check(len(of("fanatec.set")) == n, f"{prefix} glissé puis revenu sur le bouton : toujours rien")
    pg.evaluate("""sel => { const b = document.querySelector(sel), r = b.getBoundingClientRect(),
        o = { bubbles: true, pointerId: 7, clientX: r.x + 10, clientY: r.y + 10, button: 0 };
        b.dispatchEvent(new PointerEvent('pointerdown', o)); b.dispatchEvent(new PointerEvent('pointercancel', o)); b.dispatchEvent(new PointerEvent('pointerup', o)); }""", plus)
    pg.wait_for_timeout(600)
    check(len(of("fanatec.set")) == n, f"{prefix} geste repris par le navigateur (pointercancel) : rien n'est envoyé")
    x, y = centre(plus)
    pg.mouse.move(x, y); pg.mouse.down(); pg.wait_for_timeout(100)
    ev(f"document.querySelector('{root} .fp-body').scrollTop += 60"); pg.wait_for_timeout(600); pg.mouse.up(); pg.wait_for_timeout(200)
    check(len(of("fanatec.set")) == n, f"{prefix} la liste défile pendant l'appui : rien n'est envoyé")

    # Favoris
    for k in ("brf", "sen", "ffb"):
        pg.click(f"{root} .fp-star[data-star={k}]"); pg.wait_for_timeout(150)
    check([(m["key"], m["on"]) for m in of("fanatec.favorites.set")] == [("brf", True), ("sen", True), ("ffb", True)], f"{prefix} étoile : fanatec.favorites.set (un réglage à la fois)")
    check(ev(f"[...document.querySelectorAll('{root} .fp-star[aria-pressed=true]')].map(b => b.dataset.star)") == ["sen", "ffb", "brf"], f"{prefix} étoiles pleines sur les favoris")
    check(len(of("fanatec.set")) == n, f"{prefix} les étoiles n'écrivent rien sur la base")
    pg.click(f"{root} .fp-view[data-view=fav]"); pg.wait_for_timeout(200)
    check(shown() == ["sen", "ffb", "brf"] and "Favoris · 3" in txt("[data-r=favlabel]") and not vis(".fp-nofav"), f"{prefix} vue Favoris : les 3 favoris, dans l'ordre de la table ({shown()})")
    check(ev(f"[...document.querySelectorAll('{root} .fp-g')].filter(e => e.offsetParent).length") == 2 and not ev(f"[...document.querySelectorAll('{root} .fp-g > .fp-lbl')].some(e => e.offsetParent)"), f"{prefix} vue Favoris : ni titres de groupe ni groupes vides")
    h = ev(f"Math.round(document.querySelector('{root} #fp-it-ffb').getBoundingClientRect().height)")
    check(h >= 96, f"{prefix} favoris : lignes plus hautes ({h})")
    push(make_state(values=dict(VALS, ffb=62, ndp=40), diffs=["ffb", "ndp"])); pg.wait_for_timeout(200)
    check(txt("[data-r=msg]") == "2 modifications non enregistrées, dont 1 hors favoris", f"{prefix} écarts non visibles signalés ({txt('[data-r=msg]')})")
    pg.click(f"{root} [data-r=save]"); pg.wait_for_timeout(150)
    check(ev(f"document.querySelectorAll('{root} .fp-diff__row').length") == 2, f"{prefix} la confirmation liste aussi l'écart hors favoris")
    pg.click(f"{root} [data-r=cno]"); pg.wait_for_timeout(100)
    pg.screenshot(path=str(OUT / "combine_fanatec_favoris.png"))
    pg.click(f"{root} .fp-view[data-view=all]"); pg.wait_for_timeout(150)
    check(txt("[data-r=msg]") == "2 modifications non enregistrées", f"{prefix} vue Tous : pas de mention « hors favoris »")
    check(ev("localStorage.getItem('combine_fz_view')") == "all", f"{prefix} dernière vue mémorisée")
    push(make_state()); pg.wait_for_timeout(200)
    slider_checks(pg, root, prefix, ev, vis, txt)


def run_panel(pg, root, prefix):
    """Scénario commun aux deux pages (root = sélecteur de l'hôte du panneau)."""
    ev = pg.evaluate
    vis = lambda sel: ev(f"(() => {{ const e = document.querySelector('{root} {sel}'); return !!e && !e.hidden && getComputedStyle(e).display !== 'none'; }})()")
    txt = lambda sel: ev(f"(document.querySelector('{root} {sel}')||{{}}).textContent")
    state = lambda: ev("document.querySelector('[data-r=state]').textContent")
    ipad = prefix.startswith("iPad")
    # 1. base absente
    check(vis(".fp-nobase") and not vis(".fp-groups") and not vis(".fp-foot"), f"{prefix} base absente : écran « Base non connectée », ni réglages ni boutons de profil")
    check("test" in (txt(".fp-nobase p") or ""), f"{prefix} la raison donnée par le serveur est affichée")
    check(state() == "Non connectée", f"{prefix} pastille « Non connectée » ({txt('[data-r=state]')})")
    # 2. base connectée
    push(make_state()); pg.wait_for_timeout(250)
    check(vis(".fp-nofav" if ipad else ".fp-groups") and not vis(".fp-nobase") and vis(".fp-foot"), f"{prefix} base connectée : les réglages remplacent l'écran d'absence")
    n_items = ev(f"document.querySelectorAll('{root} .fp-it').length")
    n_groups = ev(f"document.querySelectorAll('{root} .fp-g').length")
    check(n_items == 13 and n_groups == 5, f"{prefix} 13 réglages en 5 groupes construits depuis la table du serveur ({n_items}/{n_groups})")
    check(txt("[data-v=ffb]") == "60" and txt("[data-u=ffb]") == "%" and txt("[data-v=sen]") == "900", f"{prefix} valeurs lues affichées (FFB 60 %, SEN 900)")
    check(txt("[data-v=bli]") == "OFF", f"{prefix} BLI au maximum = OFF")
    check(txt("[data-r=car]") == "Porsche 963" and txt("[data-r=profile]") == "GT3 profil", f"{prefix} voiture et profil identifiés")
    check("3 voitures" in txt("[data-r=shared]") and "télémétrie" in txt("[data-r=shared]"), f"{prefix} profil partagé et méthode d'identification dits")
    check(ev(f"document.querySelector('{root} [data-r=save]').getAttribute('aria-disabled')") == "true", f"{prefix} Enregistrer / Revenir grisés sans écart")
    if ipad:                                    # D2a : l'iPad s'ouvre sur « Favoris »
        views_checks(pg, root, prefix, ev, vis, txt)
    else:
        check(not vis(".fp-views") and ev(f"document.querySelectorAll('{root} .fp-star').length") == 0, f"{prefix} présentation inchangée : ni sélecteur de vues ni étoiles")
    if not ipad:
        check(ev(f"document.querySelectorAll('{root} .fp-slider').length") == 0, f"{prefix} pas de curseur sur la Samsung")
        fz["conn"].send(json.dumps(ramp_msg(True, 760, 540, 14, 36))); pg.wait_for_timeout(250)
        check(vis("[data-r=rampstop]") and "760" in txt("[data-r=msg]") and ev(f"[...document.querySelectorAll('{root} .fp-b')].every(b => b.getAttribute('aria-disabled') === 'true')"),
              f"{prefix} un changement lancé depuis l'iPad est visible, réglages bloqués")
        n = len(of("fanatec.ramp.cancel"))
        pg.click(f"{root} [data-r=rampstop]"); pg.wait_for_timeout(150)
        check(len(of("fanatec.ramp.cancel")) == n + 1, f"{prefix} la Samsung peut l'arrêter")
        fz["conn"].send(json.dumps(ramp_msg(False))); pg.wait_for_timeout(200)
        check(not vis("[data-r=rampstop]"), f"{prefix} fin du changement : retour à la normale")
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
    check(vis(".fp-groups") and state() == "Lecture seule", f"{prefix} lecture seule : réglages visibles mais bloqués")
    # 11. retour à l'absence
    push(make_state(base={"status": "absent", "name": "Podium DD1"}, values=None, writable=False, profile=None)); pg.wait_for_timeout(200)
    check(vis(".fp-nobase") and not vis(".fp-groups"), f"{prefix} base débranchée : retour à l'écran « Base non connectée »")


async def real_favorites():
    url = f"{WS_BASE}/ws/fanatec?token={TOKEN}"

    async def favs_of(ws, seconds=1.5):
        got = []
        try:
            while True:
                d = json.loads(await asyncio.wait_for(ws.recv(), seconds))
                if d["type"] == "fanatec.favorites":
                    got.append(d["keys"])
                    return got + await favs_of(ws, 0.4)
        except asyncio.TimeoutError:
            return got
    async with websockets.connect(url) as a, websockets.connect(url) as b:
        check((await favs_of(a))[:1] == [[]] and (await favs_of(b))[:1] == [[]], "serveur : liste des favoris envoyée à la connexion (vide au départ)")
        await a.send(json.dumps({"type": "fanatec.favorites.set", "key": "brf", "on": True}))
        await favs_of(a); await favs_of(b, 0.8)
        await a.send(json.dumps({"type": "fanatec.favorites.set", "key": "ffb", "on": True}))
        ga, gb = await favs_of(a), await favs_of(b, 0.8)
        check(bool(ga and gb) and ga[-1] == gb[-1] == ["ffb", "brf"], f"serveur : les deux écrans reçoivent la liste, dans l'ordre de la table ({gb[-1:]})")
        check(json.loads(FAV_FILE.read_text(encoding="utf-8")) == {"keys": ["ffb", "brf"]}, "serveur : enregistré dans le fichier de test")
        for bad in ({"key": "inconnu", "on": True}, {"key": "ffb", "on": "oui"}, {"key": ["ffb"], "on": True}):
            await a.send(json.dumps(dict(bad, type="fanatec.favorites.set")))
            got = await favs_of(a)
            check(bool(got) and got[-1] == ["ffb", "brf"], f"serveur : demande invalide ignorée ({bad})")
        await a.send(json.dumps({"type": "fanatec.favorites.set", "key": "brf", "on": False}))
        got = await favs_of(a)
        check(bool(got) and got[-1] == ["ffb"], "serveur : retrait d'un favori")
        FAV_FILE.write_text("{ casse", encoding="utf-8")
        await a.send(json.dumps({"type": "fanatec.favorites.set", "key": "sen", "on": True}))
        await favs_of(a)
        check(FAV_FILE.read_text(encoding="utf-8") == "{ casse", "serveur : un fichier illisible n'est pas écrasé")
    FAV_FILE.unlink()


asyncio.run(real_favorites())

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
