import datetime as dt

from gsc_mcp.query import DateRange, Query
from gsc_mcp.report import compare, short_key, to_csv, to_markdown
from gsc_mcp.sources import DemoSource, Row

WEEK = DateRange(dt.date(2026, 6, 7), dt.date(2026, 6, 13))


def test_demo_data_is_deterministic_sorted_and_limited():
    src = DemoSource()
    a = src.fetch(Query(WEEK, "query", 5))
    assert a == src.fetch(Query(WEEK, "query", 5))
    assert len(a) == 5
    assert [r.clicks for r in a] == sorted((r.clicks for r in a), reverse=True)


def test_demo_filters_apply():
    src = DemoSource()
    pages = src.fetch(Query(WEEK, "page", 100, page_contains="/courses/"))
    assert pages and all("/courses/" in r.key for r in pages)
    countries = src.fetch(Query(WEEK, "country", 100, country="USA"))
    assert [r.key for r in countries] == ["usa"]
    devices = {r.key for r in src.fetch(Query(WEEK, "device", 10))}
    assert devices == {"MOBILE", "DESKTOP", "TABLET"}


def test_demo_date_dimension_returns_every_day_in_order():
    rows = DemoSource().fetch(Query(WEEK, "date", 100))
    assert [r.key for r in rows] == [(WEEK.start + dt.timedelta(days=i)).isoformat() for i in range(7)]


def test_country_totals_add_up_to_the_unfiltered_total():
    src = DemoSource()
    total = sum(r.impressions for r in src.fetch(Query(WEEK, "query", 1000)))
    by_country = sum(r.impressions for r in src.fetch(Query(WEEK, "country", 1000)))
    assert abs(total - by_country) / total < 0.01  # rounding only


def test_csv_shortens_pages_and_escapes_commas():
    rows = [Row("https://www.x.example/blog/a,b/?p=1", 10, 200, 3.25)]
    assert to_csv(rows, "page").splitlines() == ["page,clicks,impressions,ctr,position", "/blog/a b/?p=1,10,200,0.0500,3.2"]
    assert short_key("rag tutorial", "query") == "rag tutorial"


def test_markdown_table_formats_numbers():
    md = to_markdown([Row("sql interview questions", 1234, 56789, 7.04)], "query", "Top queries")
    assert "| sql interview questions | 1,234 | 56,789 | 2.2% | 7.0 |" in md


def test_compare_sorts_by_absolute_click_change_and_includes_new_and_lost_keys():
    class Two:
        site_url = "sc-domain:t.example"

        def fetch(self, q):
            if q.dates == WEEK:
                return [Row("grew", 50, 500, 3.0), Row("new", 5, 40, 9.0), Row("flat", 10, 100, 4.0)]
            return [Row("grew", 10, 300, 5.0), Row("lost", 30, 600, 2.0), Row("flat", 10, 90, 4.1)]

    changes = compare(Two(), Query(WEEK, "query", 10))
    assert [c.key for c in changes] == ["grew", "lost", "new", "flat"]
    assert changes[0].clicks_pct == 4.0
    lost = changes[1]
    assert (lost.clicks, lost.clicks_prev, lost.position) == (0, 30, None)
    assert changes[2].clicks_pct is None  # nothing before: no percentage
