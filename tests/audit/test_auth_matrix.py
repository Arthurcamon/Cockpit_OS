"""AUDIT — matrice d'authentification : toutes les routes HTTP et WebSocket (phase 3, test n°1).

Sans token / faux token / token valide. Les routes DANGEREUSES (lancement, actions système, fermeture de PID,
éjection, macros, focus) ne sont JAMAIS appelées avec un token valide : seul le refus 401 est vérifié (le contrôle
d'accès s'exécute avant toute action). Les comportements souhaités mais absents sont des `xfail` référencés.
"""
import asyncio
import json
import os
import re

import _hermetic as H
from _hermetic import check, xfail, note

H.use_sandbox()
H.start_server(log_level="info")
import websockets  # noqa: E402

BAD = {"Authorization": "Bearer faux-token"}
SAFE_GET = ["/api/devices", "/shortcuts/apps", "/shortcuts/windows", "/shortcuts/scenes"]
DANGEROUS_POST = ["/api/devices/x/kick", "/shortcuts/launch/x", "/shortcuts/system/lock", "/shortcuts/windows/focus/1",
                  "/shortcuts/scenes/x/run", "/setup/apps/close/99999999"]

print("\n— Routes protégées par verify_token (GET sans effet de bord)")
for p in SAFE_GET:
    check(H.http("GET", p)[0] == 401, f"GET {p} sans token → 401")
    check(H.http("GET", p, BAD)[0] == 401, f"GET {p} faux token → 401")
    check(H.http("GET", p, H.bearer())[0] == 200, f"GET {p} Bearer valide → 200")
    check(H.http("GET", p + "?token=" + H.TOKEN)[0] == 200, f"GET {p} ?token= valide → 200")

print("\n— Routes dangereuses : refus avant toute action (jamais appelées avec un token valide)")
for p in DANGEROUS_POST:
    check(H.http("POST", p)[0] == 401, f"POST {p} sans token → 401")
    check(H.http("POST", p, BAD)[0] == 401, f"POST {p} faux token → 401")
note("garde-fou : aucun POST dangereux n'est envoyé avec un token valide")

print("\n— Page d'accueil")
check(H.http("GET", "/")[0] == 403, "GET / sans token → 403")
check(H.http("GET", "/?token=faux")[0] == 403, "GET /?token=faux → 403")
st, body = H.http("GET", "/?token=" + H.TOKEN)
check(st == 200 and H.TOKEN in body, "GET /?token=valide → 200, le token est injecté dans le HTML (window.AUTH_TOKEN)")

print("\n— Routes volontairement ouvertes")
check(H.http("GET", "/api/health")[0] == 200, "GET /api/health → 200 (santé)")
for p in ("/css/nothing.css", "/js/app-core.js", "/tabs/setup.html"):
    check(H.http("GET", p)[0] == 200, f"GET {p} → 200 (statiques, sans token injecté)")

print("\n— SEC-02 / SEC-03 : diagnostic et documentation sans token (souhaité : 401)")
for p in ("/api/status", "/api/debug/media-poll", "/api/debug/media", "/api/debug/audio", "/api/debug/deezer-player"):
    check(H.http("GET", p)[0] in (401, 403), f"SEC-02 : GET {p} sans token refusé")
    check(H.http("GET", p, BAD)[0] in (401, 403), f"SEC-02 : GET {p} faux token refusé")
    check(H.http("GET", p, H.bearer())[0] == 200, f"SEC-02 : GET {p} avec token → 200 (l'outil de diagnostic reste utilisable)")
for p in ("/api/docs", "/openapi.json"):
    check(H.http("GET", p)[0] in (401, 403, 404), f"SEC-03 : GET {p} non servi hors mode DEBUG")

print("\n— SEC-01 (REPORTÉ, décision d'Arthur) : télémétrie sans token — documente l'état actuel")
note("SEC-01 reporté : /telemetry/ingest, /telemetry/latest et /ws/telemetry restent ouverts tant que le plugin SimHub n'envoie pas de token")
xfail("SEC-01", H.http("GET", "/telemetry/latest")[0] in (401, 403), "GET /telemetry/latest sans token devrait être refusé (reporté)")
st, _ = H.http("POST", "/telemetry/ingest", {"Content-Type": "application/json"}, json.dumps({"timestamp": "2026-01-01T00:00:00"}).encode())
xfail("SEC-01", st in (401, 403), f"POST /telemetry/ingest sans token devrait être refusé (reporté ; statut actuel {st})")
st, _ = H.http("POST", "/telemetry/ingest", {"Content-Type": "text/plain", "Origin": "http://evil.example"}, b'{"timestamp": 1}')
check(st == 422, f"POST /telemetry/ingest en text/plain depuis une origine hostile → 422 (pas de contournement CORS « simple request », statut {st})")
st, _ = H.http("OPTIONS", "/telemetry/ingest", {"Origin": "http://evil.example", "Access-Control-Request-Method": "POST"})
check(st == 400, f"préflight CORS depuis une origine hostile → 400 (statut {st})")


async def ws_try(path, origin=None):
    try:
        async with websockets.connect(H.WS_BASE + path, origin=origin, open_timeout=5) as w:
            try:
                first = await asyncio.wait_for(w.recv(), 2)
            except Exception:                                # noqa: BLE001
                first = None
            return True, first
    except Exception as e:                                   # noqa: BLE001
        return False, type(e).__name__


