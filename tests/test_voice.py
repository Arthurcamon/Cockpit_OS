"""Dash simplifié, phase 6 : annonces vocales des alertes importantes (n° 10), désactivables dans les Réglages.
Plan : docs/ipad/PLAN-dash-simplifie-phase6.md. Aucune voix réelle : Voice(dry_run=True), et le serveur de test a COCKPIT_VOICE_DRY_RUN."""
import asyncio
import json
import time

import websockets

from _common import OUT, TOKEN, WS_BASE, check, finish
from services.voice import Announcer, Voice

path = OUT / "voice_settings_test.json"
if path.exists():
    path.unlink()


class Clock:
    t = 1000.0

    def __call__(self):
        return self.t


clk = Clock()
v = Voice(settings_path=path, dry_run=True)
a = Announcer(v, clock=clk)


def state(key=None, level="white", title="", sit=None, banner=None):
    return {"message": {"key": key, "level": level, "title": title, "reason": ""} if key else None,
            "situation": {"kind": sit} if sit else None, "banner": banner}


check(v.enabled is True, "activées par défaut")
a.on_state(state("penalite", "amber", "Stop & go à purger"))
check(v.spoken == ["Stop & go à purger"], f"alerte orange annoncée ({v.spoken})")
clk.t += 1
a.on_state(state("penalite", "amber", "Stop & go à purger", banner={"kind": "penalty", "text": "Stop & go à purger"}))
check(v.spoken == ["Stop & go à purger"], "la même alerte (message puis bandeau) : une seule annonce")
clk.t += 1
a.on_state(state("plan", "white", "Rentrez dans 6 tours"))
check(len(v.spoken) == 1, "message blanc : pas d'annonce")
a.on_state(state("economie", "amber", "0,05 L de trop ce tour"))
check(len(v.spoken) == 1, "alerte orange sans importance (économie) : pas d'annonce")
a.on_state(state("plan", "white", "x", sit="pit"))
check(v.spoken[-1] == "Rentrez ce tour", "situation « Rentrez » annoncée")
a.on_state(state("plan", "white", "x", sit="pit"))
check(v.spoken.count("Rentrez ce tour") == 1, "toujours « Rentrez » : pas de répétition")
a.on_state(state(banner={"kind": "limiter", "text": "Limiteur oublié"}))
check(v.spoken[-1] == "Limiteur oublié", "bandeau limiteur annoncé")
a.on_state(state("freins", "amber", "Freins avant trop chauds (870 °C)"))
a.on_state(state("freins", "amber", "Freins avant trop chauds (875 °C)"))
check(v.spoken.count("Freins avant trop chauds (870 °C)") == 1 and "Freins avant trop chauds (875 °C)" not in v.spoken, "alerte qui dure : annoncée une fois")
a.on_state(state())
clk.t += 60
a.on_state(state("penalite", "amber", "Stop & go à purger"))
check(v.spoken.count("Stop & go à purger") == 2, "alerte revenue plus tard : annoncée de nouveau")
n = len(v.spoken)
v.set_enabled(False)
a.on_state(state())
a.on_state(state("carburant", "red", "Rentrez maintenant : énergie pour 0,8 tour"))
check(len(v.spoken) == n, "désactivées : rien")
check(Voice(settings_path=path, dry_run=True).enabled is False, "réglage gardé sur le PC")

# Écart minimal entre deux annonces (voix réelle remplacée par une fonction)
said = []
q = Voice(settings_path=OUT / "voice_settings_gap.json", speaker=lambda text: said.append((time.monotonic(), text)), gap=0.3)
q.say("un"); q.say("deux")
time.sleep(1.0)
check([x[1] for x in said] == ["un", "deux"] and said[1][0] - said[0][0] >= 0.29, f"au plus une annonce par écart ({[round(x[0] - said[0][0], 2) for x in said]})")


# Interrupteur des Réglages : message voice.enabled (écran maître), réponse race.state avec « voice »
async def toggle():
    url = f"{WS_BASE}/ws?token={TOKEN}"
    async with websockets.connect(url) as sam:
        await sam.send(json.dumps({"type": "device.hello", "role": "master"}))
        got = []

        async def drain(sec):
            end = time.time() + sec
            while time.time() < end:
                try:
                    got.append(json.loads(await asyncio.wait_for(sam.recv(), 0.1)))
                except asyncio.TimeoutError:
                    pass
        await drain(0.4)
        await sam.send(json.dumps({"type": "voice.enabled", "enabled": False}))
        await drain(0.6)
        off = [m for m in got if m.get("type") == "race.state" and m.get("voice") is False]
        await sam.send(json.dumps({"type": "voice.enabled", "enabled": True}))
        await drain(0.6)
        on = [m for m in got if m.get("type") == "race.state" and m.get("voice") is True]
        return off, on

off, on = asyncio.run(toggle())
check(off and on, f"voice.enabled : le serveur répond par race.state avec le réglage ({len(off)}, {len(on)})")
finish()
