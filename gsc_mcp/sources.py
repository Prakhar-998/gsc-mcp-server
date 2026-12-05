"""Where rows come from: live Search Console, or a deterministic demo dataset with the same shape."""
from __future__ import annotations

import datetime as dt
import hashlib
import json
import math
import os
from dataclasses import dataclass
from typing import Dict, Iterable, List, Protocol, Tuple

from .query import Query

SCOPES = ["https://www.googleapis.com/auth/webmasters.readonly"]


@dataclass(frozen=True)
class Row:
    key: str
    clicks: float
    impressions: float
    position: float

    @property
    def ctr(self) -> float:
        return self.clicks / self.impressions if self.impressions else 0.0


class Source(Protocol):
    site_url: str

    def fetch(self, query: Query) -> List[Row]: ...


class GoogleSource:
    """Live data through the Search Console API, with a read-only service account."""

    def __init__(self, site_url: str, service_account: str):
        self.site_url = site_url
        self._key = service_account
        self._service = None

    def _client(self):
        if self._service is None:
            from google.oauth2 import service_account  # imported lazily: demo mode needs no Google libs
            from googleapiclient.discovery import build
            info = json.loads(self._key) if self._key.lstrip().startswith("{") else None
            creds = (service_account.Credentials.from_service_account_info(info, scopes=SCOPES) if info else
                     service_account.Credentials.from_service_account_file(os.path.expanduser(self._key), scopes=SCOPES))
            self._service = build("searchconsole", "v1", credentials=creds, cache_discovery=False)
        return self._service

    def fetch(self, query: Query) -> List[Row]:
        resp = self._client().searchanalytics().query(siteUrl=self.site_url, body=query.body()).execute()
        return [Row(r["keys"][0], r["clicks"], r["impressions"], r["position"]) for r in resp.get("rows", [])]


# ---------- demo data ----------
# A fictional learning site. Each entry: (query, page path, base daily impressions, base position, trend/day)
_DEMO = [
    ("python for beginners", "/blog/python-for-beginners/", 900, 4.2, 0.002),
    ("what is a forward deployed engineer", "/blog/forward-deployed-engineer/", 650, 2.1, 0.012),
    ("forward deployed engineer salary", "/blog/forward-deployed-engineer/", 420, 3.4, 0.010),
    ("data engineer roadmap", "/blog/data-engineer-roadmap/", 780, 5.8, 0.004),
    ("sql interview questions", "/blog/sql-interview-questions/", 1300, 7.5, -0.003),
    ("system design interview", "/blog/system-design-interview/", 1100, 9.1, 0.001),
    ("generative ai course", "/courses/generative-ai/", 520, 11.4, 0.008),
    ("best generative ai course in india", "/courses/generative-ai/", 310, 8.7, 0.009),
    ("mlops vs devops", "/blog/mlops-vs-devops/", 260, 3.9, 0.006),
    ("prompt engineering examples", "/blog/prompt-engineering-examples/", 700, 6.2, -0.006),
    ("airflow tutorial", "/blog/airflow-tutorial/", 480, 12.3, 0.003),
    ("dbt vs airflow", "/blog/dbt-vs-airflow/", 230, 4.8, 0.007),
    ("rag pipeline tutorial", "/blog/rag-pipeline-tutorial/", 390, 7.9, 0.015),
    ("data analyst salary in india", "/blog/data-analyst-salary/", 1500, 6.6, -0.002),
    ("learnhub reviews", "/reviews/", 340, 1.4, 0.000),
    ("learnhub", "/", 2100, 1.0, 0.001),
]
_COUNTRIES = (("IND", 0.62), ("USA", 0.14), ("GBR", 0.05), ("CAN", 0.04), ("ARE", 0.04), ("SGP", 0.03), ("DEU", 0.02))
_DEVICES = (("MOBILE", 0.58), ("DESKTOP", 0.39), ("TABLET", 0.03))
_EPOCH = dt.date(2026, 1, 1)


def _noise(*parts: object) -> float:
    """Deterministic value in [-1, 1) for the given parts."""
    h = hashlib.sha256("|".join(map(str, parts)).encode()).digest()
    return int.from_bytes(h[:4], "big") / 2**31 - 1


def _ctr_for(position: float) -> float:
    return max(0.004, 0.32 * math.exp(-0.32 * (position - 1)))  # a typical organic CTR curve


class DemoSource:
    """Fake but self-consistent GSC data: weekly seasonality, per-query trends, a CTR curve, and stable
    results for the same request, so period comparisons and demos behave like the real thing."""

    def __init__(self, site_url: str = "sc-domain:learnhub.example"):
        self.site_url = site_url
        self.base_url = "https://www.learnhub.example"

    def _cells(self, query: Query) -> Iterable[Tuple[Dict[str, str], float, float, float]]:
        countries = [c for c in _COUNTRIES if not query.country or c[0] == query.country] or [(query.country, 0.01)]
        devices = [d for d in _DEVICES if not query.device or d[0] == query.device]
        day = query.dates.start
        while day <= query.dates.end:
            age = (day - _EPOCH).days
            weekly = 0.78 if day.weekday() >= 5 else 1.06
            for q, path, base, pos, trend in _DEMO:
                page = self.base_url + path
                if query.page_contains and query.page_contains not in page:
                    continue
                if query.query_contains and query.query_contains.lower() not in q:
                    continue
                for country, cshare in countries:
                    for device, dshare in devices:
                        imp = base * weekly * cshare * dshare * max(0.2, 1 + trend * age) * (1 + 0.15 * _noise(q, day, country, device))
                        p = max(1.0, pos + 0.6 * _noise("pos", q, day) + (1.5 if device == "MOBILE" else 0))
                        keys = {"query": q, "page": page, "country": country.lower(), "device": device,
                                "date": day.isoformat(), "searchAppearance": "WEB_LIGHT_RESULTS"}
                        yield keys, imp, imp * _ctr_for(p), p
            day += dt.timedelta(days=1)

    def fetch(self, query: Query) -> List[Row]:
        agg: Dict[str, List[float]] = {}
        for keys, imp, clicks, pos in self._cells(query):
            a = agg.setdefault(keys[query.dimension], [0.0, 0.0, 0.0])
            a[0] += clicks
            a[1] += imp
            a[2] += pos * imp  # impression-weighted position, as GSC reports it
        rows = [Row(k, round(c), round(i), round(p / i, 1) if i else 0.0) for k, (c, i, p) in agg.items() if i >= 1]
        rows.sort(key=lambda r: (r.key,) if query.dimension == "date" else (-r.clicks, -r.impressions, r.key))
        return rows[: query.limit]


def make_source(settings) -> Source:
    if settings.source == "google":
        return GoogleSource(settings.site_url, settings.service_account)
    return DemoSource()
