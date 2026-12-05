"""Shape rows for an LLM: compact CSV (fewest tokens) or a Markdown table, plus period comparisons."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Dict, List, Optional
from urllib.parse import urlsplit

from .query import Query
from .sources import Row, Source


def short_key(key: str, dimension: str) -> str:
    """Page URLs as paths, to save tokens: "https://www.x.com/blog/a/" -> "/blog/a/"."""
    if dimension != "page":
        return key
    parts = urlsplit(key)
    return (parts.path or "/") + (f"?{parts.query}" if parts.query else "")


def to_csv(rows: List[Row], dimension: str) -> str:
    lines = [f"{dimension},clicks,impressions,ctr,position"]
    for r in rows:
        k = short_key(r.key, dimension).replace(",", " ").replace("\n", " ")
        lines.append(f"{k},{r.clicks:g},{r.impressions:g},{r.ctr:.4f},{r.position:.1f}")
    return "\n".join(lines)


def to_markdown(rows: List[Row], dimension: str, title: str = "") -> str:
    out = [f"### {title}", ""] if title else []
    out += [f"| {dimension} | clicks | impressions | CTR | position |", "| :-- | --: | --: | --: | --: |"]
    for r in rows:
        k = short_key(r.key, dimension).replace("|", "\\|")
        out.append(f"| {k} | {r.clicks:,.0f} | {r.impressions:,.0f} | {r.ctr:.1%} | {r.position:.1f} |")
    return "\n".join(out)


@dataclass(frozen=True)
class Change:
    key: str
    clicks: float
    clicks_prev: float
    impressions: float
    impressions_prev: float
    position: Optional[float]
    position_prev: Optional[float]

    @property
    def clicks_delta(self) -> float:
        return self.clicks - self.clicks_prev

    @property
    def clicks_pct(self) -> Optional[float]:
        return None if not self.clicks_prev else self.clicks_delta / self.clicks_prev


def compare(source: Source, query: Query, pool: int = 500) -> List[Change]:
    """This period vs the one just before it, for the top `pool` keys of either period, sorted by the
    absolute change in clicks (biggest movers first). Returns `query.limit` rows."""
    def fetch(q: Query) -> Dict[str, Row]:
        return {r.key: r for r in source.fetch(q)}

    wide = dict(vars(query))
    wide.pop("filters", None)
    now = fetch(Query(**{**wide, "limit": max(pool, query.limit)}))
    before = fetch(Query(**{**wide, "dates": query.dates.previous(), "limit": max(pool, query.limit)}))
    changes = []
    for k in set(now) | set(before):
        a, b = now.get(k), before.get(k)
        changes.append(Change(k, a.clicks if a else 0, b.clicks if b else 0, a.impressions if a else 0,
                              b.impressions if b else 0, a.position if a else None, b.position if b else None))
    changes.sort(key=lambda c: (-abs(c.clicks_delta), c.key))
    return changes[: query.limit]


def changes_to_csv(changes: List[Change], dimension: str) -> str:
    lines = [f"{dimension},clicks,clicks_prev,clicks_change_pct,impressions,impressions_prev,position,position_prev"]
    fmt = lambda v: "" if v is None else f"{v:.1f}"
    for c in changes:
        pct = "" if c.clicks_pct is None else f"{c.clicks_pct:.1%}"
        lines.append(f"{short_key(c.key, dimension).replace(',', ' ')},{c.clicks:g},{c.clicks_prev:g},{pct},"
                     f"{c.impressions:g},{c.impressions_prev:g},{fmt(c.position)},{fmt(c.position_prev)}")
    return "\n".join(lines)
