"""
Cockpit OS — Service Windows Audio
Gestion du volume et des périphériques audio Windows via pycaw.

IMPORTANT — Dépendances Windows :
  pip install pycaw comtypes
"""

import asyncio
import platform
import re
import subprocess
from core.background import spawn
from core.logger import get_logger
from services.app_icons import icon_url_for_exe

logger = get_logger(__name__)

IS_WINDOWS = platform.system() == "Windows"

# Sans ce flag, chaque subprocess.run ci-dessous ouvre sa PROPRE fenêtre
# console visible (brièvement) dès que le process Python appelant n'a
# lui-même aucune console — le cas depuis que l'app compagnon lance main.py
# avec CREATE_NO_WINDOW (companion_app/server_control.py).
_CREATE_NO_WINDOW = subprocess.CREATE_NO_WINDOW if IS_WINDOWS else 0

if IS_WINDOWS:
    try:
        from pycaw.pycaw import AudioSession, AudioUtilities, IAudioEndpointVolume, IAudioSessionControl2, IAudioSessionManager2
        from comtypes import CLSCTX_ALL, CoInitialize, CoUninitialize
        PYCAW_AVAILABLE = True
        logger.info("pycaw chargé — contrôle audio Windows actif")
    except ImportError:
        PYCAW_AVAILABLE = False
        logger.warning("pycaw non installé — mode simulation activé")

    try:
        from winsdk.windows.devices.radios import Radio, RadioKind, RadioState, RadioAccessStatus
        WINSDK_RADIO_AVAILABLE = True
        logger.info("winsdk chargé — contrôle du radio Bluetooth actif")
    except ImportError as e:
        WINSDK_RADIO_AVAILABLE = False
        logger.warning(f"winsdk non installé — bascule Bluetooth désactivée ({e})")
else:
    PYCAW_AVAILABLE = False
    WINSDK_RADIO_AVAILABLE = False
    logger.info("Système non-Windows détecté — audio en mode simulation")


# ── Canaux du mixeur Endurance (onglet Volume) ─────────────────────────────
# Le frontend envoie un NOM DE CANAL ("jeu", "musique", "vocal"), pas un nom de
# process : c'est ici qu'il est traduit en mots-clés de process Windows. Avant,
# seuls musique et vocal étaient connus pour le MUTE, et aucun pour le VOLUME —
# donc "jeu" ne correspondait à aucun process et le curseur ne faisait rien.
# Pour un jeu absent de la liste : ajouter un fragment de son nom de process
# (visible dans Setup > Applications audio) au canal "jeu".
_CHANNEL_KEYWORDS = {
    "musique": ("deezer", "spotify", "music", "musique"),
    "vocal": ("discord", "teams", "skype", "vocal"),
    "jeu": (
        "le mans ultimate", "lmu", "rfactor", "iracing", "assetto", "ac2-win64",
        "automobilista", "ams2", "raceroom", "game", "jeu", "simu",
    ),
}
_CHANNEL_ALIASES = {"music": "musique", "discord": "vocal", "simu": "jeu"}


def _norm_name(name) -> str:
    """Nom de process sans .exe, minuscules, sans espaces ni ponctuation
    ("Le Mans Ultimate.exe" -> "lemansultimate")."""
    return re.sub(r"[^a-z0-9]+", "", str(name or "").lower().replace(".exe", ""))


def _targets_for(app_name) -> list:
    """Mots-clés (normalisés) à chercher parmi les process pour `app_name` :
    un canal du mixeur -> tous ses mots-clés ; sinon le nom tel quel."""
    raw = str(app_name or "").lower().replace(".exe", "").strip()
    channel = raw if raw in _CHANNEL_KEYWORDS else _CHANNEL_ALIASES.get(raw)
    words = _CHANNEL_KEYWORDS[channel] if channel else ((raw,) if raw else ())
    return [w for w in (_norm_name(x) for x in words) if w]


def _session_matches(process_name, targets) -> bool:
    proc = _norm_name(process_name)
    if not proc:
        return False
    for t in targets:
        # Le sens inverse (process contenu dans le mot-clé) exige 4 caractères :
        # sinon un process au nom très court correspondrait à presque tout.
        if t in proc or (len(proc) >= 4 and proc in t):
            return True
    return False


def _channel_of(process_name):
    """Canal du mixeur auquel appartient un process (ou None)."""
    for channel, words in _CHANNEL_KEYWORDS.items():
        if _session_matches(process_name, [w for w in (_norm_name(x) for x in words) if w]):
            return channel
    return None


def _get_windows_audio_devices():
    if not IS_WINDOWS:
        return None, None
    try:
        import subprocess, json
        ps_cmd = (
            "[Console]::OutputEncoding = [System.Text.Encoding]::UTF8; "
            "Get-PnpDevice -Class AudioEndpoint | "
            "Where-Object {$_.Present -eq $true} | "
            "Select-Object FriendlyName, InstanceId, Status | "
            "ConvertTo-Json"
        )
        res = subprocess.run(["powershell", "-NoProfile", "-Command", ps_cmd], capture_output=True, encoding="utf-8", errors="replace", timeout=3, creationflags=_CREATE_NO_WINDOW)
        if res.returncode == 0 and res.stdout.strip():
            raw = json.loads(res.stdout)
            if isinstance(raw, dict):
                raw = [raw]
            outputs, inputs = [], []
            for item in raw:
                fname = item.get("FriendlyName", "")
                iid = item.get("InstanceId", "")
                if not fname:
                    continue
                is_input = any(term in fname.lower() for term in ["micro", "capture", "entrée", "input", "line in"])
                dev_item = {
                    "id": iid,
                    "name": fname,
                    "active": False,
                    "icon": ("🎙️" if is_input else ("🎧" if "head" in fname.lower() or "casque" in fname.lower() else "🔊"))
                }
                if is_input:
                    inputs.append(dev_item)
                else:
                    outputs.append(dev_item)
            if outputs or inputs:
                return outputs, inputs
    except Exception as e:
        logger.debug(f"PnP audio devices enumeration fallback: {e}")
    return None, None


