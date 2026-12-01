"""Vérifie le lot A de la « Liste de fonctions » : Wi-Fi désactivé (1), onglet Performance retiré (4),
pochette de la notch → lecteur (6, déjà vérifié par verif_deezer.py), bandeau mini-lecteur Deezer (7).

Lancer : PYTHONUTF8=1 python docs/nothing/outils/verif_lotA.py
"""
import ast
from pathlib import Path

from _base import check, finish, session

ROOT = Path(__file__).resolve().parents[3]

# --- 4. Compagnon : plus d'onglet Performance (analyse du source, sans lancer l'interface Tk) ---
src = (ROOT / "companion_app" / "app.py").read_text(encoding="utf-8")
tabs = None
for node in ast.walk(ast.parse(src)):
    if isinstance(node, ast.Assign) and any(getattr(t, "id", "") == "TABS" for t in node.targets):
        tabs = [e.elts[0].value for e in node.value.elts]
check(tabs == ["Serveur", "Apps & Jeux", "Macros", "Appareils connectés"], f"compagnon : onglets {tabs}")
check(not (ROOT / "companion_app" / "tabs" / "performance_tab.py").exists(), "compagnon : performance_tab.py supprimé")

MEDIA = {"type": "media.state", "status": "playing", "title": "Titre 1", "artist": "Mara Voss", "album": "Halo",
         "position": 42, "duration": 200, "player": "deezer", "repeat": "none", "shuffle": False}


def vis(page, sel):
    return page.evaluate("s => { const e = document.querySelector(s); return !!e && getComputedStyle(e).display !== 'none' && e.offsetParent !== null; }", sel)


for light in (False, True):
    label = "clair" if light else "sombre"
    with session(theme_light=light) as s:
        p = s.page
        print(f"--- thème {label} ---")
        p.evaluate("window.__sent = []; const o = window.send; window.send = function(m) { window.__sent.push(m); }")

        # --- 1. Wi-Fi ---
        s.goto_tab("setup", 900)
        s.msg({"type": "wifi.state", "enabled": True, "connected": True, "ssid": "Freebox"})
        check(p.evaluate("document.getElementById('net-card-wifi').classList.contains('is-disabled')"), "wifi : tuile désactivée (grisée)")
        check(p.evaluate("getComputedStyle(document.getElementById('net-card-wifi')).opacity") < "0.6", "wifi : tuile visiblement atténuée")
        p.click("#net-card-wifi")
        p.wait_for_timeout(300)
        toast = p.evaluate("(document.getElementById('cockpit-toast') || {}).textContent || ''")
        check("Wi-Fi" in toast and "disponible" in toast, f"wifi : notification au toucher ({toast!r})")
        sent = p.evaluate("window.__sent.filter(m => m && m.type === 'wifi.command').length")
        check(sent == 0, f"wifi : aucune commande envoyée au PC ({sent})")
        p.mouse.move(0, 0)
        p.click("#net-card-wifi", delay=900)  # appui long : pas de sur-menu non plus
        p.wait_for_timeout(300)
        check(not p.evaluate("document.getElementById('net-overlay').classList.contains('is-open')"), "wifi : l'appui long n'ouvre pas le sur-menu")
        s.shot(f"lotA-{label}-setup")

        # --- 7. Bandeau mini-lecteur ---
        s.goto_tab("shortcuts")
        check(not vis(p, "#dz-mini"), "mini-lecteur : absent des autres onglets")
        s.goto_tab("deezer", 900)
        s.msg(MEDIA)
        check(vis(p, "#dz-mini"), "mini-lecteur : visible sur l'onglet Deezer")
        h = p.evaluate("Math.round(document.getElementById('dz-mini').getBoundingClientRect().height)")
        check(h >= 76, f"mini-lecteur : hauteur ≥ 76 px ({h})")
        got = p.evaluate("(m) => { handleMessage(m); return [document.getElementById('dzm-title').textContent, document.getElementById('dzm-artist').textContent]; }", MEDIA)
        check(got == ["Titre 1", "Mara Voss"], f"mini-lecteur : titre et artiste ({got})")
        inside = p.evaluate("(() => { const r = document.getElementById('dz-mini').getBoundingClientRect(); return r.bottom <= innerHeight && r.top > 0; })()")
        check(inside, "mini-lecteur : entièrement dans l'écran")
        s.shot(f"lotA-{label}-deezer-mini")
        # bouton lecture / pause : n'ouvre pas le lecteur
        p.click("#dzm-play")
        p.wait_for_timeout(300)
        check(not vis(p, "#view-player"), "mini-lecteur : lecture / pause n'ouvre pas le lecteur")
        cmds = p.evaluate("window.__sent.filter(m => m && /toggle/.test(JSON.stringify(m))).length")
        check(cmds >= 1, f"mini-lecteur : commande lecture / pause envoyée ({cmds})")
        # le reste du bandeau : ouvre le lecteur, bandeau masqué dedans
        p.click("#dz-mini .dz-mini__text")
        p.wait_for_timeout(400)
        check(vis(p, "#view-player"), "mini-lecteur : toucher le bandeau ouvre le lecteur")
        check(not vis(p, "#dz-mini"), "mini-lecteur : masqué dans le lecteur plein écran")
        p.click("#header-back")
        p.wait_for_timeout(300)
        check(vis(p, "#dz-mini"), "mini-lecteur : de retour après « Retour »")

        # --- 6. pochette de la notch (déjà couverte par verif_deezer.py) ---
        s.goto_tab("shortcuts")
        p.click("#header-notch")
        p.wait_for_timeout(500)
        p.click("#notchmenu-cover-box")
        p.wait_for_timeout(900)
        check(vis(p, "#view-player"), "pochette de la notch : ouvre le lecteur")

        check(not s.errors, f"aucune erreur JS ({s.errors[:2]})")
        check(not s.blocked, f"aucune action PC déclenchée ({s.blocked})")

finish()
