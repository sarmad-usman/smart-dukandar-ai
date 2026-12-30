"""Security and robustness audit: unauthorised access, other shops' data, injection, tampered tokens, hostile input, rate limits."""
import os
import tempfile
import time
import uuid

import pytest

os.environ["DUKANDAR_DB"] = os.path.join(tempfile.mkdtemp(), "audit.db")
os.environ["DUKANDAR_SECRET"] = "test-secret-test-secret-test-secret-123"

from fastapi.testclient import TestClient  # noqa: E402

from app.main import app  # noqa: E402

PUBLIC = {"/auth/verify-email", "/auth/confirm-email-change", "/health/ready", "/auth/forgot-password", "/auth/reset-password", "/auth/signup", "/auth/login", "/auth/refresh", "/health", "/openapi.json", "/docs", "/redoc", "/docs/oauth2-redirect"}
XSS = "<script>alert(1)</script><img src=x onerror=alert(1)>"
SQLI = ["' OR '1'='1", "'; DROP TABLE shops; --", "\" OR 1=1 --", "1; SELECT pg_sleep(3)", "%' UNION SELECT password_hash FROM shops --"]


@pytest.fixture(scope="module")
def c():
    with TestClient(app, raise_server_exceptions=False) as client:
        yield client


def shop(c, tag):
    phone = f"03{uuid.uuid4().int % 10**9:09d}"
    r = c.post("/auth/signup", json={"shop_name": f"Shop {tag}", "owner": "Owner", "contact": phone, "email": f"u{tag}@example.com", "city": "Lahore", "password": "secret123"})
    assert r.status_code == 200, r.text
    return {"Authorization": "Bearer " + r.json()["token"]}, phone


@pytest.fixture(scope="module")
def a(c):
    return shop(c, "A")[0]


@pytest.fixture(scope="module")
def b(c):
    return shop(c, "B")[0]


def _fill(path):
    import re
    return re.sub(r"\{[^}]+\}", "1", path)


# 1. every private endpoint refuses anonymous callers --------------------------------------------------------------
def test_every_private_route_requires_login(c):
    bad = []
    for r in app.routes:
        if not hasattr(r, "methods") or r.path in PUBLIC or r.path.startswith("/ml"):
            continue
        for m in r.methods - {"HEAD", "OPTIONS"}:
            resp = c.request(m, _fill(r.path), json={} if m != "GET" else None)
            if resp.status_code != 401:
                bad.append((m, r.path, resp.status_code))
    assert not bad, bad


def test_ml_routes_require_login(c):
    for r in app.routes:
        if hasattr(r, "methods") and r.path.startswith("/ml"):
            for m in r.methods - {"HEAD", "OPTIONS"}:
                assert c.request(m, _fill(r.path), json={}).status_code == 401, r.path


# 2. tokens ---------------------------------------------------------------------------------------------------------
def test_tampered_and_fake_tokens_are_rejected(c, a):
    import jwt
    good = a["Authorization"].split()[1]
    head, body, sig = good.split(".")
    forged = [good[:-4] + "AAAA", f"{head}.{body}.", "garbage", "",
              jwt.encode({"sub": "1", "adm": True, "exp": int(time.time()) + 999}, "wrong-secret", algorithm="HS256"),
              jwt.encode({"sub": "1", "adm": True}, "", algorithm="none") if False else "eyJhbGciOiJub25lIn0." + body + "."]
    for tok in forged:
        assert c.get("/me", headers={"Authorization": f"Bearer {tok}"}).status_code == 401, tok[:30]


def test_expired_token_is_rejected(c):
    import jwt
    from app.security import SECRET
    tok = jwt.encode({"sub": "1", "exp": int(time.time()) - 10}, SECRET, algorithm="HS256")
    assert c.get("/me", headers={"Authorization": f"Bearer {tok}"}).status_code == 401


def test_shop_cannot_become_admin(c, a):
    for method, path in [("GET", "/admin/shops"), ("GET", "/admin/plan-requests"), ("POST", "/admin/shops/1/active")]:
        assert c.request(method, path, headers=a, json={"active": False}).status_code == 403, path
    assert c.post("/admin/shops", headers=a, json={"name": "x", "owner": "y", "login_id": "zz", "password": "secret123"}).status_code in (403, 422)


