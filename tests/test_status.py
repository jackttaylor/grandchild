from grandchild.core import status


def test_memory_levels():
    assert status.memory_status(50)["level"] == "good"
    assert status.memory_status(85)["level"] == "warn"
    assert status.memory_status(95)["level"] == "bad"


def test_storage_levels_use_free_space():
    assert status.storage_status(40)["level"] == "good"
    assert status.storage_status(10)["level"] == "warn"
    assert status.storage_status(5)["level"] == "bad"


def test_restart_levels():
    assert status.restart_status(1, 0)["level"] == "good"
    assert status.restart_status(2, 1)["label"] == "Restart recommended"
    assert status.restart_status(9, 1)["label"] == "Restart needed"
    assert status.restart_status(30, 0)["level"] == "bad"


def test_startup_without_a_measured_time():
    assert status.startup_status(None, 0)["level"] == "good"
    assert status.startup_status(None, 5)["level"] == "warn"
    assert status.startup_status(130, 0)["level"] == "bad"


def test_score_is_clamped_and_falls_with_problems():
    assert status.overall_score(["good"] * 6) == 100
    assert status.overall_score(["warn", "good"]) < 100
    assert status.overall_score(["bad"] * 20) == 0


def test_summary_reads_as_a_sentence():
    assert status.summary([]).startswith("Nothing is slowing it down")
    assert status.summary(["memory is full"]) == "Memory is full."
    assert status.summary(["a", "b", "c"]) == "A, b and c."


def test_formatting():
    assert status.format_gb(25_000_000_000) == "25 GB"
    assert status.format_gb(6_100_000_000) == "6.1 GB"
    assert status.format_gb(400_000_000) == "400 MB"
    assert status.format_duration(100) == "1 min 40 s"
    assert status.format_duration(60) == "1 min"
    assert status.format_duration(42) == "42 s"
    assert status.days_text(0) == "today"
    assert status.days_text(1) == "yesterday"
    assert status.days_text(23) == "23 days ago"
    assert status.plural(1, "program") == "1 program"
    assert status.plural(3, "program") == "3 programs"


def test_wording_never_talks_down():
    # A light guard on tone: these words shouldn't appear in anything we say to people.
    banned = ["simply", "just ", "obviously", "easy for anyone", "stupid", "dummies"]
    texts = [status.headline(s) for s in (10, 60, 90)] + [status.summary(["memory is nearly full"])]
    for text in texts:
        for word in banned:
            assert word not in text.lower()
