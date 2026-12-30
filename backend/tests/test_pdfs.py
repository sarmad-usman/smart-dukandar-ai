"""Branded PDF documents: bill, daily summary, profit report."""
import uuid

import pytest
from fastapi.testclient import TestClient

from app import branding
from app.main import app


@pytest.fixture(scope="module")
def c():
    with TestClient(app) as client:
        yield client


def mk(c, tag):
    r = c.post("/auth/signup", json={"shop_name": f"PDF {tag}", "owner": "Owner", "contact": f"03{uuid.uuid4().int % 10**9:09d}",
                                    "email": f"pdf{tag}{uuid.uuid4().hex[:4]}@example.com", "city": "Lahore", "password": "secret123"})
    h = {"Authorization": "Bearer " + r.json()["token"]}
    c.post("/capital", headers=h, json={"amount": 50000})
    c.post("/tools/run", headers=h, json={"tool": "update_inventory", "args": {"name": "Cheeni", "add_stock": 100, "unit_cost": 100, "sale_price": 150}})
    return h


def sell(c, h, n=1):
    r = c.post("/sales/receipt", headers=h, json={"kind": "cash", "items": [{"name": "Cheeni", "qty": n}]})
    assert r.status_code == 200, r.text
    return r.json()["sale"]["sale_id"]


def test_bill_pdf_downloads_and_is_private(c):
    a, b = mk(c, "a"), mk(c, "b")
    sid = sell(c, a, 2)
    r = c.get(f"/sales/{sid}/receipt.pdf", headers=a)
    assert r.status_code == 200 and r.content[:4] == b"%PDF" and r.headers["content-type"] == "application/pdf"
    assert c.get(f"/sales/{sid}/receipt.pdf", headers=b).status_code == 404          # another shop's bill
    assert c.get(f"/sales/{sid}/receipt.pdf").status_code == 401
    assert c.get("/sales/99999999999999999999/receipt.pdf", headers=a).status_code == 422


def test_returned_bill_still_makes_a_pdf(c):
    h = mk(c, "r")
    sid = sell(c, h)
    assert c.post(f"/sales/{sid}/return", headers=h, json={"reason": "Wrong item"}).status_code == 200
    assert c.get(f"/sales/{sid}/receipt.pdf", headers=h).content[:4] == b"%PDF"


def _sale(n, **kw):
    lines = [{"name": f"Item {i}", "qty": 1, "unit_price": 100, "line_total": 100} for i in range(n)]
    return {"sale_id": 1, "kind": "sale", "total": 100 * n, "paid": 100 * n, "status": "ok", "created_at": "2026-12-26T12:00:00",
            "customer": None, "customer_balance": 0, "lines": lines, **kw}


@pytest.mark.parametrize("n,pages", [(0, 1), (1, 1), (11, 1), (12, 2), (27, 3), (28, 3), (200, 13)])
def test_long_bills_paginate(n, pages):
    data, count = branding._receipt({"name": "S"}, _sale(n), None, 0)
    assert data[:4] == b"%PDF" and count == pages


def test_odd_text_never_breaks_a_pdf():
    s = _sale(2, customer="علی رضا")
    s["lines"][0]["name"] = "دودھ 1 L " + "x" * 300
    assert branding.receipt_pdf({"name": "دکان", "city": None, "contact": None}, s)[:4] == b"%PDF"
    assert branding.safe("دودھ") == "????"


def test_report_pdfs(c):
    h = mk(c, "rep")
    c.post("/galla/open", headers=h, json={})
    sell(c, h, 3)
    for path in ("/reports/daily.pdf", "/export/daily.pdf"):
        r = c.get(path, headers=h)
        assert r.status_code == 200 and r.content[:4] == b"%PDF", path
        assert c.get(path).status_code == 401