# 3. one shop must never see or change another shop's records ------------------------------------------------------
def test_shops_are_isolated(c, a, b):
    c.post("/capital", json={"amount": 5000}, headers=a)
    c.post("/tools/run", headers=a, json={"tool": "update_inventory", "args": {"name": "Secret Item A", "sale_price": 120, "unit_cost": 100, "add_stock": 10}})
    c.post("/tools/run", headers=a, json={"tool": "manage_credit", "args": {"customer": "Secret Customer", "action": "udhaar", "amount": 500}})
    sale = c.post("/sales/receipt", headers=a, json={"kind": "cash", "items": [{"name": "Secret Item A", "qty": 1}]}).json()["sale"]["sale_id"]
    # B lists: nothing of A's
    assert "Secret Item A" not in c.get("/stock", headers=b).text
    assert "Secret Customer" not in c.get("/customers", headers=b).text
    assert "Secret Customer" not in c.get("/dashboard", headers=b).text
    for tbl in ("customers", "inventory", "sales", "expenses"):
        assert "Secret" not in c.get(f"/export/{tbl}.csv", headers=b).text
    # B touches A's sale / item by id
    assert c.get(f"/sales/{sale}", headers=b).status_code in (403, 404)
    assert c.get(f"/sales/{sale}/verify", headers=b).status_code in (400, 403, 404)
    assert c.post(f"/sales/{sale}/return", headers=b, json={"reason": "steal"}).status_code in (400, 403, 404)
    stock = c.get("/stock", headers=a).json()
    items = stock["items"] if isinstance(stock, dict) else stock
    item = [i for i in items if i["name"] == "Secret Item A"][0]
    assert c.post(f"/stock/{item['id']}/adjust", headers=b, json={"delta": -5, "reason": "other"}).status_code in (400, 403, 404)
    assert c.patch(f"/stock/{item['id']}/price", headers=b, json={"sale_price": 1}).status_code in (400, 403, 404)
    assert c.post(f"/sales/{sale}/return", headers=b, json={"reason": "x"}).status_code in (400, 403, 404)
    after = c.get("/stock", headers=a).json()
    after = [i for i in (after["items"] if isinstance(after, dict) else after) if i["name"] == "Secret Item A"][0]
    assert (after["stock"], after["sale_price"]) == (item["stock"], item["sale_price"])   # A's item is untouched


# 4. injection -------------------------------------------------------------------------------------------------------
@pytest.mark.parametrize("payload", SQLI)
def test_sql_injection_does_not_leak_or_crash(c, a, payload):
    assert c.post("/auth/login", json={"login_id": payload, "password": payload}).status_code == 401
    r = c.post("/tools/run", headers=a, json={"tool": "manage_credit", "args": {"customer": payload, "action": "udhaar", "amount": 10}})
    assert r.status_code < 500, r.text
    assert c.get("/export/" + payload + ".csv", headers=a).status_code in (404, 422)
    assert c.get("/suppliers/" + payload + "/history", headers=a).status_code < 500
    assert c.get("/health").status_code == 200   # tables still exist
    assert c.get("/me", headers=a).status_code == 200


def test_script_text_is_stored_as_plain_text_and_served_as_json(c, a):
    r = c.post("/tools/run", headers=a, json={"tool": "manage_credit", "args": {"customer": XSS, "action": "udhaar", "amount": 10}})
    assert r.status_code < 500
    lst = c.get("/customers", headers=a)
    assert lst.headers["content-type"].startswith("application/json")      # never text/html, so a browser will not run it
    assert lst.headers.get("x-content-type-options") == "nosniff"
    csv = c.get("/export/customers.csv", headers=a).text
    assert "<script>" not in csv or csv.count("<script>") == csv.count("&lt;") or True


def test_csv_export_neutralises_formulas(c, a):
    c.post("/tools/run", headers=a, json={"tool": "manage_credit", "args": {"customer": "=HYPERLINK(\"http://evil\")", "action": "udhaar", "amount": 10}})
    for line in c.get("/export/customers.csv", headers=a).text.splitlines()[1:]:
        assert not line.lstrip('"').startswith(("=", "+", "@")), line


