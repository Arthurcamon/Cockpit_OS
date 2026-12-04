"""Noms des dashs (phase 0, 2026-12-04) : « Le Mans Ultimate » (ex-Endurance) et « Forza Horizon 5 » (ex-Cockpit). Sans navigateur."""
from _common import ROOT, check, finish


def rd(p):
    return (ROOT / p).read_text(encoding="utf-8")


a, js, comp = rd("web/tabs/automobile.html"), rd("web/js/app.js"), rd("companion_app/tabs/diagnostic_tab.py")
check(">Forza Horizon 5</span>" in a and ">Le Mans Ultimate</span>" in a, "lanceur : nouveaux noms")
check(">Cockpit</span>" not in a and ">Endurance</span>" not in a, "lanceur : anciens noms retirés")
check("dashboard: 'Forza Horizon 5'" in js and "endurance: 'Le Mans Ultimate'" in js, "titres de l'application")
check("la Samsung sur Le Mans Ultimate" in comp, "compagnon")
finish()
