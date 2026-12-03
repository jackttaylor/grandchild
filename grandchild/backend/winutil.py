"""Small Windows helpers built on the standard library (ctypes, winreg, subprocess).

Imported only on Windows.
"""

from __future__ import annotations

import ctypes
import json
import os
import subprocess
import winreg
from ctypes import wintypes

CREATE_NO_WINDOW = 0x08000000

user32 = ctypes.WinDLL("user32", use_last_error=True)
shell32 = ctypes.WinDLL("shell32", use_last_error=True)


def run(args: list[str], timeout: float = 30) -> subprocess.CompletedProcess:
    return subprocess.run(
        args, capture_output=True, text=True, timeout=timeout,
        creationflags=CREATE_NO_WINDOW, errors="replace",
    )


def powershell(script: str, timeout: float = 60) -> str:
    result = run(
        ["powershell.exe", "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass", "-Command", script],
        timeout=timeout,
    )
    return result.stdout.strip()


def powershell_json(script: str, timeout: float = 60):
    out = powershell(script + " | ConvertTo-Json -Compress -Depth 4", timeout=timeout)
    if not out:
        return None
    try:
        return json.loads(out)
    except ValueError:
        return None


def is_admin() -> bool:
    try:
        return bool(shell32.IsUserAnAdmin())
    except Exception:
        return False


# ----- registry -----

def reg_read(root, path: str, name: str, default=None):
    try:
        with winreg.OpenKey(root, path) as key:
            return winreg.QueryValueEx(key, name)[0]
    except OSError:
        return default


def reg_write(root, path: str, name: str, value, kind=winreg.REG_DWORD) -> None:
    with winreg.CreateKeyEx(root, path, 0, winreg.KEY_SET_VALUE) as key:
        winreg.SetValueEx(key, name, 0, kind, value)


def reg_values(root, path: str) -> list[tuple[str, object, int]]:
    out = []
    try:
        with winreg.OpenKey(root, path) as key:
            i = 0
            while True:
                try:
                    out.append(winreg.EnumValue(key, i))
                except OSError:
                    break
                i += 1
    except OSError:
        pass
    return out


def reg_subkeys(root, path: str) -> list[str]:
    out = []
    try:
        with winreg.OpenKey(root, path) as key:
            i = 0
            while True:
                try:
                    out.append(winreg.EnumKey(key, i))
                except OSError:
                    break
                i += 1
    except OSError:
        pass
    return out


def reg_key_exists(root, path: str) -> bool:
    try:
        winreg.CloseKey(winreg.OpenKey(root, path))
        return True
    except OSError:
        return False


def user_shell_folder(name: str, fallback: str) -> str:
    value = reg_read(winreg.HKEY_CURRENT_USER,
                     r"Software\Microsoft\Windows\CurrentVersion\Explorer\User Shell Folders", name)
    if isinstance(value, str) and value:
        return os.path.expandvars(value)
    return os.path.join(os.path.expanduser("~"), fallback)


# ----- windows (as in on-screen windows) -----

WNDENUMPROC = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
user32.EnumWindows.argtypes = [WNDENUMPROC, wintypes.LPARAM]
user32.GetWindowThreadProcessId.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.DWORD)]
user32.IsWindowVisible.argtypes = [wintypes.HWND]
user32.GetWindowTextLengthW.argtypes = [wintypes.HWND]
user32.GetWindow.argtypes = [wintypes.HWND, ctypes.c_uint]
user32.GetWindow.restype = wintypes.HWND
user32.PostMessageW.argtypes = [wintypes.HWND, ctypes.c_uint, wintypes.WPARAM, wintypes.LPARAM]
GW_OWNER = 4
WM_CLOSE = 0x0010


def visible_windows_by_pid() -> dict[int, list[int]]:
    """Map process id -> its visible, titled, top-level windows (the ones you'd see on the taskbar)."""
    result: dict[int, list[int]] = {}

    def callback(hwnd, _):
        if user32.IsWindowVisible(hwnd) and user32.GetWindowTextLengthW(hwnd) > 0 and not user32.GetWindow(hwnd, GW_OWNER):
            pid = wintypes.DWORD()
            user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
            result.setdefault(pid.value, []).append(hwnd)
        return True

    user32.EnumWindows(WNDENUMPROC(callback), 0)
    return result