_BT_DEVICE_INSTANCE_RE = re.compile(r"^(BTHENUM|BTHLE)\\DEV_", re.IGNORECASE)


def _get_windows_bluetooth_devices():
    """
    Énumère les appareils Bluetooth réellement appairés (téléphones, casques...).

    Chaque appareil Bluetooth crée aussi, sous Windows, une sous-entrée PnP par
    service qu'il expose (Object Push, NAP, PBAP, AVRCP...). Ces sous-entrées ont
    des noms localisés impossibles à filtrer de façon fiable par mots-clés
    ("Service d'objet poussé", "Service NAP de réseau personnel"...). On les
    distingue plutôt par la forme de leur InstanceId : un appareil réel a un
    identifiant "BTHENUM\\DEV_<adresse MAC>\\..." ou "BTHLE\\DEV_<adresse MAC>\\...",
    alors qu'un service enfant a un identifiant "BTHENUM\\{<GUID de service>}_...".
    """
    if not IS_WINDOWS:
        return None
    try:
        import subprocess, json
        ps_cmd = (
            "[Console]::OutputEncoding = [System.Text.Encoding]::UTF8; "
            "Get-PnpDevice -Class Bluetooth | "
            "Where-Object {$_.InstanceId -like 'BTHENUM\\DEV_*' -or $_.InstanceId -like 'BTHLE\\DEV_*'} | "
            "Select-Object FriendlyName, InstanceId, Status | "
            "ConvertTo-Json"
        )
        res = subprocess.run(["powershell", "-NoProfile", "-Command", ps_cmd], capture_output=True, encoding="utf-8", errors="replace", timeout=3, creationflags=_CREATE_NO_WINDOW)
        if res.returncode == 0 and res.stdout.strip():
            raw = json.loads(res.stdout)
            if isinstance(raw, dict):
                raw = [raw]

            bt_dict = {}
            for item in raw:
                fname = item.get("FriendlyName", "").strip()
                iid = item.get("InstanceId", "")
                status = item.get("Status", "")
                if not fname or not iid:
                    continue
                if not _BT_DEVICE_INSTANCE_RE.match(iid):
                    continue

                is_conn = (status.upper() == "OK")
                norm_key = fname.lower()

                if norm_key in bt_dict:
                    if is_conn:
                        bt_dict[norm_key]["connected"] = True
                        bt_dict[norm_key]["id"] = iid
                else:
                    icon = "📶"
                    c_lower = fname.lower()
                    if any(x in c_lower for x in ["head", "casque", "buds", "airpods", "wh-", "wf-", "sony", "bose"]): icon = "🎧"
                    elif any(x in c_lower for x in ["key", "clavier"]): icon = "⌨️"
                    elif any(x in c_lower for x in ["mouse", "souris"]): icon = "🖱️"
                    elif any(x in c_lower for x in ["speaker", "enceinte", "jbl", "boom"]): icon = "🔊"
                    elif any(x in c_lower for x in ["phone", "galaxy", "iphone", "oppo", "reno"]): icon = "📱"

                    bt_dict[norm_key] = {
                        "id": iid,
                        "name": fname,
                        "type": "bluetooth",
                        "connected": is_conn,
                        "paired": True,
                        "battery": None,
                        "icon": icon
                    }

            return list(bt_dict.values())
    except Exception as e:
        logger.debug(f"PnP Bluetooth enumeration fallback: {e}")
    return None


async def _get_bluetooth_radio_async():
    """Retourne l'objet Radio (WinRT) correspondant à l'adaptateur Bluetooth, ou None."""
    radios = await Radio.get_radios_async()
    for r in radios:
        if r.kind == RadioKind.BLUETOOTH:
            return r
    return None


def _get_windows_bluetooth_radio_status():
    """
    Interroge l'état réel du radio Bluetooth via l'API WinRT Radio.

    Remplace l'ancienne implémentation basée sur `Get-PnpDevice -Class Bluetooth`,
    qui pouvait retourner plusieurs entrées "BTH\\*" dans un ordre non garanti
    (ex: l'énumérateur "Bluetooth LE" avec Status=Error listé avant le vrai
    radio "Bluetooth" avec Status=OK) — ce qui faisait remonter à tort un
    Bluetooth "désactivé" alors qu'il était bien actif.

    Retourne True/False si lu avec succès, None si l'API échoue ou est indisponible.
    """
    if not IS_WINDOWS or not WINSDK_RADIO_AVAILABLE:
        return None
    try:
        async def _run():
            radio = await _get_bluetooth_radio_async()
            return None if radio is None else (radio.state == RadioState.ON)
        return asyncio.run(_run())
    except Exception as e:
        logger.debug(f"Erreur lecture radio Bluetooth (winsdk): {e}")
        return None


