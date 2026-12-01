"""AUDIT lot C2 (EXE-05) — tâche planifiée élevée : dossier d'échange protégé côté Python, liste blanche et demandes périmées côté
script PowerShell, scripts d'installation.

AUCUNE ACTION RÉELLE : le script est copié dans un dossier temporaire et lancé NON élevé, avec TEMP redirigé ; seules des
cibles qui n'existent pas (ou qui doivent être refusées avant tout appel) sont soumises. Aucune demande Wi-Fi n'est
exécutée (elle agirait sur l'adaptateur réel) : le contrôle Wi-Fi est statique. L'installation réelle (ACL, tâche)
demande l'administrateur : non exécutée ici (protocole P-C2).
Avec AUDIT_OVERLAY, la copie de l'application vient des fichiers « avant » (voir run_audit_tests.py).
"""
import json
import os
import shutil
import subprocess
import tempfile
import time
import types
from pathlib import Path

import _hermetic as H
from _hermetic import check

H.use_sandbox()
H.quiet()
SB = H.sandbox()
OVERLAY = os.environ.get("AUDIT_OVERLAY")
SCRIPTS = (Path(OVERLAY) / "scripts") if OVERLAY and (Path(OVERLAY) / "scripts").exists() else (SB / "scripts")

from core import elevated  # noqa: E402
from services import wifi_service, windows_audio  # noqa: E402

