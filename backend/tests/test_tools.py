from datetime import datetime

import pytest

from app.db import connect, init_db
from app.security import hash_password, make_token, read_token, verify_password
from app.tools import ToolError, dispatch

NOW = datetime(2026, 12, 15, 15, 52)


@pytest.fixture()
def conn():
    c = connect(":memory:")
    init_db(c)
    c.execute(
        "INSERT INTO shops (name, owner, city, login_id, password_hash, created_at) VALUES (?,?,?,?,?,?)",
        ("Madina Kiryana Store", "Sarmad", "Faisalabad", "madina01", hash_password("pw"), NOW.isoformat()),
    )
    c.execute(
        "INSERT INTO shops (name, owner, city, login_id, password_hash, created_at) VALUES (?,?,?,?,?,?)",
        ("Other Shop", "X", "Lahore", "other02", hash_password("pw"), NOW.isoformat()),
    )
    c.commit()
    dispatch(c, 1, "update_inventory", {"name": "Tapal Danedar patti", "sale_price": 450, "unit_cost": 410,
                                        "add_stock": 24, "aliases": "tapal, danedar"})
    dispatch(c, 1, "update_inventory", {"name": "Cheeni 1 kg", "sale_price": 155, "unit_cost": 140, "add_stock": 9})
    dispatch(c, 1, "manage_credit", {"action": "add_customer", "customer_name": "Ali", "phone": "0300-1234567",
                                     "credit_limit": 2000})
    return c


def sale(c, **kw):
    return dispatch(c, 1, "record_sale", kw, NOW)


def test_auto_price_from_inventory(conn):
    r = sale(conn, kind="credit", customer_name="Ali", items=[{"name": "Tapal Danedar patti"}])
    assert r["lines"][0]["unit_price"] == 450
    assert r["lines"][0]["price_source"] == "auto"
    assert r["total"] == 450 and r["customer_balance"] == 450


def test_alias_resolves_item(conn):
    r = sale(conn, kind="cash", items=[{"name": "tapal"}])
    assert r["lines"][0]["name"] == "Tapal Danedar patti"


def test_custom_price_overrides_inventory(conn):
    r = sale(conn, kind="credit", customer_name="Ali",
             items=[{"name": "Tapal Danedar patti"}, {"name": "khuli patti", "unit_price": 200}])
    sources = {ln["name"]: ln["price_source"] for ln in r["lines"]}
    assert sources["Tapal Danedar patti"] == "auto"
    assert sources["khuli patti"] == "custom"
    assert r["total"] == 650


def test_custom_price_on_known_item_wins(conn):
    r = sale(conn, kind="cash", items=[{"name": "Tapal Danedar patti", "unit_price": 380}])
    assert r["total"] == 380 and r["lines"][0]["price_source"] == "custom"


def test_unknown_item_without_price_is_refused(conn):
    with pytest.raises(ToolError):
        sale(conn, kind="cash", items=[{"name": "Mystery item"}])


def test_stock_is_reduced_and_checked(conn):
    sale(conn, kind="cash", items=[{"name": "Cheeni 1 kg", "qty": 4}])
    stock = conn.execute("SELECT stock FROM inventory WHERE name='Cheeni 1 kg'").fetchone()["stock"]
    assert stock == 5
    with pytest.raises(ToolError):
        sale(conn, kind="cash", items=[{"name": "Cheeni 1 kg", "qty": 6}])


def test_credit_requires_registered_customer(conn):
    with pytest.raises(ToolError):
        sale(conn, kind="credit", customer_name="Nobody", items=[{"name": "Cheeni 1 kg"}])
    with pytest.raises(ToolError):
        sale(conn, kind="credit", items=[{"name": "Cheeni 1 kg"}])


def test_credit_limit_blocks_then_allows_with_flag(conn):
    sale(conn, kind="credit", customer_name="Ali", items=[{"name": "Tapal Danedar patti", "qty": 4}])  # 1800
    with pytest.raises(ToolError):
        sale(conn, kind="credit", customer_name="Ali", items=[{"name": "Tapal Danedar patti"}])  # 2250 > 2000
    r = sale(conn, kind="credit", customer_name="Ali", items=[{"name": "Tapal Danedar patti"}],
             allow_over_limit=True)
    assert r["warning"] == "over_limit" and r["customer_balance"] == 2250


def test_partial_payment_at_sale_time(conn):
    r = sale(conn, kind="credit", customer_name="Ali", items=[{"name": "Tapal Danedar patti"}], paid=100)
    assert r["owed_now"] == 350 and r["customer_balance"] == 350


def test_cash_sale_must_be_fully_paid(conn):
    with pytest.raises(ToolError):
        sale(conn, kind="cash", items=[{"name": "Cheeni 1 kg"}], paid=50)


