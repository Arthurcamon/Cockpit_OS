"""S4 — File d'attente musicale sur le SERVEUR (services/deezer_queue.py ; docs/ipad/TRANSITIONS.md § 3 bis, Q-01 à Q-07).

SÉCURITÉ : aucune commande ne part vers Deezer ni vers le lecteur Windows pendant ces tests.
  1. Service seul : faux lecteur Deezer + fausse horloge (le suivi de lecture est testé à la milliseconde) ;
  2. gestionnaires WebSocket en mémoire : « suivant / précédent » via la file, lecture hors file (faux services) ;
  3. serveur de test en ESSAI À BLANC (COCKPIT_QUEUE_DRY_RUN=1 : les lancements sont notés, rien n'est envoyé) ;
  4. page de la Samsung (faux serveur /ws) : plus aucune file dans le navigateur.
"""
import asyncio
import json
import time
import urllib.request

import websockets
from playwright.sync_api import sync_playwright

from _common import BASE, OUT, TOKEN, WS_BASE, check, finish
from services.deezer_queue import DeezerQueueService, compact


def trk(i, title=None):
    return {"id": 1000 + i, "title": title or f"Titre {i}", "artist": {"name": f"Artiste {i}"}, "album": {"cover_small": f"http://c/{i}.jpg"}, "duration": 200}


TRACKS = [trk(i) for i in range(8)]


class Clock:
    def __init__(self): self.t = 100.0
    def __call__(self): return self.t
    def advance(self, s): self.t += s


class FakePlayer:
    def __init__(self): self.calls = []; self.fail = False
    async def play_track(self, **kw):
        self.calls.append(kw)
        return {"type": "deezer.player.error", "message": "boum"} if self.fail else {"type": "deezer.player.launched", "title": kw.get("title")}


def media(title, status="playing", pos=30, dur=200):
    return {"type": "media.state", "title": title, "status": status, "position": pos, "duration": dur}


