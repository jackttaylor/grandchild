"""Turn raw measurements into a status level and plain-English wording.

Everything here is pure Python with no operating-system calls, so it is easy to test.
Wording rules: say what's happening and why it matters, use the real name with a
short explanation, and never talk down to the reader.
"""

from __future__ import annotations

GOOD = "good"
WARN = "warn"
BAD = "bad"

# Thresholds are deliberately simple so they are easy to explain and to change.
MEMORY_WARN = 80
MEMORY_BAD = 92
CPU_WARN = 60
CPU_BAD = 85
STORAGE_FREE_WARN = 15  # percent free
STORAGE_FREE_BAD = 7
STARTUP_WARN_SECONDS = 75
STARTUP_BAD_SECONDS = 120
RESTART_WARN_DAYS = 7
RESTART_BAD_DAYS = 21
BATTERY_HEALTH_WARN = 70
BATTERY_HEALTH_BAD = 50


def memory_status(percent: float) -> dict:
    if percent >= MEMORY_BAD:
        return {"level": BAD, "label": "Full"}
    if percent >= MEMORY_WARN:
        return {"level": WARN, "label": "Nearly full"}
    return {"level": GOOD, "label": "Comfortable"}


def cpu_status(percent: float) -> dict:
    if percent >= CPU_BAD:
        return {"level": BAD, "label": "Very busy"}
    if percent >= CPU_WARN:
        return {"level": WARN, "label": "Busy"}
    return {"level": GOOD, "label": "Good"}


def storage_status(free_percent: float) -> dict:
    if free_percent <= STORAGE_FREE_BAD:
        return {"level": BAD, "label": "Almost full"}
    if free_percent <= STORAGE_FREE_WARN:
        return {"level": WARN, "label": "Running low"}
    return {"level": GOOD, "label": "Plenty of space"}


def startup_status(seconds: float | None, optional_enabled: int) -> dict:
    if seconds is None:
        if optional_enabled >= 4:
            return {"level": WARN, "label": "Could be quicker"}
        return {"level": GOOD, "label": "Good"}
    if seconds >= STARTUP_BAD_SECONDS:
        return {"level": BAD, "label": "Very slow"}
    if seconds >= STARTUP_WARN_SECONDS:
        return {"level": WARN, "label": "Slow"}
    return {"level": GOOD, "label": "Good"}


def restart_status(days: float, updates_waiting: int) -> dict:
    if days >= RESTART_BAD_DAYS:
        return {"level": BAD, "label": "Restart needed"}
    if updates_waiting and days >= RESTART_WARN_DAYS:
        return {"level": WARN, "label": "Restart needed"}
    if days >= RESTART_WARN_DAYS or updates_waiting:
        return {"level": WARN, "label": "Restart recommended"}
    return {"level": GOOD, "label": "Recently restarted"}


def battery_status(health_percent: float | None) -> dict:
    if health_percent is None:
        return {"level": GOOD, "label": "Unknown"}
    if health_percent < BATTERY_HEALTH_BAD:
        return {"level": BAD, "label": "Worn"}
    if health_percent < BATTERY_HEALTH_WARN:
        return {"level": WARN, "label": "Ageing"}
    return {"level": GOOD, "label": "Good"}


_PENALTY = {GOOD: 0, WARN: 8, BAD: 16}


def overall_score(levels: list[str]) -> int:
    """A 0 to 100 score. Starts at 100 and loses points for each area that needs attention."""
    score = 100 - sum(_PENALTY.get(level, 0) for level in levels)
    return max(0, min(100, score))


def overall_status(score: int) -> dict:
    if score >= 85:
        return {"level": GOOD, "label": "Running well"}
    if score >= 55:
        return {"level": WARN, "label": "Room to improve"}
    return {"level": BAD, "label": "Needs attention"}


def headline(score: int) -> str:
    if score >= 85:
        return "Your computer is in good shape"
    if score >= 55:
        return "Your computer could be running faster"
    return "Your computer is being held back"


def summary(problems: list[str]) -> str:
    """Join the problem phrases into one readable sentence."""
    if not problems:
        return "Nothing is slowing it down right now. Grandchild will keep an eye on things."
    if len(problems) == 1:
        body = problems[0]
    else:
        body = ", ".join(problems[:-1]) + " and " + problems[-1]
    return body[0].upper() + body[1:] + "."


def plural(n: int, word: str, plural_word: str | None = None) -> str:
    return f"{n} {word if n == 1 else (plural_word or word + 's')}"


def format_gb(num_bytes: float) -> str:
    gb = num_bytes / 1_000_000_000
    if gb >= 10:
        return f"{gb:.0f} GB"
    if gb >= 1:
        return f"{gb:.1f} GB"
    mb = num_bytes / 1_000_000
    return f"{mb:.0f} MB"


def format_duration(seconds: float) -> str:
    seconds = int(round(seconds))
    minutes, secs = divmod(seconds, 60)
    if minutes and secs:
        return f"{minutes} min {secs} s"
    if minutes:
        return f"{minutes} min"
    return f"{secs} s"


def days_text(days: float) -> str:
    whole = int(days)
    if whole == 0:
        return "today"
    if whole == 1:
        return "yesterday"
    return f"{whole} days ago"
