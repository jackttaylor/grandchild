"""The bridge between the interface (web/app.js) and the computer.

Each public method returns plain data the page can show directly. All the wording
people read lives here and in core/status.py, so it can be reviewed and tested in one place.
"""

from __future__ import annotations

import datetime as dt
import time

from grandchild import __version__
from grandchild.core import knowledge, status
from grandchild.core.settings import Settings
from grandchild.core.status import format_duration, format_gb, plural
from grandchild.core.windows_text import friendly_update_title

PALETTE = ["#3B5BDB", "#7A5AF8", "#EE46BC", "#15B79E", "#F79009", "#F04438", "#0BA5EC", "#66C61C"]
DAY = 86_400
TEMP_WORTH_CLEARING = 200_000_000  # 200 MB


def _clock_text(when: dt.datetime) -> str:
    hour = when.hour % 12 or 12
    suffix = "AM" if when.hour < 12 else "PM"
    return f"{hour} {suffix}" if when.minute == 0 else f"{hour}:{when.minute:02d} {suffix}"


def _hours_minutes(hours: int, minutes: int) -> str:
    parts = []
    if hours:
        parts.append(plural(hours, "hour"))
    if minutes or not hours:
        parts.append(plural(minutes, "minute"))
    return " ".join(parts)


def _ok(result: dict | None, message: str | None = None) -> dict:
    result = dict(result or {})
    result.setdefault("ok", True)
    if message and result["ok"]:
        result.setdefault("message", message)
    return result


