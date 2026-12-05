import pytest

from gsc_mcp import tools
from gsc_mcp.config import load_settings


def test_search_analytics_returns_header_and_csv():
    out = tools.search_analytics(dimension="page", days_ago=28, limit=3, country="IND")
    head, *rows = out.splitlines()
    assert head.startswith("# sc-domain:learnhub.example | 2026-05-17 to 2026-06-13 | 3 rows by page")
    assert rows[0] == "page,clicks,impressions,ctr,position"
    assert len(rows) == 4 and rows[1].startswith("/")


def test_tool_errors_come_back_as_text_not_exceptions():
    assert tools.search_analytics(dimension="keyword").startswith("Invalid request: dimension")
    assert tools.compare_periods(start_date="2026-05-01").startswith("Invalid request: give both")


def test_compare_periods_names_both_ranges():
    out = tools.compare_periods(dimension="query", days_ago=7, limit=5)
    assert "2026-06-07 to 2026-06-13 vs 2026-05-31 to 2026-06-06" in out.splitlines()[0]
    assert out.splitlines()[1].startswith("query,clicks,clicks_prev,clicks_change_pct")


def test_tools_have_docstrings_that_document_every_argument():
    import inspect
    for fn in tools.TOOLS:
        doc = inspect.getdoc(fn)
        for name in inspect.signature(fn).parameters:
            assert f"{name}:" in doc, (fn.__name__, name)


def test_settings_validation():
    with pytest.raises(ValueError, match="google' or 'demo"):
        load_settings({"GSC_DATA_SOURCE": "csv"})
    with pytest.raises(ValueError, match="GOOGLE_SERVICE_ACCOUNT_JSON"):
        load_settings({"GSC_DATA_SOURCE": "google"})
    s = load_settings({"GSC_DATA_SOURCE": "google", "GOOGLE_SERVICE_ACCOUNT_JSON": "key.json", "GSC_SITE_URL": "sc-domain:a.example"})
    assert (s.source, s.site_url, s.lag_days) == ("google", "sc-domain:a.example", 2)
