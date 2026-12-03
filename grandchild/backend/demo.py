"""Made-up but realistic data, matching the agreed designs. Nothing here touches the computer."""

from __future__ import annotations

import time

GB = 1_000_000_000
DAY = 86_400


class DemoBackend:
    name = "demo"

    def __init__(self, now: float | None = None):
        self.now = now or time.time()
        self.closed: set[str] = set()
        self.startup_enabled = {
            "av": True, "onedrive": True, "teams": True, "spotify": True, "hpsa": True, "steam": True,
        }
        self.recycle_bin_emptied = False
        self.temp_cleared = False
        self.scheduled_restart_at: float | None = None
        self.saver_threshold = 20
        self.brightness = 100
        self.text_scale = 100
        self.pointer_size = "standard"
        self.tips_enabled = True
        self.dark = False

    # ----- facts -----
    def device(self) -> dict:
        return {
            "manufacturer": "HP",
            "model": "Pavilion 15-eh1000",
            "kind": "laptop",
            "windows": "Windows 11 Home",
            "serial": "5CD1234XYZ",
        }

    _APPS = [
        ("chrome", "chrome.exe", 2.6, 23, True, False),
        ("teams", "ms-teams.exe", 0.9, 4, True, False),
        ("photos", "Microsoft.Photos.exe", 0.6, 1, True, False),
        ("spotify", "Spotify.exe", 0.4, 5, True, False),
        ("winword", "WINWORD.EXE", 0.3, 1, True, False),
    ]

    def memory(self) -> dict:
        apps = []
        used = 2.2 * GB  # Windows itself
        for key, exe, gb, procs, window, system in self._APPS:
            if key in self.closed:
                continue
            used += gb * GB
            apps.append({
                "key": key, "exe_name": exe, "bytes": gb * GB, "processes": procs,
                "has_window": window, "system": system,
            })
        apps.append({"key": "windows", "exe_name": "Windows", "bytes": 2.2 * GB, "processes": 120,
                     "has_window": False, "system": True})
        return {"total": 8 * GB, "used": used, "apps": apps}

    def cpu(self) -> dict:
        history = [20, 25, 22, 30, 64, 54, 35, 25, 28, 21, 25, 31, 24, 27, 40, 30, 23, 26, 25, 20, 22]
        return {
            "percent": 22,
            "history": history,
            "top": [
                {"name": "chrome.exe", "percent": 9},
                {"name": "Windows", "percent": 6},
                {"name": "ms-teams.exe", "percent": 4},
                {"name": "MsMpEng.exe", "percent": 2},
            ],
        }

    def storage(self) -> dict:
        bin_bytes = 0 if self.recycle_bin_emptied else 6.1 * GB
        temp_bytes = 0 if self.temp_cleared else 9.4 * GB
        cats = [
            {"id": "system", "label": "Windows and programs", "bytes": 122 * GB},
            {"id": "pictures", "label": "Photos and videos", "bytes": 46 * GB},
            {"id": "downloads", "label": "Downloads", "bytes": 22 * GB},
            {"id": "documents", "label": "Documents and other", "bytes": 25.5 * GB},
            {"id": "temp", "label": "Temporary files", "bytes": temp_bytes},
            {"id": "recycle", "label": "Recycle Bin", "bytes": bin_bytes},
        ]
        used = sum(c["bytes"] for c in cats)
        return {
            "total": 256 * GB,
            "free": 256 * GB - used,
            "categories": cats,
            "recycle_bin": {"bytes": bin_bytes, "count": 0 if self.recycle_bin_emptied else 214},
            "temp": {"bytes": temp_bytes},
            "downloads": {"bytes": 22 * GB},
        }

    _STARTUP = [
        ("av", "Avast", 8),
        ("onedrive", "OneDrive", 6),
        ("teams", "ms-teams", 18),
        ("spotify", "Spotify", 9),
        ("hpsa", "HP Support Assistant", 12),
        ("steam", "Steam", 14),
    ]

    def startup(self) -> dict:
        items = []
        boot = 33
        for sid, raw, secs in self._STARTUP:
            on = self.startup_enabled[sid]
            if on:
                boot += secs
            items.append({"id": sid, "name": raw, "enabled": on, "can_change": True, "impact_seconds": secs})
        return {"boot_seconds": boot, "windows_seconds": 33, "items": items, "measured": False}

    def restart(self) -> dict:
        return {
            "boot_time": self.now - 23 * DAY - 3600 * 13,
            "updates": [
                {"title": "Security update for Windows", "needs_restart": True, "installed": False},
                {"title": "Monthly quality update", "needs_restart": True, "installed": False},
                {"title": "Virus protection updates", "needs_restart": False, "installed": True},
            ],
            "updates_checked_at": self.now - 3600 * 5,
            "reboot_pending": True,
            "scheduled_restart_at": self.scheduled_restart_at,
        }

    def battery(self) -> dict | None:
        return {
            "charge": 62, "plugged": False, "secs_left": 3 * 3600,
            "design_capacity": 41000, "full_capacity": 34440,
            "saver_threshold": self.saver_threshold, "brightness": self.brightness,
        }

    def ease(self) -> dict:
        return {"text_scale": self.text_scale, "pointer_size": self.pointer_size, "tips_enabled": self.tips_enabled}

    def system_dark(self) -> bool:
        return self.dark

    # ----- actions -----
    def close_app(self, key: str) -> dict:
        self.closed.add(key)
        return {"ok": True}

    def reopen_app(self, key: str) -> dict:
        self.closed.discard(key)
        return {"ok": True}

    def set_startup(self, item_id: str, enabled: bool) -> dict:
        if item_id not in self.startup_enabled:
            return {"ok": False, "message": "That program is no longer in the start-up list."}
        self.startup_enabled[item_id] = bool(enabled)
        return {"ok": True}

    def empty_recycle_bin(self) -> dict:
        freed = 0 if self.recycle_bin_emptied else 6.1 * GB
        self.recycle_bin_emptied = True
        return {"ok": True, "freed": freed}

    def clear_temp(self) -> dict:
        freed = 0 if self.temp_cleared else 9.4 * GB
        self.temp_cleared = True
        return {"ok": True, "freed": freed}

    def open_folder(self, which: str) -> dict:
        return {"ok": True}

    def schedule_restart(self, seconds: int) -> dict:
        self.scheduled_restart_at = time.time() + seconds
        return {"ok": True}

    def cancel_restart(self) -> dict:
        self.scheduled_restart_at = None
        return {"ok": True}

    def set_battery_saver(self, threshold: int) -> dict:
        self.saver_threshold = int(threshold)
        return {"ok": True}

    def set_brightness(self, percent: int) -> dict:
        self.brightness = int(percent)
        return {"ok": True}

    def set_text_scale(self, percent: int) -> dict:
        self.text_scale = int(percent)
        return {"ok": True}

    def set_pointer_size(self, size: str) -> dict:
        self.pointer_size = size
        return {"ok": True}

    def set_tips(self, enabled: bool) -> dict:
        self.tips_enabled = bool(enabled)
        return {"ok": True}

    def open_windows_setting(self, name: str) -> dict:
        return {"ok": True}

    def play_test_sound(self) -> dict:
        return {"ok": True}

    def set_reminder_task(self, enabled: bool) -> dict:
        return {"ok": True}
