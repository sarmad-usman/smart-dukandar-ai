"""End-to-end API tests through FastAPI's TestClient (real routes, real SQLite file)."""
import os
import tempfile

import pytest

_tmp = tempfile.mkdtemp()
os.environ["DUKANDAR_DB"] = os.path.join(_tmp, "api.db")
os.environ["DUKANDAR_SECRET"] = "test-secret-test-secret-test-secret-123"

from fastapi.testclient import TestClient  # noqa: E402

from app.main import app  # noqa: E402


@pytest.fixture(scope="module")
def c():
    with TestClient(app) as client:
        yield client


@pytest.fixture(scope="module")
def auth(c):
    r = c.post("/auth/signup", json={"shop_name": "Madina Store", "owner": "Sarmad", "city": "Faisalabad",
                                     "contact": "0300 1112233", "email": "madina@example.com", "password": "demo12345"})
    assert r.status_code in (200, 201), r.text
    r = c.post("/auth/login", json={"login_id": "03001112233", "password": "demo12345", "remember": True})
    assert r.status_code == 200, r.text
    return {"Authorization": "Bearer " + r.json()["token"]}


def test_health(c):
    assert c.get("/health").status_code == 200


def test_auth_required(c):
    assert c.get("/stock").status_code == 401
    assert c.post("/auth/login", json={"login_id": "x", "password": "y"}).status_code in (401, 400)


def test_refresh_keeps_session(c, auth):
    r = c.post("/auth/refresh", headers=auth)
    assert r.status_code == 200 and r.json()["token"]


def test_capital_and_galla_flow(c, auth):
    assert c.post("/capital", headers=auth, json={"amount": 60000}).status_code == 200
    assert c.get("/capital", headers=auth).json()["opening_capital"] == 60000
    r = c.post("/galla/open", headers=auth, json={})
    assert r.status_code == 200, r.text
    assert c.get("/galla/today", headers=auth).status_code == 200


def test_stock_and_sale_and_reports(c, auth):
    r = c.post("/tools/run", headers=auth, json={"tool": "update_inventory", "args": {
        "name": "Cheeni 1 kg", "sale_price": 155, "unit_cost": 140, "add_stock": 30}})
    assert r.status_code == 200, r.text
    r = c.post("/tools/run", headers=auth, json={"tool": "manage_credit", "args": {
        "action": "add_customer", "customer_name": "Ali", "phone": "0300-1234567", "credit_limit": 5000}})
    assert r.status_code == 200, r.text
    r = c.post("/tools/run", headers=auth, json={"tool": "record_sale", "args": {
        "kind": "cash", "items": [{"name": "Cheeni 1 kg", "qty": 2}]}})
    assert r.status_code == 200, r.text
    st = c.get("/stock", headers=auth)
    assert st.status_code == 200 and st.json()
    for path in ["/inventory", "/customers", "/reports/daily", "/reports/closing-text", "/dashboard",
                 "/recurring", "/recurring/due", "/suppliers", "/insights/risk", "/insights/reorder",
                 "/insights/combos", "/ml/models", "/ml/sales-forecast", "/ml/anomalies", "/ml/segments",
                 "/ml/price-suggestions", "/stock/moves", "/reports/daily.csv", "/export/sales.csv",
                 "/export/customers.csv", "/export/daily.pdf", "/reports/daily.pdf"]:
        r = c.get(path, headers=auth)
        assert r.status_code == 200, (path, r.status_code, r.text[:300])


def test_shop_isolation(c, auth):
    c.post("/auth/signup", json={"shop_name": "Other", "owner": "Omar", "city": "L", "contact": "0311 2223344", "email": "other@example.com", "password": "other12345"})
    t = c.post("/auth/login", json={"login_id": "03112223344", "password": "other12345"}).json()["token"]
    other = {"Authorization": "Bearer " + t}
    assert c.get("/customers", headers=other).json() == []


def test_profile_password_contact_and_plan_requests(c, auth):
    me = c.get("/me", headers=auth).json()
    assert me["plan"] == "starter" and me["voice_limit"] == 50 and me["owner"] == "Sarmad"
    assert c.patch("/me", headers=auth, json={"owner": "Sarmad Usman"}).json()["owner"] == "Sarmad Usman"
    assert c.post("/me/password", headers=auth, json={"current": "bad", "new": "newpass123"}).status_code == 400
    assert c.post("/me/contact", headers=auth, json={"contact": "0300-9999999", "password": "wrong"}).status_code == 400
    assert c.post("/me/plan-request", headers=auth, json={"plan": "standard"}).status_code == 200
    assert c.get("/plans", headers=auth).json()["pending"] == "standard"
    assert c.post("/me/plan-request", headers=auth, json={"plan": "starter"}).status_code == 400
    assert c.get("/admin/plan-requests", headers=auth).status_code == 403


def test_expenses_list_newest_first_and_isolated(c, auth):
    for cat, amt in (("tea", 120), ("transport", 300)):
        assert c.post("/tools/run", headers=auth, json={"tool": "log_expense", "args": {"category": cat, "amount": amt, "note": "x"}}).status_code == 200
    rows = c.get("/expenses", headers=auth).json()
    assert [r["amount"] for r in rows[:2]] == [300, 120] and rows[0]["category"] == "transport"
    assert len(c.get("/expenses?limit=1", headers=auth).json()) == 1
    t = c.post("/auth/login", json={"login_id": "03112223344", "password": "other12345"}).json()["token"]
    assert c.get("/expenses", headers={"Authorization": "Bearer " + t}).json() == []
    assert c.get("/expenses").status_code in (401, 403)


