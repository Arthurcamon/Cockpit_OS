"""Lanceur UNIQUE des tests d'audit (phase 3).

    python tests/audit/run_audit_tests.py            # tout (≈ 6 à 8 min, Edge requis pour les tests navigateur)
    python tests/audit/run_audit_tests.py --fast     # sans navigateur ni mesure de performance (≈ 1 min)
    python tests/audit/run_audit_tests.py auth ws    # seulement les fichiers dont le nom contient « auth » ou « ws »

Hermétique : l'application est COPIÉE dans un dossier temporaire (token temporaire, copie de shortcuts_config.json) ;
aucun fichier du dépôt n'est modifié (hors tests/.output/audit/ pour les journaux) ; aucune action réelle sur le PC
(modules Windows masqués ou remplacés par les faux de tests/audit/fakes/). Utilise le port 8799 (COCKPIT_TEST_PORT) sur
127.0.0.1 ; ne touche jamais au serveur habituel (port 8000).

Verdicts : OK, FAIL (fait échouer le lanceur), XFAIL (défaut CONFIRMÉ par l'audit, référence du constat : n'échoue pas),
XPASS (le défaut a disparu : activer le test lors de la phase 4).
"""
import os
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import _hermetic as H  # noqa: E402

OUT = Path(os.environ.get("AUDIT_OUT", H.REAL_ROOT / "tests" / ".output" / "audit"))

# (fichier, libellé, besoin du navigateur/lent)
AUDIT = [
    ("test_auth_matrix.py", "authentification de toutes les routes HTTP/WS", False),
    ("test_ws_protocol.py", "protocole WebSocket /ws (charges valides, invalides, ordre, déconnexion)", False),
    ("test_subscriptions.py", "abonnements et tâches de fond", False),
    ("test_system_actions.py", "actions système / lancement / macros / focus (tout mocké)", False),
    ("test_exec_injection.py", "injections PowerShell, tâche élevée, fermeture de PID, WMI, jeu fantôme", False),
    ("test_config_shared.py", "configuration partagée (atomicité, corruption, course)", False),
    ("test_telemetry.py", "télémétrie : validation et débit", False),
    ("test_static_hygiene.py", "hygiène statique (variable d'un except utilisée par une fonction différée)", False),
    ("test_hygiene_lot_i.py", "hygiène et documentation (lot I : config, README, dépendances, spécification)", False),
    ("test_elevated_hardening.py", "tâche élevée (EXE-05) : dossier d'échange, liste blanche du script, installation (aucune action réelle)", False),
    ("test_fanatec_hardening.py", "Fanatec : fausse base uniquement", False),
    ("test_graceful_degradation.py", "dégradation sans modules Windows / avec faux modules", False),
    ("test_ui_xss.py", "XSS frontend (Edge émulé)", True),
    ("test_ui_fanatec.py", "page Fanatec de l'Endurance contre un faux serveur Fanatec (Edge émulé)", True),
    ("test_ui_lot_k.py", "modernisation JavaScript (lot K) : fetch, plus de polyfills (Edge émulé)", True),
    ("test_ui_defects.py", "défauts fonctionnels de l'interface (Edge émulé)", True),
    ("test_ui_endurance_live.py", "Endurance alimentée par télémétrie fictive (Edge émulé)", True),
    ("test_perf_baseline.py", "performance de référence (consignée, sans seuil)", True),
]
# Tests EXISTANTS rejoués dans le bac à sable : les trois suites Fanatec (hors run_all.py) et les deux tests qui plantaient
# sans pynput/pycaw, avec les FAUX modules.
EXISTING = [("test_fanatec.py", ()), ("test_fanatec_write.py", ()), ("test_fanatec_save.py", ()),
            ("test_remote_input.py", ("pynput",)), ("test_audio_default_device.py", ("pycaw", "comtypes"))]


