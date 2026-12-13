"""Lecture des boutons du volant (widgets de la Samsung, phase 4 ; docs/ipad/SPEC-widgets-samsung.md § 5.3).

Windows « Raw Input » : écoute passive de tous les volants et manettes, sans limite de nombre de boutons (les volants en ont
souvent plus de 32), même quand le jeu est au premier plan, et sans rien envoyer au périphérique. Les rapports sont décodés
par les fonctions HID de Windows. La classe Buttons (appuis / relâchements) ne dépend pas de Windows.
"""
import ctypes
import sys
from ctypes import wintypes
from dataclasses import dataclass
from typing import Iterator, Optional

BUTTON_PAGE = 9
GAME_USAGES = (4, 5, 8)            # page 1 : joystick, manette, contrôleur multi-axes


@dataclass(frozen=True)
class Device:
    handle: int
    vid: int
    pid: int
    usage: int
    name: str
    path: str

    @property
    def ident(self) -> str:
        return f"{self.vid:04X}:{self.pid:04X}"

    @property
    def label(self) -> str:
        return f"{self.name or 'Périphérique sans nom'} [{self.ident}]"


class Buttons:
    """Boutons enfoncés, par périphérique et par type de rapport (les boutons d'un volant peuvent être répartis sur plusieurs)."""

    def __init__(self) -> None:
        self._down: dict = {}

    def update(self, handle: int, report_id: int, pressed: Optional[set]) -> list:
        """[(numéro, appuyé)] depuis le rapport précédent du même type ; pressed = None : le rapport ne parle pas des boutons."""
        if pressed is None:
            return []
        before = self._down.get((handle, report_id), set())
        self._down[(handle, report_id)] = set(pressed)
        return [(b, True) for b in sorted(set(pressed) - before)] + [(b, False) for b in sorted(before - set(pressed))]