def _set_windows_bluetooth_radio_state(enabled: bool):
    """
    Active/désactive le radio Bluetooth via l'API WinRT Radio.SetStateAsync.

    Contrairement à Enable-PnpDevice/Disable-PnpDevice (ancienne implémentation),
    cette API ne nécessite PAS de droits administrateur.

    Retourne (nouvel_état: bool|None, access_denied: bool).
    """
    if not IS_WINDOWS or not WINSDK_RADIO_AVAILABLE:
        return None, False
    try:
        async def _run():
            radio = await _get_bluetooth_radio_async()
            if radio is None:
                return None, False
            target = RadioState.ON if enabled else RadioState.OFF
            access_status = await radio.set_state_async(target)
            denied = access_status != RadioAccessStatus.ALLOWED
            return (radio.state == RadioState.ON), denied
        return asyncio.run(_run())
    except Exception as e:
        logger.debug(f"Erreur écriture radio Bluetooth (winsdk): {e}")
        return None, False


ELEVATED_TASK_NAME = "CockpitOS_BluetoothHelper"

_PYCAW_MISSING_MSG = "Contrôle audio indisponible : le module pycaw n'est pas installé sur le PC"


def _run_elevated_pnp_action(instance_id: str, enable: bool):
    """
    Active/désactive un appareil PnP (utilisé pour connecter/déconnecter un appareil
    Bluetooth déjà appairé) avec des droits administrateur, via la tâche planifiée
    pré-autorisée "CockpitOS_BluetoothHelper" (voir scripts/setup_admin_task.ps1).

    Enable-PnpDevice/Disable-PnpDevice nécessitent des droits admin ; les déclencher
    directement en sous-processus depuis ce service (non élevé) échoue silencieusement.
    La tâche planifiée, elle, a été configurée une fois (un seul prompt UAC) pour
    tourner avec les droits les plus élevés sans re-demander de confirmation ensuite.

    Retourne (succès: bool, message_erreur: str).
    """
    if not IS_WINDOWS:
        return False, "non disponible hors Windows"
    try:
        import subprocess, json, os, time
        from core.elevated import exchange_dir

        tmp = exchange_dir()      # audit EXE-05 : dossier d'échange protégé après setup_admin_task, sinon %TEMP%
        action_file = os.path.join(tmp, "cockpit_os_pnp_action.json")
        result_file = os.path.join(tmp, "cockpit_os_pnp_result.json")

        if os.path.exists(result_file):
            os.remove(result_file)
        with open(action_file, "w", encoding="utf-8") as f:
            json.dump({"instance_id": instance_id, "action": "enable" if enable else "disable"}, f)

        res = subprocess.run(
            ["schtasks", "/run", "/tn", ELEVATED_TASK_NAME],
            capture_output=True, encoding="utf-8", errors="replace", timeout=5,
            creationflags=_CREATE_NO_WINDOW,
        )
        if res.returncode != 0:
            return False, "Tâche planifiée introuvable — exécutez scripts/setup_admin_task.bat une fois."

        for _ in range(20):  # ~4s max
            if os.path.exists(result_file):
                # Set-Content -Encoding UTF8 (PowerShell 5.1) écrit toujours un BOM UTF-8
                with open(result_file, "r", encoding="utf-8-sig") as f:
                    data = json.load(f)
                os.remove(result_file)
                return bool(data.get("ok")), data.get("error", "")
            time.sleep(0.2)
        return False, "Timeout en attendant la tâche élevée."
    except Exception as e:
        return False, str(e)


