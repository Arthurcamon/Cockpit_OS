"""Vérifie le lot B de la « Liste de fonctions » : volumes de Setup (2) et colonne de droite de Remote (8).

Rien n'est envoyé au PC : `send` est remplacé par un enregistreur, l'état audio est simulé.
Lancer : PYTHONUTF8=1 python docs/nothing/outils/verif_lotB.py
"""
from _base import check, finish, session


def apps(n):
    return [{"name": f"App{i}", "pid": 1000 + i, "volume": 0.1 * i, "muted": False, "icon_url": None} for i in range(1, n + 1)]


def audio(n, master=0.55, muted=False):
    return {"type": "audio.state", "master_volume": master, "muted": muted, "applications": apps(n), "bluetooth": None}


def cols(p):
    return p.evaluate("[...document.querySelectorAll('#audio-apps-list .audio-app-item-modern')].map(e => [e.classList.contains('is-master'), e.querySelector('.audio-app-name-modern').textContent])")


def vis(p, sel):
    return p.evaluate("s => { const e = document.querySelector(s); return !!e && getComputedStyle(e).display !== 'none' && e.offsetParent !== null; }", sel)


for light in (False, True):
    label = "clair" if light else "sombre"
    with session(theme_light=light) as s:
        p = s.page
        print(f"--- thème {label} ---")
        p.evaluate("window.__sent = []; window.send = function(m) { window.__sent.push(m); }")

        # ── 2. Volumes ──────────────────────────────────────────────────────────────
        s.goto_tab("setup", 900)
        s.msg(audio(2))
        c = cols(p)
        check(c[0] == [True, "Windows"] and len(c) == 3, f"volumes : Windows en premier + 2 applications ({c})")
        check(not vis(p, "#audio-pages"), "volumes : pas de pagination avec 2 applications")
        v = p.evaluate("document.querySelector('.is-master .audio-app-value-modern').textContent")
        check(v == "55", f"volumes : la colonne Windows suit le volume principal ({v})")

        s.msg(audio(7))
        c = cols(p)
        check(len(c) == 4 and c[0][0] and [x[1] for x in c[1:]] == ["App1", "App2", "App3"], f"volumes : Windows + 3 applications en page 1 ({c})")
        dots = p.evaluate("document.querySelectorAll('#audio-pages .vol-pages__dot').length")
        check(vis(p, "#audio-pages") and dots == 3, f"volumes : 3 points de pagination pour 7 applications ({dots})")
        size = p.evaluate("(() => { const r = document.querySelector('#audio-pages .vol-pages__dot').getBoundingClientRect(); return Math.round(r.height); })()")
        check(size >= 48, f"volumes : points tactiles (hauteur {size} px, zone élargie à 76 px par ::after)")
        s.shot(f"lotB-{label}-volumes-p1")

        p.click('#audio-pages .vol-pages__dot[data-page="1"]')
        p.wait_for_timeout(300)
        c = cols(p)
        check(c[0][0] and [x[1] for x in c[1:]] == ["App4", "App5", "App6"], f"volumes : page 2 = App4 à App6, Windows reste en tête ({c})")
        p.click('#audio-pages .vol-pages__dot[data-page="2"]')
        p.wait_for_timeout(300)
        c = cols(p)
        check(c[0][0] and [x[1] for x in c[1:]] == ["App7"], f"volumes : page 3 = App7 seule ({c})")
        s.shot(f"lotB-{label}-volumes-p3")

        # une mise à jour du serveur ne ramène pas à la page 1
        s.msg(audio(7, master=0.3))
        c = cols(p)
        check(c[1][1] == "App7", "volumes : la page courante est conservée à la mise à jour")
        # moins d'applications : la page est ramenée dans les bornes
        s.msg(audio(2))
        c = cols(p)
        check(len(c) == 3 and not vis(p, "#audio-pages"), f"volumes : page ramenée dans les bornes si les apps disparaissent ({len(c)} colonnes)")

        # réglage du volume Windows (aucun envoi réel)
        p.evaluate("window.__sent.length = 0")
        sl = p.evaluate("(() => { const s = document.querySelector('.is-master .audio-app-slider-modern'); s.value = 80; s.dispatchEvent(new Event('input', {bubbles: true})); return s.value; })()")
        p.wait_for_timeout(300)
        sent = p.evaluate("window.__sent.filter(m => m && /volume/i.test(JSON.stringify(m)))")
        check(sl == "80" and len(sent) >= 1, f"volumes : réglage du volume Windows envoyé ({len(sent)} message(s))")
        p.evaluate("window.__sent.length = 0")
        p.click(".is-master .audio-app-mute-btn")
        p.wait_for_timeout(200)
        sent = p.evaluate("window.__sent.filter(m => m && /mute/i.test(JSON.stringify(m)))")
        check(len(sent) == 1, f"volumes : muet Windows envoyé ({len(sent)} message(s))")

        # ── 8. Remote ───────────────────────────────────────────────────────────────
        s.goto_tab("remote", 900)
        p.wait_for_timeout(500)
        s.remote_sent.clear()
        right = p.evaluate("[...document.querySelectorAll('.rt-side button')].filter(b => b.offsetParent).map(b => b.textContent.trim())")
        check(right == ["Clic gauche", "Clic droit", "Copier", "Coller", "Capture d'écran", "Fermer la fenêtre"],
              f"remote : colonne de droite = 2 clics + 4 raccourcis ({right})")
        check(p.evaluate("!document.querySelector('[data-rt-click=\"double\"], [data-rt-click=\"middle\"], [data-rt-scroll]')"),
              "remote : plus de double clic, clic molette ni boutons de défilement")
        small = p.evaluate("[...document.querySelectorAll('.rt-side button')].filter(b => Math.min(b.offsetWidth, b.offsetHeight) < 76).map(b => b.textContent.trim())")
        check(not small, f"remote : boutons ≥ 76 px ({small})")
        for name in ("copy", "paste", "screenshot", "close_window"):
            p.evaluate("n => document.querySelector(`[data-shortcut=\"${n}\"]`).dispatchEvent(new PointerEvent('pointerdown', {bubbles: true, cancelable: true}))", name)
        p.wait_for_timeout(300)
        sent = [m.get("name") for m in s.remote_sent if isinstance(m, dict) and m.get("type") == "shortcut"]
        check(sent == ["copy", "paste", "screenshot", "close_window"], f"remote : raccourcis envoyés {sent}")
        check(p.evaluate("!document.querySelector('#rt-kbsheet [data-shortcut=\"screenshot\"], #rt-kbsheet [data-shortcut=\"close_window\"]')"), "remote : pas de doublon dans la feuille clavier")
        hint = p.evaluate("document.querySelector('#rt-touchpad').textContent")
        check("clic droit" not in hint.lower() and "appui long" not in hint.lower(), "remote : le pavé n'annonce plus le clic droit à l'appui long")
        # appui long immobile sur le pavé : aucun clic droit
        s.remote_sent.clear()
        box = p.evaluate("(() => { const r = document.getElementById('rt-touchpad').getBoundingClientRect(); return [r.left + r.width / 2, r.top + r.height / 2]; })()")
        p.mouse.move(box[0], box[1])
        p.mouse.down()
        p.wait_for_timeout(900)
        p.mouse.up()
        rc = len([m for m in s.remote_sent if isinstance(m, dict) and m.get("type") == "mouse.click" and m.get("button") == "right"])
        check(rc == 0, f"remote : appui long sur le pavé = pas de clic droit ({rc})")
        s.remote_sent.clear()
        p.click('[data-rt-click="right"]')
        p.wait_for_timeout(300)
        rc = len([m for m in s.remote_sent if isinstance(m, dict) and m.get("type") == "mouse.click" and m.get("button") == "right"])
        check(rc == 1, f"remote : le bouton « Clic droit » envoie le clic droit ({rc})")
        s.shot(f"lotB-{label}-remote")

        check(not s.errors, f"aucune erreur JS ({s.errors[:2]})")
        check(not s.blocked, f"aucune action PC déclenchée ({s.blocked})")

finish()