async def units():
    clock, player, sent, replies = Clock(), FakePlayer(), [], []
    q = DeezerQueueService(clock=clock, player=player)

    async def bc(msg, topic=None): sent.append((msg["type"], topic, msg))
    async def reply(m): replies.append(m)
    q.set_broadcaster(bc)

    # compact
    c = compact(trk(3))
    check(c == {"id": 1003, "title": "Titre 3", "artist": "Artiste 3", "cover": "http://c/3.jpg", "duration": 200}, f"piste compacte depuis un objet Deezer ({c})")
    check(compact({"id": 5, "title": "x", "artist": "A", "cover": "u"})["artist"] == "A" and compact({"title": "sans id"}) is None, "piste déjà compacte acceptée, piste sans id refusée")

    # Q-01 : lancer
    check(await q.start(TRACKS, 2, {"type": "playlist", "id": 7}, reply), "lancer une file (piste 3 sur 8)")
    call = player.calls[-1]
    check(call["source"] == "queue_isolated" and call["track_id"] == 1002 and call["queue_track_ids"] == [1002, 1003, 1004, 1005, 1006, 1007],
          f"lecture : piste choisie + suivantes en « queue_isolated » ({call['queue_track_ids']})")
    st = q.state_message()
    check(st["active"] and st["index"] == 2 and st["total"] == 8 and st["current"]["id"] == 1002 and [u["id"] for u in st["upcoming"]] == [1003, 1004, 1005, 1006],
          "état : actif, index 2, piste en cours, 4 suivantes")
    check(any(t == "queue.tracks" and topic == "queue" for t, topic, _ in sent) and any(t == "queue.state" for t, _, _ in sent), "état diffusé à tous, liste complète aux abonnés « queue »")
    check(replies and replies[-1]["type"] == "deezer.player.launched", "le demandeur reçoit la réponse du lecteur")
    big = [trk(i) for i in range(150)]
    await q.start(big, 10)
    check(len(player.calls[-1]["queue_track_ids"]) == 100 and player.calls[-1]["queue_track_ids"][0] == 1010, "au plus 100 pistes confiées à Deezer d'un coup")
    await q.start(TRACKS, 2, {"type": "playlist", "id": 7}, reply)

    # Q-03 : suivant / précédent, garde de 500 ms
    n = len(player.calls)
    clock.advance(1.0)
    await q.next(); check(q.index == 3 and len(player.calls) == n + 1 and player.calls[-1]["track_id"] == 1003, "suivant : index 3, piste 1003 lancée")
    await q.next(); check(q.index == 3 and len(player.calls) == n + 1, "second « suivant » dans les 500 ms : écarté")
    clock.advance(0.6)
    await q.previous(); check(q.index == 2 and player.calls[-1]["track_id"] == 1002, "précédent : index 2")
    clock.advance(0.6); await q.previous(); clock.advance(0.6); await q.previous()
    clock.advance(0.6); await q.previous()
    check(q.index == 0 and player.calls[-1]["track_id"] == 1000, "au début de la file, « précédent » relance la première piste")

    # Q-05 : fin de la file
    clock.advance(0.6); await q.jump(7)
    clock.advance(0.6); await q.next()
    check(not q.active and q.state_message()["current"] is None, "dernière piste terminée : la file se désactive")
    check(await q.next() is False and await q.previous() is False, "file inactive : suivant / précédent rendus au lecteur Windows (False)")

    # Q-04 / Q-02 : suivi de la lecture
    q = DeezerQueueService(clock=clock, player=player); q.set_broadcaster(bc)
    await q.start(TRACKS, 0)
    n = len(player.calls)
    await q.on_media_state(media("Titre 4"))
    check(q.index == 0 and len(player.calls) == n, "3 s de grâce après un lancement : l'état média est ignoré")
    clock.advance(3.5)
    await q.on_media_state(media("Titre 0"))
    check(q.index == 0 and len(player.calls) == n, "titre attendu en cours : rien à faire")
    await q.on_media_state(media("Titre 1"))
    check(q.index == 1 and len(player.calls) == n, "Deezer est passé tout seul au morceau suivant : index recalé (+1), aucune relecture")
    clock.advance(3.5)
    await q.on_media_state(media("Titre 1", pos=199, dur=200))
    check(q.index == 2 and player.calls[-1]["track_id"] == 1002, "fin de piste (position ≥ durée − 2 s) : piste suivante lancée")
    n = len(player.calls); clock.advance(3.5)
    await q.on_media_state(media("Titre 2", pos=199, dur=200)); clock.advance(0.6)
    await q.on_media_state(media("Titre 2", pos=199.5, dur=200))
    check(q.index == 3 and len(player.calls) == n + 1, "fin de piste : un seul enchaînement par piste")
    clock.advance(3.5)
    await q.on_media_state(media("Titre 3", status="stopped", pos=0, dur=200))
    check(q.index == 4, "statut « arrêté » : piste suivante")

    # titre « laissé derrière » ignoré tant que la nouvelle piste n'est pas visible
    q = DeezerQueueService(clock=clock, player=player); q.set_broadcaster(bc)
    await q.start(TRACKS, 0); clock.advance(3.5)
    await q.on_media_state(media("Titre 0")); clock.advance(0.1)
    await q.jump(5); clock.advance(3.5); n = len(player.calls)
    await q.on_media_state(media("Titre 0"))
    check(q.index == 5 and len(player.calls) == n, "ancien titre encore rapporté après un lancement : ignoré (pas de reprise parasite)")
    await q.on_media_state(media("Titre 5"))

    # titre inattendu : une reprise, puis désactivation
    q = DeezerQueueService(clock=clock, player=player); q.set_broadcaster(bc)
    await q.start(TRACKS, 0); clock.advance(3.5)
    await q.on_media_state(media("Titre 0")); n = len(player.calls)
    clock.advance(1.0)
    await q.on_media_state(media("Un autre morceau"))
    check(q.index == 1 and len(player.calls) == n + 1, "titre inattendu : une tentative de reprise (morceau suivant relancé)")
    clock.advance(3.5)
    await q.on_media_state(media("Encore un autre"))
    check(not q.active, "titre inattendu persistant après la reprise : la file se désactive")

    # Q-06 : modifier la file
    q = DeezerQueueService(clock=clock, player=player); q.set_broadcaster(bc)
    await q.start(TRACKS, 3)
    v = q.version; n = len(player.calls)
    check(await q.add([trk(20), trk(21)], "end") == 2 and q.tracks[-1]["id"] == 1021 and q.version == v + 1 and len(player.calls) == n, "ajouter en fin : sans couper la lecture")
    await q.add([trk(30)], "next")
    check(q.tracks[4]["id"] == 1030 and q.index == 3, "ajouter « juste après » la piste en cours")
    await q.move(0, 6)
    check(q.tracks[q.index]["id"] == 1003 and q.index == 2, "déplacer une piste située avant : l'index suit la piste en cours")
    await q.remove(0)
    check(q.index == 1 and q.tracks[q.index]["id"] == 1003 and len(player.calls) == n, "retirer une piste située avant : index recalé, pas de coupure")
    clock.advance(1.0)
    await q.remove(q.index)
    check(q.active and len(player.calls) == n + 1 and player.calls[-1]["track_id"] == q.tracks[q.index]["id"], "retirer la piste en cours : la suivante est lancée")
    await q.clear()
    check(not q.active and q.tracks == [] and len(player.calls) == n + 1, "vider : file inactive, la musique en cours n'est pas coupée")
    check(await q.jump(3) is False and await q.remove(0) is False, "positions inconnues refusées")

    # Q-07 : lecture hors file
    q = DeezerQueueService(clock=clock, player=player); q.set_broadcaster(bc)
    await q.start(TRACKS, 1)
    await q.note_external_play("search")
    check(not q.active and len(q.tracks) == 8, "lecture hors file (recherche, flow…) : la file se désactive, la liste reste")

    # erreur du lecteur : prévenir tout le monde pour un enchaînement automatique (aucun demandeur)
    q = DeezerQueueService(clock=clock, player=player); q.set_broadcaster(bc)
    await q.start(TRACKS, 0); clock.advance(3.5)
    player.fail = True; sent.clear()
    await q.on_media_state(media("Titre 0", pos=199, dur=200))
    check(any(t == "deezer.player.error" for t, _, _ in sent), "échec de l'enchaînement automatique : l'erreur est diffusée")
    player.fail = False

    # C1 / E1 : Deezer fermé pendant que la file est active
    p1 = FakePlayer(); q = DeezerQueueService(clock=clock, player=p1); q.set_broadcaster(bc)
    await q.start(TRACKS, 0); clock.advance(3.5)
    await q.on_media_state(media("Titre 0")); n = len(p1.calls)
    for _ in range(30):
        clock.advance(1.0); await q.on_media_state(media("", status="stopped", pos=0, dur=0))
    check(len(p1.calls) == n, f"Deezer fermé (plus de titre) : aucune piste suivante lancée ({len(p1.calls) - n})")
    check(not q.active and len(q.tracks) == 8 and q.index == 0, "la file s'arrête, la liste et la position sont gardées")
    clock.advance(1.0); await q.jump(0)
    check(q.active and p1.calls[-1]["auto_launch"] is True, "toucher une piste relance (le geste de l'utilisateur peut ouvrir Deezer)")
    clock.advance(3.5); await q.on_media_state(media("Titre 0"))
    for _ in range(5):                                           # trou bref entre deux morceaux
        clock.advance(1.0); await q.on_media_state(media("", status="stopped", pos=0, dur=0))
    await q.on_media_state(media("Titre 0"))
    check(q.active and q.lost_since is None, "titre absent quelques secondes puis revenu : la file continue")
    await q.on_media_state(media("Titre 0", pos=199))
    check(p1.calls[-1]["track_id"] == 1001 and p1.calls[-1]["auto_launch"] is False, "enchaînement automatique : ne (re)lance jamais l'application")
    alive = [False]; p1.is_running = lambda: alive[0]
    clock.advance(3.5); n = len(p1.calls)
    await q.on_media_state(media("Vidéo d'un navigateur"))
    check(len(p1.calls) == n and not q.active, "Deezer fermé et un autre lecteur actif : pas de « reprise », file arrêtée")
    alive[0] = True; await q.jump(1); clock.advance(3.5); await q.on_media_state(media("Titre 1")); n = len(p1.calls); alive[0] = False
    await q.on_media_state(media("Titre 1", status="stopped", pos=0))
    check(len(p1.calls) == n and not q.active, "état « arrêté » alors que Deezer ne tourne plus : rien n'est lancé")

    # C1 / E2 : aléatoire géré par la file
    p2 = FakePlayer(); q = DeezerQueueService(clock=clock, player=p2); q.set_broadcaster(bc)
    check(await q.toggle_shuffle() is False, "aléatoire, file inactive : rendu au lecteur (False)")
    await q.start(TRACKS, 2)
    ids = [t["id"] for t in q.tracks]; n = len(p2.calls); v = q.version
    check(await q.toggle_shuffle() is True and q.shuffle and q.version == v + 1, "aléatoire activé : nouvelle version de la liste")
    mixed = [t["id"] for t in q.tracks]
    check(mixed[:3] == ids[:3] and sorted(mixed[3:]) == ids[3:] and mixed[3:] != ids[3:] and q.index == 2 and len(p2.calls) == n,
          f"seules les pistes à venir sont mélangées, la lecture n'est pas coupée ({mixed})")
    check(q.state_message()["shuffle"] is True and q.decorate({"type": "media.state", "shuffle": False})["shuffle"] is True, "le bouton aléatoire des écrans reflète le mode de la file")
    clock.advance(3.5); await q.on_media_state(media("Titre 2")); await q.on_media_state(media("Titre 2", pos=199))
    check(p2.calls[-1]["track_id"] == mixed[3] and p2.calls[-1]["queue_track_ids"] == mixed[3:], "enchaînement dans l'ordre mélangé")
    await q.add([trk(40)], "end")
    cur = q.tracks[q.index]["id"]
    await q.toggle_shuffle()
    back = [t["id"] for t in q.tracks]
    check(not q.shuffle and back == ids + [1040] and q.tracks[q.index]["id"] == cur, f"aléatoire coupé : ordre d'origine, piste en cours conservée, ajout à la fin ({back})")
    await q.toggle_shuffle(); await q.start(TRACKS, 0)
    check(q.shuffle and q.tracks[0]["id"] == 1000 and [t["id"] for t in q.tracks] != [t["id"] for t in TRACKS], "le mode reste choisi pour la liste suivante (1re piste inchangée)")
    await q.clear(); await q.start(TRACKS, 0)


