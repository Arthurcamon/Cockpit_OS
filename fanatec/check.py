"""Contrôle en LECTURE SEULE, à lancer sur le PC où la base est branchée :

    python -m fanatec.check            # une lecture (test T1 : comparer à l'app Fanatec)
    python -m fanatec.check --watch    # suit l'état en continu (test T10 : débrancher / rebrancher)

N'envoie que les 4 trames de lecture/identité. À lancer serveur Cockpit ARRÊTÉ :
un seul programme à la fois doit parler à la base.
"""
import sys
import time

from fanatec.profiles import BINDINGS_FILE, SETTINGS_DIR
from fanatec.service import FanatecService
from fanatec.settings import SETTINGS


def show(state: dict) -> None:
    base = state['base']
    print(f"\nBase : {base['status']}" + (f" — {base['reason']}" if base['reason'] else ''))
    vals, prof = state['values'], state['profile']
    if vals:
        print(f"{'réglage':<8}{'base':>8}   {'profil':>8}")
        for s in SETTINGS:
            v = vals[s.key]
            txt = 'AUTO' if s.key == 'sen' and v > s.maximum else ('OFF' if s.key == 'bli' and v >= s.maximum else f"{v}{s.unit}")
            pv = prof['values'][s.key] if prof else ''
            mark = '  <- écart' if prof and s.key in state['diffs'] else ''
            print(f"{s.abbr:<8}{txt:>8}   {str(pv):>8}{mark}")
    if prof:
        print(f"Profil : {prof['file']} (niveau {prof['level']} : {prof['method']}, {prof['sharedCount']} voiture(s))")
    else:
        print(f"Profil : aucun identifié — {len(state['candidates'])} candidat(s) : "
              + ', '.join(c['name'] for c in state['candidates']))
    for note in state['notes']:
        print(f"  note : {note}")


def main() -> None:
    print(f"Profils  : {SETTINGS_DIR}\nLiaisons : {BINDINGS_FILE}")
    svc = FanatecService()
    if '--watch' not in sys.argv:
        show(svc.cycle())
        svc.base.close()
        return
    last = None
    try:
        while True:
            st = svc.cycle()
            key = (st['base']['status'], str(st['values']), str(st['profile'] and st['profile']['file']))
            if key != last:
                last = key
                print(time.strftime('\n%H:%M:%S'), end='')
                show(st)
            time.sleep(0.5)
    except KeyboardInterrupt:
        svc.base.close()


if __name__ == '__main__':
    main()
