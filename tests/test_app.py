"""Smoke test of the Streamlit app in demo mode (skipped when streamlit isn't installed)."""
import pytest

pytest.importorskip("streamlit")
from streamlit.testing.v1 import AppTest  # noqa: E402


def test_app_renders_explore_tab_on_demo_data_without_keys(monkeypatch):
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    monkeypatch.delenv("APP_PASSWORD", raising=False)
    at = AppTest.from_file("../app/streamlit_app.py", default_timeout=30).run()
    assert not at.exception
    assert any("Demo mode" in i.value for i in at.info)
    assert any("GEMINI_API_KEY" in w.value for w in at.warning)  # chat explains what's missing
    assert len(at.dataframe) == 1 and len(at.dataframe[0].value) > 0


def test_app_asks_for_password_when_set(monkeypatch):
    monkeypatch.setenv("APP_PASSWORD", "s3cret")
    at = AppTest.from_file("../app/streamlit_app.py", default_timeout=30).run()
    assert not at.exception and len(at.text_input) == 1 and not at.dataframe