asyncio.run(units())


# ── 2. Gestionnaires WebSocket (en mémoire, faux services) ──────────────────────────────────
async def handlers():
    import core.websocket as cw
    from services import windows_media as wm
    from services import deezer_player as dp

    clock, player, out = Clock(), FakePlayer(), []
    q = DeezerQueueService(clock=clock, player=player)
    old_q, old_bc, old_send = cw.deezer_queue, cw.ws_manager.broadcast, cw.ws_manager.send_to_client
    media_calls, real_play = [], []
    old_hc, old_pt = wm.windows_media_service.handle_command, dp.deezer_player_service.play_track

    async def bc(msg, topic=None, role=None): out.append(msg)
    async def snd(ws, msg): out.append(msg)
    async def fake_hc(command, data=None): media_calls.append(command); return {"type": "media.state", "title": "x"}
    async def fake_pt(**kw): real_play.append(kw); return {"type": "deezer.player.launched", "title": kw.get("title")}
    cw.deezer_queue = q; q.set_broadcaster(bc)
    cw.ws_manager.broadcast, cw.ws_manager.send_to_client = bc, snd
    wm.windows_media_service.handle_command, dp.deezer_player_service.play_track = fake_hc, fake_pt
    try:
        await cw._handle_media_command(None, {"command": "next"})
        check(media_calls == ["next"], "file inactive : « suivant » va au lecteur Windows")
        await q.start(TRACKS, 0)
        clock.advance(1.0)
        await cw._handle_media_command(None, {"command": "next"})
        check(media_calls == ["next"] and q.index == 1, "file active : « suivant » passe par la file (le lecteur Windows n'est pas sollicité)")
        clock.advance(1.0)
        await cw._handle_media_command(None, {"command": "previous"})
        check(media_calls == ["next"] and q.index == 0, "file active : « précédent » passe par la file")
        await cw._handle_media_command(None, {"command": "toggle"})
        check(media_calls == ["next", "toggle"], "les autres commandes (lecture / pause…) vont toujours au lecteur Windows")
        old_state = wm.windows_media_service.get_current_state
        async def fake_state(): return {"type": "media.state", "title": "x", "shuffle": False}
        wm.windows_media_service.get_current_state = fake_state
        out.clear()
        await cw._handle_media_command(None, {"command": "shuffle.toggle"})
        check(media_calls == ["next", "toggle"] and q.shuffle and any(m.get("type") == "media.state" and m.get("shuffle") is True for m in out), "file active : « aléatoire » passe par la file et les écrans reçoivent l'état")
        out.clear()
        await cw._handle_media_state_request(None, {})
        check(out and out[-1].get("shuffle") is True, "demande d'état média : « aléatoire » de la file")
        await q.toggle_shuffle()
        wm.windows_media_service.get_current_state = old_state
        await cw._handle_deezer_play(None, {"track_id": 5, "title": "x", "source": "search"})
        check(not q.active and real_play and real_play[0]["source"] == "search", "lecture hors file demandée par un client : la file se désactive, la piste se lance")
    finally:
        cw.deezer_queue = old_q
        cw.ws_manager.broadcast, cw.ws_manager.send_to_client = old_bc, old_send
        wm.windows_media_service.handle_command, dp.deezer_player_service.play_track = old_hc, old_pt


