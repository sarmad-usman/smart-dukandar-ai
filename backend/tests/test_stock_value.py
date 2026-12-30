"""Optional stock value records and the "start your day" prompt."""
import uuid

import pytest
from fastapi.testclient import TestClient

from app.main import app


@pytest.fixture(scope="module")
def c():
    with TestClient(app) as client:
        yield client


def mk(c):
    r = c.post("/auth/signup", json={"shop_name": "Stock Shop", "owner": "Owner", "contact": f"03{uuid.uuid4().int % 10**9:09d}",
                                    "email": f"sv{uuid.uuid4().hex[:8]}@example.com", "city": "L", "password": "secret123"})
    return {"Authorization": "Bearer " + r.json()["token"]}


def item(c, h, name, stock, cost, price):
    assert c.post("/tools/run", headers=h, json={"tool": "update_inventory", "args": {"name": name, "add_stock": stock, "unit_cost": cost, "sale_price": price}}).status_code == 200


def test_system_value_adds_up_stock_times_cost(c):
    h = mk(c)
    assert c.get("/stock-value", headers=h).json()["system"]["at_cost"] == 0
    item(c, h, "Cheeni", 10, 100, 150)
    item(c, h, "Chawal", 4, 250, 300)
    s = c.get("/stock-value", headers=h).json()["system"]
    assert s == {"items": 2, "units": 14, "at_cost": 2000, "at_price": 2700}


def test_record_whenever_wanted_and_history(c):
    h = mk(c)
    item(c, h, "Cheeni", 10, 100, 150)
    assert c.get("/stock-value", headers=h).json()["last"] is None          # nothing is forced
    r = c.post("/stock-value", headers=h, json={"value": 1800, "note": "counted by hand"})
    assert r.status_code == 200 and r.json()["last"]["value"] == 1800 and r.json()["last"]["system_value"] == 1000
    c.post("/stock-value", headers=h, json={"value": 2500, "day": "2026-01-05"})
    hist = c.get("/stock-value", headers=h).json()["history"]
    assert [x["value"] for x in hist] == [1800, 2500]                          # newest day first
    assert c.delete(f"/stock-value/{hist[0]['id']}", headers=h).json()["history"][0]["value"] == 2500


@pytest.mark.parametrize("body", [{"value": -1}, {"value": 10**12}, {"value": 5, "day": "2999-01-01"}, {"value": 5, "day": "nope"}, {"value": "abc"}, {}])
def test_bad_records_refused(c, body):
    assert c.post("/stock-value", headers=mk(c), json=body).status_code in (400, 422)


def test_private_to_each_shop(c):
    a, b = mk(c), mk(c)
    rid = c.post("/stock-value", headers=a, json={"value": 10}).json()["last"]["id"]
    assert c.delete(f"/stock-value/{rid}", headers=b).status_code == 400
    assert c.get("/stock-value", headers=b).json()["history"] == []
    assert c.get("/stock-value").status_code == 401
    assert c.delete("/stock-value/99999999999999999999", headers=a).status_code == 422


def test_hostile_text_is_stored_as_text(c):
    h = mk(c)
    r = c.post("/stock-value", headers=h, json={"value": 1, "note": "<script>alert(1)</script>'; DROP TABLE shops;--"})
    assert r.status_code == 200 and "<script>" in r.json()["last"]["note"]
    assert c.get("/me", headers=h).status_code == 200


def test_start_prompt_first_time_then_suggestion_then_opened(c):
    h = mk(c)
    assert c.get("/galla/start-prompt", headers=h).json() == {"opened": False, "suggested": None, "first_time": True}
    c.post("/capital", headers=h, json={"amount": 5000})
    assert c.get("/galla/start-prompt", headers=h).json()["suggested"] == 5000
    assert c.post("/galla/open", headers=h, json={"opening_cash": 5200}).status_code == 200
    assert c.get("/galla/start-prompt", headers=h).json()["opened"] is True
    assert c.post("/galla/open", headers=h, json={}).status_code == 400       # not opened twice