print("\n— WebSocket")
for path in ("/ws", "/ws/remote", "/ws/fanatec"):
    check(asyncio.run(ws_try(path))[0] is False, f"WS {path} sans token → refusé")
    check(asyncio.run(ws_try(path + "?token=faux"))[0] is False, f"WS {path} faux token → refusé")
    check(asyncio.run(ws_try(path + "?token=" + H.TOKEN))[0] is True, f"WS {path} token valide → accepté")
ok, first = asyncio.run(ws_try("/ws/remote?token=" + H.TOKEN))
check(ok and first and json.loads(first).get("available") is False, "WS /ws/remote : sans pynput le serveur annonce available=false (état explicite)")
xfail("SEC-01", asyncio.run(ws_try("/ws/telemetry"))[0] is False, "WS /ws/telemetry sans token devrait être refusé (reporté)")

print("\n— SEC-06 : origine et Host")
check(asyncio.run(ws_try("/ws?token=" + H.TOKEN, origin="http://evil.example"))[0] is False, "SEC-06 : WS /ws avec Origin hostile refusé (même avec un token valide)")
check(asyncio.run(ws_try("/ws/remote?token=" + H.TOKEN, origin="http://evil.example"))[0] is False, "SEC-06 : WS /ws/remote avec Origin hostile refusé")
check(asyncio.run(ws_try("/ws?token=" + H.TOKEN, origin=f"http://127.0.0.1:{H.PORT}"))[0] is True, "SEC-06 : WS /ws avec l'Origin de la page elle-même (127.0.0.1) accepté")
check(asyncio.run(ws_try("/ws?token=" + H.TOKEN))[0] is True, "SEC-06 : WS /ws sans Origin (compagnon, outils) accepté")
st, _ = H.http("GET", "/api/health", {"Host": "evil.example"})
check(st == 421, f"SEC-06 : Host=evil.example refusé (réassociation DNS) → statut {st}")
st, _ = H.http("GET", "/api/status", {"Host": "evil.example", **H.bearer()})
check(st == 421, f"SEC-06 : Host hostile refusé même avec un token valide → {st}")
import socket as _s  # noqa: E402
own = [a for a in {i[4][0] for i in _s.getaddrinfo(_s.gethostname(), None, _s.AF_INET)} if not a.startswith("127.")]
for h in ["localhost:8799", "127.0.0.1", _s.gethostname()] + own[:2]:
    st, _ = H.http("GET", "/api/health", {"Host": h})
    check(st == 200, f"SEC-06 : Host légitime « {h} » accepté (nom de la machine et ses adresses : tablette, VPN) → {st}")

print("\n— SEC-05 : le token ne doit pas apparaître dans les journaux d'accès")
H.http("GET", "/shortcuts/apps?token=" + H.TOKEN)
asyncio.run(ws_try("/ws?token=" + H.TOKEN))
import time  # noqa: E402
time.sleep(0.5)
log = H.server_log()
check(H.TOKEN not in log, f"SEC-05 : le token n'apparaît pas dans le journal d'accès du serveur ({log.count(H.TOKEN)} occurrence(s))")
check("token=***" in log, "SEC-05 : les lignes d'accès sont conservées avec le token masqué (token=***)")

print("\n— SEC-04 : comparaison du token en temps constant")
src = "".join(p.read_text(encoding="utf-8") for p in (H.sandbox() / "core").glob("*.py")) + (H.sandbox() / "fanatec" / "router.py").read_text(encoding="utf-8")
uses_cmp = "compare_digest" in src
n_neq = len(re.findall(r"!= settings\.AUTH_TOKEN", src))
check(uses_cmp and n_neq == 0, f"SEC-04 : comparaison en temps constant (compare_digest présent, {n_neq} comparaison(s) « != settings.AUTH_TOKEN » restante(s))")
from core.security import token_ok  # noqa: E402
check(token_ok(H.TOKEN) and not token_ok("") and not token_ok(None) and not token_ok(H.TOKEN + "x") and not token_ok(H.TOKEN[:-1]) and not token_ok("é" * 40) and not token_ok(123),
      "SEC-04 : token_ok accepte le bon jeton et refuse vide, None, préfixe, suffixe, non-ASCII et non-texte (sans exception)")

print("\n— SEC-09 / SEC-10 / XSS-05 : configuration et en-têtes")
from config import settings  # noqa: E402
xfail("SEC-10", settings.HOST != "0.0.0.0", f"le serveur écoute sur {settings.HOST} (toutes les interfaces, dont Radmin VPN)")
check(settings.DEEZER_USER_ID in ("", None) or os.environ.get("DEEZER_USER_ID"), f"SEC-09 : aucun identifiant Deezer codé en dur dans la configuration (valeur dans ce test : {settings.DEEZER_USER_ID!r})")
import urllib.request  # noqa: E402
hdrs = {k.lower(): v for k, v in urllib.request.urlopen(H.BASE + "/?token=" + H.TOKEN, timeout=5).headers.items()}
xfail("XSS-05", "content-security-policy" in hdrs, f"aucun en-tête Content-Security-Policy (en-têtes présents : {sorted(hdrs)})")
check("no-store" in hdrs.get("cache-control", ""), "la page d'accueil (qui contient le token) n'est jamais mise en cache")

H.stop_server()
H.finish()