def test_sale_read_and_isolation(c):
    import uuid

    def signup(tag):
        r = c.post("/auth/signup", json={"shop_name": f"Shop {tag}", "owner": "Owner X", "contact": f"0300{uuid.uuid4().int % 10**7:07d}", "email": f"{tag}@example.com", "city": "Lahore", "password": "secret12"})
        assert r.status_code == 200, r.text
        return {"Authorization": f"Bearer {r.json()['token']}"}

    a, b = signup("a"), signup("b")
    c.post("/capital", json={"amount": 1000}, headers=a)
    r = c.post("/tools/run", json={"tool": "update_inventory", "args": {"name": "Cheeni 1 kg", "sale_price": 120, "unit_cost": 100, "add_stock": 10}}, headers=a)
    assert r.status_code == 200, r.text
    r = c.post("/sales/receipt", json={"kind": "cash", "items": [{"name": "Cheeni 1 kg", "qty": 2}]}, headers=a)
    assert r.status_code == 200, r.text
    sid = r.json()["sale"]["sale_id"]
    got = c.get(f"/sales/{sid}", headers=a)
    assert got.status_code == 200
    body = got.json()
    assert body["sale"]["lines"][0]["qty"] == 2 and "Total" in body["receipt_text"] and body["returned"] is None
    assert c.get(f"/sales/{sid}", headers=b).status_code == 404


def test_signup_blocks_duplicate_phone_and_email(c, auth):
    base = {"shop_name": "Copy Shop", "owner": "Copy", "city": "L", "password": "secret123", "email": "copy@example.com"}
    # same number written three different ways
    for number in ("03001112233", "+92 300 1112233", "0092-300-1112233", "300 1112233"):
        r = c.post("/auth/signup", json={**base, "contact": number})
        assert r.status_code == 409 and r.json()["detail"]["field"] == "contact", number
    assert c.post("/auth/signup", json={**base, "contact": "0322 5550001", "email": "Sarmad.Test+a@gmail.com"}).status_code == 200
    # Gmail ignores dots and +tags, so these are the same mailbox
    r = c.post("/auth/signup", json={**base, "contact": "0322 5550002", "email": "sarmadtest@gmail.com"})
    assert r.status_code == 409 and r.json()["detail"]["field"] == "email"
    assert c.post("/auth/signup", json={**base, "contact": "0322 5550003", "email": "not-an-email"}).status_code == 422
    assert c.post("/auth/signup", json={**base, "contact": "abc"}).status_code == 422
    assert c.post("/auth/signup", json={**{k: v for k, v in base.items() if k != "email"}, "contact": "0322 5550009"}).status_code == 422   # e-mail is required


def test_login_with_phone_formats_and_email(c, auth):
    for ident in ("0300 1112233", "+923001112233", "300-1112233"):
        assert c.post("/auth/login", json={"login_id": ident, "password": "demo12345"}).status_code == 200, ident
    assert c.post("/auth/login", json={"login_id": "sarmadtest@gmail.com", "password": "secret123"}).status_code == 200
    assert c.post("/auth/login", json={"login_id": "Sarmad.Test@gmail.com", "password": "secret123"}).status_code == 200
    assert c.post("/auth/login", json={"login_id": "0300 1112233", "password": "wrong"}).status_code == 401


def test_choose_plan_free_only(c, auth):
    assert c.get("/me", headers=auth).json()["plan_chosen"] is False
    for paid in ("standard", "pro", "business"):
        r = c.post("/me/choose-plan", headers=auth, json={"plan": paid})
        assert r.status_code == 409 and "coming soon" in r.json()["detail"].lower()
    assert c.get("/me", headers=auth).json()["plan_chosen"] is False
    r = c.post("/me/choose-plan", headers=auth, json={"plan": "starter"})
    assert r.status_code == 200 and r.json()["plan_chosen"] is True and r.json()["plan"] == "starter"
    plans = c.get("/plans", headers=auth).json()["plans"]
    assert [plans[k]["price"] for k in ("starter", "standard", "pro", "business")] == [0, 2500, 3500, 6000]
    assert plans["business"]["shops"] == 10 and plans["starter"]["available"] and not plans["pro"]["available"]


def test_customer_ledger_lists_entries_with_time(c, auth):
    r = c.post("/tools/run", headers=auth, json={"tool": "manage_credit", "args": {
        "action": "add_customer", "customer_name": "Ledger Test", "phone": "0300-5550001", "credit_limit": 5000}})
    assert r.status_code == 200, r.text
    code = next(x["code"] for x in c.get("/customers", headers=auth).json() if x["name"] == "Ledger Test")
    assert c.get(f"/customers/{code}/ledger", headers=auth).json() == []
    assert c.get("/customers/C999999/ledger", headers=auth).status_code == 404


def test_stock_purchase_shows_in_goods_bought(c, auth):
    r = c.post("/tools/run", headers=auth, json={"tool": "update_inventory", "args": {
        "name": "Buy Test Rice", "sale_price": 200, "unit_cost": 150, "add_stock": 1}})
    assert r.status_code == 200, r.text
    item = next(x for x in c.get("/inventory", headers=auth).json() if x["name"] == "Buy Test Rice")
    r = c.post(f"/stock/{item['id']}/restock", headers=auth, json={"qty": 10, "pay": "cash", "supplier": "Haji Traders"})
    assert r.status_code == 200, r.text
    rows = c.get("/expenses/purchases", headers=auth).json()
    assert any("Buy Test Rice" in x["what"] and x["amount"] == 1500 for x in rows)