def ask_window_to_close(hwnd: int) -> bool:
    """The same as clicking a window's X: the program can still ask to save first."""
    return bool(user32.PostMessageW(hwnd, WM_CLOSE, 0, 0))


# ----- system settings -----

HWND_BROADCAST = 0xFFFF
WM_SETTINGCHANGE = 0x001A
SMTO_ABORTIFHUNG = 0x0002
SPI_SETCURSORS = 0x0057
SPIF_UPDATEINIFILE = 0x01
SPIF_SENDCHANGE = 0x02


user32.SendMessageTimeoutW.argtypes = [
    wintypes.HWND, ctypes.c_uint, wintypes.WPARAM, ctypes.c_wchar_p, ctypes.c_uint, ctypes.c_uint,
    ctypes.POINTER(ctypes.c_size_t),
]
user32.SystemParametersInfoW.argtypes = [ctypes.c_uint, ctypes.c_uint, ctypes.c_void_p, ctypes.c_uint]


def broadcast_setting_change(area: str | None = None) -> None:
    result = ctypes.c_size_t()
    user32.SendMessageTimeoutW(HWND_BROADCAST, WM_SETTINGCHANGE, 0, area, SMTO_ABORTIFHUNG, 2000, ctypes.byref(result))


def reload_cursors() -> None:
    user32.SystemParametersInfoW(SPI_SETCURSORS, 0, None, SPIF_UPDATEINIFILE | SPIF_SENDCHANGE)


# ----- Recycle Bin -----

class SHQUERYRBINFO(ctypes.Structure):
    _fields_ = [("cbSize", wintypes.DWORD), ("i64Size", ctypes.c_longlong), ("i64NumItems", ctypes.c_longlong)]


shell32.SHQueryRecycleBinW.argtypes = [ctypes.c_wchar_p, ctypes.POINTER(SHQUERYRBINFO)]
shell32.SHQueryRecycleBinW.restype = ctypes.c_long
shell32.SHEmptyRecycleBinW.argtypes = [wintypes.HWND, ctypes.c_wchar_p, wintypes.DWORD]
shell32.SHEmptyRecycleBinW.restype = ctypes.c_long


def recycle_bin_info() -> tuple[int, int]:
    info = SHQUERYRBINFO()
    info.cbSize = ctypes.sizeof(SHQUERYRBINFO)
    hr = shell32.SHQueryRecycleBinW(None, ctypes.byref(info))
    if hr != 0:
        return 0, 0
    return int(info.i64Size), int(info.i64NumItems)


SHERB_NOCONFIRMATION = 0x1
SHERB_NOPROGRESSUI = 0x2
SHERB_NOSOUND = 0x4
S_OK = 0
E_UNEXPECTED_EMPTY = -2147418113  # returned when the bin is already empty


def empty_recycle_bin() -> bool:
    hr = shell32.SHEmptyRecycleBinW(None, None, SHERB_NOCONFIRMATION | SHERB_NOPROGRESSUI | SHERB_NOSOUND)
    return hr in (S_OK, E_UNEXPECTED_EMPTY)


# ----- file descriptions ("Google Chrome" instead of chrome.exe) -----

def file_description(path: str) -> str | None:
    try:
        version = ctypes.WinDLL("version")
        size = version.GetFileVersionInfoSizeW(path, None)
        if not size:
            return None
        buf = ctypes.create_string_buffer(size)
        if not version.GetFileVersionInfoW(path, 0, size, buf):
            return None
        ptr = ctypes.c_void_p()
        length = wintypes.UINT()
        if not version.VerQueryValueW(buf, "\\VarFileInfo\\Translation", ctypes.byref(ptr), ctypes.byref(length)) or not length.value:
            return None
        lang, codepage = ctypes.cast(ptr, ctypes.POINTER(wintypes.WORD * 2)).contents
        sub = f"\\StringFileInfo\\{lang:04x}{codepage:04x}\\FileDescription"
        if not version.VerQueryValueW(buf, sub, ctypes.byref(ptr), ctypes.byref(length)) or not length.value:
            return None
        text = ctypes.wstring_at(ptr, length.value - 1).strip()
        return text or None
    except Exception:
        return None
