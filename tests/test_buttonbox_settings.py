"""C4 — Choix des touches de la button box depuis la Samsung (Réglages).

SÉCURITÉ : le serveur de test écrit dans tests/.output/buttonbox_config.json (COCKPIT_BUTTONBOX_CONFIG) et ne tape aucune
touche ; le vrai buttonbox_config.json est comparé avant / après et ne doit pas changer.
"""
import asyncio
import json
import tempfile
from pathlib import Path

import websockets
from playwright.sync_api import sync_playwright

from _common import BASE, OUT, ROOT, TOKEN, WS_BASE, check, finish
import services.scancode_input as sci

REAL = ROOT / "buttonbox_config.json"
before = REAL.read_bytes() if REAL.exists() else None
TEST_FILE = OUT / "buttonbox_config.json"
errors = []

# ── 1. Contrôle des touches ──
ok_cases = {"h": "H", "H": "H", "ctrl+H": "ctrl+H", "SHIFT+ctrl+f5": "ctrl+shift+F5", "esc": "Esc", "num4": "num4", "alt+up": "alt+up", "f12": "F12"}
for given, expected in ok_cases.items():
    got, why = sci.normalize_key(given)
    check(got == expected, f"touche acceptée « {given} » → « {expected} » ({got} {why})")
for bad in ("", "win+r", "alt+F4", "ctrl+alt+F4", "alt+tab", "ctrl+esc", "alt+space", "ctrl+alt+delete", "ctrl+ctrl+h", "ctrl+shift+alt+h", "bonjour", "h+i", "ctrl+", "f13", "é"):
    got, why = sci.normalize_key(bad)
    check(got is None and why, f"refusée « {bad} » ({why})")


async def unit():
    tmp = Path(tempfile.mkdtemp()) / "bb.json"
    saved, sci.CONFIG_PATH = sci.CONFIG_PATH, tmp
    try:
        tmp.write_text(json.dumps({"_aide": "texte à garder", "buttons": {"starter": {"key": "S", "mode": "hold"}, "headlights": {"key": "H"}, "perso": {"key": "J"}}}), encoding="utf-8")
        box = sci.ButtonBox()
        ok, why = await box.set_key("starter", "ctrl+d")
        d = json.loads(tmp.read_text(encoding="utf-8"))
        check(ok and d["buttons"]["starter"] == {"key": "ctrl+D", "mode": "hold"}, f"changement enregistré, mode « maintenu » gardé ({d['buttons']['starter']})")
        check(d["_aide"] == "texte à garder" and d["buttons"]["perso"] == {"key": "J"} and d["buttons"]["headlights"] == {"key": "H"}, "le reste du fichier est intact")
        check(box.buttons()["starter"]["key"] == "ctrl+D", "pris en compte tout de suite")
        ids = [b["id"] for b in box.settings_message()["buttons"]]
        check(ids[:14] == list(sci.DEFAULT_BUTTONS) and "perso" in ids, "liste : les 14 boutons puis les boutons ajoutés à la main")
        ok, why = await box.set_key("inconnu", "h")
        check(not ok and "inconnu" in why.lower(), f"bouton inconnu refusé ({why})")
        text = tmp.read_text(encoding="utf-8")
        ok, why = await box.set_key("headlights", "alt+F4")
        check(not ok and tmp.read_text(encoding="utf-8") == text, "raccourci Windows refusé, fichier inchangé")
        tmp.write_text("{ pas du json", encoding="utf-8")
        ok, why = await box.set_key("headlights", "k")
        check(not ok and tmp.read_text(encoding="utf-8") == "{ pas du json", f"fichier illisible : jamais écrasé ({why})")
        tmp.unlink()
        ok, why = await box.set_key("headlights", "k")
        d = json.loads(tmp.read_text(encoding="utf-8"))
        check(ok and d["buttons"]["headlights"]["key"] == "K" and d["buttons"]["starter"]["mode"] == "hold", "fichier absent : créé avec les touches d'origine")
    finally:
        sci.CONFIG_PATH = saved


asyncio.run(unit())


