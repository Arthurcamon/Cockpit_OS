"""AUDIT lot H — page Fanatec de l'Endurance (FAN-02, FAN-04) : source de l'identification, avertissement si l'application
Fanatec est ouverte, accord (`ack`) envoyé avec « Enregistrer » / « Revenir ». UNIQUEMENT un faux serveur Fanatec
(page.route_web_socket) : le vrai module Fanatec n'est pas utilisé, aucune écriture HID possible.
"""
import json
import re

import _browser as B
import _hermetic as H
from _hermetic import check
from playwright.sync_api import sync_playwright

H.use_sandbox()
H.start_server()

TABLE = [{"key": "ffb", "abbr": "FFB", "name": "Force", "group": "FORCE", "kind": "step", "min": 0, "max": 100, "step": 1, "unit": "%"}]


def state(method, app=None):
    return {"type": "fanatec.state", "base": {"status": "connected", "name": "Podium DD1", "reason": ""}, "writable": True,
            "lock": {"active": False, "reason": ""}, "table": TABLE, "values": {"ffb": 60},
            "profile": {"file": "P.pws", "name": "Profil P", "method": method, "level": 1, "sharedCount": 1,
                        "source": "telemetry" if method in ("voiture", "equipe") else "base", "values": {"ffb": 55}},
            "candidates": [], "diffs": ["ffb"], "car": {"name": "Voiture"}, "event": "", "eventSeq": 0, "lost": 0, "notes": [],
            "app": app or {"running": False, "name": "", "blocking": False}}


sent = []
holder = {}


def fz_mock(ws):
    holder["ws"] = ws
    ws.on_message(lambda m: sent.append(json.loads(m)))
    ws.send(json.dumps(state("equipe")))


def push(st):
    holder["ws"].send(json.dumps(st))
    page.wait_for_timeout(400)


with sync_playwright() as p:
    browser, ctx, page = B.new_page(p)
    page.route_web_socket(re.compile(r".*/ws/fanatec.*"), fz_mock)
    B.open_app(page)
    B.goto_tab(page, "automobile")
    page.click('#tab-automobile [data-launch="endurance"]')
    page.wait_for_timeout(1200)
    page.click('.en-tab[data-page="fanatec"]')
    page.wait_for_timeout(1200)

    print("\n— FAN-02 : source de l'identification et accord avant Enregistrer / Revenir")
    shared = page.evaluate("document.getElementById('en-fz-shared').textContent")
    check("télémétrie" in shared, f"FAN-02 : la page dit que le profil vient de la télémétrie ({shared!r})")
    page.click("#en-fz-save")
    page.wait_for_timeout(400)
    txt = page.evaluate("document.getElementById('en-fz-confirm-text').textContent")
    check("télémétrie" in txt and "ATTENTION" in txt, f"FAN-02 : la confirmation avertit que l'identification vient d'une télémétrie non authentifiée ({txt[:70]!r}…)")
    page.click("#en-fz-confirm-ok")
    page.wait_for_timeout(400)
    saves = [m for m in sent if m.get("type") == "fanatec.save"]
    check(len(saves) == 1 and saves[0].get("ack") == "equipe" and saves[0].get("keys") == ["ffb"], f"FAN-02 : « Enregistrer » envoie l'accord de la méthode affichée ({saves})")
    page.click("#en-fz-revert")
    page.wait_for_timeout(400)
    page.click("#en-fz-confirm-ok")
    page.wait_for_timeout(400)
    reverts = [m for m in sent if m.get("type") == "fanatec.revert"]
    check(len(reverts) == 1 and reverts[0].get("ack") == "equipe", f"FAN-02 : « Revenir » envoie aussi l'accord ({reverts})")

    push(state("etat"))
    txt2 = ""
    page.click("#en-fz-save")
    page.wait_for_timeout(400)
    txt2 = page.evaluate("document.getElementById('en-fz-confirm-text').textContent")
    check("ATTENTION" not in txt2, "FAN-02 : profil identifié par l'état de la base → aucun avertissement de télémétrie")
    page.click("#en-fz-confirm-ok")
    page.wait_for_timeout(300)
    saves = [m for m in sent if m.get("type") == "fanatec.save"]
    check(saves[-1].get("ack") == "etat", f"FAN-02 : l'accord envoyé suit la méthode affichée ({saves[-1].get('ack')!r})")

    print("\n— FAN-04 : application Fanatec ouverte")
    page.wait_for_timeout(10500)                  # le message temporaire « Enregistrement… » (10 s) laisse la place à la ligne d'état
    push(state("etat", {"running": True, "name": "FanaLab.exe", "blocking": False}))
    msg = page.evaluate("document.getElementById('en-fz-msg').textContent")
    check("Application Fanatec ouverte" in msg and "désactivées" not in msg, f"FAN-04 : avertissement affiché, réglages encore possibles ({msg!r})")
    push(state("etat", {"running": True, "name": "FanaLab.exe", "blocking": True}))
    msg = page.evaluate("document.getElementById('en-fz-msg').textContent")
    check("écritures désactivées" in msg, f"FAN-04 : mode blocage → « écritures désactivées » ({msg!r})")
    push(state("etat"))
    msg = page.evaluate("document.getElementById('en-fz-msg').textContent")
    check("Application Fanatec" not in msg, f"FAN-04 : application fermée → l'avertissement disparaît ({msg!r})")
    check(not [e for e in page._errs if "Error" in e], f"aucune erreur JavaScript ({[e for e in page._errs][:2]})")
    page.evaluate("exitAutomobileFullscreen()")
    page.close(); ctx.close(); browser.close()

H.finish()
