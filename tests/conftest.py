import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from grandchild.api import Api  # noqa: E402
from grandchild.backend.demo import DemoBackend  # noqa: E402
from grandchild.core.settings import Settings  # noqa: E402

# A fixed "now": Thursday 3 December 2026, midday.
NOW = 1796385600.0


@pytest.fixture
def settings(tmp_path):
    return Settings(tmp_path)


@pytest.fixture
def backend():
    return DemoBackend(now=NOW)


@pytest.fixture
def api(backend, settings):
    return Api(backend, settings, clock=lambda: NOW)