class WindowsAudioService:
    """
    Gère le volume, les applications audio, les périphériques audio (sortie/entrée)
    et les options Bluetooth sous Windows / Simulation.
    """

    def __init__(self):
        self._sim_volume = 0.65
        self._sim_muted = False
        self._sim_apps = [
            {"name": "Deezer", "pid": 1234, "volume": 1.0, "muted": False},
            {"name": "Chrome", "pid": 5678, "volume": 0.8, "muted": False},
        ]
        self._active_output_id = "out_speakers"
        self._active_input_id = "in_mic"
        self._sim_output_devices = [
            {"id": "out_speakers", "name": "Haut-parleurs (Realtek High Definition Audio)", "active": True, "icon": "🔊"},
            {"id": "out_headphones", "name": "Casque Bluetooth (Sony WH-1000XM4)", "active": False, "icon": "🎧"},
            {"id": "out_hdmi", "name": "Écran TV / HDMI (NVIDIA High Definition)", "active": False, "icon": "🖥️"}
        ]
        self._sim_input_devices = [
            {"id": "in_mic", "name": "Microphone (Realtek High Definition Audio)", "active": True, "icon": "🎙️"},
            {"id": "in_headset", "name": "Microphone Casque (Sony WH-1000XM4)", "active": False, "icon": "🎧"}
        ]
        self._bluetooth_enabled = True
        self._bluetooth_devices = [
            {"id": "bt_sony", "name": "WH-1000XM4", "type": "casque", "connected": True, "paired": True, "battery": 85, "icon": "🎧"}
        ]
        self._last_pnp_fetch_time = 0
        self._cached_real_outputs = None
        self._cached_real_inputs = None
        self._cached_real_bt = None
        self._cached_real_bt_radio_status = None

        # Cache de l'interface COM IAudioEndpointVolume — évite de la recréer (Activate())
        # à chaque commande, ce qui est relativement coûteux et devenait un goulot
        # d'étranglement pendant un glissement de slider (dizaines de commandes/seconde
        # même throttlées côté frontend). Invalidé et reconstruit automatiquement en cas
        # d'échec (ex: périphérique de sortie par défaut changé en cours de route).
        self._cached_vol_ctrl = None
        # Identifiant de la sortie par défaut à laquelle ce contrôleur est lié. Sert à détecter un
        # changement de sortie fait PAR WINDOWS (casque Bluetooth qui se connecte et devient la sortie
        # par défaut) : l'ancien contrôleur (haut-parleurs) répond toujours sans erreur, le curseur
        # réglait alors le mauvais appareil.
        self._cached_vol_dev_id = None
        self._default_output_endpoint_id = None

    def _default_render_endpoint(self):
        """Périphérique COM de la sortie audio PAR DÉFAUT (rôle multimédia) à l'instant présent."""
        try:
            enumerator = AudioUtilities.GetDeviceEnumerator()
        except AttributeError:                       # anciennes versions de pycaw
            import comtypes
            from pycaw.pycaw import CLSID_MMDeviceEnumerator, IMMDeviceEnumerator
            enumerator = comtypes.CoCreateInstance(
                CLSID_MMDeviceEnumerator, IMMDeviceEnumerator, comtypes.CLSCTX_INPROC_SERVER)
        return enumerator.GetDefaultAudioEndpoint(0, 1)      # eRender, eMultimedia

    def _sessions(self) -> list:
        """Sessions audio (une par application) de la sortie par défaut. pycaw.GetAllSessions() relit d'abord toute la
        fiche du périphérique (≈ 80 ms de processeur à chaque fois) ; ici on ne demande que le gestionnaire de sessions."""
        try:
            interface = self._default_render_endpoint().Activate(IAudioSessionManager2._iid_, CLSCTX_ALL, None)
            listing = interface.QueryInterface(IAudioSessionManager2).GetSessionEnumerator()
            out = []
            for i in range(listing.GetCount()):
                control = listing.GetSession(i)
                if control is not None:
                    out.append(AudioSession(control.QueryInterface(IAudioSessionControl2)))
            return out
        except Exception as e:
            logger.debug(f"Sessions audio : lecture directe impossible ({e})")
            return AudioUtilities.GetAllSessions()

    def _get_volume_controller(self):
        """
        Retourne le contrôleur IAudioEndpointVolume de la sortie par défaut ACTUELLE, mis en cache tant
        que cette sortie ne change pas : l'identifiant de la sortie par défaut est relu à chaque appel
        (quelques µs) et le contrôleur est reconstruit dès qu'il diffère.
        """
        try:
            device = self._default_render_endpoint()
            dev_id = device.GetId()
        except Exception:
            # Sortie par défaut illisible un instant (périphérique en cours de changement) : on garde
            # le dernier contrôleur plutôt que de tout casser ; sans cache, on retombe sur GetSpeakers().
            if self._cached_vol_ctrl is not None:
                return self._cached_vol_ctrl
            device, dev_id = None, None

        if self._cached_vol_ctrl is not None and dev_id is not None and dev_id == self._cached_vol_dev_id:
            return self._cached_vol_ctrl

        if device is None:
            speakers = AudioUtilities.GetSpeakers()
            # Versions récentes de pycaw : GetSpeakers() peut retourner un
            # wrapper AudioDevice dont le COM device est dans ._dev
            device = speakers._dev if hasattr(speakers, '_dev') else speakers
        if self._cached_vol_dev_id is not None and dev_id != self._cached_vol_dev_id:
            logger.info("Sortie audio par défaut changée (casque Bluetooth connecté/déconnecté ?) : "
                        "le volume suit maintenant le nouvel appareil")
        interface = device.Activate(IAudioEndpointVolume._iid_, CLSCTX_ALL, None)
        self._cached_vol_ctrl = interface.QueryInterface(IAudioEndpointVolume)
        self._cached_vol_dev_id = dev_id
        self._default_output_endpoint_id = dev_id
        return self._cached_vol_ctrl

    def _invalidate_volume_controller(self):
        """À appeler quand le périphérique de sortie par défaut change, ou si un appel COM échoue."""
        self._cached_vol_ctrl = None
        self._cached_vol_dev_id = None

    def _with_volume_controller(self, fn):
        """
        Exécute fn(vol_ctrl) avec le contrôleur mis en cache ; si ça échoue (interface
        périmée — device débranché/changé entre-temps), invalide le cache et retente
        une fois avec une interface fraîchement recréée avant d'abandonner.
        """
        try:
            return fn(self._get_volume_controller())
        except Exception as e:
            logger.debug(f"Contrôleur volume périmé, reconstruction : {e}")
            self._invalidate_volume_controller()
            return fn(self._get_volume_controller())

    def _refresh_pnp_devices_sync(self):
        import time
        try:
            real_out, real_in = _get_windows_audio_devices()
            real_bt = _get_windows_bluetooth_devices()
            bt_radio_status = _get_windows_bluetooth_radio_status()
            if real_out is not None:
                self._cached_real_outputs = real_out
            if real_in is not None:
                self._cached_real_inputs = real_in
            if real_bt is not None:
                self._cached_real_bt = real_bt
            if bt_radio_status is not None:
                self._cached_real_bt_radio_status = bt_radio_status
        except Exception as e:
            logger.debug(f"Erreur rafraîchissement PnP devices: {e}")
        self._last_pnp_fetch_time = time.time()

    def _set_active_device(self, dev_id: str, direction: str):
        if direction == "input":
            self._active_input_id = dev_id
            if self._cached_real_inputs:
                for d in self._cached_real_inputs:
                    d["active"] = (d["id"] == dev_id or d["name"] == dev_id)
            for d in self._sim_input_devices:
                d["active"] = (d["id"] == dev_id or d["name"] == dev_id)
        else:
            self._active_output_id = dev_id
            if self._cached_real_outputs:
                for d in self._cached_real_outputs:
                    d["active"] = (d["id"] == dev_id or d["name"] == dev_id)
            for d in self._sim_output_devices:
                d["active"] = (d["id"] == dev_id or d["name"] == dev_id)
            # Le contrôleur de volume mis en cache pointe vers l'ANCIEN périphérique de
            # sortie par défaut — invalidé ici pour forcer sa reconstruction sur le nouveau.
            self._invalidate_volume_controller()

        # L'identifiant vient du client : on ne le transmet à PowerShell que s'il désigne un appareil
        # réellement énuméré (liste en cache), et jamais dans le texte de la commande (variable d'environnement).
        known = {d.get("id") for d in (self._cached_real_outputs or []) + (self._cached_real_inputs or [])}
        if IS_WINDOWS and dev_id and dev_id in known:
            try:
                import os, subprocess
                ps_cmd = "Get-PnpDevice -InstanceId $env:COCKPIT_PNP_ID -ErrorAction SilentlyContinue | Enable-PnpDevice -Confirm:$false -ErrorAction SilentlyContinue"
                subprocess.run(["powershell", "-NoProfile", "-Command", ps_cmd], capture_output=True, timeout=2, creationflags=_CREATE_NO_WINDOW,
                               env={**os.environ, "COCKPIT_PNP_ID": dev_id})
            except Exception as e:
                logger.debug(f"Attempt set default audio endpoint PnP: {e}")
        elif IS_WINDOWS and dev_id:
            logger.debug("Changement de périphérique audio : identifiant absent de la liste énumérée, commande PnP non lancée")

    def _set_bluetooth_connected(self, dev_id: str, connected: bool):
        """Retourne (succès: bool, message_erreur: str) — l'appel a réellement agi sur Windows ou non."""
        if IS_WINDOWS and dev_id and not dev_id.startswith("bt_"):
            # Le script élevé active/désactive n'importe quel InstanceId reçu : on ne lui transmet qu'un appareil
            # Bluetooth réellement énuméré (liste en cache) et de forme BTHENUM\DEV_ / BTHLE\DEV_.
            if not (_BT_DEVICE_INSTANCE_RE.match(dev_id or "") and any(d.get("id") == dev_id for d in (self._cached_real_bt or []))):
                logger.warning("Bluetooth : identifiant refusé (appareil non énuméré ou hors BTHENUM/BTHLE)")
                return False, "Appareil Bluetooth inconnu"
            ok, err = _run_elevated_pnp_action(dev_id, enable=connected)
        else:
            ok, err = True, ""

        if ok:
            if self._cached_real_bt:
                for d in self._cached_real_bt:
                    if d["id"] == dev_id or d["name"] == dev_id:
                        d["connected"] = connected
                        break
            for d in self._bluetooth_devices:
                if d["id"] == dev_id or d["name"] == dev_id:
                    d["connected"] = connected
                    break
        else:
            logger.warning(f"Échec connect/disconnect Bluetooth pour {dev_id}: {err}")

        return ok, err

    def _get_output_devices_list(self) -> list:
        real_out = self._cached_real_outputs
        if real_out:
            # L'appareil ACTIF est celui que Windows utilise réellement (sortie par défaut), pas seulement
            # celui choisi dans l'app : un casque Bluetooth qui se connecte devient la sortie par défaut
            # sans passer par l'app. L'identifiant PnP se termine par celui du point de terminaison audio.
            default_id = (self._default_output_endpoint_id or "").lower()
            if default_id:
                real_default = [d for d in real_out if str(d["id"]).lower().endswith(default_id)]
                if len(real_default) == 1:
                    self._active_output_id = real_default[0]["id"]
            for d in real_out:
                d["active"] = (d["id"] == self._active_output_id or d["name"] == self._active_output_id)
            if not any(d["active"] for d in real_out) and real_out:
                real_out[0]["active"] = True
                self._active_output_id = real_out[0]["id"]
            return real_out

        if IS_WINDOWS:          # jamais de périphérique inventé sous Windows : liste vide tant que l'énumération n'a pas abouti
            return []
        for d in self._sim_output_devices:
            d["active"] = (d["id"] == self._active_output_id or d["name"] == self._active_output_id)
        return self._sim_output_devices

    def _get_input_devices_list(self) -> list:
        real_in = self._cached_real_inputs
        if real_in:
            for d in real_in:
                d["active"] = (d["id"] == self._active_input_id or d["name"] == self._active_input_id)
            if not any(d["active"] for d in real_in) and real_in:
                real_in[0]["active"] = True
                self._active_input_id = real_in[0]["id"]
            return real_in

        if IS_WINDOWS:
            return []
        for d in self._sim_input_devices:
            d["active"] = (d["id"] == self._active_input_id or d["name"] == self._active_input_id)
        return self._sim_input_devices

    def _get_bluetooth_devices_list(self) -> list:
        # Ne forcer connected: False que si le radio réel est explicitement confirmé désactivé (is False),
        # ou en mode simulation (status is None) si self._bluetooth_enabled est False.
        if self._cached_real_bt_radio_status is False or (self._cached_real_bt_radio_status is None and not self._bluetooth_enabled):
            if self._cached_real_bt:
                for d in self._cached_real_bt:
                    d["connected"] = False
                return self._cached_real_bt
            if IS_WINDOWS:
                return []
            for d in self._bluetooth_devices:
                d["connected"] = False
            return self._bluetooth_devices

        real_bt = self._cached_real_bt
        if real_bt:
            return real_bt

        return [] if IS_WINDOWS else self._bluetooth_devices

    # ── État complet ──────────────────────────────────────────────────────────

    async def get_full_state(self, devices: bool = False) -> dict:
        import time
        # Listes des appareils (deux PowerShell, plusieurs secondes de processeur) : seulement quand une page les affiche
        # (`devices`), au plus toutes les 30 s, en arrière-plan.
        if devices and time.time() - self._last_pnp_fetch_time > 30.0:
            self._last_pnp_fetch_time = time.time()
            spawn(asyncio.to_thread(self._refresh_pnp_devices_sync), name="audio-pnp-refresh")

        if PYCAW_AVAILABLE:
            loop = asyncio.get_running_loop()
            state = await loop.run_in_executor(None, self._read_windows_state_sync)
        elif IS_WINDOWS:
            # Sous Windows la simulation est interdite (convention : simulation = autre OS) : état explicite.
            state = {"type": "audio.state", "source": "unavailable", "unavailable": True, "error": _PYCAW_MISSING_MSG, "applications": []}
        else:
            state = {
                "type": "audio.state",
                "master_volume": self._sim_volume,
                "muted": self._sim_muted,
                "applications": self._sim_apps.copy(),
                "source": "simulation",
            }

        state["output_devices"] = self._get_output_devices_list()
        state["input_devices"] = self._get_input_devices_list()

        # Utilise l'état réel du radio Bluetooth Windows si disponible (_cached_real_bt_radio_status is not None),
        # sinon retombe sur self._bluetooth_enabled qui ne sert plus que de repli pour la simulation (non-Windows).
        bt_enabled = self._cached_real_bt_radio_status if self._cached_real_bt_radio_status is not None else self._bluetooth_enabled

        if IS_WINDOWS and not WINSDK_RADIO_AVAILABLE:
            # Sans winsdk l'état du radio est inconnu : ni « activé » ni « désactivé » inventé.
            state["bluetooth"] = {"enabled": False, "unavailable": True, "devices": self._get_bluetooth_devices_list(),
                                  "reason": "Module winsdk non installé : état du Bluetooth inconnu"}
        else:
            state["bluetooth"] = {
                "enabled": bt_enabled,
                "devices": self._get_bluetooth_devices_list()
            }
        return state

    def _read_windows_state_sync(self) -> dict:
        """Lecture synchrone de l'état audio — appelée depuis un thread executor.
        CoInitialize est requis car les threads executor n'ont pas de contexte COM.
        """
        CoInitialize()
        try:
            master_vol, is_muted = self._with_volume_controller(
                lambda vc: (vc.GetMasterVolumeLevelScalar(), bool(vc.GetMute()))
            )

            sessions = self._sessions()
            apps = []
            seen_names = set()
            excluded_names = {"system", "system audio", "windows audio", "audiodg", "idle", "host", "volume principal"}

            for session in sessions:
                try:
                    if session.Process and session.Process.name():
                        pname_raw = session.Process.name().replace(".exe", "")
                        pname = pname_raw.capitalize()
                        pname_lower = pname_raw.lower()

                        if pname_lower in excluded_names:
                            continue

                        # Déduplication : 1 seule entrée par nom d'application
                        if pname_lower in seen_names:
                            continue
                        seen_names.add(pname_lower)

                        vol = session.SimpleAudioVolume
                        try:
                            icon_url = icon_url_for_exe(session.Process.exe())
                        except Exception:
                            icon_url = None
                        apps.append({
                            "name": pname,
                            "pid": session.Process.pid,
                            "icon_url": icon_url,
                            "volume": round(vol.GetMasterVolume(), 2),
                            "muted": bool(vol.GetMute()),
                            "channel": _channel_of(pname_raw),
                        })
                except Exception:
                    continue

            return {
                "type": "audio.state",
                "master_volume": round(master_vol, 2),
                "muted": is_muted,
                "applications": apps,
                "source": "windows",
            }

        except Exception as e:
            logger.error(f"Erreur lecture audio Windows : {e}")
            return {"type": "audio.state", "error": str(e), "source": "windows"}
        finally:
            CoUninitialize()

    # ── Commandes audio ───────────────────────────────────────────────────────

    async def handle_command(self, data: dict) -> dict:
        command = data.get("command", "")

        if IS_WINDOWS and not PYCAW_AVAILABLE and command.startswith(("audio.volume", "audio.mute", "audio.app")):
            return {"type": "error", "message": _PYCAW_MISSING_MSG}

        if PYCAW_AVAILABLE:
            loop = asyncio.get_running_loop()
            try:
                return await loop.run_in_executor(
                    None, self._run_windows_audio_command_sync, command, data
                )
            except Exception as e:
                logger.error(f"Erreur commande audio Windows : {e}")
                return {"type": "error", "message": str(e)}

        return await self._simulate_audio_command(command, data)

    def _run_windows_audio_command_sync(self, command: str, data: dict) -> dict:
        """Exécution synchrone des commandes pycaw — dans un thread executor.
        CoInitialize est requis car les threads executor n'ont pas de contexte COM.
        """
        CoInitialize()
        try:
            if command == "audio.volume.set":
                value = max(0.0, min(1.0, float(data.get("value", 0.5))))
                self._with_volume_controller(lambda vc: vc.SetMasterVolumeLevelScalar(value, None))
                return {"type": "audio.volume.updated", "value": value}

            elif command == "audio.mute.toggle":
                current_mute = self._with_volume_controller(lambda vc: vc.GetMute())
                self._with_volume_controller(lambda vc: vc.SetMute(not current_mute, None))
                return {"type": "audio.mute.updated", "muted": not current_mute}

            elif command == "audio.app.volume.set":
                pid = data.get("pid")
                app_name = data.get("name") or data.get("app") or data.get("appName")
                value = max(0.0, min(1.0, float(data.get("value", 0.5))))

                if app_name and str(app_name).lower() in ("master", "volume principal"):
                    try:
                        self._with_volume_controller(lambda vc: vc.SetMasterVolumeLevelScalar(value, None))
                        return {"type": "audio.volume.updated", "value": value}
                    except Exception as e:
                        return {"type": "error", "message": str(e)}

                targets = _targets_for(app_name)
                sessions = self._sessions()
                updated = False
                for session in sessions:
                    try:
                        if session.Process:
                            spid = session.Process.pid
                            pname = session.Process.name().replace(".exe", "") if session.Process.name() else ""

                            pid_match = (pid is not None and str(spid) == str(pid))
                            name_match = bool(targets) and _session_matches(pname, targets)

                            if pid_match or name_match:
                                session.SimpleAudioVolume.SetMasterVolume(value, None)
                                updated = True  # noqa: F841 — audit MNT-07 : valeur jamais lue, réponse inchangée (hors périmètre du lot J)
                    except Exception:
                        continue
                return {"type": "audio.app.volume.updated", "pid": pid, "name": app_name, "value": value}

            elif command in ("audio.app.mute.toggle", "audio.app.mute.set", "audio.mute.set"):
                pid = data.get("pid")
                app_name = data.get("name") or data.get("app") or data.get("appKey") or data.get("appName")
                requested_muted = data.get("muted")

                if (not pid and not app_name) or (app_name and str(app_name).lower() in ("master", "volume principal", "général", "general")):
                    if requested_muted is not None:
                        new_mute = bool(requested_muted)
                    else:
                        new_mute = not bool(self._with_volume_controller(lambda vc: vc.GetMute()))
                    self._with_volume_controller(lambda vc: vc.SetMute(new_mute, None))
                    return {"type": "audio.mute.updated", "muted": new_mute}

                targets = _targets_for(app_name)

                sessions = self._sessions()
                final_muted = None
                for session in sessions:
                    try:
                        if session.Process:
                            spid = session.Process.pid
                            pname = session.Process.name().replace(".exe", "").lower().strip() if session.Process.name() else ""

                            pid_match = (pid is not None and str(spid) == str(pid))
                            name_match = bool(targets) and _session_matches(pname, targets)

                            if pid_match or name_match:
                                vol = session.SimpleAudioVolume
                                if requested_muted is not None:
                                    new_mute = bool(requested_muted)
                                else:
                                    new_mute = not bool(vol.GetMute())
                                vol.SetMute(new_mute, None)
                                final_muted = new_mute
                    except Exception:
                        continue
                if final_muted is None and requested_muted is not None:
                    final_muted = bool(requested_muted)
                return {"type": "audio.app.mute.updated", "pid": pid, "appKey": app_name, "muted": bool(final_muted)}

            elif command == "audio.device.set_default":
                dev_id = data.get("device_id", "")
                direction = data.get("direction", "output")
                self._set_active_device(dev_id, direction)
                logger.info(f"Périphérique audio par défaut défini ({direction}) : {dev_id}")
                return {"type": "audio.device.updated", "device_id": dev_id, "direction": direction}

            elif command == "bluetooth.toggle":
                # 1. Détermine l'état cible souhaité
                req_enabled = data.get("enabled")
                current_enabled = self._cached_real_bt_radio_status if self._cached_real_bt_radio_status is not None else self._bluetooth_enabled
                target_enabled = bool(req_enabled) if req_enabled is not None else not current_enabled

                # 2. Bascule le radio via l'API WinRT Radio (aucun droit admin requis)
                real_status, access_denied = _set_windows_bluetooth_radio_state(target_enabled)

                if real_status is not None:
                    self._cached_real_bt_radio_status = real_status
                    final_enabled = real_status
                else:
                    logger.warning("Impossible de modifier l'état du Bluetooth : adaptateur radio introuvable (winsdk)")
                    self._bluetooth_enabled = target_enabled
                    final_enabled = target_enabled
                    access_denied = True

                if not final_enabled:
                    if self._cached_real_bt:
                        for d in self._cached_real_bt:
                            d["connected"] = False
                    for d in self._bluetooth_devices:
                        d["connected"] = False

                logger.info(f"Bluetooth state: {'activé' if final_enabled else 'désactivé'}")
                if access_denied and final_enabled != target_enabled:
                    return {
                        "type": "error",
                        "message": "Impossible de modifier l'état du Bluetooth : accès refusé ou adaptateur introuvable.",
                        "enabled": final_enabled
                    }
                return {"type": "bluetooth.updated", "enabled": final_enabled}

            elif command in ("bluetooth.connect", "bluetooth.disconnect"):
                dev_id = data.get("device_id", "")
                target_state = (command == "bluetooth.connect")
                ok, err = self._set_bluetooth_connected(dev_id, target_state)
                logger.info(f"Appareil Bluetooth {dev_id} {'connecté' if target_state else 'déconnecté'} : {'ok' if ok else 'échec — ' + err}")
                if not ok:
                    return {
                        "type": "error",
                        "message": "Impossible de modifier la connexion Bluetooth : exécutez scripts/setup_admin_task.bat une fois (droits admin requis).",
                        "device_id": dev_id
                    }
                return {"type": "bluetooth.updated", "device_id": dev_id, "connected": target_state}

            elif command == "bluetooth.scan":
                logger.info("Recherche d'appareils Bluetooth lancée")
                self._refresh_pnp_devices_sync()
                return {"type": "bluetooth.scan.completed"}

            else:
                return {"type": "error", "message": f"Commande audio inconnue : {command}"}

        except Exception as e:
            logger.error(f"Erreur pycaw sync : {e}")
            return {"type": "error", "message": str(e)}
        finally:
            CoUninitialize()

    async def _simulate_audio_command(self, command: str, data: dict) -> dict:
        if command == "audio.volume.set":
            value = max(0.0, min(1.0, float(data.get("value", 0.5))))
            self._sim_volume = value
            return {"type": "audio.volume.updated", "value": value}

        elif command == "audio.mute.toggle":
            self._sim_muted = not self._sim_muted
            return {"type": "audio.mute.updated", "muted": self._sim_muted}

        elif command == "audio.app.volume.set":
            pid = data.get("pid")
            app_name = data.get("name") or data.get("app") or data.get("appName")
            value = max(0.0, min(1.0, float(data.get("value", 0.5))))
            if app_name and str(app_name).lower() in ("master", "volume principal"):
                self._sim_volume = value
                return {"type": "audio.volume.updated", "value": value}
            for app in self._sim_apps:
                spid = app.get("pid")
                sname = app.get("name", "")
                if (pid is not None and str(spid) == str(pid)) or (app_name and str(sname).lower() in str(app_name).lower()):
                    app["volume"] = value
            return {"type": "audio.app.volume.updated", "pid": pid, "name": app_name, "value": value}

        elif command in ("audio.app.mute.toggle", "audio.app.mute.set", "audio.mute.set"):
            pid = data.get("pid")
            app_name = data.get("name") or data.get("app") or data.get("appKey") or data.get("appName")
            requested_muted = data.get("muted")

            if (not pid and not app_name) or (app_name and str(app_name).lower() in ("master", "volume principal", "général", "general")):
                if requested_muted is not None:
                    self._sim_muted = bool(requested_muted)
                else:
                    self._sim_muted = not self._sim_muted
                return {"type": "audio.mute.updated", "muted": self._sim_muted}

            new_mute = bool(requested_muted) if requested_muted is not None else True
            for app in self._sim_apps:
                spid = app.get("pid")
                sname = app.get("name", "")
                if (pid is not None and str(spid) == str(pid)) or (app_name and str(sname).lower() in str(app_name).lower()):
                    if requested_muted is not None:
                        app["muted"] = bool(requested_muted)
                    else:
                        app["muted"] = not app.get("muted", False)
                    new_mute = app["muted"]
            return {"type": "audio.app.mute.updated", "pid": pid, "appKey": app_name, "muted": new_mute}

        elif command == "audio.device.set_default":
            dev_id = data.get("device_id", "")
            direction = data.get("direction", "output")
            self._set_active_device(dev_id, direction)
            return {"type": "audio.device.updated", "device_id": dev_id, "direction": direction}

        elif command == "bluetooth.toggle":
            req_enabled = data.get("enabled")
            if req_enabled is not None:
                self._bluetooth_enabled = bool(req_enabled)
            else:
                self._bluetooth_enabled = not self._bluetooth_enabled
            if not self._bluetooth_enabled:
                if self._cached_real_bt:
                    for d in self._cached_real_bt:
                        d["connected"] = False
                for d in self._bluetooth_devices:
                    d["connected"] = False
            return {"type": "bluetooth.updated", "enabled": self._bluetooth_enabled}

        elif command in ("bluetooth.connect", "bluetooth.disconnect"):
            dev_id = data.get("device_id", "")
            target_state = (command == "bluetooth.connect")
            self._set_bluetooth_connected(dev_id, target_state)
            return {"type": "bluetooth.updated", "device_id": dev_id, "connected": target_state}

        elif command == "bluetooth.scan":
            self._refresh_pnp_devices_sync()
            return {"type": "bluetooth.scan.completed"}

        return {"type": "error", "message": f"Commande audio inconnue : {command}"}


# Instance unique partagée dans toute l'application
windows_audio_service = WindowsAudioService()
