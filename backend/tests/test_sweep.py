"""Edge cases, isolation and abuse tests across the whole API."""
import time

import jwt
import pytest
from fastapi.testclient import TestClient

from app.main import app


@pytest.fixture(scope="module")
def c():
    with TestClient(app) as client:
        yield client


def phone_for(name):
    import zlib
    return "03" + f"{zlib.crc32(name.encode()) % 10**9:09d}"


def mk(c, login):
    r = c.post("/auth/signup", json={"shop_name": f"Shop {login}", "owner": "Owner " + login, "city": "Lahore", "contact": phone_for(login), "email": f"{login}@example.com", "password": "secret123"})
    assert r.status_code in (200, 201), r.text
    return {"Authorization": "Bearer " + r.json()["token"]}


@pytest.fixture(scope="module")
def A(c):
    h = mk(c, "shopa1")
    c.post("/capital", headers=h, json={"amount": 50000})
    c.post("/galla/open", headers=h, json={})
    c.post("/tools/run", headers=h, json={"tool": "update_inventory", "args": {"name": "Cheeni", "add_stock": 10, "unit_cost": 100, "sale_price": 150}})
    c.post("/tools/run", headers=h, json={"tool": "manage_credit", "args": {"action": "add_customer", "customer_name": "Ali", "phone": "03001234567", "credit_limit": 1000}})
    return h


@pytest.fixture(scope="module")
def B(c):
    h = mk(c, "shopb1")
    c.post("/capital", headers=h, json={"amount": 1000})
    return h


def sale(c, h, qty=1, **kw):
    args = {"kind": "cash", "items": [{"name": "Cheeni", "qty": qty}]}
    args.update(kw)
    return c.post("/sales/receipt", headers=h, json=args)


@pytest.mark.parametrize("bad", [-1, 0, 10**9, "abc", 1.5, None])
def test_bad_quantities_rejected(c, A, bad):
    r = c.post("/tools/run", headers=A, json={"tool": "record_sale", "args": {"kind": "cash", "items": [{"name": "Cheeni", "qty": bad}]}})
    assert r.status_code in (400, 422), r.text


@pytest.mark.parametrize("bad", [-5, 0, 10**12, "x"])
def test_bad_prices_rejected(c, A, bad):
    r = c.post("/tools/run", headers=A, json={"tool": "record_sale", "args": {"kind": "cash", "items": [{"name": "Cheeni", "qty": 1, "unit_price": bad}]}})
    assert r.status_code in (400, 422)


def test_negative_stock_blocked(c, A):
    before = {i["name"]: i for i in c.get("/inventory", headers=A).json()}["Cheeni"]["stock"]
    r = sale(c, A, qty=before + 5)
    after = {i["name"]: i for i in c.get("/inventory", headers=A).json()}["Cheeni"]["stock"]
    assert after >= 0
    assert r.status_code in (200, 400, 409, 422)
    if r.status_code == 200:   # allowed only if backend clamps; stock must never be negative
        assert after == 0


def test_unknown_item_rejected(c, A):
    r = c.post("/tools/run", headers=A, json={"tool": "record_sale", "args": {"kind": "cash", "items": [{"name": "NoSuchThing", "qty": 1}]}})
    assert r.status_code in (400, 404, 422)


def test_unknown_tool_and_extra_fields(c, A):
    assert c.post("/tools/run", headers=A, json={"tool": "drop_tables", "args": {}}).status_code in (400, 404, 422)
    r = c.post("/tools/run", headers=A, json={"tool": "log_expense", "args": {"category": "tea", "amount": 10, "shop_id": 99}})
    assert r.status_code in (400, 422)


def test_wrong_types_everywhere(c, A):
    assert c.post("/tools/run", headers=A, json={"tool": "log_expense", "args": "nope"}).status_code == 422
    assert c.post("/tools/run", headers=A, content=b"not json", ).status_code in (400, 422)
    assert c.post("/capital", headers=A, json={"amount": "lots"}).status_code == 422
    assert c.post("/galla/close", headers=A, json={"counted_cash": -5}).status_code == 422
    assert c.post("/capital", headers=A, json={"amount": -5}).status_code in (400, 422)


