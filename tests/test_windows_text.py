import struct

from grandchild.core import windows_text as wt


def test_manufacturer_names_are_tidied():
    assert wt.friendly_manufacturer("Hewlett-Packard") == "HP"
    assert wt.friendly_manufacturer("Dell Inc.") == "Dell"
    assert wt.friendly_manufacturer("LENOVO") == "Lenovo"
    assert wt.friendly_manufacturer("ASUSTeK COMPUTER INC.") == "ASUS"
    assert wt.friendly_manufacturer("To be filled by O.E.M.") is None
    assert wt.friendly_manufacturer("Framework") == "Framework"


def test_lenovo_uses_the_readable_model_name():
    assert wt.friendly_model("LENOVO", "20XW0055UK", "ThinkPad X1 Carbon Gen 9") == "ThinkPad X1 Carbon Gen 9"
    assert wt.friendly_model("HP", "HP Pavilion Laptop 15-eh1xxx") == "Pavilion Laptop 15-eh1xxx"
    assert wt.friendly_model("Dell Inc.", "System Product Name") is None


def test_serial_placeholders_are_hidden():
    assert wt.clean_serial("5CD1234XYZ") == "5CD1234XYZ"
    assert wt.clean_serial("Default string") is None
    assert wt.clean_serial("0000000") is None
    assert wt.clean_serial(None) is None


def test_windows_caption():
    assert wt.friendly_windows("Microsoft Windows 11 Home") == "Windows 11 Home"


def test_update_titles_become_plain_english():
    assert wt.friendly_update_title("2026-11 Cumulative Update for Windows 11 Version 24H2 for x64-based Systems (KB5046617)") == "Monthly Windows update"
    assert wt.friendly_update_title("Security Intelligence Update for Microsoft Defender Antivirus - KB2267602 (Version 1.421.123.0)") == "Virus protection update"
    assert wt.friendly_update_title("2026-11 Cumulative Update for .NET Framework 3.5 and 4.8.1 (KB5045934)") == "Update for a Windows component (.NET)"
    assert wt.friendly_update_title("Intel - System - 10.1.1.44") == "Hardware driver update"
    assert wt.friendly_update_title("Windows Malicious Software Removal Tool x64 - v5.130 (KB890830)") == "Malicious Software Removal Tool"
    assert wt.friendly_update_title("Some Other Thing (KB123)") == "Some Other Thing"


def test_startup_approved_flags_round_trip():
    assert wt.approved_is_enabled(None)
    assert wt.approved_is_enabled(wt.approved_value(True))
    off = wt.approved_value(False, now=1_700_000_000)
    assert len(off) == 12 and off[0] == 0x03
    assert not wt.approved_is_enabled(off)
    filetime = struct.unpack("<Q", off[4:])[0]
    assert filetime == (1_700_000_000 + 11_644_473_600) * 10_000_000
    assert wt.approved_is_enabled(bytes([0x06]) + bytes(11))
    assert not wt.approved_is_enabled(bytes([0x07]) + bytes(11))


def test_store_app_states():
    assert wt.appx_state_enabled(2) and wt.appx_state_enabled(4)
    assert not wt.appx_state_enabled(1) and not wt.appx_state_enabled(0)


def test_powercfg_parsing_takes_the_battery_value():
    sample = """Power Setting GUID: e69653ca-cf7f-4f05-aa73-cb833fa90ad4  (Battery saver threshold)
      Minimum Possible Setting: 0x00000000
      Maximum Possible Setting: 0x00000064
      Possible Settings increment: 0x00000001
    Current AC Power Setting Index: 0x00000014
    Current DC Power Setting Index: 0x0000001e"""
    assert wt.parse_powercfg_dc_index(sample) == 30
    assert wt.parse_powercfg_dc_index("") is None
