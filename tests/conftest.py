import datetime as dt

import pytest

from gsc_mcp import tools


@pytest.fixture(autouse=True)
def demo_env(monkeypatch):
    """Every test runs on demo data with a fixed 'today', and a fresh source."""
    monkeypatch.setenv("GSC_DATA_SOURCE", "demo")
    monkeypatch.delenv("GOOGLE_SERVICE_ACCOUNT_JSON", raising=False)
    monkeypatch.setattr(tools, "_today", lambda: dt.date(2026, 6, 15))
    tools._source.cache_clear()
    yield
    tools._source.cache_clear()
