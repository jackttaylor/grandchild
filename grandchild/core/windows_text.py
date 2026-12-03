"""Pure helpers for tidying up the raw text and data Windows gives us. No Windows calls, so they run anywhere."""

from __future__ import annotations

import re
import struct
import time

_MAKERS = {
    "hewlett-packard": "HP",
    "hp": "HP",
    "dell inc.": "Dell",
    "dell": "Dell",
    "lenovo": "Lenovo",
    "asustek computer inc.": "ASUS",
    "asus": "ASUS",
    "acer": "Acer",
    "microsoft corporation": "Microsoft",
    "samsung electronics co., ltd.": "Samsung",
    "toshiba": "Toshiba",
    "dynabook inc.": "Dynabook",
    "micro-star international co., ltd.": "MSI",
    "gigabyte technology co., ltd.": "Gigabyte",
    "huawei": "Huawei",
    "apple inc.": "Apple",
}

_PLACEHOLDERS = {
    "", "to be filled by o.e.m.", "default string", "system serial number", "system product name",
    "system manufacturer", "none", "not applicable", "0", "123456789", "o.e.m.",
}


def friendly_manufacturer(raw: str | None) -> str | None:
    if not raw:
        return None
    key = raw.strip().lower()
    if key in _PLACEHOLDERS:
        return None
    if key in _MAKERS:
        return _MAKERS[key]
    for prefix, nice in _MAKERS.items():
        if key.startswith(prefix):
            return nice
    return raw.strip()


def friendly_model(manufacturer: str | None, model: str | None, product_version: str | None = None) -> str | None:
    """Lenovo puts the readable name ("ThinkPad X1 Carbon") in a different field from the model code."""
    candidates = []
    if (manufacturer or "").strip().lower() == "lenovo" and product_version:
        candidates.append(product_version)
    candidates.append(model)
    for value in candidates:
        if value and value.strip().lower() not in _PLACEHOLDERS:
            text = value.strip()
            maker = friendly_manufacturer(manufacturer)
            # Avoid "HP HP Pavilion"
            if maker and text.lower().startswith(maker.lower() + " "):
                text = text[len(maker) + 1:]
            return text
    return None


def clean_serial(raw: str | None) -> str | None:
    if not raw:
        return None
    text = raw.strip()
    if text.lower() in _PLACEHOLDERS or set(text) <= {"0", " ", "-"}:
        return None
    return text


def friendly_windows(caption: str | None) -> str | None:
    if not caption:
        return None
    return re.sub(r"^Microsoft\s+", "", caption.strip())


def friendly_update_title(title: str) -> str:
    t = title or ""
    low = t.lower()
    if "security intelligence" in low or "defender antivirus" in low or "antimalware" in low:
        return "Virus protection update"
    if "malicious software removal" in low:
        return "Malicious Software Removal Tool"
    if "cumulative update" in low and ".net" in low:
        return "Update for a Windows component (.NET)"
    if "cumulative update" in low:
        return "Monthly Windows update"
    if "feature update" in low:
        return "New version of Windows"
    if "driver" in low or re.search(r"\b(intel|realtek|nvidia|amd|synaptics)\b", low):
        return "Hardware driver update"
    t = re.sub(r"\s*\(KB\d+\)\s*", " ", t)
    t = re.sub(r"^\d{4}-\d{2}\s+", "", t)
    return re.sub(r"\s+", " ", t).strip() or "Windows update"


# ----- Start-up "approved" flags -----
# Windows remembers whether each start-up entry is switched on in a 12-byte value under
# ...\Explorer\StartupApproved. This is the same switch Task Manager's Start-up tab uses.
# The first byte is even when enabled (0x02, 0x06) and odd when disabled (0x03, 0x07).
# The last 8 bytes are the time it was disabled.

def approved_is_enabled(data: bytes | None) -> bool:
    if not data:
        return True
    return data[0] & 1 == 0


def _filetime(now: float) -> int:
    return int((now + 11_644_473_600) * 10_000_000)


def approved_value(enabled: bool, now: float | None = None) -> bytes:
    if enabled:
        return bytes([0x02, 0, 0, 0]) + bytes(8)
    return bytes([0x03, 0, 0, 0]) + struct.pack("<Q", _filetime(now if now is not None else time.time()))


def appx_state_enabled(state: int | None) -> bool:
    """Store apps keep a 'State' number: 2 and 4 mean on, 0 and 1 mean off."""
    return state in (2, 4, 5)


def parse_powercfg_dc_index(output: str) -> int | None:
    """Read the battery-power value from `powercfg /query` output (works in any language: it's the last hex number)."""
    values = re.findall(r"0x([0-9a-fA-F]{8})", output or "")
    if not values:
        return None
    return int(values[-1], 16)