# ── 2. Serveur : rôles ──
async def drain(ws, seconds=0.8):
    out = []
    try:
        while True:
            out.append(json.loads(await asyncio.wait_for(ws.recv(), seconds)))
    except asyncio.TimeoutError:
        return out


async def server():
    url = f"{WS_BASE}/ws?token={TOKEN}"
    async with websockets.connect(url) as sam, websockets.connect(url) as ipad:
        await sam.send(json.dumps({"type": "device.hello", "role": "master"}))
        await ipad.send(json.dumps({"type": "device.hello", "role": "slave"}))
        await drain(sam); await drain(ipad)
        for msg in ({"type": "buttonbox.set", "button": "headlights", "key": "j"}, {"type": "buttonbox.settings.request"}):
            await ipad.send(json.dumps(msg))
            got = await drain(ipad)
            check(any(m["type"] == "error" for m in got) and not any(m["type"] in ("buttonbox.settings", "buttonbox.set.result") for m in got), f"l'iPad ne peut pas : {msg['type']}")
        check(not TEST_FILE.exists(), "rien n'a été écrit")
        await sam.send(json.dumps({"type": "buttonbox.set", "button": "headlights", "key": "ctrl+j"}))
        a, b = await drain(sam), await drain(ipad)
        res = [m for m in a if m["type"] == "buttonbox.set.result"]
        check(res and res[0]["ok"], f"la Samsung change une touche ({res})")
        cfg = [m for m in b if m["type"] == "buttonbox.config"]
        check(cfg and cfg[-1]["buttons"]["headlights"]["key"] == "ctrl+J", "l'iPad reçoit aussitôt la nouvelle lettre")
        check(not [m for m in b if m["type"] == "buttonbox.settings"], "la liste de réglage n'est pas envoyée à l'iPad")
        check(json.loads(TEST_FILE.read_text(encoding="utf-8"))["buttons"]["headlights"]["key"] == "ctrl+J", "écrit dans le fichier de test")
        await sam.send(json.dumps({"type": "buttonbox.set", "button": "headlights", "key": "x" * 60}))
        check(any(m["type"] == "error" for m in await drain(sam)), "message mal formé refusé")
        await sam.send(json.dumps({"type": "buttonbox.set", "button": "headlights", "key": "h"})); await drain(sam)


asyncio.run(server())

