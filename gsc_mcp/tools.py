"""The tools, as plain functions: the MCP server and the Streamlit app both expose these.

Docstrings and type hints are the tool schema the model sees, so keep them precise.
No `from __future__ import annotations` here: it turns the hints into strings, and the Gemini SDK then fails every
call that has arguments."""
import datetime as dt
import logging
from functools import lru_cache
from typing import Optional

from .config import load_settings
from .query import Query, QueryError, resolve_dates
from .report import changes_to_csv, compare, to_csv
from .sources import Source, make_source

log = logging.getLogger(__name__)


@lru_cache(maxsize=1)
def _source() -> Source:
    return make_source(load_settings())


def _today() -> dt.date:
    return dt.date.today()


def search_analytics(dimension: str = "query", days_ago: Optional[int] = None, start_date: Optional[str] = None,
                     end_date: Optional[str] = None, limit: int = 10, country: Optional[str] = None,
                     device: Optional[str] = None, page_contains: Optional[str] = None,
                     query_contains: Optional[str] = None) -> str:
    """Google Search Console performance (clicks, impressions, CTR, average position), grouped by one dimension.

    Args:
        dimension: Group rows by "query", "page", "country", "device" or "date".
        days_ago: Look back this many complete days (default 7). Ignored when start_date and end_date are given.
        start_date: First day, YYYY-MM-DD. Use with end_date for a specific range such as a calendar month.
        end_date: Last day, YYYY-MM-DD.
        limit: Most rows to return, sorted by clicks (default 10).
        country: Only this country, as a 3-letter ISO code such as "IND" or "USA".
        device: Only "DESKTOP", "MOBILE" or "TABLET".
        page_contains: Only URLs containing this text, such as "/blog/".
        query_contains: Only search queries containing this text.

    Returns:
        A header line saying the property and date range, then CSV rows: key,clicks,impressions,ctr,position.
    """
    try:
        s = load_settings()
        q = Query(resolve_dates(days_ago, start_date, end_date, today=_today(), lag_days=s.lag_days), dimension,
                  limit, country, device, page_contains, query_contains)
        rows = _source().fetch(q)
    except QueryError as e:
        return f"Invalid request: {e}"
    except Exception as e:  # API/auth errors: tell the model, don't crash the server
        log.exception("search_analytics failed")
        return f"Search Console request failed: {type(e).__name__}: {e}"
    head = f"# {_source().site_url} | {q.dates} | {len(rows)} rows by {dimension}"
    return head + "\n" + (to_csv(rows, dimension) if rows else "no data for this request")


def compare_periods(dimension: str = "query", days_ago: Optional[int] = None, start_date: Optional[str] = None,
                    end_date: Optional[str] = None, limit: int = 10, country: Optional[str] = None,
                    device: Optional[str] = None, page_contains: Optional[str] = None,
                    query_contains: Optional[str] = None) -> str:
    """Biggest movers: a period against the period of the same length just before it, sorted by the change in clicks.

    Use for "what dropped", "what grew", "week over week" or "month over month" questions.

    Args:
        dimension: Compare by "query", "page", "country", "device" or "date".
        days_ago: Length of the recent period in complete days (default 7); compared with the days_ago before it.
        start_date: First day of the recent period, YYYY-MM-DD (with end_date).
        end_date: Last day of the recent period, YYYY-MM-DD.
        limit: Most rows to return (default 10).
        country: Only this country, as a 3-letter ISO code such as "IND".
        device: Only "DESKTOP", "MOBILE" or "TABLET".
        page_contains: Only URLs containing this text.
        query_contains: Only search queries containing this text.

    Returns:
        A header line with both date ranges, then CSV rows with current and previous clicks, impressions and position.
    """
    try:
        s = load_settings()
        q = Query(resolve_dates(days_ago, start_date, end_date, today=_today(), lag_days=s.lag_days), dimension,
                  limit, country, device, page_contains, query_contains)
        changes = compare(_source(), q)
    except QueryError as e:
        return f"Invalid request: {e}"
    except Exception as e:
        log.exception("compare_periods failed")
        return f"Search Console request failed: {type(e).__name__}: {e}"
    head = f"# {_source().site_url} | {q.dates} vs {q.dates.previous()} | by {dimension}"
    return head + "\n" + (changes_to_csv(changes, dimension) if changes else "no data for this request")


TOOLS = (search_analytics, compare_periods)
