"""Monthly bills kept out of today's expenses, owner's own cash, re-order paid in cash or on credit, daily history."""
import uuid

import pytest
from fastapi.testclient import TestClient

from app import main


@pytest.fixture()
def shop():
    with TestClient(main.app) as c:
        r = c.post("/auth/signup", json={"shop_name": "Cash Shop", "owner": "Owner", "contact": f"03{uuid.uuid4().int % 10**9:09d}",
                                         "email": f"c{uuid.uuid4().hex[:6]}@example.com", "city": "L", "password": "secret123"})
        h = {"Authorization": "Bearer " + r.json()["token"]}
        run = lambda tool, args: c.post("/tools/run", headers=h, json={"tool": tool, "args": args})
        assert run("update_inventory", {"name": "Cheeni", "add_stock": 100, "unit_cost": 100, "sale_price": 150}).status_code == 200
        c.post("/capital", headers=h, json={"amount": 10000})
        assert c.post("/galla/open", headers=h, json={"opening_cash": 10000}).status_code == 200
        c.run, c.h = run, h
        yield c


def today(c):
    return c.get("/galla/today", headers=c.h).json()


def test_monthly_bill_is_not_todays_expense(shop):
    c = shop
    assert c.run("log_expense", {"category": "tea", "amount": 200}).status_code == 200
    assert c.run("log_expense", {"category": "electricity", "amount": 5000, "monthly": True}).status_code == 200
    g = today(c)
    assert g["expenses"] == 200 and g["expected_cash"] == 10000 - 200
    rep = c.get("/reports/daily", headers=c.h).json()
    assert rep["expenses"] == 200 and rep["monthly_bills"] == 5000 and rep["net_profit"] == -200 and rep["net_after_bills"] == -5200
    ex = c.get("/expenses", headers=c.h).json()
    assert {e["category"]: e["recurring"] for e in ex} == {"tea": 0, "electricity": 1}


def test_recurring_bill_is_marked_monthly(shop):
    c = shop
    r = c.post("/recurring", headers=c.h, json={"category": "rent", "label": "Shop rent", "day_of_month": 1, "amount_mode": "fixed", "fixed_amount": 20000})
    assert r.status_code == 200, r.text
    r = c.post(f"/recurring/{r.json()['id']}/confirm", headers=c.h, json={})
    assert r.status_code == 200, r.text
    assert today(c)["expenses"] == 0
    assert c.get("/reports/daily", headers=c.h).json()["monthly_bills"] == 20000


def test_owner_takes_and_adds_cash_without_touching_profit(shop):
    c = shop
    assert c.post("/galla/cash-move", headers=c.h, json={"kind": "owner_draw", "amount": 1500, "note": "ghar"}).status_code == 200
    mv = c.post("/galla/cash-move", headers=c.h, json={"kind": "owner_add", "amount": 4000}).json()
    g = today(c)
    assert g["owner_took"] == 1500 and g["owner_added"] == 4000 and g["expected_cash"] == 10000 - 1500 + 4000
    rep = c.get("/reports/daily", headers=c.h).json()
    assert rep["net_profit"] == 0 and rep["owner_took"] == 1500 and rep["owner_added"] == 4000
    assert len(c.get("/galla/cash-moves", headers=c.h).json()) == 2
    assert c.delete(f"/galla/cash-move/{mv['id']}", headers=c.h).status_code == 200
    assert today(c)["expected_cash"] == 10000 - 1500
    assert c.post("/galla/cash-move", headers=c.h, json={"kind": "purchase", "amount": 5}).status_code == 422
    assert c.post("/galla/cash-move", headers=c.h, json={"kind": "owner_draw", "amount": 0}).status_code == 422


def _item_id(c):
    return next(i["id"] for i in c.get("/inventory", headers=c.h).json() if i["name"] == "Cheeni")


def test_restock_cash_takes_money_from_the_box(shop):
    c = shop
    r = c.post(f"/stock/{_item_id(c)}/restock", headers=c.h, json={"qty": 10, "unit_cost": 110, "pay": "cash"})
    assert r.status_code == 200, r.text
    assert r.json()["stock"] == 110 and r.json()["paid"] == 1100 and r.json()["owed"] == 0
    g = today(c)
    assert g["stock_cash"] == 1100 and g["expected_cash"] == 10000 - 1100
    assert c.get("/reports/daily", headers=c.h).json()["expenses"] == 0     # buying goods is not an expense


def test_restock_on_credit_is_owed_to_the_supplier(shop):
    c = shop
    iid = _item_id(c)
    assert c.post(f"/stock/{iid}/restock", headers=c.h, json={"qty": 5, "pay": "credit"}).status_code == 400   # supplier needed
    r = c.post(f"/stock/{iid}/restock", headers=c.h, json={"qty": 5, "unit_cost": 100, "pay": "credit", "supplier": "Ali Traders"})
    assert r.status_code == 200 and r.json()["owed"] == 500
    assert today(c)["expected_cash"] == 10000
    sup = {s["supplier"]: s for s in c.get("/suppliers", headers=c.h).json()}
    assert sup["Ali Traders"]["owed"] == 500


def test_restock_part_paid(shop):
    c = shop
    iid = _item_id(c)
    r = c.post(f"/stock/{iid}/restock", headers=c.h, json={"qty": 10, "unit_cost": 100, "pay": "part", "paid": 400, "supplier": "Ali Traders"})
    assert r.status_code == 200, r.text
    assert r.json()["paid"] == 400 and r.json()["owed"] == 600
    assert today(c)["expected_cash"] == 10000 - 400
    assert {s["supplier"]: s["owed"] for s in c.get("/suppliers", headers=c.h).json()}["Ali Traders"] == 600
    assert c.post(f"/stock/{iid}/restock", headers=c.h, json={"qty": 1, "unit_cost": 100, "pay": "part", "paid": 100, "supplier": "A"}).status_code == 400
    assert c.post(f"/stock/{_item_id(c)}/restock", headers=c.h, json={"qty": 0}).status_code == 422


def test_history_and_items_of_a_day(shop):
    c = shop
    assert c.run("record_sale", {"kind": "cash", "items": [{"name": "Cheeni", "qty": 2}]}).status_code == 200
    assert c.run("record_sale", {"kind": "cash", "items": [{"name": "Cheeni", "qty": 1}]}).status_code == 200
    c.run("log_expense", {"category": "tea", "amount": 100})
    h = c.get("/galla/history?days=7", headers=c.h).json()
    assert len(h) == 1 and h[0]["sales_count"] == 2 and h[0]["sales"] == 450 and h[0]["expenses"] == 100 and h[0]["net_profit"] == 450 - 300 - 100
    rep = c.get("/reports/daily", headers=c.h).json()
    assert rep["items_qty"] == 3 and rep["items_sold"][0]["name"] == "Cheeni" and rep["items_sold"][0]["qty"] == 3