# ── Windows ──
if sys.platform == "win32":
    _user32 = ctypes.WinDLL("user32", use_last_error=True)
    _kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    _hid = ctypes.WinDLL("hid")

    _HID_TYPE, _WM_INPUT, _RID_INPUT, _INPUTSINK, _PM_REMOVE = 2, 0x00FF, 0x10000003, 0x100, 1
    _NAME, _INFO, _PREPARSED = 0x20000007, 0x2000000B, 0x20000005
    _OK, _INPUT_REPORT, _MESSAGE_ONLY = 0x00110000, 0, -3

    class _ListEntry(ctypes.Structure):
        _fields_ = [("hDevice", wintypes.HANDLE), ("dwType", wintypes.DWORD)]

    class _HidInfo(ctypes.Structure):
        _fields_ = [("vid", wintypes.DWORD), ("pid", wintypes.DWORD), ("version", wintypes.DWORD),
                    ("usagePage", wintypes.USHORT), ("usage", wintypes.USHORT)]

    class _InfoUnion(ctypes.Union):
        _fields_ = [("hid", _HidInfo), ("pad", ctypes.c_byte * 24)]

    class _DeviceInfo(ctypes.Structure):
        _fields_ = [("cbSize", wintypes.DWORD), ("dwType", wintypes.DWORD), ("u", _InfoUnion)]

    class _Registration(ctypes.Structure):
        _fields_ = [("usUsagePage", wintypes.USHORT), ("usUsage", wintypes.USHORT), ("dwFlags", wintypes.DWORD), ("hwndTarget", wintypes.HWND)]

    class _Header(ctypes.Structure):
        _fields_ = [("dwType", wintypes.DWORD), ("dwSize", wintypes.DWORD), ("hDevice", wintypes.HANDLE), ("wParam", wintypes.WPARAM)]

    class _Caps(ctypes.Structure):
        _fields_ = [("Usage", wintypes.USHORT), ("UsagePage", wintypes.USHORT), ("InputReportByteLength", wintypes.USHORT),
                    ("OutputReportByteLength", wintypes.USHORT), ("FeatureReportByteLength", wintypes.USHORT), ("Reserved", wintypes.USHORT * 17),
                    ("NumberLinkCollectionNodes", wintypes.USHORT), ("NumberInputButtonCaps", wintypes.USHORT), ("rest", wintypes.USHORT * 8)]

    class _ButtonCaps(ctypes.Structure):
        _fields_ = [("UsagePage", wintypes.USHORT), ("ReportID", ctypes.c_ubyte), ("IsAlias", ctypes.c_ubyte), ("BitField", wintypes.USHORT),
                    ("LinkCollection", wintypes.USHORT), ("LinkUsage", wintypes.USHORT), ("LinkUsagePage", wintypes.USHORT),
                    ("IsRange", ctypes.c_ubyte), ("IsStringRange", ctypes.c_ubyte), ("IsDesignatorRange", ctypes.c_ubyte), ("IsAbsolute", ctypes.c_ubyte),
                    ("ReportCount", wintypes.USHORT), ("Reserved2", wintypes.USHORT), ("Reserved", wintypes.ULONG * 9),
                    ("UsageMin", wintypes.USHORT), ("UsageMax", wintypes.USHORT), ("tail", wintypes.USHORT * 6)]

    _user32.GetRawInputDeviceList.argtypes = [ctypes.c_void_p, ctypes.POINTER(wintypes.UINT), wintypes.UINT]
    _user32.GetRawInputDeviceList.restype = wintypes.UINT
    _user32.GetRawInputDeviceInfoW.argtypes = [wintypes.HANDLE, wintypes.UINT, ctypes.c_void_p, ctypes.POINTER(wintypes.UINT)]
    _user32.GetRawInputDeviceInfoW.restype = wintypes.UINT
    _user32.GetRawInputData.argtypes = [wintypes.HANDLE, wintypes.UINT, ctypes.c_void_p, ctypes.POINTER(wintypes.UINT), wintypes.UINT]
    _user32.GetRawInputData.restype = wintypes.UINT
    _user32.RegisterRawInputDevices.argtypes = [ctypes.POINTER(_Registration), wintypes.UINT, wintypes.UINT]
    _user32.CreateWindowExW.restype = wintypes.HWND
    _user32.CreateWindowExW.argtypes = [wintypes.DWORD, wintypes.LPCWSTR, wintypes.LPCWSTR, wintypes.DWORD, ctypes.c_int, ctypes.c_int,
                                        ctypes.c_int, ctypes.c_int, wintypes.HWND, wintypes.HMENU, wintypes.HINSTANCE, ctypes.c_void_p]
    _user32.DestroyWindow.argtypes = [wintypes.HWND]
    _user32.PeekMessageW.argtypes = [ctypes.POINTER(wintypes.MSG), wintypes.HWND, wintypes.UINT, wintypes.UINT, wintypes.UINT]
    _user32.DispatchMessageW.argtypes = [ctypes.POINTER(wintypes.MSG)]
    _kernel32.CreateFileW.restype = wintypes.HANDLE
    _kernel32.CreateFileW.argtypes = [wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD, ctypes.c_void_p, wintypes.DWORD, wintypes.DWORD, wintypes.HANDLE]
    _kernel32.CloseHandle.argtypes = [wintypes.HANDLE]
    _hid.HidD_GetProductString.argtypes = [wintypes.HANDLE, ctypes.c_void_p, wintypes.ULONG]
    _hid.HidD_GetProductString.restype = ctypes.c_ubyte
    for _name, _args in (("HidP_GetCaps", [ctypes.c_void_p, ctypes.c_void_p]),
                         ("HidP_GetButtonCaps", [ctypes.c_int, ctypes.c_void_p, ctypes.POINTER(wintypes.USHORT), ctypes.c_void_p]),
                         ("HidP_MaxUsageListLength", [ctypes.c_int, wintypes.USHORT, ctypes.c_void_p]),
                         ("HidP_GetUsages", [ctypes.c_int, wintypes.USHORT, wintypes.USHORT, ctypes.c_void_p, ctypes.POINTER(wintypes.ULONG), ctypes.c_void_p, ctypes.c_void_p, wintypes.ULONG]),
                         ("HidP_SetUsages", [ctypes.c_int, wintypes.USHORT, wintypes.USHORT, ctypes.c_void_p, ctypes.POINTER(wintypes.ULONG), ctypes.c_void_p, ctypes.c_void_p, wintypes.ULONG]),
                         ("HidP_InitializeReportForID", [ctypes.c_int, ctypes.c_ubyte, ctypes.c_void_p, ctypes.c_void_p, wintypes.ULONG])):
        _function = getattr(_hid, _name)
        _function.argtypes = _args
        _function.restype = wintypes.ULONG

    def _product_name(path: str) -> str:
        handle = _kernel32.CreateFileW(path, 0, 3, None, 3, 0, None)        # ouverture sans lecture ni écriture : le nom seulement
        if not handle or handle == wintypes.HANDLE(-1).value:
            return ""
        try:
            buffer = ctypes.create_unicode_buffer(127)
            return buffer.value.strip() if _hid.HidD_GetProductString(handle, buffer, ctypes.sizeof(buffer)) else ""
        finally:
            _kernel32.CloseHandle(handle)

    class Reader:
        """usages : usages de la page 1 à écouter ; None = tous les périphériques HID (essais de décodage seulement)."""

        def __init__(self, usages: Optional[tuple] = GAME_USAGES) -> None:
            self.usages = usages
            self.only: Optional[str] = None     # « VID:PID » : seul ce périphérique est décodé
            self._window = None
            self._devices: dict = {}           # handle -> (Device, données préparées)
            self.reports: dict = {}            # handle -> nombre de rapports reçus (périphérique vu mais sans bouton ?)

        # ── Périphériques ──
        def _query(self, handle: int, command: int) -> Optional[ctypes.Array]:
            size = wintypes.UINT(0)
            _user32.GetRawInputDeviceInfoW(handle, command, None, ctypes.byref(size))
            if not size.value:
                return None
            buffer = ctypes.create_string_buffer(size.value * (2 if command == _NAME else 1))     # le nom se compte en caractères
            return buffer if _user32.GetRawInputDeviceInfoW(handle, command, buffer, ctypes.byref(size)) != 0xFFFFFFFF else None

        def _device(self, handle: int) -> Optional[Device]:
            if handle in self._devices:
                return self._devices[handle][0]
            info, size = _DeviceInfo(), wintypes.UINT(ctypes.sizeof(_DeviceInfo))
            info.cbSize = size.value
            if _user32.GetRawInputDeviceInfoW(handle, _INFO, ctypes.byref(info), ctypes.byref(size)) == 0xFFFFFFFF or info.dwType != _HID_TYPE:
                return None
            hid = info.u.hid
            if self.usages is not None and not (hid.usagePage == 1 and hid.usage in self.usages):
                return None
            preparsed, raw_name = self._query(handle, _PREPARSED), self._query(handle, _NAME)
            if preparsed is None:
                return None
            path = raw_name.raw.decode("utf-16-le", "replace").split("\0")[0] if raw_name is not None else ""
            device = Device(handle, hid.vid, hid.pid, hid.usage, _product_name(path), path)
            self._devices[handle] = (device, preparsed)
            return device

        def devices(self) -> list:
            count, size = wintypes.UINT(0), ctypes.sizeof(_ListEntry)
            _user32.GetRawInputDeviceList(None, ctypes.byref(count), size)
            entries = (_ListEntry * (count.value + 8))()
            count.value = len(entries)
            found = _user32.GetRawInputDeviceList(entries, ctypes.byref(count), size)
            if found == 0xFFFFFFFF:
                return []
            return [d for d in (self._device(e.hDevice) for e in entries[:found] if e.dwType == _HID_TYPE) if d is not None]

        # ── Décodage ──
        def decode(self, handle: int, report: bytes, page: int = BUTTON_PAGE) -> tuple:
            """(numéro de rapport, boutons enfoncés) ; None à la place des boutons si ce rapport n'en parle pas."""
            preparsed = self._devices[handle][1]
            report_id = report[0] if report else 0
            room = _hid.HidP_MaxUsageListLength(_INPUT_REPORT, page, preparsed)
            if not room:
                return report_id, None
            usages, length = (wintypes.USHORT * room)(), wintypes.ULONG(room)
            buffer = ctypes.create_string_buffer(report, len(report))
            status = _hid.HidP_GetUsages(_INPUT_REPORT, page, 0, usages, ctypes.byref(length), preparsed, buffer, len(report))
            return report_id, set(usages[:length.value]) if status == _OK else None

        def sample(self, device: Device) -> Optional[tuple]:
            """Pour les essais : (périphérique, page, rapport, boutons, rapport « appuyé », rapport « relâché ») fabriqués par
            Windows à partir de son descripteur ; None s'il n'a pas de bouton. Rien n'est envoyé au périphérique."""
            preparsed, caps = self._devices[device.handle][1], _Caps()
            if _hid.HidP_GetCaps(preparsed, ctypes.byref(caps)) != _OK or not caps.NumberInputButtonCaps:
                return None
            count = wintypes.USHORT(caps.NumberInputButtonCaps)
            buttons = (_ButtonCaps * count.value)()
            if _hid.HidP_GetButtonCaps(_INPUT_REPORT, buttons, ctypes.byref(count), preparsed) != _OK:
                return None
            for cap in buttons[:count.value]:
                wanted = [u for u in range(cap.UsageMin, (cap.UsageMax if cap.IsRange else cap.UsageMin) + 1) if u][:2]
                if not wanted:
                    continue
                idle = ctypes.create_string_buffer(caps.InputReportByteLength)
                if _hid.HidP_InitializeReportForID(_INPUT_REPORT, cap.ReportID, preparsed, idle, len(idle)) != _OK:
                    continue
                pressed = ctypes.create_string_buffer(idle.raw, len(idle))
                usages, length = (wintypes.USHORT * len(wanted))(*wanted), wintypes.ULONG(len(wanted))
                if _hid.HidP_SetUsages(_INPUT_REPORT, cap.UsagePage, 0, usages, ctypes.byref(length), preparsed, pressed, len(pressed)) != _OK:
                    continue
                return device, cap.UsagePage, cap.ReportID, tuple(wanted), pressed.raw, idle.raw
            return None

        # ── Écoute (open, poll et close sur le même fil) ──
        def open(self) -> None:
            self._window = _user32.CreateWindowExW(0, "STATIC", "cockpit-volant", 0, 0, 0, 0, 0, _MESSAGE_ONLY, None, None, None)
            if not self._window:
                raise OSError(ctypes.get_last_error(), "fenêtre d'écoute impossible")
            wanted = (_Registration * len(GAME_USAGES))(*[_Registration(1, u, _INPUTSINK, self._window) for u in GAME_USAGES])
            if not _user32.RegisterRawInputDevices(wanted, len(wanted), ctypes.sizeof(_Registration)):
                error = ctypes.get_last_error()
                self.close()
                raise OSError(error, "écoute des volants refusée par Windows")

        def close(self) -> None:
            if self._window:
                _user32.DestroyWindow(self._window)
                self._window = None

        def poll(self) -> Iterator[tuple]:
            """Rapports arrivés depuis le dernier appel : (périphérique, numéro de rapport, boutons ou None). Ne bloque pas."""
            message = wintypes.MSG()
            while self._window and _user32.PeekMessageW(ctypes.byref(message), self._window, 0, 0, _PM_REMOVE):
                if message.message == _WM_INPUT:
                    yield from self._read(message.lParam)
                _user32.DispatchMessageW(ctypes.byref(message))

        def _read(self, raw_input: int) -> Iterator[tuple]:
            size, header = wintypes.UINT(0), ctypes.sizeof(_Header)
            _user32.GetRawInputData(raw_input, _RID_INPUT, None, ctypes.byref(size), header)
            if size.value < header + 8:
                return
            buffer = ctypes.create_string_buffer(size.value)
            if _user32.GetRawInputData(raw_input, _RID_INPUT, buffer, ctypes.byref(size), header) == 0xFFFFFFFF:
                return
            head = _Header.from_buffer(buffer)
            device = self._device(head.hDevice) if head.dwType == _HID_TYPE and head.hDevice else None
            if device is None or (self.only is not None and device.ident != self.only):
                return
            length = int.from_bytes(buffer.raw[header:header + 4], "little")
            count = int.from_bytes(buffer.raw[header + 4:header + 8], "little")
            for i in range(count):
                start = header + 8 + i * length
                report = buffer.raw[start:start + length]
                if len(report) == length and length:
                    self.reports[device.handle] = self.reports.get(device.handle, 0) + 1
                    yield (device, *self.decode(device.handle, report))
