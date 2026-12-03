"""Grandchild's own settings, saved as a small JSON file in the user's app-data folder."""

from __future__ import annotations

import json
import os
import threading
from pathlib import Path

DEFAULTS = {
    "theme": "system",          # light | dark | system
    "text_size": "standard",    # standard | large (Grandchild's own text only)
    "weekly_checkup": True,
    "restart_reminder": True,
    "scheduled_restart": None,  # ISO time string while a restart is scheduled
    "closed_apps": {},          # key -> {name, exe}, so "Reopen" works
    "startup_original": {},     # start-up id -> enabled, as it was before Grandchild changed it
}

VALID = {
    "theme": {"light", "dark", "system"},
    "text_size": {"standard", "large"},
}


def default_dir() -> Path:
    base = os.environ.get("APPDATA") or os.environ.get("XDG_CONFIG_HOME") or str(Path.home() / ".config")
    return Path(base) / "Grandchild"


class Settings:
    def __init__(self, folder: Path | None = None):
        self.folder = Path(folder) if folder else default_dir()
        self.path = self.folder / "settings.json"
        self._lock = threading.Lock()
        self._values = dict(DEFAULTS)
        self._load()

    def _load(self) -> None:
        try:
            data = json.loads(self.path.read_text(encoding="utf-8"))
            if isinstance(data, dict):
                for key, value in data.items():
                    if key in DEFAULTS:
                        self._values[key] = value
        except (OSError, ValueError):
            pass

    def _save(self) -> None:
        try:
            self.folder.mkdir(parents=True, exist_ok=True)
            tmp = self.path.with_suffix(".tmp")
            tmp.write_text(json.dumps(self._values, indent=2), encoding="utf-8")
            os.replace(tmp, self.path)
        except OSError:
            pass  # Settings are a convenience; never crash because they can't be saved.

    def get(self, key: str):
        with self._lock:
            return self._values.get(key, DEFAULTS.get(key))

    def set(self, key: str, value) -> None:
        if key not in DEFAULTS:
            raise KeyError(key)
        if key in VALID and value not in VALID[key]:
            raise ValueError(f"{value!r} is not a valid {key}")
        with self._lock:
            self._values[key] = value
            self._save()

    def all(self) -> dict:
        with self._lock:
            return dict(self._values)