class Api:
    def __init__(self, backend, settings: Settings | None = None, clock=time.time):
        self._backend = backend
        self._settings = settings or Settings()
        self._clock = clock

    # ------------------------------------------------------------------ shell
    def get_shell(self) -> dict:
        theme = self._settings.get("theme")
        try:
            system_dark = bool(self._backend.system_dark())
        except Exception:
            system_dark = False
        dark = theme == "dark" or (theme == "system" and system_dark)
        return {
            "version": __version__,
            "demo": getattr(self._backend, "name", "") == "demo",
            "theme": theme,
            "dark": dark,
            "text_size": self._settings.get("text_size"),
            "device": self.get_device(),
            "has_battery": self._battery_raw() is not None,
        }

    def get_device(self) -> dict:
        try:
            d = self._backend.device() or {}
        except Exception:
            d = {}
        kind = d.get("kind") or "desktop"
        name = " ".join(x for x in (d.get("manufacturer"), d.get("model")) if x) or (
            "Your laptop" if kind == "laptop" else "Your computer")
        return {"kind": kind, "name": name, "windows": d.get("windows"), "serial": d.get("serial")}

    # --------------------------------------------------------------- overview
    def get_overview(self) -> dict:
        mem = self.get_memory()
        cpu = self.get_processor()
        sto = self.get_storage()
        sta = self.get_startup()
        res = self.get_restart()
        bat = self.get_battery()

        parts = [mem, cpu, sto, sta, res] + ([bat] if bat["present"] else [])
        score = status.overall_score([p["status"]["level"] for p in parts])
        problems = []
        if mem["status"]["level"] != status.GOOD:
            problems.append("memory is nearly full because several programs are open")
        if sto["status"]["level"] != status.GOOD:
            problems.append("storage space is running low")
        if sta["status"]["level"] != status.GOOD and sta["optional_on"]:
            problems.append(f"{plural(sta['optional_on'], 'optional program')} launch when Windows starts")
        if res["status"]["level"] != status.GOOD:
            problems.append(f"it hasn't been restarted in {res['days']} days" if res["days"] >= 2
                            else "Windows updates are waiting for a restart")
        if cpu["status"]["level"] != status.GOOD:
            problems.append("the processor is very busy")
        if bat["present"] and bat["status"]["level"] != status.GOOD:
            problems.append("the battery has worn down")

        return {
            "score": score,
            "status": status.overall_status(score),
            "headline": status.headline(score),
            "summary": status.summary(problems),
            "easy_fixes": self._easy_fix_plan(sta, sto),
            "memory": mem, "processor": cpu, "storage": sto, "startup": sta, "restart": res, "battery": bat,
            "checked_at": self._clock(),
        }

    def _easy_fix_plan(self, startup: dict, storage: dict) -> list[str]:
        plan = []
        optional = [i for i in startup["items"] if i["enabled"] and not i["keep"] and i["can_change"] and i["known"]]
        if optional:
            plan.append(f"Switch off {plural(len(optional), 'optional start-up program')}")
        if storage["temp_bytes"] >= TEMP_WORTH_CLEARING:
            plan.append(f"Clear {format_gb(storage['temp_bytes'])} of old temporary files")
        return plan

    def fix_easy_things(self) -> dict:
        startup = self.get_startup()
        switched = 0
        for item in startup["items"]:
            if item["enabled"] and not item["keep"] and item["can_change"] and item["known"]:
                if self._set_startup(item["id"], False).get("ok"):
                    switched += 1
        freed = 0
        if self.get_storage()["temp_bytes"] >= TEMP_WORTH_CLEARING:
            freed = self._backend.clear_temp().get("freed", 0)
        done = []
        if switched:
            done.append(f"switched off {plural(switched, 'start-up program')}")
        if freed:
            done.append(f"cleared {format_gb(freed)} of temporary files")
        if not done:
            return {"ok": True, "message": "Nothing needed fixing.", "can_undo": False}
        text = " and ".join(done)
        return {"ok": True, "message": "Done. " + text[0].upper() + text[1:] + ".", "can_undo": switched > 0}

    def undo_easy_fix(self) -> dict:
        return self.restore_startup()

    # ----------------------------------------------------------------- memory
    def get_memory(self) -> dict:
        raw = self._backend.memory()
        total, used = raw["total"], raw["used"]
        pct = round(used / total * 100) if total else 0
        apps = []
        colour = 0
        for app in raw["apps"]:
            system = app.get("system")
            name = "Windows and background tasks" if app["key"] == "windows" else knowledge.friendly_name(
                app["exe_name"], app.get("description"))
            note = ("Windows itself and small helpers it needs. These can't be closed."
                    if app["key"] == "windows" else knowledge.memory_note(app["exe_name"], app.get("processes", 1)))
            if not system and not app.get("has_window"):
                note = "Running in the background without a window."
            apps.append({
                "key": app["key"], "name": name, "note": note, "size": format_gb(app["bytes"]),
                "bytes": app["bytes"], "percent_of_total": app["bytes"] / total * 100 if total else 0,
                "can_close": bool(app.get("has_window")) and not system,
                "system": bool(system),
                "colour": "#98A2B3" if system else PALETTE[colour % len(PALETTE)],
                "initial": name[:1].upper(),
            })
            if not system:
                colour += 1
        closed = self._settings.get("closed_apps") or {}
        for key, info in closed.items():
            if not any(a["key"] == key for a in apps):
                apps.append({"key": key, "name": info.get("name", key), "note": "Closed by Grandchild.",
                             "size": "Closed", "bytes": 0, "percent_of_total": 0, "can_close": False,
                             "system": False, "closed": True, "colour": "#D0D5DD",
                             "initial": info.get("name", key)[:1].upper()})
        return {
            "percent": pct, "total": format_gb(total), "used": format_gb(used),
            "status": status.memory_status(pct), "apps": apps,
            "top_name": next((a["name"] for a in apps if not a["system"] and not a.get("closed")), None),
        }

    def close_app(self, key: str) -> dict:
        name = next((a["name"] for a in self.get_memory()["apps"] if a["key"] == key), key)
        result = self._backend.close_app(key)
        if result.get("ok"):
            closed = dict(self._settings.get("closed_apps") or {})
            closed[key] = {"name": name, "exe": result.get("exe")}
            self._settings.set("closed_apps", closed)
            return _ok(result, f"Asked {name} to close. If it has unsaved work, it will check with you first.")
        return _ok(result)

    def reopen_app(self, key: str) -> dict:
        closed = dict(self._settings.get("closed_apps") or {})
        info = closed.pop(key, {})
        result = self._backend.reopen_app(key, info.get("exe")) if info.get("exe") else self._backend.reopen_app(key)
        self._settings.set("closed_apps", closed)
        return _ok(result)

    # -------------------------------------------------------------- processor
    def get_processor(self) -> dict:
        raw = self._backend.cpu()
        pct = round(raw["percent"])
        top = [{"name": "Windows" if t["name"] == "Windows" else knowledge.friendly_name(t["name"]),
                "percent": round(t["percent"]), "colour": PALETTE[i % len(PALETTE)]}
               for i, t in enumerate(raw.get("top", []))]
        peak = max(raw["history"]) if raw["history"] else pct
        note = ("Plenty of spare capacity. Nothing is overloading it." if pct < status.CPU_WARN
                else "It's working hard right now. If this lasts more than a few minutes, check the list below.")
        return {"percent": pct, "history": raw["history"], "peak": round(peak), "top": top,
                "status": status.cpu_status(pct), "note": note}

    # ---------------------------------------------------------------- storage
    def get_storage(self) -> dict:
        raw = self._backend.storage()
        total, free = raw["total"], raw["free"]
        free_pct = free / total * 100 if total else 100
        cats = []
        for c, colour in zip(raw["categories"], ["#3B5BDB", "#EE46BC", "#15B79E", "#7A5AF8", "#F79009", "#F04438"]):
            if c["bytes"] > 0:
                cats.append({"id": c["id"], "label": c["label"], "size": format_gb(c["bytes"]),
                             "bytes": c["bytes"], "colour": colour})
        bin_bytes = raw["recycle_bin"]["bytes"]
        temp_bytes = raw["temp"]["bytes"]
        return {
            "total": format_gb(total), "free": format_gb(free), "free_bytes": free, "total_bytes": total,
            "used_percent": round(100 - free_pct), "status": status.storage_status(free_pct),
            "categories": cats,
            "recycle_bin": {"size": format_gb(bin_bytes), "bytes": bin_bytes, "count": raw["recycle_bin"]["count"]},
            "temp_bytes": temp_bytes, "temp_size": format_gb(temp_bytes),
            "downloads_size": format_gb(raw["downloads"]["bytes"]),
            "clearable": format_gb(bin_bytes + temp_bytes),
            "clearable_bytes": bin_bytes + temp_bytes,
            "still_measuring": bool(raw.get("still_measuring")),
        }

    def empty_recycle_bin(self) -> dict:
        r = self._backend.empty_recycle_bin()
        return _ok(r, f"Recycle Bin emptied. {format_gb(r.get('freed', 0))} freed.")

    def clear_temp(self) -> dict:
        r = self._backend.clear_temp()
        return _ok(r, f"Cleared {format_gb(r.get('freed', 0))} of old temporary files.")

    def open_folder(self, which: str) -> dict:
        return _ok(self._backend.open_folder(which))

    # ---------------------------------------------------------------- startup
    def get_startup(self) -> dict:
        raw = self._backend.startup()
        items = []
        for item in raw["items"]:
            advice = knowledge.startup_advice(item["name"])
            items.append({
                "id": item["id"], "name": advice["name"], "note": advice["note"], "keep": advice["keep"],
                "known": advice["known"], "enabled": item["enabled"], "can_change": item["can_change"],
                "impact_seconds": item.get("impact_seconds"),
            })
        items.sort(key=lambda i: (not i["keep"], i["name"].lower()))
        on = [i for i in items if i["enabled"]]
        optional_on = sum(1 for i in on if not i["keep"])
        seconds = raw.get("boot_seconds")
        segments = []
        if raw.get("windows_seconds"):
            segments.append({"label": "Windows", "weight": raw["windows_seconds"], "colour": "#3B5BDB"})
        for i in on:
            segments.append({"label": i["name"], "weight": i["impact_seconds"] or 6,
                             "colour": "#6172F3" if i["keep"] else "#F79009", "keep": i["keep"]})
        if seconds:
            time_text = f"About {format_duration(seconds)} to start up"
        else:
            time_text = f"{plural(len(on), 'program')} start with Windows"
        return {
            "items": items, "enabled_count": len(on), "optional_on": optional_on,
            "seconds": seconds, "duration": format_duration(seconds) if seconds else None,
            "time_text": time_text, "measured": raw.get("measured", False),
            "segments": segments, "status": status.startup_status(seconds, optional_on),
            "can_restore": bool(self._startup_original()),
        }

    def _startup_original(self) -> dict:
        return dict(self._settings.get("startup_original") or {})

    def _set_startup(self, item_id: str, enabled: bool) -> dict:
        original = self._startup_original()
        if item_id not in original:
            current = next((i["enabled"] for i in self._backend.startup()["items"] if i["id"] == item_id), None)
            if current is not None:
                original[item_id] = current
                self._settings.set("startup_original", original)
        return self._backend.set_startup(item_id, enabled)

    def set_startup(self, item_id: str, enabled: bool) -> dict:
        return _ok(self._set_startup(item_id, bool(enabled)))

    def apply_startup_recommendations(self) -> dict:
        changed = 0
        for item in self.get_startup()["items"]:
            if item["enabled"] and not item["keep"] and item["known"] and item["can_change"]:
                if self._set_startup(item["id"], False).get("ok"):
                    changed += 1
        return _ok({}, f"Switched off {plural(changed, 'optional program')}." if changed else "Nothing to change.")

    def restore_startup(self) -> dict:
        original = self._startup_original()
        for item_id, enabled in original.items():
            self._backend.set_startup(item_id, enabled)
        self._settings.set("startup_original", {})
        return _ok({}, "Start-up programs are back to how they were.")

    # ---------------------------------------------------------------- restart
    def get_restart(self) -> dict:
        raw = self._backend.restart()
        now = self._clock()
        days = int((now - raw["boot_time"]) // DAY)
        updates = None
        waiting = 0
        if raw["updates"] is not None:
            updates = []
            for u in raw["updates"]:
                if u.get("installed") and not u.get("needs_restart"):
                    state, label = "good", "Installed"
                    note = "Up to date. These install by themselves."
                elif u.get("needs_restart"):
                    state, label = "warn", "Needs a restart"
                    note = "Downloaded and ready. It finishes installing when you restart."
                    waiting += 1
                else:
                    state, label = "warn", "Waiting"
                    note = "Windows will download and install this by itself." if not u.get("downloaded") else "Downloaded and ready to install."
                updates.append({"title": friendly_update_title(u["title"]), "state": state, "label": label, "note": note})
            if not updates:
                updates.append({"title": "Windows is up to date", "state": "good", "label": "Up to date",
                                "note": "There are no updates waiting."})
        if raw.get("reboot_pending") and not waiting:
            waiting = 1
        scheduled = self._settings.get("scheduled_restart")
        if scheduled:
            try:
                when = dt.datetime.fromisoformat(scheduled).timestamp()
                if when < raw["boot_time"] or when < now - 3600:
                    self._settings.set("scheduled_restart", None)
                    scheduled = None
            except ValueError:
                scheduled = None
        boot = dt.datetime.fromtimestamp(raw["boot_time"])
        checked = raw.get("updates_checked_at")
        return {
            "days": days,
            "since_text": status.days_text(days),
            "boot_time_ms": raw["boot_time"] * 1000,
            "boot_date": boot.strftime("%A %d %B").replace(" 0", " "),
            "now_ms": now * 1000,
            "updates": updates, "updates_waiting": waiting, "reboot_pending": bool(raw.get("reboot_pending")),
            "checked_text": ("Checked for updates at " + dt.datetime.fromtimestamp(checked).strftime("%H:%M").lstrip("0"))
            if checked else "Checking for updates…",
            "scheduled": scheduled,
            "scheduled_text": _clock_text(dt.datetime.fromisoformat(scheduled)) if scheduled else None,
            "status": status.restart_status(days, waiting),
            "reminder": self._settings.get("restart_reminder"),
        }

    def restart_now(self) -> dict:
        r = self._backend.schedule_restart(60)
        if r.get("ok"):
            when = dt.datetime.fromtimestamp(self._clock() + 60)
            self._settings.set("scheduled_restart", when.isoformat(timespec="minutes"))
        return _ok(r, "Restarting in one minute. Save any open work now, or press Cancel to stop it.")

    def restart_tonight(self) -> dict:
        now = dt.datetime.fromtimestamp(self._clock())
        target = now.replace(hour=3, minute=0, second=0, microsecond=0)
        if target <= now:
            target += dt.timedelta(days=1)
        r = self._backend.schedule_restart(int((target - now).total_seconds()))
        if r.get("ok"):
            self._settings.set("scheduled_restart", target.isoformat(timespec="minutes"))
        return _ok(r, "Restart scheduled for 3 AM. Leave the computer switched on and plugged in.")

    def cancel_restart(self) -> dict:
        r = self._backend.cancel_restart()
        self._settings.set("scheduled_restart", None)
        return _ok(r, "Restart cancelled.")

    # ---------------------------------------------------------------- battery
    def _battery_raw(self):
        try:
            return self._backend.battery()
        except Exception:
            return None

    def get_battery(self) -> dict:
        raw = self._battery_raw()
        if raw is None:
            return {"present": False, "status": {"level": status.GOOD, "label": "No battery"}}
        health = None
        if raw.get("design_capacity") and raw.get("full_capacity"):
            health = min(100, round(raw["full_capacity"] / raw["design_capacity"] * 100))
        secs = raw.get("secs_left")
        if raw.get("plugged"):
            time_text = "Plugged in and charging" if raw["charge"] < 100 else "Plugged in and fully charged"
        elif secs:
            hours, rem = divmod(secs, 3600)
            time_text = "About " + _hours_minutes(hours, rem // 60) + " remaining at current use"
        else:
            time_text = "On battery power"
        if health is None:
            health_note = "Windows didn't report the battery's original capacity, so we can't measure its health."
        elif health >= status.BATTERY_HEALTH_WARN:
            health_note = f"A full charge now holds {health}% of what it did when new. All batteries lose capacity gradually, and this is typical."
        else:
            health_note = f"A full charge now holds {health}% of what it did when new. If it runs out too quickly, a replacement battery would help."
        return {
            "present": True, "charge": raw["charge"], "plugged": raw.get("plugged"), "time_text": time_text,
            "health": health, "health_note": health_note, "status": status.battery_status(health),
            "saver_threshold": raw.get("saver_threshold"), "brightness": raw.get("brightness"),
        }

    def set_battery_saver(self, threshold: int = 30) -> dict:
        return _ok(self._backend.set_battery_saver(int(threshold)), f"Battery saver will switch on at {int(threshold)}%.")

    def set_brightness(self, percent: int = 70) -> dict:
        return _ok(self._backend.set_brightness(int(percent)), f"Screen brightness set to {int(percent)}%.")

    # ------------------------------------------------------------ easier to use
    def get_ease(self) -> dict:
        return self._backend.ease()

    def set_text_scale(self, percent: int) -> dict:
        return _ok(self._backend.set_text_scale(int(percent)),
                   "Text size changed. A few programs only pick this up after you sign out and back in.")

    def set_pointer_size(self, size: str) -> dict:
        return _ok(self._backend.set_pointer_size(size), "Mouse pointer size changed.")

    def set_tips(self, enabled: bool) -> dict:
        return _ok(self._backend.set_tips(bool(enabled)),
                   "Windows tips and suggestions switched " + ("on." if enabled else "off."))

    def open_windows_setting(self, name: str) -> dict:
        return _ok(self._backend.open_windows_setting(name))

    def play_test_sound(self) -> dict:
        return _ok(self._backend.play_test_sound())

    # --------------------------------------------------------------- settings
    def get_settings(self) -> dict:
        s = self._settings.all()
        return {k: s[k] for k in ("theme", "text_size", "weekly_checkup", "restart_reminder")}

    def set_setting(self, key: str, value) -> dict:
        if key not in ("theme", "text_size", "weekly_checkup", "restart_reminder"):
            return {"ok": False, "message": "Unknown setting."}
        self._settings.set(key, value)
        if key in ("weekly_checkup", "restart_reminder") and hasattr(self._backend, "set_reminder_task"):
            self._backend.set_reminder_task(bool(self._settings.get("weekly_checkup") or self._settings.get("restart_reminder")))
        return {"ok": True, "shell": self.get_shell() if key in ("theme", "text_size") else None}

    # ------------------------------------------------------- weekly reminder
    def reminder_check(self) -> str | None:
        """Used by the weekly scheduled task. Returns the page to open, or None if all is well."""
        if self._settings.get("restart_reminder") and self.get_restart()["days"] >= status.RESTART_WARN_DAYS:
            return "restart"
        if self._settings.get("weekly_checkup") and self.get_overview()["score"] < 85:
            return "overview"
        return None