def test_failed_sale_changes_nothing(conn):
    before = conn.execute("SELECT COUNT(*) c FROM sales").fetchone()["c"]
    with pytest.raises(ToolError):
        sale(conn, kind="cash", items=[{"name": "Cheeni 1 kg"}, {"name": "Mystery item"}])
    assert conn.execute("SELECT COUNT(*) c FROM sales").fetchone()["c"] == before
    assert conn.execute("SELECT stock FROM inventory WHERE name='Cheeni 1 kg'").fetchone()["stock"] == 9


def test_payment_reduces_balance_and_cannot_overpay(conn):
    sale(conn, kind="credit", customer_name="Ali", items=[{"name": "Tapal Danedar patti"}])
    r = dispatch(conn, 1, "manage_credit", {"action": "payment", "customer_name": "Ali", "amount": 200}, NOW)
    assert r["balance"] == 250
    with pytest.raises(ToolError):
        dispatch(conn, 1, "manage_credit", {"action": "payment", "customer_name": "Ali", "amount": 999}, NOW)


def test_duplicate_customer_and_bad_phone(conn):
    with pytest.raises(ToolError):
        dispatch(conn, 1, "manage_credit", {"action": "add_customer", "customer_name": "Ali", "phone": "03001234567"})
    with pytest.raises(ToolError):
        dispatch(conn, 1, "manage_credit", {"action": "add_customer", "customer_name": "Zed", "phone": "123"})


def test_shops_are_isolated(conn):
    with pytest.raises(ToolError):
        dispatch(conn, 2, "record_sale", {"kind": "cash", "items": [{"name": "Cheeni 1 kg"}]})
    with pytest.raises(ToolError):
        dispatch(conn, 2, "manage_credit", {"action": "balance", "customer_name": "Ali"})


def test_unknown_tool_and_extra_args_are_refused(conn):
    with pytest.raises(ToolError):
        dispatch(conn, 1, "run_sql", {"query": "DROP TABLE sales"})
    with pytest.raises(ToolError):
        dispatch(conn, 1, "log_expense", {"category": "tea", "amount": 50, "sql": "DROP TABLE sales"})


def test_expense_validation(conn):
    assert dispatch(conn, 1, "log_expense", {"category": "electricity", "amount": 2700})["amount"] == 2700
    with pytest.raises(ToolError):
        dispatch(conn, 1, "log_expense", {"category": "electricity", "amount": -5})
    with pytest.raises(ToolError):
        dispatch(conn, 1, "log_expense", {"category": "gambling", "amount": 5})


def test_statement_urdu_and_english(conn):
    sale(conn, kind="credit", customer_name="Ali", items=[{"name": "Tapal Danedar patti"}], paid=0)
    dispatch(conn, 1, "manage_credit", {"action": "payment", "customer_name": "Ali", "amount": 100}, NOW)
    ur = dispatch(conn, 1, "generate_statement", {"customer_name": "Ali"}, NOW)["text"]
    assert "Assalam-o-Alaikum Ali Sahab" in ur and "Kul Baqi Udhaar: Rs. 350" in ur and "Wasool Shuda: Rs. 100" in ur
    en = dispatch(conn, 1, "generate_statement", {"customer_name": "Ali", "lang": "en"}, NOW)["text"]
    assert "Total Outstanding: Rs. 350" in en


def test_password_and_token_roundtrip():
    h = hash_password("secret")
    assert verify_password("secret", h) and not verify_password("wrong", h)
    assert read_token(make_token(7, True)) == {"shop_id": 7, "is_admin": True, "remember": False, "ver": 0}


def test_galla_math_and_close(conn):
    from app import galla
    galla.open_day(conn, 1, 20000, "2026-12-15")
    sale(conn, kind="cash", items=[{"name": "Tapal Danedar patti", "qty": 2}])           # +900
    sale(conn, kind="credit", customer_name="Ali", items=[{"name": "Cheeni 1 kg"}], paid=55)  # +55, 100 owed
    dispatch(conn, 1, "manage_credit", {"action": "payment", "customer_name": "Ali", "amount": 40}, NOW)  # +40
    dispatch(conn, 1, "log_expense", {"category": "electricity", "amount": 700}, NOW)     # -700
    s = galla.summary(conn, 1, "2026-12-15")
    assert s["expected_cash"] == 20000 + 900 + 55 + 40 - 700
    closed = galla.close_day(conn, 1, 20290, "2026-12-15")
    assert closed["difference"] == 20290 - closed["expected_cash"] and closed["closed"]
    with pytest.raises(ToolError):
        galla.close_day(conn, 1, 1, "2026-12-15")


