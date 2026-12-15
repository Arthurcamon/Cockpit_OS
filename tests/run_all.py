"""Lance le serveur de test puis toutes les suites, et résume le résultat.

    python tests/run_all.py            # tout
    python tests/run_all.py server     # seulement les suites dont le nom contient « server »
"""
import os
import subprocess
import sys
from pathlib import Path

from _common import PORT, SERVER_LOG, kill_server, start_server, wait_until_up

HERE = Path(__file__).resolve().parent

# Ordre important : test_browser_reliability coupe et relance le serveur, il passe en dernier.
SUITES = [
    "test_game_detect.py",
    "test_server_perf.py",
    "test_server_reliability.py",
    "test_race_state.py",
    "test_recorder.py",
    "test_standings.py",
    "test_car_category.py",
    "test_widgets.py",
    "test_widgets_settings.py",
    "test_combine_bbx.py",
    "test_new_data.py",
    "test_engineer.py",
    "test_engineer_situation.py",
    "test_engineer_fuel.py",
    "test_engineer_delta.py",
    "test_engineer_race.py",
    "test_engineer_start.py", "test_engineer_duel.py",
    "test_wheel.py",
    "test_voice.py",
    "test_setup_memory.py",
    "test_perf.py",
    "test_diag_probe.py",
    "test_deezer_queue.py",
    "test_combine_roles.py",
    "test_combine_page.py",
    "test_combine_state.py",
    "test_combine_media.py",
    "test_combine_buttons.py",
    "test_buttonbox_settings.py",
    "test_combine_fanatec.py",
    "test_fanatec_ramp.py",
    "test_companion_diagnostic.py",
    "test_endurance_s2.py",
    "test_lmu_dash.py",
    "test_endurance_r3b.py",
    "test_keyboard_scale.py",
    "test_dash_names.py",
    "test_browser_tabs.py",
    "test_browser_ui.py",
    "test_browser_reliability.py",
]


def main():
    selected = [s for s in SUITES if not sys.argv[1:] or any(a in s for a in sys.argv[1:])]
    SERVER_LOG.write_text("", encoding="utf-8")
    kill_server()
    start_server()
    if not wait_until_up():
        print(f"Le serveur de test ne démarre pas sur le port {PORT} — voir {SERVER_LOG}")
        kill_server()
        return 1

    env = dict(os.environ, PYTHONIOENCODING="utf-8")
    results = {}
    try:
        for suite in selected:
            print(f"\n=== {suite} ===", flush=True)
            results[suite] = subprocess.run([sys.executable, str(HERE / suite)], cwd=str(HERE), env=env).returncode == 0
    finally:
        kill_server()

    print("\n=== Résumé ===")
    for suite, passed in results.items():
        print(("OK    " if passed else "ECHEC ") + suite)
    return 0 if all(results.values()) else 1


if __name__ == "__main__":
    sys.exit(main())
