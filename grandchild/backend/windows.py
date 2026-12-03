"""The real thing: reads facts from Windows and carries out fixes.

Every fix here is either undoable (start-up switches, settings) or only removes things
Windows itself treats as disposable (Recycle Bin, old temporary files). Grandchild never
deletes a person's own documents, photos or downloads.
"""

from __future__ import annotations

import os
import subprocess
import tempfile
import threading
import time
import winreg
import xml.etree.ElementTree as ET
from pathlib import Path

import psutil

from grandchild.backend import winutil as w
from grandchild.core import knowledge
from grandchild.core.windows_text import (
    appx_state_enabled,
    approved_is_enabled,
    approved_value,
    clean_serial,
    friendly_manufacturer,
    friendly_model,
    friendly_windows,
    parse_powercfg_dc_index,
)

HKCU = winreg.HKEY_CURRENT_USER
HKLM = winreg.HKEY_LOCAL_MACHINE
APPROVED = r"Software\Microsoft\Windows\CurrentVersion\Explorer\StartupApproved"
RUN = r"Software\Microsoft\Windows\CurrentVersion\Run"
RUN32 = r"Software\WOW6432Node\Microsoft\Windows\CurrentVersion\Run"
APPX = r"Software\Classes\Local Settings\Software\Microsoft\Windows\CurrentVersion\AppModel\SystemAppData"

# source id -> (root of the Run list, Run path, root of approval flags, approval path)
RUN_SOURCES = {
    "hkcu": (HKCU, RUN, HKCU, APPROVED + r"\Run"),
    "hklm": (HKLM, RUN, HKLM, APPROVED + r"\Run"),
    "hklm32": (HKLM, RUN32, HKLM, APPROVED + r"\Run32"),
}

TEMP_MIN_AGE_DAYS = 7
SETTINGS_PAGES = {
    "nightlight": "ms-settings:nightlight",
    "quiet": "ms-settings:quiethours",
    "sound": "ms-settings:sound",
    "display": "ms-settings:display",
    "windowsupdate": "ms-settings:windowsupdate",
    "recyclebin": "shell:RecycleBinFolder",
}
POINTER_SIZES = {"standard": (32, 1), "large": (64, 3), "xlarge": (96, 5)}
TIPS_VALUES = [
    (r"Software\Microsoft\Windows\CurrentVersion\ContentDeliveryManager", "SubscribedContent-338389Enabled"),
    (r"Software\Microsoft\Windows\CurrentVersion\ContentDeliveryManager", "SubscribedContent-310093Enabled"),
    (r"Software\Microsoft\Windows\CurrentVersion\ContentDeliveryManager", "SubscribedContent-338388Enabled"),
    (r"Software\Microsoft\Windows\CurrentVersion\ContentDeliveryManager", "SoftLandingEnabled"),
    (r"Software\Microsoft\Windows\CurrentVersion\ContentDeliveryManager", "SystemPaneSuggestionsEnabled"),
    (r"Software\Microsoft\Windows\CurrentVersion\UserProfileEngagement", "ScoobeSystemSettingEnabled"),
]


def _folder_size(path: str, min_age_days: float = 0, budget_s: float = 6.0) -> int:
    """Total size of files in a folder, stopping politely if it takes too long."""
    total = 0
    cutoff = time.time() - min_age_days * 86_400
    deadline = time.monotonic() + budget_s
    stack = [path]
    while stack and time.monotonic() < deadline:
        current = stack.pop()
        try:
            with os.scandir(current) as entries:
                for entry in entries:
                    try:
                        if entry.is_dir(follow_symlinks=False):
                            stack.append(entry.path)
                        elif entry.is_file(follow_symlinks=False):
                            st = entry.stat(follow_symlinks=False)
                            if st.st_mtime <= cutoff:
                                total += st.st_size
                    except OSError:
                        continue
        except OSError:
            continue
    return total


