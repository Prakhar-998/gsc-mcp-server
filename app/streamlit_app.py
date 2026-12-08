"""Streamlit chat over the same Search Console tools the MCP server exposes, with Gemini function calling.

Secrets (Streamlit secrets or environment): GEMINI_API_KEY, GSC_DATA_SOURCE (demo | google),
GSC_SITE_URL, GOOGLE_SERVICE_ACCOUNT_JSON, and optionally APP_PASSWORD and GEMINI_MODEL."""
from __future__ import annotations

import datetime as dt
import hmac
import io
import os
import sys
from pathlib import Path

import pandas as pd
import streamlit as st

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))  # run from the repo root on Streamlit Cloud

st.set_page_config(page_title="GSC Copilot", page_icon="🔎", layout="wide")

# Streamlit secrets -> environment, so the shared config loader sees them
try:
    for k, v in st.secrets.items():
        if isinstance(v, str):
            os.environ.setdefault(k, v)
except FileNotFoundError:
    pass

from gsc_mcp import tools  # noqa: E402  (after the environment is set)
from gsc_mcp.config import load_settings  # noqa: E402

settings = load_settings()


def password_ok() -> bool:
    expected = os.environ.get("APP_PASSWORD")
    if not expected:  # the public demo has no password
        return True
    if st.session_state.get("authed"):
        return True
    pw = st.text_input("Password", type="password")
    if pw and hmac.compare_digest(pw, expected):
        st.session_state.authed = True
        st.rerun()
    elif pw:
        st.error("Wrong password")
    return False


if not password_ok():
    st.stop()

st.title("🔎 GSC Copilot")
st.caption(f"Ask questions about Google Search Console data in plain English · property `{tools._source().site_url}`")
if settings.source == "demo":
    st.info("Demo mode: the data is generated (a fictional learning site), not a real Search Console property.")

SYSTEM = f"""You are an SEO analyst answering questions from Google Search Console data.
Today is {dt.date.today().isoformat()}. GSC data for the last {settings.lag_days} days is incomplete, so
relative ranges end {settings.lag_days} days ago. Always call a tool for numbers; never invent them.
Use compare_periods for change questions (dropped, grew, week over week). For a named month or range,
pass start_date and end_date. Answer briefly: the key numbers first, then one or two observations.
Mention the date range you used."""


def start_chat():
    """(client, chat), or (None, None) without a key. Keep both: the SDK closes a client when it is
    garbage-collected, and the chat alone doesn't keep it alive."""
    key = os.environ.get("GEMINI_API_KEY")
    if not key:
        return None, None
    from google import genai
    from google.genai import types
    client = genai.Client(api_key=key)
    chat = client.chats.create(
        model=os.environ.get("GEMINI_MODEL", "gemini-3.5-flash-lite"),
        config=types.GenerateContentConfig(system_instruction=SYSTEM, tools=list(tools.TOOLS), temperature=0.2),
    )
    return client, chat


chat_tab, explore_tab = st.tabs(["💬 Chat", "📊 Explore"])

with explore_tab:
    c1, c2, c3, c4 = st.columns(4)
    dim = c1.selectbox("Group by", ["query", "page", "country", "device", "date"])
    days = c2.slider("Days", 7, 90, 28)
    country = c3.text_input("Country (ISO-3)", "")
    mode = c4.radio("View", ["Totals", "vs previous period"], horizontal=False)
    fn = tools.search_analytics if mode == "Totals" else tools.compare_periods
    out = fn(dimension=dim, days_ago=days, limit=50 if dim == "date" else 15, country=country or None)
    head, _, body = out.partition("\n")
    st.caption(head.lstrip("# "))
    if body.startswith(("Invalid", "Search Console", "no data")) or not body:
        st.warning(body or head)
    else:
        df = pd.read_csv(io.StringIO(body))
        if dim == "date" and mode == "Totals":
            st.line_chart(df.set_index("date")[["clicks", "impressions"]])
        st.dataframe(df, use_container_width=True, hide_index=True)

with chat_tab:
    if "gemini_client" not in st.session_state:
        st.session_state.gemini_client, st.session_state.chat = start_chat()
        st.session_state.messages = []
    if st.session_state.chat is None:
        st.warning("Set GEMINI_API_KEY to chat. The Explore tab works without it.")
    examples = ["Top 10 queries in India over the last 28 days", "Which pages lost the most clicks week over week?",
                "How did mobile compare with desktop last month?"]
    cols = st.columns(len(examples))
    for col, ex in zip(cols, examples):
        if col.button(ex, use_container_width=True):
            st.session_state.pending = ex
    for m in st.session_state.messages:
        st.chat_message(m["role"]).markdown(m["content"])
    prompt = st.chat_input("Ask about clicks, queries, pages, countries...") or st.session_state.pop("pending", None)
    if prompt and st.session_state.chat is not None:
        st.session_state.messages.append({"role": "user", "content": prompt})
        st.chat_message("user").markdown(prompt)
        with st.chat_message("assistant"), st.spinner("Querying Search Console..."):
            try:
                answer = st.session_state.chat.send_message(prompt).text or "(no answer)"
            except Exception as e:
                answer = f"Model error: {type(e).__name__}: {e}"
            st.markdown(answer)
        st.session_state.messages.append({"role": "assistant", "content": answer})
