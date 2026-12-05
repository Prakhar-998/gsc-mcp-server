"""Turn tool arguments into a validated Search Analytics request."""
from __future__ import annotations

import datetime as dt
import re
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional

DIMENSIONS = ("query", "page", "country", "device", "date", "searchAppearance")
DEVICES = ("DESKTOP", "MOBILE", "TABLET")
MAX_ROWS = 25_000  # the API's per-request limit


class QueryError(ValueError):
    """Bad tool arguments; the message is safe to show to the model."""


@dataclass(frozen=True)
class DateRange:
    start: dt.date
    end: dt.date

    @property
    def days(self) -> int:
        return (self.end - self.start).days + 1

    def previous(self) -> "DateRange":
        """The range of the same length just before this one (for period-over-period)."""
        end = self.start - dt.timedelta(days=1)
        return DateRange(end - dt.timedelta(days=self.days - 1), end)

    def __str__(self) -> str:
        return f"{self.start.isoformat()} to {self.end.isoformat()}"


def resolve_dates(days_ago: Optional[int] = None, start_date: Optional[str] = None,
                  end_date: Optional[str] = None, *, today: Optional[dt.date] = None,
                  lag_days: int = 2) -> DateRange:
    """An explicit start/end wins; otherwise the last `days_ago` complete days (default 7)."""
    today = today or dt.date.today()
    if start_date or end_date:
        if not (start_date and end_date):
            raise QueryError("give both start_date and end_date (YYYY-MM-DD), or neither")
        try:
            start, end = dt.date.fromisoformat(start_date), dt.date.fromisoformat(end_date)
        except ValueError as e:
            raise QueryError(f"dates must be YYYY-MM-DD: {e}") from None
        if start > end:
            raise QueryError("start_date is after end_date")
        if end > today:
            raise QueryError("end_date is in the future")
        return DateRange(start, end)
    n = 7 if days_ago is None else int(days_ago)
    if not 1 <= n <= 480:  # GSC keeps 16 months
        raise QueryError("days_ago must be between 1 and 480")
    end = today - dt.timedelta(days=lag_days)
    return DateRange(end - dt.timedelta(days=n - 1), end)


@dataclass
class Query:
    dates: DateRange
    dimension: str = "query"
    limit: int = 10
    country: Optional[str] = None        # ISO 3166-1 alpha-3, e.g. "IND"
    device: Optional[str] = None
    page_contains: Optional[str] = None
    query_contains: Optional[str] = None
    filters: List[Dict[str, str]] = field(default_factory=list, init=False)

    def __post_init__(self) -> None:
        if self.dimension not in DIMENSIONS:
            raise QueryError(f"dimension must be one of {', '.join(DIMENSIONS)}")
        if not 1 <= int(self.limit) <= MAX_ROWS:
            raise QueryError(f"limit must be between 1 and {MAX_ROWS}")
        self.limit = int(self.limit)
        if self.country:
            self.country = self.country.strip().upper()
            if not re.fullmatch(r"[A-Z]{3}", self.country):
                raise QueryError("country must be a 3-letter ISO code such as IND or USA")
            self.filters.append({"dimension": "country", "operator": "equals", "expression": self.country})
        if self.device:
            self.device = self.device.strip().upper()
            if self.device not in DEVICES:
                raise QueryError(f"device must be one of {', '.join(DEVICES)}")
            self.filters.append({"dimension": "device", "operator": "equals", "expression": self.device})
        if self.page_contains:
            self.filters.append({"dimension": "page", "operator": "contains", "expression": self.page_contains})
        if self.query_contains:
            self.filters.append({"dimension": "query", "operator": "contains", "expression": self.query_contains})

    def body(self) -> Dict[str, Any]:
        """The searchanalytics.query request body."""
        body: Dict[str, Any] = {
            "startDate": self.dates.start.isoformat(),
            "endDate": self.dates.end.isoformat(),
            "dimensions": [self.dimension],
            "rowLimit": self.limit,
        }
        if self.filters:
            body["dimensionFilterGroups"] = [{"groupType": "and", "filters": list(self.filters)}]
        return body
