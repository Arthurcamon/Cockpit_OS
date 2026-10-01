"""Navigateur : vraies icônes d'applications, toasts, Deezer sans style inline."""
from playwright.sync_api import sync_playwright

from _common import BASE, OUT, TOKEN, check, finish

errors, bad = [], []
with sync_playwright() as p:
    browser = p.chromium.launch(channel="msedge", headless=True)
    page = browser.new_page(viewport={"width": 1920, "height": 1200})
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.on("response", lambda r: bad.append(f"{r.status} {r.url}") if r.status >= 400 and "favicon" not in r.url else None)
    page.goto(f"{BASE}/?token={TOKEN}")
    page.wait_for_selector("#tab-shortcuts .rc-grid", timeout=10000)

    # --- Icônes réelles (Setup) ---
    page.click('.tab-nav__btn[data-tab="setup"]')
    page.wait_for_selector("#app-grid .app-card[data-pid]", timeout=15000)
    page.wait_for_timeout(2500)
    icons = page.evaluate("""() => [...document.querySelectorAll('#app-grid .app-card')].map(c => {
        const img = c.querySelector('.ic img'); return [c.dataset.name, img ? img.getAttribute('src') : null, img ? img.naturalWidth : 0]; })""")
    for name, src, w in icons:
        print(f"   {name:28s} {src or '(emoji)'} {w}px")
    with_img = [i for i in icons if i[1]]
    # Les apps UWP (Calculatrice…) retombent normalement sur l'emoji : on en tolère une.
    check(len(with_img) >= len(icons) - 1, f"applications ouvertes : vraies icônes ({len(with_img)}/{len(icons)})")
    check(all(i[2] > 0 for i in with_img), "toutes les icônes se chargent (pas d'image cassée)")
    mixer = page.evaluate("""() => [...document.querySelectorAll('#apps-volume-content .app-item-icon, .apps-volume-content .app-item-icon')]
        .map(e => { const i = e.querySelector('img'); return i ? i.getAttribute('src') : e.textContent; })""")
    check(any(str(m).startswith("/assets/app_icons/") for m in mixer), f"mixeur de volume : vraies icônes ({mixer})")
    net = page.evaluate("[...document.querySelectorAll('#net-cards .net-card .ic')].map(e => [!!e.querySelector('svg'), e.textContent.trim(), Math.round(e.querySelector('svg').getBoundingClientRect().width)])")
    check(all(n[0] and n[1] == "" for n in net), f"cartes Wi-Fi/Bluetooth : SVG à la place des emojis {net}")
    check(all(n[2] == 30 for n in net), "SVG à la taille prévue (30px)")
    page.evaluate("UI.updateSetupWifi({type:'wifi.state', enabled:false, networks:[]})")
    empty = page.evaluate("(() => { const e = document.querySelector('#net-list-wifi .empty-state .ic'); return e ? [!!e.querySelector('svg'), e.textContent.trim()] : null; })()")
    check(empty and empty[0] and empty[1] == "", f"états vides du sur-menu réseau en SVG ({empty})")
    mute = page.evaluate("""() => { const b = document.querySelector('.audio-app-mute-btn[data-pid]'); const cs = getComputedStyle(b);
        b.classList.add('muted'); const cm = getComputedStyle(b).color; b.classList.remove('muted');
        return [b.getAttribute('style'), cs.width, cm, b.className]; }""")
    check(mute[0] is None and mute[1] == "36px", f"bouton muet stylé en CSS, sans style inline ({mute[:2]})")
    check(mute[2] == "rgb(255, 122, 107)", f"état muet visible (rouge danger) ({mute[2]})")
    check("sim-mixer-icon-btn" not in mute[3], "plus de classe Endurance sur le mixeur")
    page.screenshot(path=str(OUT / "setup_icons.png"))

    # --- Toast ---
    page.evaluate("UI.showToast('Test erreur', 'error')")
    page.wait_for_timeout(400)
    t = page.evaluate("(() => { const t = document.getElementById('cockpit-toast'); const cs = getComputedStyle(t); return [t.className, cs.color, cs.opacity, cs.position, cs.zIndex]; })()")
    check("toast" in t[0] and t[1] == "rgb(255, 122, 107)" and t[2] == "1", f"toast d'erreur rouge et visible ({t[:3]})")
    check(t[3] == "fixed" and t[4] == "9999", "toast au-dessus de tout")
    page.evaluate("UI.showToast('Info', 'info')")
    page.wait_for_timeout(300)
    check(page.evaluate("getComputedStyle(document.getElementById('cockpit-toast')).color") != "rgb(255, 122, 107)", "toast info non rouge")

    # --- Deezer : lignes de playlists + squelettes ---
    page.click('.tab-nav__btn[data-tab="deezer"]')
    page.wait_for_selector("#dz-playlists-grid", state="attached", timeout=10000)
    page.evaluate("""() => { State.playlistsExpanded = true;
        UI.renderPlaylists([{id: 1, title: 'Playlist test', nb_tracks: 12, picture_medium: ''}, {id: 2, title: 'Autre', nb_tracks: 3}]); }""")
    page.wait_for_timeout(500)
    row = page.evaluate("""() => { const r = document.querySelector('.playlist-row-item');
        const inl = [...r.querySelectorAll('[style]')].map(e => e.className);
        const play = getComputedStyle(r.querySelector('.playlist-row-play-btn'));
        const title = getComputedStyle(r.querySelector('.playlist-row-title'));
        return [inl, play.width, play.backgroundColor, title.fontSize, title.whiteSpace]; }""")
    check(row[0] == [], f"lignes de playlists sans style inline ({row[0]})")
    check(row[1] == "44px" and row[2] == "rgb(59, 130, 246)" and row[3] == "20px" and row[4] == "nowrap", f"rendu conservé via CSS {row[1:]}")
    page.evaluate("UI.showTracksSkeleton(); UI.showSearchResultsSkeleton();")
    sk = page.evaluate("""() => { const b = document.querySelector('#dz-tracks-list .skeleton-bar--num'); const cs = getComputedStyle(b);
        return [document.querySelectorAll('#dz-tracks-list [style], #dz-search-results [style]').length, cs.width, cs.height, cs.animationName,
                getComputedStyle(document.querySelector('#dz-search-results .skeleton-bar--cover')).width]; }""")
    check(sk[0] == 0 and sk[1] == "24px" and sk[2] == "16px" and sk[3] == "shimmer" and sk[4] == "48px", f"squelettes via classes CSS {sk}")
    browser.close()

check(not errors, f"aucune exception JS {errors[:3]}")
check(not bad, f"aucune ressource en erreur {bad[:5]}")
finish()
