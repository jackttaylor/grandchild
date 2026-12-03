"""The API with demo data: what people see, and what each button does."""

import json

from tests.conftest import NOW


def test_overview_summarises_problems(api):
    o = api.get_overview()
    assert 0 <= o["score"] <= 100
    assert o["status"]["level"] == "warn"
    assert "memory is nearly full" in o["summary"].lower()
    assert "23 days" in o["summary"]
    assert o["easy_fixes"] == ["Switch off 4 optional start-up programs", "Clear 9.4 GB of old temporary files"]
    json.dumps(o)  # everything must be sendable to the page


def test_fix_easy_things_and_undo(api, backend):
    before = api.get_overview()["score"]
    r = api.fix_easy_things()
    assert r["ok"] and r["can_undo"]
    assert r["message"] == "Done. Switched off 4 start-up programs and cleared 9.4 GB of temporary files."
    assert backend.startup_enabled == {"av": True, "onedrive": True, "teams": False, "spotify": False, "hpsa": False, "steam": False}
    assert api.get_overview()["score"] > before
    api.undo_easy_fix()
    assert all(backend.startup_enabled.values())


def test_recommended_programs_are_never_switched_off(api, backend):
    api.apply_startup_recommendations()
    assert backend.startup_enabled["av"] and backend.startup_enabled["onedrive"]


def test_memory_view(api):
    m = api.get_memory()
    assert m["percent"] == 88
    names = [a["name"] for a in m["apps"]]
    assert names[0] == "Google Chrome"
    windows = next(a for a in m["apps"] if a["key"] == "windows")
    assert windows["system"] and not windows["can_close"]


def test_close_and_reopen_app(api):
    r = api.close_app("spotify")
    assert r["ok"] and "Spotify" in r["message"]
    m = api.get_memory()
    closed = next(a for a in m["apps"] if a["key"] == "spotify")
    assert closed.get("closed")
    assert m["percent"] < 88
    api.reopen_app("spotify")
    assert not any(a.get("closed") for a in api.get_memory()["apps"])


def test_startup_view_and_toggle(api, backend):
    s = api.get_startup()
    assert s["time_text"] == "About 1 min 40 s to start up"
    assert s["optional_on"] == 4
    assert [i["name"] for i in s["items"]][:2] == ["Avast", "OneDrive"]  # recommended first
    api.set_startup("steam", False)
    s = api.get_startup()
    assert s["optional_on"] == 3 and s["can_restore"]
    api.restore_startup()
    assert backend.startup_enabled["steam"] is True
    assert not api.get_startup()["can_restore"]


def test_storage_view_and_cleanup(api):
    s = api.get_storage()
    assert s["free"] == "25 GB" and s["status"]["level"] == "warn"
    assert api.empty_recycle_bin()["message"] == "Recycle Bin emptied. 6.1 GB freed."
    assert api.clear_temp()["message"] == "Cleared 9.4 GB of old temporary files."
    assert api.get_storage()["clearable_bytes"] == 0


def test_restart_view(api):
    r = api.get_restart()
    assert r["days"] == 23
    assert r["status"]["label"] == "Restart needed"
    assert r["updates_waiting"] == 2
    assert [u["title"] for u in r["updates"]] == ["Security update for Windows", "Monthly quality update", "Virus protection updates"]


def test_restart_tonight_and_cancel(api, settings):
    r = api.restart_tonight()
    assert r["ok"]
    view = api.get_restart()
    assert view["scheduled_text"] == "3 AM"
    api.cancel_restart()
    assert api.get_restart()["scheduled"] is None
    assert settings.get("scheduled_restart") is None


def test_battery_view(api):
    b = api.get_battery()
    assert b["present"] and b["health"] == 84
    assert b["time_text"] == "About 3 hours remaining at current use"
    assert api.set_battery_saver(30)["message"] == "Battery saver will switch on at 30%."
    assert api.get_battery()["saver_threshold"] == 30


def test_no_battery(api, backend):
    backend.battery = lambda: None
    assert api.get_battery() == {"present": False, "status": {"level": "good", "label": "No battery"}}
    assert api.get_shell()["has_battery"] is False
    assert "battery" not in api.get_overview()["summary"].lower()


def test_ease_settings(api, backend):
    api.set_text_scale(150)
    api.set_pointer_size("large")
    api.set_tips(False)
    assert api.get_ease() == {"text_scale": 150, "pointer_size": "large", "tips_enabled": False}


def test_theme_setting(api, backend):
    assert api.get_shell()["dark"] is False
    backend.dark = True
    assert api.get_shell()["dark"] is True  # "system" follows Windows
    r = api.set_setting("theme", "light")
    assert r["shell"]["dark"] is False
    assert api.set_setting("bogus", 1)["ok"] is False


def test_device_card(api, backend):
    d = api.get_device()
    assert d == {"kind": "laptop", "name": "HP Pavilion 15-eh1000", "windows": "Windows 11 Home", "serial": "5CD1234XYZ"}
    backend.device = lambda: {"kind": "desktop"}
    assert api.get_device()["name"] == "Your computer"


def test_reminder_check(api, settings):
    assert api.reminder_check() == "restart"
    settings.set("restart_reminder", False)
    assert api.reminder_check() == "overview"
    settings.set("weekly_checkup", False)
    assert api.reminder_check() is None


def test_every_public_method_returns_json(api):
    for name in ("get_shell", "get_overview", "get_memory", "get_processor", "get_storage", "get_startup",
                 "get_restart", "get_battery", "get_ease", "get_settings", "get_device"):
        json.dumps(getattr(api, name)())
