"""Vérifie le lot C de la « Liste de fonctions » : compagnon (point 3 démarrage avec Windows, point 5 ligne d'apps 1×8).

SÛR : rien n'est lancé sur le système réel.
  - l'onglet Apps est construit dans une fenêtre Tk de test, sur une COPIE de shortcuts_config.json (config_writer.CONFIG_PATH
    est redirigé vers un dossier temporaire) ;
  - le raccourci de démarrage et le serveur ne sont pas touchés : le dossier Démarrage est redirigé vers un dossier temporaire
    et ServerController est remplacé par un faux ;
  - la fenêtre du compagnon n'est jamais ouverte (elle fermerait une instance du serveur en cours, voir reclaim_external_instance).
Capture : shots/lotC-apps.png (la fenêtre de test apparaît quelques secondes à l'écran).
Lancer : PYTHONUTF8=1 python docs/nothing/outils/verif_lotC.py
"""
import ast
import hashlib
import json
import shutil
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tests"))

from _common import check, finish  # noqa: E402

tmp = Path(tempfile.mkdtemp(prefix="cockpit_lotC_"))

# ── 3. Raccourci de démarrage : argument --startup, fenêtre réduite, migration (dossier Démarrage temporaire) ──
import companion_app.startup_shortcut as ss  # noqa: E402

ss.STARTUP_DIR = tmp / "Startup"
ss.SHORTCUT_PATH = ss.STARTUP_DIR / "Cockpit OS Compagnon.lnk"
check(not ss.is_enabled(), "démarrage : désactivé au départ (dossier temporaire)")
ss.enable()
check(ss.is_enabled(), "démarrage : raccourci créé (dossier temporaire)")
import win32com.client  # noqa: E402

lnk = win32com.client.Dispatch("WScript.Shell").CreateShortCut(str(ss.SHORTCUT_PATH))
check("--startup" in lnk.Arguments and "companion_app" in lnk.Arguments and lnk.Arguments.rstrip().endswith("--startup"), f"démarrage : le raccourci lance le compagnon avec --startup ({lnk.Arguments})")
check(lnk.WindowStyle == 7, f"démarrage : fenêtre réduite (WindowStyle {lnk.WindowStyle})")
check(not ss.is_outdated(), "démarrage : raccourci à jour")
# ancien raccourci (sans --startup) : détecté comme périmé, puis migré
old = win32com.client.Dispatch("WScript.Shell").CreateShortCut(str(ss.SHORTCUT_PATH))
old.Arguments = f'"{ss.COMPANION_MAIN}"'
old.Save()
check(ss.is_outdated(), "démarrage : ancien raccourci (sans --startup) détecté")
ss.enable()
check(not ss.is_outdated(), "démarrage : ancien raccourci migré")
ss.disable()
check(not ss.is_enabled(), "démarrage : raccourci retiré")

# ── 3. Point d'entrée : --startup démarre le serveur avant l'interface, caché dans le tray (analyse du source) ──
main_src = (ROOT / "companion_app" / "main.py").read_text(encoding="utf-8")
check(main_src.index("controller.start()") < main_src.index("from companion_app.app import run"), "démarrage : le serveur est lancé AVANT le chargement de l'interface")
app_src = (ROOT / "companion_app" / "app.py").read_text(encoding="utf-8")
check("self.withdraw()" in app_src and "if startup:" in app_src, "démarrage : fenêtre cachée (tray) en démarrage Windows")
ctrl_src = (ROOT / "companion_app" / "server_control.py").read_text(encoding="utf-8")
check("proc.pid == self.pid" in ctrl_src, "démarrage : le serveur qu'on vient de lancer n'est pas fermé comme « orphelin »")
for f in ("main.py", "app.py", "startup_shortcut.py", "server_control.py", "tabs/server_tab.py", "tabs/apps_games_tab.py"):
    ast.parse((ROOT / "companion_app" / f).read_text(encoding="utf-8"))
check(True, "compagnon : tous les fichiers modifiés se compilent")

# ── 5. Onglet Apps : une ligne de 8 cases, sur une copie de la config ──
import companion_app.config_writer as cw  # noqa: E402

cfg = tmp / "shortcuts_config.json"
src = ROOT / "shortcuts_config.json"
data = json.loads(src.read_text(encoding="utf-8")) if src.exists() else {"apps": []}
SHA0 = hashlib.sha256(src.read_bytes()).hexdigest() if src.exists() else None
cfg.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
cw.CONFIG_PATH = cfg
check(cw.CONFIG_PATH != src, "apps : la config utilisée est une copie temporaire")

import customtkinter as ctk  # noqa: E402
from companion_app import theme  # noqa: E402
from companion_app.tabs import apps_games_tab as ag  # noqa: E402
from tkinterdnd2 import TkinterDnD  # noqa: E402


class FakeController:
    state = "stopped"
    log_queue = None


class Win(ctk.CTk, TkinterDnD.DnDWrapper):
    pass


theme.apply_theme()
win = Win()
win.TkdndVersion = TkinterDnD._require(win)
win.geometry("980x860+40+40")
win.configure(fg_color=theme.BG_APP)
frame = ctk.CTkFrame(win, fg_color=theme.BG_APP)
frame.pack(fill="both", expand=True, padx=16, pady=16)
ag.build(frame, FakeController())
win.update()
win.update_idletasks()
win.after(400, win.update)
win.update()

def walk(w):
    yield w
    for c in w.winfo_children():
        yield from walk(c)


slots = [w for w in walk(win) if hasattr(w, "cockpit_slot_index")]
check(len(slots) == 8, f"apps : 8 emplacements ({len(slots)})")
rows = {int(w.grid_info()["row"]) for w in slots}
cols = sorted(int(w.grid_info()["column"]) for w in slots)
check(rows == {0}, f"apps : une seule ligne ({sorted(rows)})")
check(cols == list(range(8)), f"apps : colonnes 0 à 7 ({cols})")
right = max(w.winfo_rootx() + w.winfo_width() for w in slots)
win_right = win.winfo_rootx() + win.winfo_width()
check(right <= win_right, f"apps : la ligne tient dans la fenêtre (bord droit {right} ≤ {win_right})")
widths = {w.winfo_width() for w in slots}
check(min(widths) >= 80, f"apps : cases lisibles (largeur {sorted(widths)} px)")
# l'ordre des emplacements est conservé : l'emplacement i est bien à la colonne i
check(all(int(w.grid_info()["column"]) == w.cockpit_slot_index for w in slots), "apps : l'emplacement n est à la colonne n (ordre de la tablette)")
check((hashlib.sha256(src.read_bytes()).hexdigest() if src.exists() else None) == SHA0, "apps : config d'origine non touchée (empreinte identique)")

try:
    from PIL import ImageGrab
    x, y, w_, h_ = win.winfo_rootx(), win.winfo_rooty(), win.winfo_width(), win.winfo_height()
    win.update()
    ImageGrab.grab(bbox=(x, y, x + w_, y + h_)).save(str(HERE / "shots" / "lotC-apps.png"))
except Exception as e:  # capture facultative
    print("capture impossible :", e)

win.destroy()
shutil.rmtree(tmp, ignore_errors=True)
finish()