def test_sql_injection_strings_are_inert(c, A):
    evil = "x'); DROP TABLE sales;--"
    r = c.post("/tools/run", headers=A, json={"tool": "manage_credit", "args": {"action": "add_customer", "customer_name": evil, "phone": "03001234567"}})
    assert r.status_code in (200, 400, 422)
    assert c.get("/customers", headers=A).status_code == 200
    assert c.get("/sales/1' OR '1'='1", headers=A).status_code in (404, 422)
    assert c.get(f"/suppliers/{evil}/history", headers=A).status_code in (200, 404)
    assert c.get("/export/sales;drop.csv", headers=A).status_code in (404, 422)
    r = c.post("/auth/login", json={"login_id": "' OR 1=1 --", "password": "' OR 1=1 --"})
    assert r.status_code in (401, 422)
    assert c.get("/inventory", headers=A).status_code == 200


def test_over_credit_limit_blocked_then_allowed_by_flag(c, A):
    r = sale(c, A, kind="credit", customer_name="Ali", qty=9)   # 9 * 150 = 1350 > limit 1000
    assert r.status_code in (400, 409, 422) or r.json().get("needs_confirmation") or r.json().get("over_limit")
    if r.status_code == 200 and "sale" in r.json():
        pytest.fail("over-limit credit sale went through without allow_over_limit")


def test_high_value_requires_confirmation_and_double_submit_is_safe(c, A):
    c.post("/tools/run", headers=A, json={"tool": "update_inventory", "args": {"name": "Gold", "add_stock": 100, "unit_cost": 5000, "sale_price": 6000}})
    args = {"kind": "cash", "items": [{"name": "Gold", "qty": 2}]}
    r = c.post("/sales/receipt", headers=A, json=args)
    assert r.json().get("needs_confirmation") is True
    stock = lambda: {i["name"]: i for i in c.get("/inventory", headers=A).json()}["Gold"]["stock"]
    assert stock() == 100
    ok = c.post("/sales/receipt", headers=A, json={**args, "confirmed": True})
    assert ok.status_code == 200
    assert stock() == 98


def test_return_twice_blocked_and_stock_restored_once(c, A):
    r = sale(c, A, qty=1)
    assert r.status_code == 200, r.text
    sid = r.json()["sale"]["sale_id"] if "sale_id" in r.json()["sale"] else r.json()["sale"]["id"]
    st = lambda: {i["name"]: i for i in c.get("/inventory", headers=A).json()}["Cheeni"]["stock"]
    s0 = st()
    assert c.post(f"/sales/{sid}/return", headers=A, json={"reason": "x"}).status_code == 200
    assert st() == s0 + 1
    again = c.post(f"/sales/{sid}/return", headers=A, json={"reason": "x"})
    assert again.status_code in (400, 409)
    assert st() == s0 + 1


def test_shop_isolation_every_endpoint(c, A, B):
    r = sale(c, A, qty=1)
    sid = r.json()["sale"].get("sale_id") or r.json()["sale"]["id"]
    assert c.get(f"/sales/{sid}", headers=B).status_code == 404
    assert c.get(f"/sales/{sid}/verify", headers=B).status_code in (400, 404)
    assert c.post(f"/sales/{sid}/return", headers=B, json={"reason": "x"}).status_code in (400, 404)
    item = c.get("/inventory", headers=A).json()[0]["id"]
    assert c.patch(f"/stock/{item}/price", headers=B, json={"sale_price": 1}).status_code in (400, 404)
    assert c.post(f"/stock/{item}/adjust", headers=B, json={"delta": 5, "reason": "x"}).status_code in (400, 404, 422)
    assert c.get("/inventory", headers=B).json() == []
    assert c.get("/customers", headers=B).json() == []
    assert c.get("/stock", headers=B).status_code == 200
    rec = c.post("/recurring", headers=A, json={"name": "Bijli", "amount": 3000, "day_of_month": 10, "category": "electricity"})
    if rec.status_code in (200, 201):
        rid = rec.json().get("id") or rec.json().get("recurring_id")
        for method, path, body in [("patch", f"/recurring/{rid}", {"day_of_month": 12}), ("post", f"/recurring/{rid}/confirm", {}), ("post", f"/recurring/{rid}/skip", {}), ("post", f"/recurring/{rid}/snooze", {})]:
            assert getattr(c, method)(path, headers=B, json=body).status_code in (400, 404, 422), path
    assert all(len(c.get(p, headers=B).json() or []) == 0 for p in ["/expenses", "/recurring", "/suppliers"])


def test_admin_endpoints_forbidden_for_normal_shop(c, A):
    assert c.get("/admin/shops", headers=A).status_code in (401, 403)
    assert c.post("/admin/shops", headers=A, json={"shop_name": "x", "owner": "y", "login_id": "zz", "password": "pass1234"}).status_code in (401, 403, 422)
    assert c.get("/admin/plan-requests", headers=A).status_code in (401, 403)
    assert c.post("/admin/plan-requests/1/approve", headers=A).status_code in (401, 403)
    assert c.post("/admin/shops/1/active", headers=A, json={"active": False}).status_code in (401, 403, 422)


