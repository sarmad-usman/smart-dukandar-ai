"""Structured JSON logging with redaction, plus a request-id middleware. Standard library only.

    from app.logging_conf import setup_logging
    setup_logging(app)        # app is optional; with a FastAPI/Starlette app it also adds RequestIdMiddleware

Privacy rules: logs never contain request or response bodies, query strings, phone numbers, CNICs, emails,
bearer tokens or passwords. Redaction runs on the message, on exception text and on every extra field.
"""
import contextvars
import json
import logging
import os
import re
import sys
import time
import uuid

REDACTED = "[redacted]"
request_id_var: contextvars.ContextVar[str] = contextvars.ContextVar("request_id", default="-")

_PATTERNS = [
    (re.compile(r"(?<!\d)\d{5}-\d{7}-\d(?!\d)"), "[cnic]"),
    (re.compile(r"(?<!\d)\d{13}(?!\d)"), "[cnic]"),
    (re.compile(r"(?<![\w.])(?:\+|00)?92[-\s]?3\d{2}[-\s]?\d{7}(?!\d)"), "[phone]"),
    (re.compile(r"(?<!\d)03\d{2}[-\s]?\d{7}(?!\d)"), "[phone]"),
    (re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+"), "[email]"),
    (re.compile(r"(?i)\bbearer\s+[A-Za-z0-9._~+/=-]+"), "Bearer " + REDACTED),
    (re.compile(r"\beyJ[A-Za-z0-9_-]{5,}\.[A-Za-z0-9_-]{5,}\.[A-Za-z0-9_-]*"), "[jwt]"),
    (re.compile(r"(?i)(\"?(?:password|passwd|pwd|secret|api[_-]?key|token|authorization)\"?\s*[:=]\s*)(\"[^\"]*\"|'[^']*'|[^\s,;&}]+)"),
     r"\1" + REDACTED),
]
_SENSITIVE_KEYS = re.compile(r"(?i)password|passwd|pwd|secret|api[_-]?key|token|authorization|cookie|phone|mobile|cnic|email")
_STANDARD = set(logging.LogRecord("x", 0, "x", 0, "", (), None).__dict__) | {"message", "asctime", "taskName"}


def redact_text(text: str) -> str:
    for pat, repl in _PATTERNS:
        text = pat.sub(repl, text)
    return text


def redact_value(value, key: str = ""):
    if key and _SENSITIVE_KEYS.search(key):
        return REDACTED
    if isinstance(value, str):
        return redact_text(value)
    if isinstance(value, dict):
        return {str(k): redact_value(v, str(k)) for k, v in value.items()}
    if isinstance(value, (list, tuple, set)):
        return [redact_value(v) for v in value]
    return value


class RedactionFilter(logging.Filter):
    def filter(self, record: logging.LogRecord) -> bool:
        record.msg = redact_text(record.getMessage())
        record.args = ()
        for k in list(record.__dict__):
            if k not in _STANDARD:
                record.__dict__[k] = redact_value(record.__dict__[k], k)
        if record.exc_info and not record.exc_text:
            record.exc_text = logging.Formatter().formatException(record.exc_info)
        if record.exc_text:
            record.exc_text = redact_text(record.exc_text)
        return True


class JsonFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        out = {"ts": time.strftime("%Y-%m-%dT%H:%M:%S", time.gmtime(record.created)) + "Z",
               "level": record.levelname, "logger": record.name, "msg": redact_text(record.getMessage()),
               "request_id": request_id_var.get()}
        for k, v in record.__dict__.items():
            if k not in _STANDARD:
                out[k] = redact_value(v, k)
        if record.exc_info or record.exc_text:
            text = record.exc_text or self.formatException(record.exc_info)
            out["exc"] = redact_text(text)
        return json.dumps(out, ensure_ascii=False, default=str)


def setup_logging(app=None, level: str | None = None) -> None:
    """Idempotent. Installs one JSON stdout handler with redaction; adds the middleware when given an app."""
    root = logging.getLogger()
    root.setLevel((level or os.environ.get("DUKANDAR_LOG_LEVEL", "INFO")).upper())
    if not any(getattr(h, "_dukandar", False) for h in root.handlers):
        handler = logging.StreamHandler(sys.stdout)
        handler._dukandar = True
        handler.setFormatter(JsonFormatter())
        handler.addFilter(RedactionFilter())
        root.handlers = [handler]
    logging.getLogger("uvicorn.access").setLevel(logging.WARNING)  # our middleware logs requests, without queries
    if app is not None and hasattr(app, "add_middleware") and not getattr(app, "_dukandar_logging", False):
        app.add_middleware(RequestIdMiddleware)
        app._dukandar_logging = True


_SAFE_ID = re.compile(r"^[A-Za-z0-9_-]{8,64}$")


class RequestIdMiddleware:
    """Plain ASGI middleware. Sets X-Request-ID and logs method, path, status and duration. Never bodies or queries."""

    def __init__(self, app, logger_name: str = "dukandar.request"):
        self.app = app
        self.log = logging.getLogger(logger_name)

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            return await self.app(scope, receive, send)
        incoming = dict(scope.get("headers") or []).get(b"x-request-id", b"").decode("latin-1")
        rid = incoming if _SAFE_ID.match(incoming) else uuid.uuid4().hex[:16]
        token = request_id_var.set(rid)
        status = {"code": 500}
        started = time.perf_counter()

        async def send_wrapper(message):
            if message["type"] == "http.response.start":
                status["code"] = message["status"]
                message = {**message, "headers": [*message.get("headers", []), (b"x-request-id", rid.encode())]}
            await send(message)

        try:
            await self.app(scope, receive, send_wrapper)
        finally:
            self.log.info("request", extra={"method": scope.get("method"), "path": scope.get("path"),
                                            "status": status["code"],
                                            "duration_ms": round((time.perf_counter() - started) * 1000, 1)})
            request_id_var.reset(token)
