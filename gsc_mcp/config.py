"""Settings from environment variables. Nothing site-specific is hard-coded."""
from __future__ import annotations

import os
from dataclasses import dataclass
from typing import Mapping, Optional


@dataclass(frozen=True)
class Settings:
    site_url: str                 # GSC property: "sc-domain:example.com" or "https://www.example.com/"
    source: str = "demo"          # "google" (live Search Console) or "demo" (deterministic fake data)
    service_account: Optional[str] = None  # path to the key file, or the JSON itself
    lag_days: int = 2             # GSC data for the last ~2 days is incomplete; ranges end this many days ago


def load_settings(env: Optional[Mapping[str, str]] = None) -> Settings:
    env = os.environ if env is None else env
    source = env.get("GSC_DATA_SOURCE", "demo").strip().lower()
    if source not in ("google", "demo"):
        raise ValueError(f"GSC_DATA_SOURCE must be 'google' or 'demo', not {source!r}")
    site = env.get("GSC_SITE_URL", "sc-domain:example.com").strip()
    key = env.get("GOOGLE_SERVICE_ACCOUNT_JSON") or None
    if source == "google" and not key:
        raise ValueError("GSC_DATA_SOURCE=google needs GOOGLE_SERVICE_ACCOUNT_JSON (a key file path or the JSON)")
    return Settings(site_url=site, source=source, service_account=key, lag_days=int(env.get("GSC_LAG_DAYS", "2")))
