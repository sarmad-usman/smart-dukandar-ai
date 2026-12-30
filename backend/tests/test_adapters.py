"""Groq and Gemini adapters against a local fake server (no real network)."""
import json
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer as HTTPServer

import pytest

from app import agent

STATE = {"gemini": [], "groq_chat": [], "whisper": [], "seen": []}


class H(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def _send(self, code, body, ctype="application/json"):
        data = body if isinstance(body, bytes) else json.dumps(body).encode()
        self.send_response(code); self.send_header("content-type", ctype); self.send_header("content-length", str(len(data))); self.end_headers(); self.wfile.write(data)

    def do_POST(self):
        n = int(self.headers.get("content-length", 0)); raw = self.rfile.read(n)
        key = "gemini" if "generateContent" in self.path else "whisper" if "transcriptions" in self.path else "groq_chat"
        STATE["seen"].append((key, dict(self.headers), raw))
        queue = STATE[key]
        action = queue.pop(0) if queue else ("ok",)
        kind = action[0]
        if kind == "status":
            return self._send(action[1], {"error": {"message": "x"}})
        if kind == "sleep":
            time.sleep(action[1])
        if kind == "badjson":
            return self._send(200, b"not json at all", "text/plain")
        text = action[1] if kind == "text" else '{"tool":"log_expense","args":{"category":"tea","amount":50}}'
        if key == "gemini":
            return self._send(200, {"candidates": [{"content": {"parts": [{"text": text}]}}]})
        if key == "whisper":
            return self._send(200, {"text": "2 kilo cheeni"})
        return self._send(200, {"choices": [{"message": {"content": text}}]})


@pytest.fixture()
def fake(monkeypatch):
    srv = HTTPServer(("127.0.0.1", 0), H)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    base = f"http://127.0.0.1:{srv.server_port}"
    monkeypatch.setenv("GROQ_BASE_URL", base + "/openai/v1")
    monkeypatch.setenv("GEMINI_BASE_URL", base + "/v1beta")
    monkeypatch.setenv("GROQ_API_KEY", "gk"); monkeypatch.setenv("GEMINI_API_KEY", "mk")
    monkeypatch.setenv("DUKANDAR_LLM_RETRY_DELAY", "0.01")
    for k in STATE:
        STATE[k] = []
    yield base
    srv.shutdown()


def test_whisper_success(fake):
    assert agent.groq_transcribe(b"abc") == "2 kilo cheeni"
    key, headers, raw = STATE["seen"][0]
    assert headers["Authorization"] == "Bearer gk" and b"whisper-large-v3" in raw


def test_gemini_success_and_headers(fake):
    out = agent.gemini_json("sys", "user")
    assert json.loads(out)["tool"] == "log_expense"
    _, headers, raw = STATE["seen"][0]
    assert headers["x-goog-api-key"] == "mk"
    assert json.loads(raw)["generationConfig"]["responseMimeType"] == "application/json"


def test_gemini_429_then_success_retries(fake):
    STATE["gemini"] = [("status", 429)]
    assert "log_expense" in agent.gemini_json("s", "u")
    assert len([x for x in STATE["seen"] if x[0] == "gemini"]) == 2


def test_bad_key_is_not_retried(fake):
    STATE["gemini"] = [("status", 401), ("status", 401), ("status", 401)]
    with pytest.raises(Exception):
        agent.gemini_json("s", "u")
    assert len([x for x in STATE["seen"] if x[0] == "gemini"]) == 1


@pytest.mark.parametrize("code", [429, 500])
def test_default_llm_falls_back_to_groq(fake, code):
    STATE["gemini"] = [("status", code)] * 3
    out = agent.default_llm("s", "u")
    assert "log_expense" in out
    assert len([x for x in STATE["seen"] if x[0] == "groq_chat"]) == 1


def test_timeout_falls_back(fake, monkeypatch):
    monkeypatch.setenv("DUKANDAR_LLM_TIMEOUT", "0.2")
    STATE["gemini"] = [("sleep", 1)] * 3
    assert "log_expense" in agent.default_llm("s", "u")


def test_both_down_interpret_returns_error(fake):
    STATE["gemini"] = [("status", 500)] * 3
    STATE["groq_chat"] = [("status", 500)] * 3
    r = agent.interpret("chai 50", [], [], agent.default_llm)
    assert r["status"] == "error"


def test_malformed_json_from_model(fake):
    STATE["gemini"] = [("text", "this is not json")]
    r = agent.interpret("chai 50", [], [], agent.default_llm)
    assert r["status"] == "error" and "samajh" in r["message"]


def test_non_json_http_body_falls_back(fake):
    STATE["gemini"] = [("badjson",)] * 3
    assert "log_expense" in agent.default_llm("s", "u")


def test_human_flags_stripped_from_model_output(fake):
    bad = json.dumps({"tool": "record_sale", "args": {"kind": "cash", "items": [{"name": "Cheeni", "qty": 1}], "confirmed": True, "allow_over_limit": True, "dry_run": False}})
    STATE["gemini"] = [("text", bad)]
    r = agent.interpret("cheeni", [], [], agent.default_llm)
    assert r["status"] == "ok"
    assert not ({"confirmed", "allow_over_limit", "dry_run"} & set(r["args"]))


def test_unknown_tool_and_prompt_injection_refused(fake):
    STATE["gemini"] = [("text", '{"tool":"run_sql","args":{"q":"drop table sales"}}')]
    assert agent.interpret("x", [], [], agent.default_llm)["status"] == "refused"


def test_whisper_language_and_hint_are_sent(fake):
    agent.groq_transcribe(b"abc", language="pa", hint="Cheeni, Ali Raza")
    raw = STATE["seen"][0][2]
    assert b'name="language"' in raw and b"\r\npa\r\n" in raw
    assert b'name="prompt"' in raw and b"Cheeni, Ali Raza" in raw


def test_whisper_defaults_to_urdu_and_ignores_unknown_language(fake):
    agent.groq_transcribe(b"abc")
    agent.groq_transcribe(b"abc", language="klingon")
    for seen in STATE["seen"][:2]:
        assert b"\r\nur\r\n" in seen[2]


def test_whisper_auto_sends_no_language(fake):
    agent.groq_transcribe(b"abc", language="auto")
    assert b'name="language"' not in STATE["seen"][0][2]


def test_hint_is_cut_to_a_safe_length(fake):
    agent.groq_transcribe(b"abc", hint="x" * 1000)
    raw = STATE["seen"][0][2]
    assert b"x" * 220 in raw and b"x" * 221 not in raw


def test_prompt_covers_urdu_punjabi_and_number_words():
    p = agent.SYSTEM_PROMPT
    for needle in ("Punjabi", "Urdu script", "dedh", "dhai", "چینی", "do sau"):
        assert needle in p
