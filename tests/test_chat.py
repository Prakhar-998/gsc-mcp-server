"""The chat must survive several messages. The Gemini SDK closes a Client when it is garbage-collected, and a
chat doesn't keep its Client alive, so an app that stores only the chat fails with "client has been closed"."""
import gc
import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from types import SimpleNamespace

import pytest

pytest.importorskip("streamlit")
genai = pytest.importorskip("google.genai")
from streamlit.testing.v1 import AppTest  # noqa: E402


class FakeClient:
    """Closes itself when collected, like genai.Client, and its chats share only the connection."""

    def __init__(self, **kwargs):
        self.connection = SimpleNamespace(closed=False)
        self.chats = SimpleNamespace(create=lambda connection=self.connection, **kw: FakeChat(connection))

    def close(self):
        self.connection.closed = True

    def __del__(self):
        self.close()


class FakeChat:
    def __init__(self, connection):
        self.connection = connection
        self.sent = 0

    def send_message(self, text):
        if self.connection.closed:
            raise RuntimeError("Cannot send a request, as the client has been closed.")
        self.sent += 1
        return SimpleNamespace(text=f"answer {self.sent} to: {text}")


class FakeGemini(BaseHTTPRequestHandler):
    """Answers with the number of turns it was sent, so lost history shows up too. Asked for "India", it first
    calls a tool, then answers with what the tool returned."""

    def do_POST(self):
        request = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        last = request["contents"][-1]["parts"][0]
        if "functionResponse" in last:
            part = {"text": json.dumps(last["functionResponse"]["response"])}
        elif "India" in last["text"]:
            part = {"functionCall": {"name": "search_analytics",
                                     "args": {"dimension": "query", "country": "IND", "days_ago": 28, "limit": 10}}}
        else:
            part = {"text": f"turns: {len(request['contents'])}"}
        body = json.dumps({"candidates": [{"content": {"role": "model", "parts": [part]},
                                           "finishReason": "STOP"}]}).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *args):
        pass


@pytest.fixture
def gemini_url():
    server = ThreadingHTTPServer(("127.0.0.1", 0), FakeGemini)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{server.server_port}"
    server.shutdown()
    server.server_close()


def ask(monkeypatch, *questions):
    """Send the questions one after another in one session; returns the app's answers."""
    monkeypatch.setenv("GEMINI_API_KEY", "test-key")
    monkeypatch.delenv("APP_PASSWORD", raising=False)
    at = AppTest.from_file("../app/streamlit_app.py", default_timeout=30).run()
    for question in questions:
        gc.collect()
        at.chat_input[0].set_value(question).run()
        assert not at.exception
    return [m["content"] for m in at.session_state.messages if m["role"] == "assistant"]


def test_two_messages_in_a_row_with_a_fake_client(monkeypatch):
    monkeypatch.setattr(genai, "Client", FakeClient)
    assert ask(monkeypatch, "first", "second") == ["answer 1 to: first", "answer 2 to: second"]


def test_two_messages_in_a_row_with_the_real_sdk(monkeypatch, gemini_url):
    """The pinned SDK itself, talking to a local server: catches a change in how it closes clients."""
    monkeypatch.setenv("GOOGLE_GEMINI_BASE_URL", gemini_url)
    assert ask(monkeypatch, "first", "second") == ["turns: 1", "turns: 3"]


def test_the_sdk_can_call_the_tools_with_arguments(monkeypatch, gemini_url):
    """The SDK checks arguments against the tools' type hints, and fails if the hints are strings."""
    monkeypatch.setenv("GOOGLE_GEMINI_BASE_URL", gemini_url)
    [answer] = ask(monkeypatch, "Top 10 queries in India over the last 28 days")
    result = json.loads(answer)["result"]
    assert "2026-05-17" in result and "2026-06-13" in result  # 28 days, ending 2 days before the fixed today
    assert "10 rows by query" in result
