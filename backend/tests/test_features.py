from datetime import date, datetime

import pytest

from app import exports, galla, insights, recurring, returns, suppliers
from app.db import connect, init_db
from app.security import hash_password
from app.tools import ToolError, customer_balance, dispatch, verify_sale

NOW = datetime(2026, 12, 15, 10, 0)


@pytest.fixture()
def conn():
    c = connect(":memory:")
    init_db(c)
    c.execute("INSERT INTO shops (name, owner, city, login_id, password_hash, created_at) VALUES (?,?,?,?,?,?)",
              ("Madina", "S", "FSD", "m1", hash_password("pw"), NOW.isoformat()))
    c.commit()
    dispatch(c, 1, "update_inventory", {"name": "Cheeni 1 kg", "sale_price": 155, "unit_cost": 140, "add_stock": 20})
    dispatch(c, 1, "manage_credit", {"action": "add_customer", "customer_name": "Ali", "phone": "0300-1234567",
                                     "credit_limit": 2000})
    return c


# ---------------- recurring
def test_recurring_not_due_before_day_and_due_after(conn):
    recurring.add_recurring(conn, 1, "electricity", "Bijli bill", 20, "ask")
    assert recurring.due_items(conn, 1, date(2026, 12, 19)) == []
    due = recurring.due_items(conn, 1, date(2026, 12, 20))
    assert len(due) == 1 and due[0]["needs_amount"] is True
    assert recurring.due_items(conn, 1, date(2026, 12, 22))[0]["overdue_days"] == 2


def test_confirm_editable_amount_then_hidden_and_remembered(conn):
    rid = recurring.add_recurring(conn, 1, "electricity", "Bijli bill", 20, "ask")["id"]
    recurring.confirm_recurring(conn, 1, rid, 4200, today=date(2026, 12, 20), now=datetime(2026, 12, 20, 9))
    assert conn.execute("SELECT amount FROM expenses").fetchone()["amount"] == 4200
    assert recurring.due_items(conn, 1, date(2026, 12, 21)) == []
    with pytest.raises(ToolError):
        recurring.confirm_recurring(conn, 1, rid, 100, today=date(2026, 12, 21))
    nxt = recurring.due_items(conn, 1, date(2027, 1, 20))
    assert nxt[0]["suggested_amount"] == 4200 and nxt[0]["needs_amount"] is False


def test_fixed_amount_can_still_be_edited(conn):
    rid = recurring.add_recurring(conn, 1, "rent", "Kiraya", 1, "fixed", 15000)["id"]
    assert recurring.due_items(conn, 1, date(2026, 12, 1))[0]["suggested_amount"] == 15000
    recurring.confirm_recurring(conn, 1, rid, 16000, today=date(2026, 12, 1), now=datetime(2026, 12, 1, 9))
    assert conn.execute("SELECT amount FROM expenses").fetchone()["amount"] == 16000


def test_day_31_clamps_to_month_end(conn):
    recurring.add_recurring(conn, 1, "wages", "Tankhwah", 31, "fixed", 20000)
    assert recurring.due_items(conn, 1, date(2026, 2, 27)) == []
    assert len(recurring.due_items(conn, 1, date(2026, 2, 28))) == 1


def test_snooze_skip_and_change_day(conn):
    rid = recurring.add_recurring(conn, 1, "tea", "Chai", 5, "fixed", 3000)["id"]
    recurring.snooze_recurring(conn, 1, rid, today=date(2026, 12, 5))
    assert recurring.due_items(conn, 1, date(2026, 12, 5)) == []
    assert len(recurring.due_items(conn, 1, date(2026, 12, 6))) == 1
    recurring.update_recurring(conn, 1, rid, day_of_month=25)
    assert recurring.due_items(conn, 1, date(2026, 12, 10)) == []
    recurring.skip_recurring(conn, 1, rid, today=date(2026, 12, 26))
    assert recurring.due_items(conn, 1, date(2026, 12, 27)) == []


def test_recurring_validation_and_isolation(conn):
    with pytest.raises(ToolError):
        recurring.add_recurring(conn, 1, "rent", "K", 32, "fixed", 1)
    with pytest.raises(ToolError):
        recurring.add_recurring(conn, 1, "rent", "K", 5, "fixed", None)
    rid = recurring.add_recurring(conn, 1, "rent", "K", 5, "fixed", 10)["id"]
    with pytest.raises(ToolError):
        recurring.update_recurring(conn, 2, rid, day_of_month=3)


# ---------------- returns
def test_return_cash_sale_restores_stock_and_galla(conn):
    galla.open_day(conn, 1, 1000, "2026-12-15")
    s = dispatch(conn, 1, "record_sale", {"kind": "cash", "items": [{"name": "Cheeni 1 kg", "qty": 2}]}, NOW)
    before = galla.summary(conn, 1, "2026-12-15")["expected_cash"]
    r = returns.return_sale(conn, 1, s["sale_id"], "kharab", now=NOW)
    assert r["refund_cash"] == 310
    assert conn.execute("SELECT stock FROM inventory").fetchone()["stock"] == 20
    assert galla.summary(conn, 1, "2026-12-15")["expected_cash"] == before - 310
    with pytest.raises(ToolError):
        returns.return_sale(conn, 1, s["sale_id"])


def test_return_credit_sale_reduces_balance(conn):
    s = dispatch(conn, 1, "record_sale", {"kind": "credit", "customer_name": "Ali",
                                          "items": [{"name": "Cheeni 1 kg", "qty": 3}]}, NOW)
    assert customer_balance(conn, 1, 1) == 465
    returns.return_sale(conn, 1, s["sale_id"], now=NOW)
    assert customer_balance(conn, 1, 1) == 0


# ---------------- suppliers / exports
def test_supplier_balance(conn):
    suppliers.add_entry(conn, 1, "Akram Traders", "bill", 50000)
    suppliers.add_entry(conn, 1, "Akram Traders", "payment", 20000)
    assert suppliers.balances(conn, 1)[0]["owed"] == 30000
    with pytest.raises(ToolError):
        suppliers.add_entry(conn, 1, "X", "bill", 0)


def test_csv_export_blocks_formulas(conn):
    dispatch(conn, 1, "update_inventory", {"name": "=HYPERLINK(1)", "sale_price": 1, "unit_cost": 1, "add_stock": 1})
    out = exports.to_csv(conn, 1, "inventory")
    assert "'=HYPERLINK(1)" in out and out.splitlines()[0].lstrip("\ufeff").startswith("item")


# ---------------- insights
def test_reorder_uses_real_sales(conn):
    for _ in range(14):
        dispatch(conn, 1, "record_sale", {"kind": "cash", "items": [{"name": "Cheeni 1 kg", "qty": 1}]}, NOW)
    r = insights.reorder_suggestions(conn, 1, date(2026, 12, 16))
    assert r and r[0]["item"] == "Cheeni 1 kg" and r[0]["stock"] == 6 and r[0]["suggested_qty"] >= 1


def test_risk_rules_flag_stale_full_limit_customer(conn):
    dispatch(conn, 1, "record_sale", {"kind": "credit", "customer_name": "Ali", "allow_over_limit": True,
                                      "items": [{"name": "Cheeni 1 kg", "qty": 12}]}, datetime(2026, 9, 1, 10))
    row = insights.customer_risk(conn, 1, date(2026, 12, 16))[0]
    assert row["risk"] in ("Medium", "High") and row["features"]["late_events"] == 1
    assert row["reasons"]


def test_combos_fall_back_when_few_sales(conn):
    assert insights.combos(conn, 1)["source"] in ("synthetic_demo", "none")
