"""Look up friendly names and advice for programs, from data/known_apps.json."""

from __future__ import annotations

import json
import re
from functools import lru_cache
from importlib import resources


@lru_cache(maxsize=1)
def _data() -> dict:
    text = resources.files("grandchild").joinpath("data/known_apps.json").read_text(encoding="utf-8")
    return json.loads(text)


def _key(name: str) -> str:
    name = name.strip().lower()
    name = re.sub(r"\.exe$", "", name)
    return name


def lookup(name: str) -> dict | None:
    """Find advice for a program by file name or start-up entry name. Returns None if unknown."""
    apps = _data()["apps"]
    key = _key(name)
    if key in apps:
        return apps[key]
    # Start-up entries are often things like "com.squirrel.Teams.Teams" or "Steam Client".
    for known, info in apps.items():
        if len(known) >= 4 and (known in key or key in known):
            return info
    return None


def is_system_process(name: str) -> bool:
    return _key(name) in set(_data()["system_processes"])


def friendly_name(name: str, fallback: str | None = None) -> str:
    info = lookup(name)
    if info and info.get("name"):
        return info["name"]
    if fallback:
        return fallback
    stem = _key(name)
    return stem[:1].upper() + stem[1:]


def memory_note(name: str, process_count: int = 1) -> str:
    info = lookup(name) or {}
    kind = info.get("kind")
    if kind == "browser":
        return "Each open tab and extension uses memory, even ones in the background."
    if kind == "document":
        return "If you have a document open, you'll be asked to save it before it closes."
    if kind == "antivirus":
        return "Protects against malware. Best left running."
    if process_count > 5:
        return f"Running as {process_count} separate parts."
    return "Open on your computer."


def startup_advice(name: str) -> dict:
    """Return {'name', 'note', 'keep'} for a start-up entry."""
    info = lookup(name)
    if info:
        return {
            "name": info.get("name") or friendly_name(name),
            "note": info.get("startup_note") or "Starts automatically with Windows.",
            "keep": bool(info.get("keep")),
            "known": True,
        }
    return {
        "name": friendly_name(name),
        "note": "We don't recognise this one. If you're not sure what it is, it's fine to leave it on.",
        "keep": False,
        "known": False,
    }