def parse(out: str):
    m = re.search(r"RESULTAT: .*? — (\d+) ok, (\d+) échec\(s\), (\d+) xfail, (\d+) xpass", out)
    if m:
        return tuple(int(x) for x in m.groups())
    ok = len(re.findall(r"^\s*OK\s", out, re.M))
    ko = len(re.findall(r"^\s*(?:FAIL|ÉCHEC)", out, re.M))
    return ok, ko, 0, 0


def run(label, file, cwd, env, timeout):
    t0 = time.time()
    try:
        r = subprocess.run([sys.executable, str(file)], cwd=str(cwd), env=env, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=timeout)
        out, rc = r.stdout + r.stderr, r.returncode
    except subprocess.TimeoutExpired as e:
        out, rc = (e.stdout or "") + "\nTIMEOUT", 124
    log = OUT / (Path(file).stem + ".log")
    log.write_text(out, encoding="utf-8")
    ok, ko, xf, xp = parse(out)
    status = "OK" if rc == 0 and ko == 0 else "ECHEC"
    return {"file": Path(file).name, "label": label, "rc": rc, "ok": ok, "fail": ko, "xfail": xf, "xpass": xp, "status": status, "s": time.time() - t0,
            "xrefs": sorted(set(re.findall(r"^XFAIL ([A-Z]+-\d+)", out, re.M))), "xpass_refs": sorted(set(re.findall(r"^XPASS ([A-Z]+-\d+)", out, re.M)))}


def main():
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    fast = "--fast" in sys.argv
    OUT.mkdir(parents=True, exist_ok=True)
    sb = H.make_sandbox()
    env0 = dict(os.environ, PYTHONIOENCODING="utf-8", AUDIT_SANDBOX=str(sb), AUDIT_OUT=str(OUT), COCKPIT_TOKEN=H.TOKEN)
    print(f"Bac à sable : {sb}\nJournaux    : {OUT}\n")
    results = []
    try:
        for f, label, slow in AUDIT:
            if (fast and slow) or (args and not any(a in f for a in args)):
                continue
            print(f"… {f:34s} {label}", flush=True)
            results.append(run(label, HERE / f, HERE, env0, 900))
        for f, fk in EXISTING:
            if args and "existant" not in args and not any(a in f for a in args):
                continue
            shutil.copy2(H.REAL_ROOT / "tests" / f, sb / "tests" / f)
            env = dict(env0)
            if fk:
                env["PYTHONPATH"] = H.fakes_dir(fk)
            print(f"… {f:34s} (test existant rejoué en bac à sable{', faux ' + '/'.join(fk) if fk else ''})", flush=True)
            results.append(run("existant" + (f" + faux {'/'.join(fk)}" if fk else ""), sb / "tests" / f, sb / "tests", env, 300))
    finally:
        H.kill_port()
        shutil.rmtree(sb, ignore_errors=True)
    print("\n" + "=" * 100)
    print(f"{'fichier':34s} {'état':6s} {'ok':>4s} {'échec':>6s} {'xfail':>6s} {'xpass':>6s} {'durée':>7s}")
    for r in results:
        print(f"{r['file']:34s} {r['status']:6s} {r['ok']:4d} {r['fail']:6d} {r['xfail']:6d} {r['xpass']:6d} {r['s']:6.0f}s")
    tot = lambda k: sum(r[k] for r in results)       # noqa: E731
    print(f"{'TOTAL':34s} {'':6s} {tot('ok'):4d} {tot('fail'):6d} {tot('xfail'):6d} {tot('xpass'):6d}")
    refs = sorted({x for r in results for x in r["xrefs"]})
    print(f"\nConstats confirmés par un test (XFAIL) : {len(refs)} références : {', '.join(refs)}")
    xp = sorted({x for r in results for x in r["xpass_refs"]})
    if xp:
        print(f"XPASS (à activer) : {', '.join(xp)}")
    bad = [r for r in results if r["status"] != "OK"]
    print("\nRÉSULTAT GLOBAL :", "TOUT OK" if not bad else "ÉCHECS dans " + ", ".join(r["file"] for r in bad))
    return 0 if not bad else 1


if __name__ == "__main__":
    sys.exit(main())