class WindowsBackend:
    name = "windows"

    def __init__(self):
        self._lock = threading.Lock()
        self._cpu_history: list[float] = []
        self._cpu_top: list[dict] = []
        self._procs: dict[int, psutil.Process] = {}
        self._updates: dict | None = None
        self._device: dict | None = None
        self._folder_sizes: dict | None = None
        self._battery_caps: tuple | None = None
        self._boot_seconds: float | None | bool = False  # False = not looked up yet
        self._exe_paths: dict[str, str] = {}
        self._start_background_work()

    # ----- background work, so the window opens instantly -----
    def _start_background_work(self) -> None:
        threading.Thread(target=self._cpu_sampler, daemon=True).start()
        threading.Thread(target=self._slow_lookups, daemon=True).start()

    def _cpu_sampler(self) -> None:
        psutil.cpu_percent(interval=None)
        cores = psutil.cpu_count() or 1
        tick = 0
        while True:
            time.sleep(2)
            value = psutil.cpu_percent(interval=None)
            with self._lock:
                self._cpu_history.append(value)
                self._cpu_history[:] = self._cpu_history[-30:]
            tick += 1
            if tick % 2 == 0:
                self._sample_top_processes(cores)

    def _sample_top_processes(self, cores: int) -> None:
        totals: dict[str, float] = {}
        seen = set()
        for proc in psutil.process_iter(["name"]):
            seen.add(proc.pid)
            tracked = self._procs.get(proc.pid)
            if tracked is None:
                self._procs[proc.pid] = proc
                try:
                    proc.cpu_percent(None)
                except psutil.Error:
                    pass
                continue
            try:
                pct = tracked.cpu_percent(None) / cores
            except psutil.Error:
                continue
            name = proc.info.get("name") or "?"
            if name.lower() in ("system idle process", "idle"):
                continue
            totals[name] = totals.get(name, 0.0) + pct
        for pid in list(self._procs):
            if pid not in seen:
                del self._procs[pid]
        top = sorted(totals.items(), key=lambda kv: kv[1], reverse=True)[:5]
        with self._lock:
            self._cpu_top = [{"name": n, "percent": round(p, 1)} for n, p in top if p >= 0.5]

    def _slow_lookups(self) -> None:
        for job in (self._lookup_device, self._lookup_folder_sizes, self._lookup_updates, self._lookup_boot_time):
            try:
                job()
            except Exception:
                pass

    # ----- device -----
    def _lookup_device(self) -> None:
        data = w.powershell_json(
            "$cs = Get-CimInstance Win32_ComputerSystem; $p = Get-CimInstance Win32_ComputerSystemProduct; "
            "$b = Get-CimInstance Win32_BIOS; $os = Get-CimInstance Win32_OperatingSystem; "
            "[pscustomobject]@{maker=$cs.Manufacturer; model=$cs.Model; version=$p.Version; "
            "pcType=$cs.PCSystemType; serial=$b.SerialNumber; caption=$os.Caption}",
            timeout=30,
        ) or {}
        has_battery = psutil.sensors_battery() is not None
        kind = "laptop" if data.get("pcType") == 2 or has_battery else "desktop"
        self._device = {
            "manufacturer": friendly_manufacturer(data.get("maker")),
            "model": friendly_model(data.get("maker"), data.get("model"), data.get("version")),
            "kind": kind,
            "windows": friendly_windows(data.get("caption")),
            "serial": clean_serial(data.get("serial")),
        }

    def device(self) -> dict:
        if self._device is None:
            self._lookup_device()
        return self._device

    # ----- memory -----
    def memory(self) -> dict:
        vm = psutil.virtual_memory()
        windows = w.visible_windows_by_pid()
        groups: dict[str, dict] = {}
        for proc in psutil.process_iter(["name", "memory_info", "exe"]):
            name = proc.info.get("name") or ""
            mem = proc.info.get("memory_info")
            if not name or mem is None:
                continue
            key = name.lower().removesuffix(".exe")
            group = groups.setdefault(key, {
                "key": key, "exe_name": name, "bytes": 0, "processes": 0, "has_window": False,
                "system": knowledge.is_system_process(name), "pids": [], "exe": None,
            })
            group["bytes"] += mem.rss
            group["processes"] += 1
            group["pids"].append(proc.pid)
            if proc.pid in windows:
                group["has_window"] = True
            if not group["exe"] and proc.info.get("exe"):
                group["exe"] = proc.info["exe"]
        apps = []
        for g in sorted(groups.values(), key=lambda g: g["bytes"], reverse=True):
            if g["system"] or g["bytes"] < 50_000_000:
                continue
            if g["exe"]:
                self._exe_paths[g["key"]] = g["exe"]
                g["description"] = w.file_description(g["exe"])
            apps.append({k: v for k, v in g.items() if k not in ("pids", "exe")})
            if len(apps) >= 8:
                break
        listed = sum(a["bytes"] for a in apps)
        used = vm.total - vm.available
        apps.append({"key": "windows", "exe_name": "Windows", "bytes": max(0, used - listed), "processes": 0,
                     "has_window": False, "system": True})
        return {"total": vm.total, "used": used, "apps": apps}

    def close_app(self, key: str) -> dict:
        windows = w.visible_windows_by_pid()
        asked = 0
        for proc in psutil.process_iter(["name", "exe"]):
            name = (proc.info.get("name") or "").lower().removesuffix(".exe")
            if name != key or knowledge.is_system_process(name):
                continue
            if proc.info.get("exe"):
                self._exe_paths[key] = proc.info["exe"]
            for hwnd in windows.get(proc.pid, []):
                asked += w.ask_window_to_close(hwnd)
        if not asked:
            return {"ok": False, "message": "This program has no open window to close. It may be running in the background."}
        return {"ok": True, "exe": self._exe_paths.get(key)}

    def reopen_app(self, key: str, exe: str | None = None) -> dict:
        path = exe or self._exe_paths.get(key)
        if not path or "WindowsApps" in path:
            return {"ok": False, "message": "Open it again from the Start menu."}
        try:
            subprocess.Popen([path], creationflags=w.CREATE_NO_WINDOW, close_fds=True)
            return {"ok": True}
        except OSError:
            return {"ok": False, "message": "Open it again from the Start menu."}

    # ----- processor -----
    def cpu(self) -> dict:
        with self._lock:
            history = list(self._cpu_history)
            top = list(self._cpu_top)
        if not history:
            history = [psutil.cpu_percent(interval=0.3)]
        return {"percent": history[-1], "history": history, "top": top}

    # ----- storage -----
    def _lookup_folder_sizes(self) -> None:
        temp = os.environ.get("TEMP") or tempfile.gettempdir()
        self._folder_sizes = {
            "downloads": _folder_size(w.user_shell_folder("{374DE290-123F-4565-9164-39C4925E467B}", "Downloads")),
            "pictures": _folder_size(w.user_shell_folder("My Pictures", "Pictures"))
            + _folder_size(w.user_shell_folder("My Video", "Videos")),
            "documents": _folder_size(w.user_shell_folder("Personal", "Documents")),
            "temp": _folder_size(temp, min_age_days=TEMP_MIN_AGE_DAYS),
        }

    def storage(self) -> dict:
        drive = os.environ.get("SystemDrive", "C:") + "\\"
        usage = psutil.disk_usage(drive)
        bin_bytes, bin_count = w.recycle_bin_info()
        sizes = self._folder_sizes or {}
        known = [
            {"id": "pictures", "label": "Photos and videos", "bytes": sizes.get("pictures", 0)},
            {"id": "downloads", "label": "Downloads", "bytes": sizes.get("downloads", 0)},
            {"id": "documents", "label": "Documents", "bytes": sizes.get("documents", 0)},
            {"id": "temp", "label": "Temporary files", "bytes": sizes.get("temp", 0)},
            {"id": "recycle", "label": "Recycle Bin", "bytes": bin_bytes},
        ]
        rest = max(0, usage.used - sum(c["bytes"] for c in known))
        categories = [{"id": "system", "label": "Windows, programs and other", "bytes": rest}] + known
        return {
            "total": usage.total,
            "free": usage.free,
            "categories": categories,
            "recycle_bin": {"bytes": bin_bytes, "count": bin_count},
            "temp": {"bytes": sizes.get("temp", 0)},
            "downloads": {"bytes": sizes.get("downloads", 0)},
            "still_measuring": self._folder_sizes is None,
        }

    def empty_recycle_bin(self) -> dict:
        before, _ = w.recycle_bin_info()
        ok = w.empty_recycle_bin()
        after, _ = w.recycle_bin_info()
        return {"ok": ok, "freed": max(0, before - after)}

    def clear_temp(self) -> dict:
        """Delete files in the user's temp folder that are over a week old. Files in use are skipped."""
        temp = os.environ.get("TEMP") or tempfile.gettempdir()
        cutoff = time.time() - TEMP_MIN_AGE_DAYS * 86_400
        freed = 0
        for root, dirs, files in os.walk(temp, topdown=False):
            for name in files:
                path = os.path.join(root, name)
                try:
                    st = os.stat(path, follow_symlinks=False)
                    if st.st_mtime <= cutoff:
                        os.remove(path)
                        freed += st.st_size
                except OSError:
                    continue
            if root != temp:
                try:
                    if not os.listdir(root) and os.stat(root).st_mtime <= cutoff:
                        os.rmdir(root)
                except OSError:
                    pass
        threading.Thread(target=self._lookup_folder_sizes, daemon=True).start()
        return {"ok": True, "freed": freed}

    def open_folder(self, which: str) -> dict:
        folders = {
            "downloads": w.user_shell_folder("{374DE290-123F-4565-9164-39C4925E467B}", "Downloads"),
            "recyclebin": "shell:RecycleBinFolder",
        }
        target = folders.get(which)
        if not target:
            return {"ok": False}
        os.startfile(target)
        return {"ok": True}

    # ----- start-up -----
    def startup(self) -> dict:
        admin = w.is_admin()
        items = []
        for source, (root, path, aroot, apath) in RUN_SOURCES.items():
            flags = {name: data for name, data, _ in w.reg_values(aroot, apath)}
            for name, command, _ in w.reg_values(root, path):
                if not name:
                    continue
                items.append({
                    "id": f"{source}|{name}", "name": name, "command": str(command),
                    "enabled": approved_is_enabled(flags.get(name)),
                    "can_change": source == "hkcu" or admin, "impact_seconds": None,
                })
        for source, folder, aroot in (
            ("folder", os.path.join(os.environ.get("APPDATA", ""), r"Microsoft\Windows\Start Menu\Programs\Startup"), HKCU),
            ("commonfolder", os.path.join(os.environ.get("ProgramData", ""), r"Microsoft\Windows\Start Menu\Programs\Startup"), HKLM),
        ):
            flags = {name: data for name, data, _ in w.reg_values(aroot, APPROVED + r"\StartupFolder")}
            try:
                entries = [e for e in os.listdir(folder) if e.lower() != "desktop.ini"]
            except OSError:
                entries = []
            for entry in entries:
                items.append({
                    "id": f"{source}|{entry}", "name": os.path.splitext(entry)[0], "command": entry,
                    "enabled": approved_is_enabled(flags.get(entry)),
                    "can_change": source == "folder" or admin, "impact_seconds": None,
                })
        for package in w.reg_subkeys(HKCU, APPX):
            for task in w.reg_subkeys(HKCU, APPX + "\\" + package):
                state = w.reg_read(HKCU, APPX + "\\" + package + "\\" + task, "State")
                if state is None:
                    continue
                items.append({
                    "id": f"appx|{package}\\{task}", "name": package.split("_")[0], "command": package,
                    "enabled": appx_state_enabled(state), "can_change": True, "impact_seconds": None,
                })
        if self._boot_seconds is False:
            self._lookup_boot_time()
        return {"boot_seconds": self._boot_seconds or None, "windows_seconds": None, "items": items,
                "measured": bool(self._boot_seconds)}

    def _lookup_boot_time(self) -> None:
        # Windows records how long each start-up took. Reading it usually needs administrator rights,
        # so this often returns nothing, and the app then shows the number of programs instead.
        out = w.powershell(
            "try { $e = Get-WinEvent -FilterHashtable @{LogName='Microsoft-Windows-Diagnostics-Performance/Operational'; Id=100} "
            "-MaxEvents 1 -ErrorAction Stop; ([xml]$e.ToXml()).Event.EventData.Data | "
            "Where-Object { $_.Name -eq 'BootTime' } | ForEach-Object { $_.'#text' } } catch { '' }",
            timeout=20,
        )
        try:
            self._boot_seconds = int(out.strip()) / 1000 if out.strip() else None
        except ValueError:
            self._boot_seconds = None

    def set_startup(self, item_id: str, enabled: bool) -> dict:
        source, _, name = item_id.partition("|")
        try:
            if source in RUN_SOURCES:
                _, _, aroot, apath = RUN_SOURCES[source]
                w.reg_write(aroot, apath, name, approved_value(enabled), winreg.REG_BINARY)
            elif source in ("folder", "commonfolder"):
                aroot = HKCU if source == "folder" else HKLM
                w.reg_write(aroot, APPROVED + r"\StartupFolder", name, approved_value(enabled), winreg.REG_BINARY)
            elif source == "appx":
                w.reg_write(HKCU, APPX + "\\" + name, "State", 2 if enabled else 1)
            else:
                return {"ok": False, "message": "That program is no longer in the start-up list."}
        except PermissionError:
            return {"ok": False, "message": "Windows needs administrator permission to change this one."}
        except OSError:
            return {"ok": False, "message": "Windows didn't allow that change. Please try again."}
        return {"ok": True}

    # ----- restart and updates -----
    def _lookup_updates(self) -> None:
        data = w.powershell_json(
            "$s = New-Object -ComObject Microsoft.Update.Session; "
            "$r = $s.CreateUpdateSearcher().Search('IsInstalled=0 and IsHidden=0'); "
            "@($r.Updates | ForEach-Object { [pscustomobject]@{title=$_.Title; downloaded=$_.IsDownloaded} })",
            timeout=180,
        )
        if isinstance(data, dict):
            data = [data]
        self._updates = {"list": data or [], "checked_at": time.time()}

    def _reboot_pending(self) -> bool:
        return w.reg_key_exists(HKLM, r"SOFTWARE\Microsoft\Windows\CurrentVersion\WindowsUpdate\Auto Update\RebootRequired") or \
            w.reg_key_exists(HKLM, r"SOFTWARE\Microsoft\Windows\CurrentVersion\Component Based Servicing\RebootPending")

    def restart(self) -> dict:
        pending = self._reboot_pending()
        updates = None
        if self._updates is not None:
            updates = [{"title": u.get("title", ""), "needs_restart": False, "installed": False,
                        "downloaded": bool(u.get("downloaded"))} for u in self._updates["list"]]
            if pending:
                updates.insert(0, {"title": "Updates already installed", "needs_restart": True, "installed": True})
        return {
            "boot_time": psutil.boot_time(),
            "updates": updates,
            "updates_checked_at": self._updates["checked_at"] if self._updates else None,
            "reboot_pending": pending,
            "scheduled_restart_at": None,
        }

    def schedule_restart(self, seconds: int) -> dict:
        result = w.run(["shutdown.exe", "/r", "/t", str(int(seconds)), "/c",
                        "Grandchild: restarting as you asked. Please save any open work."])
        return {"ok": result.returncode == 0}

    def cancel_restart(self) -> dict:
        w.run(["shutdown.exe", "/a"])
        return {"ok": True}

    # ----- battery -----
    def _lookup_battery_caps(self) -> tuple:
        out = Path(tempfile.gettempdir()) / "grandchild-battery.xml"
        try:
            w.run(["powercfg.exe", "/batteryreport", "/xml", "/output", str(out)], timeout=30)
            root = ET.parse(out).getroot()
            design = full = None
            for el in root.iter():
                tag = el.tag.split("}")[-1]
                if tag == "DesignCapacity" and design is None:
                    design = int(el.text)
                elif tag == "FullChargeCapacity" and full is None:
                    full = int(el.text)
            return (design, full)
        except Exception:
            return (None, None)
        finally:
            try:
                out.unlink()
            except OSError:
                pass

    def battery(self) -> dict | None:
        b = psutil.sensors_battery()
        if b is None:
            return None
        if self._battery_caps is None:
            self._battery_caps = self._lookup_battery_caps()
        design, full = self._battery_caps
        query = w.run(["powercfg.exe", "/query", "SCHEME_CURRENT", "SUB_ENERGYSAVER", "ESBATTTHRESHOLD"]).stdout
        brightness = w.powershell("(Get-CimInstance -Namespace root/WMI -ClassName WmiMonitorBrightness -ErrorAction SilentlyContinue | Select-Object -First 1).CurrentBrightness", timeout=15)
        secs = b.secsleft if isinstance(b.secsleft, int) and b.secsleft > 0 else None
        return {
            "charge": round(b.percent), "plugged": bool(b.power_plugged), "secs_left": secs,
            "design_capacity": design, "full_capacity": full,
            "saver_threshold": parse_powercfg_dc_index(query),
            "brightness": int(brightness) if brightness.strip().isdigit() else None,
        }

    def set_battery_saver(self, threshold: int) -> dict:
        r1 = w.run(["powercfg.exe", "/setdcvalueindex", "SCHEME_CURRENT", "SUB_ENERGYSAVER", "ESBATTTHRESHOLD", str(int(threshold))])
        w.run(["powercfg.exe", "/setactive", "SCHEME_CURRENT"])
        return {"ok": r1.returncode == 0}

    def set_brightness(self, percent: int) -> dict:
        w.powershell(
            "Get-CimInstance -Namespace root/WMI -ClassName WmiMonitorBrightnessMethods | "
            f"Invoke-CimMethod -MethodName WmiSetBrightness -Arguments @{{Timeout=0; Brightness={int(percent)}}}",
            timeout=15,
        )
        return {"ok": True}

    # ----- easier to use -----
    def ease(self) -> dict:
        scale = w.reg_read(HKCU, r"Software\Microsoft\Accessibility", "TextScaleFactor", 100)
        base = w.reg_read(HKCU, r"Control Panel\Cursors", "CursorBaseSize", 32)
        size = min(POINTER_SIZES, key=lambda k: abs(POINTER_SIZES[k][0] - int(base or 32)))
        tips = w.reg_read(HKCU, TIPS_VALUES[0][0], TIPS_VALUES[0][1], 1)
        return {"text_scale": int(scale or 100), "pointer_size": size, "tips_enabled": bool(tips)}

    def set_text_scale(self, percent: int) -> dict:
        percent = max(100, min(225, int(percent)))
        w.reg_write(HKCU, r"Software\Microsoft\Accessibility", "TextScaleFactor", percent)
        w.broadcast_setting_change("WindowMetrics")
        return {"ok": True}

    def set_pointer_size(self, size: str) -> dict:
        base, access = POINTER_SIZES.get(size, POINTER_SIZES["standard"])
        w.reg_write(HKCU, r"Control Panel\Cursors", "CursorBaseSize", base)
        w.reg_write(HKCU, r"Software\Microsoft\Accessibility", "CursorSize", access)
        w.reload_cursors()
        return {"ok": True}

    def set_tips(self, enabled: bool) -> dict:
        for path, name in TIPS_VALUES:
            w.reg_write(HKCU, path, name, 1 if enabled else 0)
        return {"ok": True}

    def open_windows_setting(self, name: str) -> dict:
        target = SETTINGS_PAGES.get(name)
        if not target:
            return {"ok": False}
        os.startfile(target)
        return {"ok": True}

    def play_test_sound(self) -> dict:
        import winsound

        winsound.PlaySound("SystemAsterisk", winsound.SND_ALIAS | winsound.SND_ASYNC)
        return {"ok": True}

    # ----- weekly check-up -----
    TASK_NAME = "Grandchild weekly check-up"

    def set_reminder_task(self, enabled: bool) -> dict:
        """Create or remove a Task Scheduler entry that runs `Grandchild --reminder` on Sunday mornings."""
        import sys

        if not getattr(sys, "frozen", False):
            return {"ok": False, "message": "The weekly check-up only works in the installed app."}
        if enabled:
            command = f'"{sys.executable}" --reminder'
            r = w.run(["schtasks.exe", "/Create", "/F", "/SC", "WEEKLY", "/D", "SUN", "/ST", "11:00",
                       "/TN", self.TASK_NAME, "/TR", command])
        else:
            r = w.run(["schtasks.exe", "/Delete", "/F", "/TN", self.TASK_NAME])
        return {"ok": r.returncode == 0}

    def system_dark(self) -> bool:
        value = w.reg_read(HKCU, r"Software\Microsoft\Windows\CurrentVersion\Themes\Personalize", "AppsUseLightTheme", 1)
        return value == 0
