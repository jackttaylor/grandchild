import json

import pytest

from grandchild.core import knowledge
from grandchild.core.settings import Settings


def test_known_programs():
    assert knowledge.friendly_name("chrome.exe") == "Google Chrome"
    assert knowledge.friendly_name("WINWORD.EXE") == "Microsoft Word"
    assert knowledge.friendly_name("someunknownthing.exe") == "Someunknownthing"
    assert knowledge.friendly_name("someunknownthing.exe", "Nice Name") == "Nice Name"


def test_startup_advice():
    assert knowledge.startup_advice("OneDrive")["keep"] is True
    assert knowledge.startup_advice("Spotify")["keep"] is False
    assert knowledge.startup_advice("com.squirrel.Teams.Teams")["name"] == "Microsoft Teams"
    unknown = knowledge.startup_advice("ZzyzxHelper")
    assert unknown["known"] is False and "fine to leave it on" in unknown["note"]


def test_system_processes_are_never_offered():
    for name in ("svchost.exe", "explorer.exe", "csrss.exe", "MsMpEng.exe", "msedgewebview2.exe"):
        assert knowledge.is_system_process(name)
    assert not knowledge.is_system_process("chrome.exe")


def test_known_apps_file_is_valid():
    from importlib import resources
    data = json.loads(resources.files("grandchild").joinpath("data/known_apps.json").read_text(encoding="utf-8"))
    for key, info in data["apps"].items():
        assert key == key.lower()
        assert "name" in info


def test_settings_save_and_reload(tmp_path):
    s = Settings(tmp_path)
    assert s.get("theme") == "system"
    s.set("theme", "dark")
    assert Settings(tmp_path).get("theme") == "dark"
    with pytest.raises(ValueError):
        s.set("theme", "purple")
    with pytest.raises(KeyError):
        s.set("nonsense", 1)


def test_settings_survive_a_damaged_file(tmp_path):
    (tmp_path / "settings.json").write_text("{not json", encoding="utf-8")
    assert Settings(tmp_path).get("theme") == "system"
