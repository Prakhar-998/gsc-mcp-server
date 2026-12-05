import datetime as dt

import pytest

from gsc_mcp.query import DateRange, Query, QueryError, resolve_dates

TODAY = dt.date(2026, 6, 15)


def test_relative_range_ends_lag_days_ago_and_counts_inclusively():
    r = resolve_dates(7, today=TODAY, lag_days=2)
    assert (r.start, r.end, r.days) == (dt.date(2026, 6, 7), dt.date(2026, 6, 13), 7)


def test_explicit_range_wins_and_previous_period_is_adjacent_and_same_length():
    r = resolve_dates(30, "2026-05-01", "2026-05-31", today=TODAY)
    assert r == DateRange(dt.date(2026, 5, 1), dt.date(2026, 5, 31))
    assert r.previous() == DateRange(dt.date(2026, 3, 31), dt.date(2026, 4, 30))


@pytest.mark.parametrize("args, msg", [
    ((None, "2026-05-01", None), "both"),
    ((None, "2026-05-10", "2026-05-01"), "after"),
    ((None, "2026-05-01", "2026-07-01"), "future"),
    ((None, "05/01/2026", "2026-05-02"), "YYYY-MM-DD"),
    ((0, None, None), "between 1 and 480"),
])
def test_bad_dates_are_rejected_with_a_message_the_model_can_act_on(args, msg):
    with pytest.raises(QueryError, match=msg):
        resolve_dates(*args, today=TODAY)


def test_body_has_filters_anded_and_normalised():
    q = Query(resolve_dates(7, today=TODAY), "page", 25, country="ind", device="mobile", page_contains="/blog/")
    body = q.body()
    assert body["dimensions"] == ["page"] and body["rowLimit"] == 25
    filters = body["dimensionFilterGroups"][0]["filters"]
    assert {"dimension": "country", "operator": "equals", "expression": "IND"} in filters
    assert {"dimension": "device", "operator": "equals", "expression": "MOBILE"} in filters
    assert {"dimension": "page", "operator": "contains", "expression": "/blog/"} in filters


def test_no_filter_group_without_filters():
    assert "dimensionFilterGroups" not in Query(resolve_dates(7, today=TODAY)).body()


@pytest.mark.parametrize("kwargs, msg", [
    ({"dimension": "keyword"}, "dimension"),
    ({"limit": 0}, "limit"),
    ({"limit": 30000}, "limit"),
    ({"country": "IN"}, "3-letter"),
    ({"device": "watch"}, "device"),
])
def test_bad_arguments_are_rejected(kwargs, msg):
    with pytest.raises(QueryError, match=msg):
        Query(resolve_dates(7, today=TODAY), **kwargs)