def test_high_value_sale_needs_confirmation(conn):
    big = dict(kind="cash", items=[{"name": "Aata bulk", "qty": 6, "unit_price": 1000}])  # Rs. 6,000
    preview = sale(conn, **big)
    assert preview["needs_confirmation"] and preview["total"] == 6000
    assert conn.execute("SELECT COUNT(*) c FROM sales").fetchone()["c"] == 0      # nothing saved yet
    done = sale(conn, **big, confirmed=True)
    assert done["sale_id"] and done["total"] == 6000
    exactly = sale(conn, kind="cash", items=[{"name": "Aata bulk", "qty": 5, "unit_price": 1000}])  # Rs. 5,000
    assert "sale_id" in exactly                                                    # limit is "above", not "at"


# ---------------------------------------------------------------- v1: customer IDs, phone once, ledger check
def test_customer_gets_an_id_and_cnic_is_refused(conn):
    r = dispatch(conn, 1, "manage_credit", {"action": "add_customer", "customer_name": "Sana", "phone": "03211234567"})
    assert r["customer_id"] == "C002"                      # Ali from the fixture is C001
    with pytest.raises(ToolError):
        dispatch(conn, 1, "manage_credit", {"action": "add_customer", "customer_name": "Zed",
                                            "phone": "03211234568", "cnic": "35202-1234567-1"})
    assert "cnic" not in dict(conn.execute("SELECT * FROM customers LIMIT 1").fetchone()).keys()


def test_lookup_by_customer_id_wins_over_name(conn):
    r = sale(conn, kind="credit", customer_id="c001", customer_name="someone else",
             items=[{"name": "Cheeni 1 kg"}])
    assert r["customer"] == "Ali" and r["customer_id"] == "C001"
    with pytest.raises(ToolError):
        sale(conn, kind="credit", customer_id="C099", items=[{"name": "Cheeni 1 kg"}])


def test_phone_is_required_once_and_changes_only_on_request(conn):
    with pytest.raises(ToolError):
        dispatch(conn, 1, "manage_credit", {"action": "add_customer", "customer_name": "NoPhone"})
    with pytest.raises(ToolError):                         # re-adding must not overwrite the number
        dispatch(conn, 1, "manage_credit", {"action": "add_customer", "customer_name": "Ali", "phone": "03999999999"})
    assert conn.execute("SELECT phone FROM customers WHERE code='C001'").fetchone()["phone"] == "03001234567"
    r = dispatch(conn, 1, "manage_credit", {"action": "update_phone", "customer_id": "C001", "phone": "0345-7654321"})
    assert r["old_phone_last4"] == "4567" and r["new_phone_last4"] == "4321"
    assert conn.execute("SELECT phone FROM customers WHERE code='C001'").fetchone()["phone"] == "03457654321"
    with pytest.raises(ToolError):
        dispatch(conn, 1, "manage_credit", {"action": "update_phone", "customer_id": "C001"})


def test_dry_run_saves_nothing_and_sale_returns_ledger_check(conn):
    preview = sale(conn, kind="credit", customer_name="Ali", items=[{"name": "Cheeni 1 kg"}], dry_run=True)
    assert preview["needs_confirmation"] and preview["total"] == 155
    assert conn.execute("SELECT COUNT(*) c FROM sales").fetchone()["c"] == 0
    done = sale(conn, kind="credit", customer_name="Ali", items=[{"name": "Cheeni 1 kg"}], paid=55)
    assert done["ledger_check"]["ok"] and len(done["ledger_check"]["checks"]) == 5


def test_ledger_check_catches_tampering(conn):
    from app.tools import verify_sale
    done = sale(conn, kind="credit", customer_name="Ali", items=[{"name": "Cheeni 1 kg"}])
    conn.execute("UPDATE credit_ledger SET amount = amount + 10 WHERE sale_id = ?", (done["sale_id"],))
    bad = verify_sale(conn, 1, done["sale_id"])
    assert not bad["ok"] and any(c["name"].startswith("udhaar") and not c["ok"] for c in bad["checks"])


def test_duplicate_customer_name_or_number_is_refused():
    from app.db import connect, init_db
    from app.security import hash_password
    from app.tools import ToolError, dispatch
    c = connect(":memory:")
    init_db(c)
    c.execute("INSERT INTO shops (name, owner, city, login_id, password_hash, created_at) VALUES (?,?,?,?,?,?)",
              ("M", "S", "FSD", "m1", hash_password("pw"), "2026-10-01T10:00:00"))
    c.commit()
    add = lambda n, ph: dispatch(c, 1, "manage_credit", {"action": "add_customer", "customer_name": n, "phone": ph})
    add("Ali", "0300-1234567")
    for name, ph in (("ali ", "0300-9999999"), ("Ali Khan", "+92 300 1234567")):   # same name / same number
        with pytest.raises(ToolError, match="pehle se register"):
            add(name, ph)
    add("Bilal", "0300-7654321")
    with pytest.raises(ToolError, match="pehle se register"):
        dispatch(c, 1, "manage_credit", {"action": "update_phone", "customer_name": "Bilal", "phone": "0300 1234567"})