asyncio.run(handlers())


# ── 3. Serveur de test, essai à blanc ───────────────────────────────────────────────────────
def api(path):
    sep = "&" if "?" in path else "?"
    return json.loads(urllib.request.urlopen(f"{BASE}{path}{sep}token={TOKEN}").read())


async def drain(ws, seconds=0.5):
    out, end = [], time.time() + seconds
    while time.time() < end:
        try:
            out.append(json.loads(await asyncio.wait_for(ws.recv(), timeout=max(0.05, end - time.time()))))
        except asyncio.TimeoutError:
            break
    return out


def of(msgs, t): return [m for m in msgs if m.get("type") == t]


async def server():
    url = f"{WS_BASE}/ws?token={TOKEN}"
    async with websockets.connect(url) as sam, websockets.connect(url) as ipad:
        first = await drain(sam, 0.6); await drain(ipad, 0.3)
        st = of(first, "queue.state")
        check(st and st[0]["active"] is False, f"instantané de la file à la connexion ({st[:1] and st[0]['active']})")
        await sam.send(json.dumps({"type": "device.hello", "role": "master"}))
        await ipad.send(json.dumps({"type": "device.hello", "role": "slave"}))
        await drain(sam, 0.3); await drain(ipad, 0.3)
        await ipad.send(json.dumps({"type": "subscribe", "topics": ["queue"]}))
        sub = of(await drain(ipad, 0.8), "queue.tracks")
        check(sub, "abonnement « queue » : liste complète renvoyée tout de suite")

        comp = [{"id": 2000 + i, "title": f"Piste {i}", "artist": f"Art {i}", "cover": "", "duration": 180} for i in range(6)]
        await sam.send(json.dumps({"type": "queue.play", "tracks": comp, "index": 2, "source": {"type": "playlist", "id": 9}}))
        a, b = await drain(sam, 0.8), await drain(ipad, 0.2)
        s1 = of(a, "queue.state"); s2 = of(b, "queue.state")
        check(s1 and s1[-1]["active"] and s1[-1]["index"] == 2 and s1[-1]["current"]["id"] == 2002, f"queue.play : la Samsung reçoit l'état ({s1[-1:] and s1[-1]['index']})")
        check(s2 and s2[-1]["index"] == 2, "l'iPad voit la même file (état partagé)")
        check(of(b, "queue.tracks") and len(of(b, "queue.tracks")[-1]["tracks"]) == 6, "l'iPad abonné reçoit la liste complète")
        check(not of(a, "queue.tracks"), "la Samsung (non abonnée) ne reçoit pas la liste complète")
        check(of(a, "deezer.player.launched"), "le demandeur reçoit la réponse du lecteur (essai à blanc)")
        log = api("/api/queue/debug")["dry_log"]
        check(log and log[-1]["track_id"] == 2002 and log[-1]["ids"] == [2002, 2003, 2004, 2005], f"lancement noté (rien n'est envoyé à Deezer) ({log[-1:]})")

        await asyncio.sleep(0.6)
        await ipad.send(json.dumps({"type": "queue.next"}))
        a = await drain(sam, 0.6)
        s = of(a, "queue.state")
        check(s and s[-1]["index"] == 3 and api("/api/queue/debug")["dry_log"][-1]["track_id"] == 2003, "queue.next envoyé par l'iPad : la Samsung voit l'index 3")
        await asyncio.sleep(0.6)
        await sam.send(json.dumps({"type": "queue.jump", "index": 5}))
        a = await drain(sam, 0.5); check(of(a, "queue.state")[-1]["index"] == 5, "queue.jump 5")
        await sam.send(json.dumps({"type": "queue.add", "tracks": [{"id": 2100, "title": "Ajoutée"}], "position": "end"}))
        a = await drain(sam, 0.5)
        check(of(a, "queue.state")[-1]["total"] == 7, "queue.add : 7 pistes")
        await sam.send(json.dumps({"type": "queue.move", "from": 6, "to": 0}))
        a = await drain(sam, 0.5)
        check(of(a, "queue.state")[-1]["index"] == 6 and of(a, "queue.state")[-1]["current"]["id"] == 2005, "queue.move : l'index suit la piste en cours")
        await sam.send(json.dumps({"type": "queue.tracks.request"}))
        check(len(of(await drain(sam, 0.5), "queue.tracks")[-1]["tracks"]) == 7, "queue.tracks.request : liste complète")
        await sam.send(json.dumps({"type": "queue.clear"}))
        a = await drain(sam, 0.5)
        check(of(a, "queue.state")[-1]["active"] is False and of(a, "queue.state")[-1]["total"] == 0, "queue.clear : file vide et inactive")

        for bad, why in [({"type": "queue.play", "tracks": []}, "liste vide"), ({"type": "queue.play", "tracks": [{"title": "sans id"}]}, "piste sans id"),
                         ({"type": "queue.play", "tracks": [{"id": 1}], "index": -1}, "index négatif"), ({"type": "queue.jump", "index": "3"}, "index texte"),
                         ({"type": "queue.add", "tracks": [{"id": 1}], "position": "milieu"}, "position inconnue"), ({"type": "queue.move", "from": 1}, "déplacement incomplet")]:
            await sam.send(json.dumps(bad))
            e = of(await drain(sam, 0.3), "error")
            check(e and "invalide" in e[0]["message"], f"message refusé sans erreur interne : {why}")
        await sam.send(json.dumps({"type": "queue.jump", "index": 3}))
        e = of(await drain(sam, 0.3), "error")
        check(e and "inconnue" in e[0]["message"], "queue.jump sur une file vide : refus explicite")


