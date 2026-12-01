"""Audit des 6 onglets × 2 thèmes (recréé le 2026-11-17, version compacte de l'ancien verif_final).

Relève, pour Raccourcis, Setup, Deezer, Remote, Fanatec et Réglages, en sombre et en clair :
  - erreurs JavaScript (échec) ;
  - cibles tactiles interactives < 76 px (rapport) ;
  - textes < 20 px (rapport) ;
  - contraste texte / fond < 4,5:1 (rapport ; 3:1 dès 24 px) ;
  - blur et ombres portées (échec : interdits par la spec §1).
Rien n'est lancé sur le PC (actions système / lancement interceptées, voir _base.py).
Lancer : PYTHONUTF8=1 python docs/nothing/outils/verif_final.py [--strict]   (--strict : les rapports font échouer)
"""
import sys

from _base import check, finish, session

STRICT = "--strict" in sys.argv
TABS = ["shortcuts", "setup", "deezer", "remote", "fanatec"]

AUDIT_JS = r"""
() => {
  const root = document.querySelector('.tab-panel--active') || document.body;
  const vis = e => { const r = e.getBoundingClientRect(), c = getComputedStyle(e);
    return r.width > 0 && r.height > 0 && c.visibility !== 'hidden' && c.display !== 'none' && +c.opacity > 0.05 && r.bottom > 0 && r.top < innerHeight && r.right > 0 && r.left < innerWidth; };
  const label = e => (e.id ? '#' + e.id : '') + '.' + String(e.className && e.className.baseVal !== undefined ? e.className.baseVal : e.className).trim().split(/\s+/).slice(0, 2).join('.');
  const parse = s => { const m = s.match(/rgba?\(([^)]+)\)/); if (!m) return null; const p = m[1].split(/[ ,/]+/).map(Number); return { r: p[0], g: p[1], b: p[2], a: p.length > 3 ? p[3] : 1 }; };
  const bgOf = e => { let c = [], n = e; while (n) { const b = parse(getComputedStyle(n).backgroundColor); if (b && b.a > 0) { c.push(b); if (b.a >= 0.99) break; } n = n.parentElement; }
    let base = { r: 15, g: 15, b: 15 }; if (!(c.length && c[c.length - 1].a >= 0.99)) { const bb = parse(getComputedStyle(document.body).backgroundColor); if (bb && bb.a > 0) base = bb; }
    c.reverse().forEach(b => { base = { r: base.r * (1 - b.a) + b.r * b.a, g: base.g * (1 - b.a) + b.g * b.a, b: base.b * (1 - b.a) + b.b * b.a }; }); return base; };
  const lum = c => { const f = v => { v /= 255; return v <= .03928 ? v / 12.92 : Math.pow((v + .055) / 1.055, 2.4); }; return .2126 * f(c.r) + .7152 * f(c.g) + .0722 * f(c.b); };
  const ratio = (a, b) => { const x = lum(a), y = lum(b); return (Math.max(x, y) + .05) / (Math.min(x, y) + .05); };
  const out = { small: [], tiny: [], contrast: [], fx: [] };
  root.querySelectorAll('button, a[href], input, select, [role=button], [role=switch]').forEach(e => {
    if (!vis(e)) return; const r = e.getBoundingClientRect();
    if (Math.min(r.width, r.height) < 76) out.small.push(label(e) + ' ' + Math.round(r.width) + 'x' + Math.round(r.height));
  });
  const seen = new Set();
  const walker = document.createTreeWalker(root, NodeFilter.SHOW_TEXT);
  while (walker.nextNode()) {
    const t = walker.currentNode; if (!t.textContent.trim()) continue; const e = t.parentElement; if (!e || seen.has(e) || !vis(e)) continue; seen.add(e);
    const c = getComputedStyle(e), fs = parseFloat(c.fontSize);
    if (fs < 20) out.tiny.push(label(e) + ' ' + fs + 'px « ' + t.textContent.trim().slice(0, 18) + ' »');
    const fg = parse(c.color); if (!fg) continue; const bg = bgOf(e);
    const eff = { r: bg.r * (1 - fg.a) + fg.r * fg.a, g: bg.g * (1 - fg.a) + fg.g * fg.a, b: bg.b * (1 - fg.a) + fg.b * fg.a };
    const cr = ratio(eff, bg), need = fs >= 24 ? 3 : 4.5;
    if (cr < need) out.contrast.push(label(e) + ' ' + cr.toFixed(1) + ':1 « ' + t.textContent.trim().slice(0, 18) + ' »');
  }
  root.querySelectorAll('*').forEach(e => { if (!vis(e)) return; const c = getComputedStyle(e);
    if (c.boxShadow !== 'none' && !/inset/.test(c.boxShadow) && !e.matches('.notch, .notch *')) out.fx.push(label(e) + ' ombre');
    if ((c.backdropFilter && c.backdropFilter !== 'none') || (c.filter && /blur/.test(c.filter))) out.fx.push(label(e) + ' blur'); });
  return out;
}
"""

for light in (False, True):
    label = "clair" if light else "sombre"
    with session(theme_light=light) as s:
        print(f"--- thème {label} ---")
        pages = [("shortcuts", None), ("setup", None), ("deezer", None), ("remote", None), ("fanatec", None), ("settings", "#header-settings-btn")]
        for name, opener in pages:
            if opener:
                s.page.click(opener)
                s.page.wait_for_timeout(700)
            else:
                s.goto_tab(name, 900)
            r = s.page.evaluate(AUDIT_JS)
            s.shot(f"final-{label}-{name}")
            check(not r["fx"], f"{name} : aucun flou ni ombre portée ({r['fx'][:3]})")
            for key, txt in (("small", "cibles < 76 px"), ("tiny", "textes < 20 px"), ("contrast", "contrastes insuffisants")):
                ok = not r[key]
                if STRICT:
                    check(ok, f"{name} : {txt} ({len(r[key])}) {r[key][:4]}")
                else:
                    print(("OK   " if ok else "NOTE ") + f"{name} : {txt} : {len(r[key])} {r[key][:4] if r[key] else ''}")
        check(not s.errors, f"aucune erreur JS ({s.errors[:2]})")
        check(not s.blocked, f"aucune action PC déclenchée ({s.blocked})")

finish()