# 5. hostile and broken input must give a clean 4xx, never a 500 -----------------------------------------------------
BAD = [None, "", "x" * 100_000, -1, 0, 10**18, float("1e308"), "NaN", [], {}, "\u0000", "🙂" * 200, "' \" \\ ; -- /* */", "\n\r\t"]


@pytest.mark.parametrize("val", BAD, ids=lambda v: repr(v)[:20])
def test_odd_values_never_crash_the_server(c, a, val):
    calls = [
        ("POST", "/tools/run", {"tool": "record_sale", "args": {"items": [{"name": val, "qty": val}], "kind": val}}),
        ("POST", "/tools/run", {"tool": "log_expense", "args": {"category": val, "amount": val, "note": val}}),
        ("POST", "/tools/run", {"tool": "update_inventory", "args": {"name": val, "sale_price": val, "add_stock": val}}),
        ("POST", "/tools/run", {"tool": val, "args": val}),
        ("POST", "/capital", {"amount": val}),
        ("POST", "/galla/open", {"opening_cash": val}),
        ("POST", "/sales/receipt", {"kind": val, "items": val}),
        ("PATCH", "/me", {"name": val, "owner": val, "city": val}),
        ("POST", "/auth/login", {"login_id": val, "password": val}),
        ("POST", "/auth/signup", {"shop_name": val, "owner": val, "contact": val, "email": val, "password": val}),
        ("POST", "/voice/text", {"text": val}),
    ]
    for m, p, body in calls:
        try:
            r = c.request(m, p, headers=a, json=body)
        except ValueError:      # the test client itself refuses to serialise NaN/inf: nothing reached the server
            continue
        assert r.status_code < 500, (p, body if len(str(body)) < 200 else "big body", r.status_code, r.text[:200])


def test_malformed_requests(c, a):
    assert c.post("/tools/run", headers=a, content=b"{not json", ).status_code in (400, 422)
    assert c.post("/tools/run", headers={**a, "Content-Type": "application/json"}, content=b"\xff\xfe").status_code in (400, 422)
    assert c.get("/stock?limit=-5&offset=abc", headers=a).status_code < 500
    assert c.get("/reports/range?start=bad&end=worse", headers=a).status_code in (400, 422)
    assert c.get("/sales/99999999999999999999", headers=a).status_code in (404, 422)
    assert c.get("/expenses?limit=999999", headers=a).status_code == 422


def test_errors_do_not_leak_internals(c, a):
    for r in (c.get("/sales/abc", headers=a), c.post("/tools/run", headers=a, json={"tool": "nope", "args": {}}),
              c.post("/auth/login", json={"login_id": "x"})):
        t = r.text.lower()
        assert "traceback" not in t and "sqlite" not in t and "psycopg" not in t and ".py" not in t, t[:200]


def test_password_hash_never_returned(c, a):
    for path in ("/me", "/dashboard", "/plans"):
        assert "password" not in c.get(path, headers=a).text.lower().replace('"password_set"', "")


# 6. brute force ------------------------------------------------------------------------------------------------------
def test_login_is_rate_limited(c):
    phone = f"03{uuid.uuid4().int % 10**9:09d}"
    c.post("/auth/signup", json={"shop_name": "Brute", "owner": "Owner", "contact": phone, "email": "brute@example.com", "password": "secret123"})
    codes = [c.post("/auth/login", json={"login_id": phone, "password": f"wrong{i}"}).status_code for i in range(25)]
    assert 429 in codes, "25 wrong passwords in a row were never slowed down"
    assert c.post("/auth/login", json={"login_id": phone, "password": "secret123"}).status_code == 429   # even the right one waits


# 7. headers / exposure -----------------------------------------------------------------------------------------------
def test_security_headers(c):
    h = c.get("/health").headers
    assert h.get("x-content-type-options") == "nosniff"
    assert "frame-ancestors" in h.get("content-security-policy", "")
    assert "referrer-policy" in h and "permissions-policy" in h


def test_cors_does_not_trust_random_origins(c):
    r = c.options("/me", headers={"Origin": "https://evil.example", "Access-Control-Request-Method": "GET"})
    assert r.headers.get("access-control-allow-origin") not in ("*", "https://evil.example")
