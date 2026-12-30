"""Every message raised in the code must have an English and an Urdu text, so a new Roman Urdu error cannot reach the
screen untranslated. Scans the source with ast: ToolError(...), HTTPException(...), _taken(...) and the agent's
{"status": "error"/"refused", "message"/"reason": ...} replies."""
import ast
import re
from pathlib import Path

from app import messages

APP = Path(__file__).resolve().parents[1] / "app"
URDU = re.compile("[\u0600-\u06ff]")


def _text(node):
    """The literal text of a string expression, with f-string values replaced by 'X'; None if it is not a literal."""
    if isinstance(node, ast.Constant) and isinstance(node.value, str):
        return node.value
    if isinstance(node, ast.JoinedStr):
        return "".join(v.value if isinstance(v, ast.Constant) else "X" for v in node.values)
    if isinstance(node, ast.BinOp) and isinstance(node.op, ast.Add):
        left = _text(node.left)
        return None if left is None else left + (_text(node.right) or "X")
    return None


def _found():
    out = []
    for f in sorted(APP.glob("*.py")):
        if f.name == "messages.py":
            continue
        for node in ast.walk(ast.parse(f.read_text(encoding="utf-8"))):
            if isinstance(node, ast.Call) and getattr(node.func, "id", "") in ("ToolError", "HTTPException", "_taken"):
                name = node.func.id
                idx = 0 if name == "ToolError" else 1
                if len(node.args) > idx:
                    arg = node.args[idx]
                    cands = [arg]
                    if isinstance(arg, ast.Dict):
                        cands = [v for k, v in zip(arg.keys, arg.values) if isinstance(k, ast.Constant) and k.value == "message"]
                    for c in cands:
                        t = _text(c)
                        if t is not None:
                            out.append((f.name, node.lineno, t))
            if isinstance(node, ast.Dict):
                keys = {k.value: v for k, v in zip(node.keys, node.values) if isinstance(k, ast.Constant)}
                st = keys.get("status")
                if isinstance(st, ast.Constant) and st.value in ("error", "refused"):
                    for k in ("message", "reason"):
                        t = _text(keys[k]) if k in keys else None
                        if t is not None:
                            out.append((f.name, node.lineno, t))
    return [x for x in out if not x[2].startswith("EXTRA:")]


def test_scanner_finds_messages():
    assert len(_found()) > 80


def test_every_message_is_in_the_catalogue():
    missing = [f"{f}:{ln}: {t!r}" for f, ln, t in _found() if not messages.has(t)]
    assert not missing, "add these to app/messages.py:\n" + "\n".join(missing)


def test_translations_are_real():
    for msg, (en, ur, ro) in {**messages.CATALOGUE, **messages.EXTRA}.items():
        assert en.strip() and ur.strip(), msg
        assert URDU.search(ur), f"Urdu text is not in Urdu script: {msg}"
        assert not URDU.search(en), msg
        if ro is not None:
            assert not URDU.search(ro), msg
    for _p, en, ur, _ro in messages.PATTERNS:
        assert URDU.search(ur) and not URDU.search(en)


def test_translate_and_header():
    m = "Password ghalat hai."
    assert messages.translate(m, "en") == "The password is wrong."
    assert URDU.search(messages.translate(m, "ur"))
    assert messages.translate(m, "roman") == m
    assert messages.translate("Type DELETE to confirm.", "roman").startswith("Tasdeeq")
    assert messages.translate("something new", "ur") == "something new"
    assert messages.translate("Stock manfi nahi ho sakta (maujood: 4).", "en") == "Stock cannot go below zero (available: 4)."
    assert "Ali" in messages.translate("Ali ka baqi sirf Rs. 40 hai.", "ur")
    assert messages.lang_from_header("UR") == "ur" and messages.lang_from_header("xx") == "en" and messages.lang_from_header(None) == "en"
    assert messages.translate_detail({"field": "email", "message": "Enter a valid e-mail address."}, "roman")["message"].startswith("Sahi")


def test_http_errors_follow_x_lang():
    from fastapi import FastAPI, HTTPException
    from fastapi.testclient import TestClient
    app = FastAPI()
    messages.install(app)

    @app.get("/boom")
    def boom():
        raise HTTPException(400, "Password ghalat hai.")

    c = TestClient(app)
    assert c.get("/boom").json()["detail"] == "Password ghalat hai."
    assert c.get("/boom", headers={"X-Lang": "en"}).json()["detail"] == "The password is wrong."
    assert c.get("/boom", headers={"X-Lang": "roman"}).json()["detail"] == "Password ghalat hai."
    assert URDU.search(c.get("/boom", headers={"X-Lang": "ur"}).json()["detail"])


def test_closing_text_follows_language():
    from app import reports
    rep = {"start": "2026-12-29", "net_profit": 500, "sales": 2000, "cogs": 1200, "expenses": 300, "cash_received": 1500, "udhaar_given": 500, "top_items": [{"name": "Chini"}]}
    assert "munafa" in reports.closing_text(rep)
    t = messages.LANG.set("en")
    try:
        assert "profit" in reports.closing_text(rep) and "munafa" not in reports.closing_text(rep)
        messages.LANG.set("ur")
        assert URDU.search(reports.closing_text(rep))
    finally:
        messages.LANG.reset(t)


def test_middleware_sets_language_for_handlers():
    from fastapi import FastAPI
    from fastapi.testclient import TestClient
    app = FastAPI()
    messages.install(app)

    @app.get("/lang")
    def lang():
        return {"lang": messages.LANG.get()}

    c = TestClient(app)
    assert c.get("/lang").json() == {"lang": None}
    assert c.get("/lang", headers={"X-Lang": "ur"}).json() == {"lang": "ur"}


def test_validation_errors_follow_x_lang():
    from fastapi import FastAPI
    from fastapi.testclient import TestClient
    from pydantic import BaseModel, Field
    app = FastAPI()
    messages.install(app)

    class In(BaseModel):
        name: str = Field(min_length=3)

    @app.post("/x")
    def x(b: In):
        return {}

    c = TestClient(app)
    en = c.post("/x", json={"name": "a"}).json()["detail"][0]["msg"]
    ur = c.post("/x", json={"name": "a"}, headers={"X-Lang": "ur"}).json()["detail"][0]["msg"]
    ro = c.post("/x", json={"name": "a"}, headers={"X-Lang": "roman"}).json()["detail"][0]["msg"]
    assert "at least 3" in en and URDU.search(ur) and "3" in ur and ro.startswith("Kam az kam 3")
    assert URDU.search(c.post("/x", json={}, headers={"X-Lang": "ur"}).json()["detail"][0]["msg"])
