import asyncio
import io
import json
import logging

import pytest

from app.logging_conf import (REDACTED, JsonFormatter, RedactionFilter, RequestIdMiddleware, redact_text,
                              redact_value, setup_logging)

RAW = ["0300-1234567", "03001234567", "0300 1234567", "+92 300 1234567", "+923001234567", "923001234567",
       "35202-1234567-1", "3520212345671", "ali@example.com", "eyJhbGciOiJIUzI1NiJ9.eyJzaG9wIjoxfQ.abc123xyz"]


@pytest.mark.parametrize("raw", RAW)
def test_sensitive_values_are_masked(raw):
    out = redact_text(f"customer reached at {raw} today")
    assert raw not in out and "[" in out


def test_bearer_and_password_masked():
    assert "abc.def" not in redact_text("Authorization: Bearer abc.def-123")
    assert "hunter2" not in redact_text('login failed password=hunter2 user=madina01')
    assert "hunter2" not in redact_text('{"password": "hunter2", "login_id": "madina01"}')
    assert "madina01" in redact_text('{"password": "hunter2", "login_id": "madina01"}')  # non secret stays


def test_normal_text_and_money_survive():
    s = "Sale 12 saved total Rs. 5,400 for C001 at 2026-12-15 10:30"
    assert redact_text(s) == s


def test_extra_fields_masked_by_key_and_value():
    d = redact_value({"phone": "0300-1234567", "note": "call 0300-1234567", "amount": 450, "nested": {"token": "x"}})
    assert d["phone"] == REDACTED and "0300" not in d["note"] and d["amount"] == 450
    assert d["nested"]["token"] == REDACTED


def _logger(name):
    buf = io.StringIO()
    h = logging.StreamHandler(buf)
    h.setFormatter(JsonFormatter())
    h.addFilter(RedactionFilter())
    lg = logging.getLogger(name)
    lg.handlers, lg.propagate = [h], False
    lg.setLevel(logging.INFO)
    return lg, buf


def test_json_line_has_no_raw_secrets_even_in_exceptions():
    lg, buf = _logger("t.json")
    try:
        raise ValueError("bad number 0300-1234567 for ali@example.com")
    except ValueError:
        lg.error("failed for 03001234567", exc_info=True, extra={"cnic": "35202-1234567-1", "shop_id": 7})
    line = buf.getvalue()
    for raw in ("0300-1234567", "03001234567", "ali@example.com", "35202-1234567-1"):
        assert raw not in line
    rec = json.loads(line)
    assert rec["level"] == "ERROR" and rec["shop_id"] == 7 and "request_id" in rec


async def _app(scope, receive, send):
    await receive()
    await send({"type": "http.response.start", "status": 201, "headers": [(b"content-type", b"text/plain")]})
    await send({"type": "http.response.body", "body": b"secret body 0300-1234567"})


def _call(app, headers=(), path="/customers", query=b"phone=03001234567"):
    sent = []

    async def receive():
        return {"type": "http.request", "body": b'{"password":"hunter2"}'}

    async def send(m):
        sent.append(m)

    scope = {"type": "http", "method": "POST", "path": path, "query_string": query, "headers": list(headers)}
    asyncio.run(app(scope, receive, send))
    return sent


def test_middleware_sets_header_and_logs_metadata_only():
    lg, buf = _logger("t.req")
    sent = _call(RequestIdMiddleware(_app, "t.req"))
    hdrs = dict(sent[0]["headers"])
    assert sent[0]["status"] == 201 and len(hdrs[b"x-request-id"]) >= 8
    log = json.loads(buf.getvalue())
    assert log["method"] == "POST" and log["path"] == "/customers" and log["status"] == 201
    assert "duration_ms" in log and log["request_id"] == hdrs[b"x-request-id"].decode()
    text = buf.getvalue()
    assert "hunter2" not in text and "secret body" not in text and "03001234567" not in text


def test_middleware_accepts_safe_incoming_id_and_replaces_unsafe():
    lg, _ = _logger("t.req2")
    ok = dict(_call(RequestIdMiddleware(_app, "t.req2"), [(b"x-request-id", b"abc12345-def")])[0]["headers"])
    assert ok[b"x-request-id"] == b"abc12345-def"
    bad = dict(_call(RequestIdMiddleware(_app, "t.req2"), [(b"x-request-id", b"x\r\nSet-Cookie: a")])[0]["headers"])
    assert bad[b"x-request-id"] != b"x\r\nSet-Cookie: a" and b"\n" not in bad[b"x-request-id"]


def test_path_with_phone_is_masked_and_errors_are_logged_as_500():
    lg, buf = _logger("t.req3")

    async def boom(scope, receive, send):
        raise RuntimeError("down")

    with pytest.raises(RuntimeError):
        _call(RequestIdMiddleware(boom, "t.req3"), path="/customers/03001234567")
    log = json.loads(buf.getvalue())
    assert log["status"] == 500 and "03001234567" not in buf.getvalue()


def test_setup_logging_is_idempotent_and_adds_middleware_once():
    class FakeApp:
        def __init__(self):
            self.added = []

        def add_middleware(self, cls, **kw):
            self.added.append(cls)

    root = logging.getLogger()
    saved = root.handlers[:]
    try:
        app = FakeApp()
        setup_logging(app)
        setup_logging(app)
        setup_logging()
        assert app.added == [RequestIdMiddleware]
        assert sum(getattr(h, "_dukandar", False) for h in root.handlers) == 1
    finally:
        root.handlers = saved