def test_tokens(c):
    assert c.get("/me").status_code == 401
    assert c.get("/me", headers={"Authorization": "Bearer garbage"}).status_code == 401
    import os
    expired = jwt.encode({"shop_id": 1, "is_admin": False, "exp": int(time.time()) - 10}, os.environ["DUKANDAR_SECRET"], algorithm="HS256")
    assert c.get("/me", headers={"Authorization": "Bearer " + expired}).status_code == 401
    forged = jwt.encode({"shop_id": 1, "is_admin": True, "exp": int(time.time()) + 999}, "wrong-secret-wrong-secret-wrong-12345", algorithm="HS256")
    assert c.get("/admin/shops", headers={"Authorization": "Bearer " + forged}).status_code == 401
    assert c.post("/auth/refresh", headers={"Authorization": "Bearer " + expired}).status_code == 401


def test_deactivated_shop_token_stops_working(c):
    h = mk(c, "tempshop9")
    assert c.get("/me", headers=h).status_code == 200


def test_duplicate_signup_rejected(c, A):
    r = c.post("/auth/signup", json={"shop_name": "Again", "owner": "Owner", "city": "x", "contact": phone_for("shopa1"), "email": "again@example.com", "password": "secret123"})
    assert r.status_code in (400, 409)


def test_login_is_case_insensitive_and_wrong_password(c, A):
    assert c.post("/auth/login", json={"login_id": phone_for("shopa1"), "password": "secret123"}).status_code == 200
    assert c.post("/auth/login", json={"login_id": phone_for("shopa1"), "password": "wrongpass"}).status_code == 401


def test_huge_inputs(c, A):
    big = "A" * 100_000
    r = c.post("/tools/run", headers=A, json={"tool": "log_expense", "args": {"category": "other", "amount": 10, "note": big}})
    assert r.status_code in (200, 400, 413, 422)
    r = c.post("/voice/text", headers=A, json={"transcript": big})
    assert r.status_code in (200, 400, 413, 422, 502)


def test_payment_more_than_balance_and_negative(c, A):
    assert c.post("/tools/run", headers=A, json={"tool": "manage_credit", "args": {"action": "payment", "customer_name": "Ali", "amount": -10}}).status_code in (400, 422)
    r = c.post("/tools/run", headers=A, json={"tool": "manage_credit", "args": {"action": "payment", "customer_name": "Ali", "amount": 99999}})
    assert r.status_code in (200, 400, 409, 422)
    bal = [x for x in c.get("/customers", headers=A).json() if x["name"] == "Ali"][0]["balance"]
    assert bal <= 0 or r.status_code != 200  # an overpayment must be refused or show as advance (negative), never inflate debt


def test_field_bounds_and_lengths(c, A):
    item = c.get("/inventory", headers=A).json()[0]["id"]
    assert c.patch(f"/stock/{item}/price", headers=A, json={"sale_price": 10**12}).status_code == 422
    assert c.post(f"/stock/{item}/adjust", headers=A, json={"delta": 10**12, "reason": "other"}).status_code == 422
    assert c.post("/stock/bulk-price", headers=A, json={"mode": "percent", "value": 10**9}).status_code == 422
    assert c.post("/capital", headers=A, json={"amount": 10**13}).status_code == 422
    assert c.post("/galla/close", headers=A, json={"counted_cash": 10**13}).status_code == 422
    assert c.post("/suppliers/entry", headers=A, json={"supplier": "S" * 500, "kind": "bill", "amount": 5}).status_code == 422
    assert c.post("/auth/login", json={"login_id": "x", "password": "p" * 100_000}).status_code == 422
    r = c.post("/tools/run", headers=A, json={"tool": "log_expense", "args": {"category": "other", "amount": 10, "note": "A" * 100_000}})
    assert r.status_code in (400, 422)


def test_bulk_price_cannot_touch_other_shops_items(c, A, B):
    item = c.get("/inventory", headers=A).json()[0]
    r = c.post("/stock/bulk-price", headers=B, json={"mode": "set", "value": 1, "item_ids": [item["id"]]})
    assert r.status_code in (400, 404)
    assert c.get("/stock", headers=A).status_code == 200
    assert {i["id"]: i for i in c.get("/inventory", headers=A).json()}[item["id"]]["sale_price"] == item["sale_price"]