# ── 3. Écran de la Samsung ──
with sync_playwright() as p:
    browser = p.chromium.launch(channel="msedge", headless=True)
    pg = browser.new_page(viewport={"width": 1920, "height": 1200})
    pg.on("pageerror", lambda e: errors.append("pageerror: " + str(e)))
    pg.route("**/shortcuts/**", lambda r: r.fulfill(status=200, body="{}"))
    pg.goto(f"{BASE}/?token={TOKEN}")
    pg.wait_for_selector("#header-settings-btn", timeout=15000)
    pg.wait_for_timeout(1500)
    ev = pg.evaluate
    pg.click("#header-settings-btn"); pg.wait_for_selector("[data-go=bbox]", state="visible", timeout=10000)
    pg.click("[data-go=bbox]"); pg.wait_for_selector("#rgx-bb-list [data-bb]", timeout=5000)
    rows = ev("[...document.querySelectorAll('#rgx-bb-list [data-bb]')].map(r => [r.dataset.bb, r.querySelector('.rgx-bb-chip').textContent])")
    check(len(rows) == 14 and rows[0] == ["pit_limiter", "L"] and ["escape", "Échap"] in rows, f"14 boutons avec leur touche ({rows[:3]})")
    seat = ev("[...document.querySelectorAll('#rgx-bb-list [data-bb^=seat_]')].map(r => r.textContent)")
    check(len(seat) == 6 and "Siège : monter" in seat[5] and "Siège : vision −" in seat[0], f"réglages du siège nommés ({seat[:2]})")
    check("touche maintenue" in ev("document.querySelector('[data-bb=starter]').textContent"), "démarreur : « touche maintenue » indiqué")
    check(ev("document.getElementById('rgx-bb-warn').hidden") and ev("document.getElementById('rgx-bb-over').hidden"), "ni doublon ni fenêtre ouverte au départ")
    pg.screenshot(path=str(OUT / "samsung_buttonbox.png"))
    pg.click("[data-bb=headlights]"); pg.wait_for_timeout(150)
    check(ev("document.getElementById('rgx-bb-prev').textContent") == "H", "fenêtre de choix : touche actuelle affichée")
    small = ev("[...document.querySelectorAll('#rgx-bb-over .rgx-bb-k, #rgx-bb-over .btn')].filter(b => { const r = b.getBoundingClientRect(); return r.width && (r.width < 72 || r.height < 72); }).length")
    check(small == 0, f"toutes les cibles tactiles ≥ 72 px ({small} trop petites)")
    fits = ev("(() => { const s = document.querySelector('.rgx-bb-sheet'); const r = s.getBoundingClientRect(); return [r.top >= 0, r.bottom <= innerHeight, s.scrollHeight <= s.clientHeight + 1]; })()")
    check(all(fits), f"la fenêtre tient à l'écran sans défiler ({fits})")
    check(ev("!document.querySelector('#rgx-bb-over input, #rgx-bb-over textarea')"), "aucun champ de saisie : pas de clavier à l'écran")
    gap = ev("(() => { const s = document.querySelector('.rgx-bb-sheet').getBoundingClientRect(), n = document.querySelector('.header').getBoundingClientRect(); return [Math.round(s.top), Math.round(n.bottom)]; })()")
    check(gap[0] >= gap[1] - 1, f"la fenêtre de choix passe sous le bandeau du haut ({gap})")
    pg.click("#rgx-bb-over [data-mod=ctrl]"); pg.click("#rgx-bb-over [data-key=G]")
    check(ev("document.getElementById('rgx-bb-prev').textContent") == "Ctrl + G", "Ctrl + G composé")
    pg.screenshot(path=str(OUT / "samsung_buttonbox_choix.png"))
    pg.click("#rgx-bb-cancel"); pg.wait_for_timeout(200)
    check(ev("document.querySelector('[data-bb=headlights] .rgx-bb-chip').textContent") == "H", "Annuler : rien ne change")
    pg.click("[data-bb=headlights]"); pg.click("#rgx-bb-over [data-key=L]"); pg.click("#rgx-bb-ok"); pg.wait_for_timeout(900)
    check(ev("document.getElementById('rgx-bb-over').hidden") and ev("document.querySelector('[data-bb=headlights] .rgx-bb-chip').textContent") == "L", "Enregistrer : la liste montre la nouvelle touche")
    warn = ev("[document.getElementById('rgx-bb-warn').hidden, document.getElementById('rgx-bb-warn').textContent]")
    check(not warn[0] and "Limiteur" in warn[1] and "Phares" in warn[1], f"même touche sur deux boutons : signalé ({warn[1]})")
    check(json.loads(TEST_FILE.read_text(encoding="utf-8"))["buttons"]["headlights"]["key"] == "L", "enregistré par le serveur")
    pg.click("[data-bb=headlights]"); pg.click("#rgx-bb-over [data-mod=alt]"); pg.click("#rgx-bb-over [data-key=F4]"); pg.click("#rgx-bb-ok"); pg.wait_for_timeout(900)
    err = ev("[document.getElementById('rgx-bb-over').hidden, document.getElementById('rgx-bb-err').textContent]")
    check(not err[0] and "Windows" in err[1], f"Alt + F4 : refus expliqué, fenêtre gardée ({err[1]})")
    pg.click("#rgx-bb-def"); pg.click("#rgx-bb-ok"); pg.wait_for_timeout(900)
    check(ev("document.querySelector('[data-bb=headlights] .rgx-bb-chip').textContent") == "H" and ev("document.getElementById('rgx-bb-warn').hidden"), "« Touche d'origine » : retour à H, plus de doublon")
    pg.click(".rgx-page[data-page=bbox] .rgx-back"); pg.wait_for_timeout(200)
    check(ev("document.getElementById('settings-root').dataset.page") == "", "Retour vers les Réglages")
    browser.close()

check((REAL.read_bytes() if REAL.exists() else None) == before, "le vrai buttonbox_config.json n'a pas changé")
check(not errors, f"aucune erreur JS ({errors})")
finish()