tmp = Path(tempfile.mkdtemp(prefix="elev_test_"))
try:
    print("\n— EXE-05 : dossier d'échange côté Python")
    xdir = tmp / "x"
    xdir.mkdir()
    os.environ["COCKPIT_EXCHANGE_DIR"] = str(xdir)
    check(elevated.exchange_dir() == str(xdir), "COCKPIT_EXCHANGE_DIR (essais) a priorité")
    del os.environ["COCKPIT_EXCHANGE_DIR"]
    pd = tmp / "pd"
    (pd / "CockpitOS" / "exchange").mkdir(parents=True)
    old_pd = os.environ.get("ProgramData")
    os.environ["ProgramData"] = str(pd)
    check(elevated.exchange_dir() == str(pd / "CockpitOS" / "exchange"), "dossier %ProgramData%\\CockpitOS\\exchange utilisé quand il existe")
    os.environ["ProgramData"] = str(tmp / "absent")
    check(elevated.exchange_dir() == tempfile.gettempdir(), "sans ce dossier (tâche installée à l'ancienne) : %TEMP%, comportement d'avant")
    if old_pd is None:
        del os.environ["ProgramData"]
    else:
        os.environ["ProgramData"] = old_pd

    # Les deux services écrivent leur demande dans ce dossier et lisent le résultat dedans (schtasks simulé).
    os.environ["COCKPIT_EXCHANGE_DIR"] = str(xdir)
    seen = {}

    def make_fake(kind):
        def fake_run(args, *a, **k):
            if args and args[0] == "schtasks":
                seen[kind] = sorted(p.name for p in xdir.iterdir())
                (xdir / f"cockpit_os_{kind}_result.json").write_text(json.dumps({"ok": True}), encoding="utf-8")
            return types.SimpleNamespace(returncode=0, stdout="", stderr="")
        return fake_run

    real_run = subprocess.run
    stray = [Path(tempfile.gettempdir()) / f"cockpit_os_{k}_action.json" for k in ("pnp", "wifi")]
    try:
        subprocess.run = make_fake("pnp")
        r = windows_audio._run_elevated_pnp_action("BTHENUM\\DEV_AABBCCDDEEFF\\X", False)
        check(r == (True, "") and seen.get("pnp") == ["cockpit_os_pnp_action.json"], f"EXE-05 : Bluetooth — demande déposée et résultat lu dans le dossier d'échange ({r}, {seen.get('pnp')})")
        for f in xdir.iterdir():
            f.unlink()
        subprocess.run = make_fake("wifi")
        r = wifi_service._run_elevated_wifi_toggle(True)
        check(r == (True, "") and seen.get("wifi") == ["cockpit_os_wifi_action.json"], f"EXE-05 : Wi-Fi — demande déposée et résultat lu dans le dossier d'échange ({r}, {seen.get('wifi')})")
    finally:
        subprocess.run = real_run
        for s in stray:
            s.unlink(missing_ok=True)
        del os.environ["COCKPIT_EXCHANGE_DIR"]

    print("\n— EXE-05 : script élevé (lancé NON élevé, cibles inexistantes uniquement)")
    inst = tmp / "ProgramData_CockpitOS"
    (inst / "exchange").mkdir(parents=True)
    shutil.copy2(SCRIPTS / "bt_elevated_action.ps1", inst / "bt_elevated_action.ps1")
    ex = inst / "exchange"
    fake_temp = tmp / "faketemp"
    fake_temp.mkdir()
    env = dict(os.environ, TEMP=str(fake_temp), TMP=str(fake_temp))

    def run_script(req, age=0, raw=None):
        act, res = ex / "cockpit_os_pnp_action.json", ex / "cockpit_os_pnp_result.json"
        for f in (act, res):
            f.unlink(missing_ok=True)
        act.write_text(raw if raw is not None else json.dumps(req), encoding="utf-8")
        if age:
            t = time.time() - age
            os.utime(act, (t, t))
        subprocess.run(["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(inst / "bt_elevated_action.ps1")],
                       env=env, capture_output=True, timeout=90)
        out = json.loads(res.read_text(encoding="utf-8-sig")) if res.exists() else None
        return out, act.exists()

    out, left = run_script({"instance_id": "USB\\VID_FFFF&PID_FFFF\\COCKPIT_TEST", "action": "disable"})
    check(out and out.get("ok") is False and "Refus" in out.get("error", "") and not left, f"identifiant hors BTHENUM/BTHLE : refusé par la liste blanche ({out})")
    out, left = run_script({"instance_id": "BTHENUM\\DEV_000000000000\\COCKPIT_TEST_INEXISTANT", "action": "disable"})
    check(out and out.get("ok") is False and not left, f"identifiant bien formé mais inexistant : échec, rien n'est désactivé ({str(out)[:90]})")
    out, left = run_script({"instance_id": "BTHENUM\\DEV_000000000000\\COCKPIT_TEST_INEXISTANT", "action": "format"})
    check(out and out.get("ok") is False and "Refus" in out.get("error", ""), f"action inconnue : refusée ({out})")
    out, left = run_script({"instance_id": "USB\\VID_FFFF&PID_FFFF\\COCKPIT_TEST", "action": "disable"}, age=600)
    check(out is None and not left, "demande vieille de 10 minutes : supprimée sans être exécutée (aucun résultat)")
    out, left = run_script(None, raw=json.dumps({"instance_id": "USB\\X", "action": "disable", "pad": "x" * 6000}))
    check(out is None and not left, "demande anormalement volumineuse : supprimée sans être exécutée")

    print("\n— EXE-05 : scripts d'installation (analyse statique, aucune exécution)")
    ps_parse = "$e=$null;$t=$null;[void][System.Management.Automation.Language.Parser]::ParseFile('%s',[ref]$t,[ref]$e);$e.Count"
    for name in ("bt_elevated_action.ps1", "setup_admin_task.ps1"):
        r = real_run(["powershell", "-NoProfile", "-Command", ps_parse % (SCRIPTS / name)], capture_output=True, text=True, timeout=60)
        check(r.stdout.strip() == "0", f"{name} : aucune erreur de syntaxe PowerShell ({r.stdout.strip()!r})")
    action = (SCRIPTS / "bt_elevated_action.ps1").read_text(encoding="utf-8", errors="replace")
    setup = (SCRIPTS / "setup_admin_task.ps1").read_text(encoding="utf-8", errors="replace")
    check("-isnot [bool]" in action and "BTHENUM|BTHLE" in action and '"Bluetooth"' in action, "script : « enable » booléen exigé, classe Bluetooth exigée, identifiants BTHENUM/BTHLE seuls")
    check("ProgramData" in setup and "/inheritance:r" in setup, "installation : le script est copié sous %ProgramData% avec héritage des droits retiré")
    check("S-1-5-32-545:(OI)(CI)RX" in setup and "S-1-5-32-545:(OI)(CI)M" not in setup and "S-1-5-32-545:(OI)(CI)F" not in setup, "installation : le groupe Utilisateurs n'a que lecture/exécution sur le dossier du script")
    check('-File `"$installed`"' in setup and "$actionScript" not in setup, "installation : la tâche pointe vers la copie protégée, plus vers le dossier du projet")
    check("Get-FileHash" in setup and "Read-Host" in setup, "installation : empreinte SHA-256 affichée et confirmation demandée avant la copie")
finally:
    shutil.rmtree(tmp, ignore_errors=True)

H.finish()
