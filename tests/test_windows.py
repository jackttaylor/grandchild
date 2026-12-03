"""Checks against a real Windows computer. These run on GitHub's Windows test machines.

They only read information, apart from one start-up test that adds a harmless entry
of its own, switches it off and on, and removes it again.
"""

import sys

import pytest

pytestmark = pytest.mark.skipif(sys.platform != "win32", reason="Windows only")


@pytest.fixture(scope="module")
def win():
    from grandchild.backend.windows import WindowsBackend

    return WindowsBackend()


def test_device(win):
    d = win.device()
    assert d["kind"] in ("laptop", "desktop")
    assert set(d) == {"manufacturer", "model", "kind", "windows", "serial"}
    assert d["windows"] is None or d["windows"].startswith("Windows")


def test_memory(win):
    m = win.memory()
    assert 0 < m["used"] <= m["total"]
    assert m["apps"][-1]["key"] == "windows"
    assert not any(a["exe_name"].lower() in ("svchost.exe", "csrss.exe") for a in m["apps"])


def test_processor(win):
    c = win.cpu()
    assert 0 <= c["percent"] <= 100


def test_storage(win):
    s = win.storage()
    assert 0 < s["free"] < s["total"]
    assert s["recycle_bin"]["bytes"] >= 0


def test_startup_lists_entries(win):
    s = win.startup()
    assert isinstance(s["items"], list)
    for item in s["items"]:
        assert "|" in item["id"]


def test_startup_switch_round_trip(win):
    import winreg

    from grandchild.backend import winutil as w
    from grandchild.backend.windows import APPROVED, RUN

    name = "GrandchildTestEntry"
    w.reg_write(winreg.HKEY_CURRENT_USER, RUN, name, "cmd.exe /c exit", winreg.REG_SZ)
    try:
        item_id = "hkcu|" + name
        assert next(i for i in win.startup()["items"] if i["id"] == item_id)["enabled"] is True
        assert win.set_startup(item_id, False)["ok"]
        assert next(i for i in win.startup()["items"] if i["id"] == item_id)["enabled"] is False
        assert win.set_startup(item_id, True)["ok"]
        assert next(i for i in win.startup()["items"] if i["id"] == item_id)["enabled"] is True
    finally:
        for path in (RUN, APPROVED + r"\Run"):
            try:
                with winreg.OpenKey(winreg.HKEY_CURRENT_USER, path, 0, winreg.KEY_SET_VALUE) as key:
                    winreg.DeleteValue(key, name)
            except OSError:
                pass


def test_restart(win):
    import time

    r = win.restart()
    assert 0 < r["boot_time"] < time.time()
    assert isinstance(r["reboot_pending"], bool)


def test_battery_is_none_or_sensible(win):
    b = win.battery()
    assert b is None or 0 <= b["charge"] <= 100


def test_ease_and_theme(win):
    e = win.ease()
    assert 100 <= e["text_scale"] <= 225
    assert e["pointer_size"] in ("standard", "large", "xlarge")
    assert isinstance(win.system_dark(), bool)


def test_helpers():
    from grandchild.backend import winutil as w

    assert isinstance(w.visible_windows_by_pid(), dict)
    size, count = w.recycle_bin_info()
    assert size >= 0 and count >= 0
    assert w.file_description(sys.executable)  # python.exe describes itself


def test_api_with_real_data(tmp_path, win):
    import json

    from grandchild.api import Api
    from grandchild.core.settings import Settings

    api = Api(win, Settings(tmp_path))
    o = api.get_overview()
    assert 0 <= o["score"] <= 100
    json.dumps(o)
    json.dumps(api.get_shell())