asyncio.run(server())


# ── 4. Page de la Samsung (faux serveur /ws) : plus aucune file dans le navigateur ───────────
sent, errors = [], []


def fake_ws(route):
    def on_msg(raw):
        m = json.loads(raw); sent.append(m)
    route.on_message(on_msg)


with sync_playwright() as p:
    browser = p.chromium.launch(channel="msedge", headless=True)
    pg = browser.new_page(viewport={"width": 1920, "height": 1200})
    pg.on("pageerror", lambda e: errors.append("pageerror: " + str(e)))
    pg.route("**/shortcuts/**", lambda r: r.fulfill(status=200, body="{}"))
    pg.route_web_socket("**/ws?**", fake_ws)
    pg.goto(f"{BASE}/?token={TOKEN}")
    pg.wait_for_selector('.tab-nav__btn[data-tab=automobile]', timeout=15000)
    pg.wait_for_timeout(1000)
    ev = pg.evaluate
    check(ev("typeof Queue === 'object' && typeof State.customQueue === 'undefined' && typeof playNextQueueTrack === 'undefined'"), "navigateur : plus de file locale (State.customQueue, playNextQueueTrack supprimés)")

    ev("Queue.play([{id: 7, title: 'A', artist: {name: 'Art'}, album: {cover_small: 'u'}, duration: 100, readable: true, extra: 'x'}, {id: 8, title: 'B'}], 1, {type: 'playlist', id: 3})")
    pg.wait_for_timeout(200)
    qp = [m for m in sent if m.get("type") == "queue.play"]
    check(qp and qp[-1]["index"] == 1 and qp[-1]["tracks"][0] == {"id": 7, "title": "A", "artist": "Art", "cover": "u", "duration": 100} and qp[-1]["source"] == {"type": "playlist", "id": 3},
          f"Queue.play envoie des pistes compactes ({qp[-1:] and qp[-1]['tracks'][0]})")

    ev("handleMessage({type: 'queue.state', active: true, index: 0, total: 3, version: 1, state_version: 1, source: null, current: {id: 7, title: 'A', artist: 'Art', cover: ''}, upcoming: [{id: 8, title: 'Titre suivant', artist: 'Moi', cover: 'http://c/1.jpg'}, {id: 9, title: 'Encore', artist: '', cover: ''}]})")
    check(ev("Queue.currentId()") == 7, "queue.state reçu : piste en cours connue")
    ev("activateTab('deezer')"); pg.wait_for_timeout(800)
    ev("UI.renderPlayerQueue()")
    rows = ev("[...document.querySelectorAll('#dzp-queue .result-item__title')].map(e => e.textContent)")
    check(rows == ["Titre suivant", "Encore"], f"« À suivre » du lecteur plein écran : les suivantes envoyées par le serveur ({rows})")

    n = len(sent)
    for sel in ("#dzp-next", "#dzp-prev", "#notchmenu-next", "#notchmenu-prev", "#dash-media-next", "#dash-media-prev"):
        check(ev(f"!!document.querySelector('{sel}')"), f"bouton {sel} présent")
        ev(f"document.querySelector('{sel}').click()")
    pg.wait_for_timeout(200)
    mc = [m["command"] for m in sent[n:] if m.get("type") == "media.command"]
    check(mc == ["next", "previous", "next", "previous", "next", "previous"] and not [m for m in sent[n:] if str(m.get("type", "")).startswith("queue.")],
          f"lecteur plein écran, notch, tableau de bord : de simples media.command, le serveur choisit ({mc})")

    tracks = [{"id": 11, "title": "Un", "artist": {"name": "X"}, "duration": 10}, {"id": 12, "title": "Deux", "artist": {"name": "Y"}, "duration": 20}]
    ev("UI.renderTracksOnly(%s, {playlistId: 42})" % json.dumps(tracks))
    pg.wait_for_timeout(500)
    n = len(sent)
    items = ev("document.querySelectorAll('#dz-tracks-list .track-item').length")
    if items >= 2:
        ev("document.querySelectorAll('#dz-tracks-list .track-item')[1].click()")
        pg.wait_for_timeout(200)
        qp = [m for m in sent[n:] if m.get("type") == "queue.play"]
        check(qp and qp[-1]["index"] == 1 and [t["id"] for t in qp[-1]["tracks"]] == [11, 12] and qp[-1]["source"] == {"type": "playlist", "id": 42},
              "clic sur une piste de la playlist : queue.play (liste affichée, index, source)")
    else:
        check(False, f"liste de pistes rendue ({items} éléments)")
    pg.screenshot(path=str(OUT / "deezer-queue.png"))
    browser.close()

check(not errors, f"aucune erreur JS ({errors})")
finish()
