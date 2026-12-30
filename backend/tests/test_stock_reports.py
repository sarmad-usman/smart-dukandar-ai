import sqlite3
from datetime import date, datetime

import pytest

from app import exports, galla, reports, returns, stock
from app.db import connect, init_db
from app.security import hash_password
from app.tools import ToolError, dispatch

DAY = "2026-12-15"
NOW = datetime(2026, 12, 15, 11, 0)


@pytest.fixture()
def conn():
    c = connect(":memory:")
    init_db(c)
    c.execute("INSERT INTO shops (name, owner, city, login_id, password_hash, created_at) VALUES (?,?,?,?,?,?)",
              ("Madina", "S", "FSD", "m1", hash_password("pw"), NOW.isoformat()))
    c.commit()
    dispatch(c, 1, "update_inventory", {"name": "Cheeni 1 kg", "sale_price": 155, "unit_cost": 140, "add_stock": 50})
    dispatch(c, 1, "update_inventory", {"name": "Aata 5 kg", "sale_price": 1020, "unit_cost": 960, "add_stock": 10})
    dispatch(c, 1, "manage_credit", {"action": "add_customer", "customer_name": "Ali", "phone": "0300-1234567",
                                     "credit_limit": 5000})
    return c


def sell(c, items, kind="cash", **kw):
    return dispatch(c, 1, "record_sale", {"kind": kind, "items": items, **kw}, NOW)


# ---------------- opening capital and galla
def test_capital_set_once_change_on_request(conn):
    assert galla.get_capital(conn, 1)["is_set"] is False
    galla.capital_setup(conn, 1, 50000, now=NOW)
    with pytest.raises(ToolError):
        galla.capital_setup(conn, 1, 60000)
    assert galla.capital_setup(conn, 1, 60000, change=True)["opening_capital"] == 60000
    with pytest.raises(ToolError):
        galla.capital_setup(conn, 1, -1, change=True)


def test_galla_opening_defaults(conn):
    with pytest.raises(ToolError):                       # nothing known yet
        galla.open_day(conn, 1, None, DAY)
    galla.capital_setup(conn, 1, 50000)
    assert galla.open_day(conn, 1, None, DAY)["opening_cash"] == 50000      # first day: capital
    sell(conn, [{"name": "Cheeni 1 kg", "qty": 2}])                          # +310 cash today
    out = galla.close_day(conn, 1, 50300, DAY)
    assert out["expected_cash"] == 50310 and out["difference"] == -10
    assert out["profit"]["net_profit"] == 30                                 # 310 - 280
    assert galla.open_day(conn, 1, None, "2026-12-16")["opening_cash"] == 50300   # next day: counted cash


def test_galla_default_uses_expected_when_not_closed(conn):
    galla.capital_setup(conn, 1, 1000)
    galla.open_day(conn, 1, None, DAY)
    sell(conn, [{"name": "Cheeni 1 kg"}])
    assert galla.open_day(conn, 1, None, "2026-12-16")["opening_cash"] == 1155


# ---------------- stock and prices
def test_list_stock_values(conn):
    r = stock.list_stock(conn, 1)
    assert r["totals"]["value_at_cost"] == 50 * 140 + 10 * 960
    assert r["totals"]["value_at_sale_price"] == 50 * 155 + 10 * 1020
    assert r["totals"]["expected_profit"] == 50 * 15 + 10 * 60
    assert next(i for i in r["items"] if i["name"] == "Cheeni 1 kg")["margin_pct"] == 9.7


def test_set_price_validation_and_warning(conn):
    with pytest.raises(ToolError):
        stock.set_price(conn, 1, 1, sale_price=0)
    with pytest.raises(ToolError):
        stock.set_price(conn, 1, 1, unit_cost=-5)
    with pytest.raises(ToolError):
        stock.set_price(conn, 1, 1)
    with pytest.raises(ToolError):
        stock.set_price(conn, 2, 1, sale_price=10)        # other shop
    ok = stock.set_price(conn, 1, 1, sale_price=170)
    assert ok["sale_price"] == 170 and "warning" not in ok
    low = stock.set_price(conn, 1, 1, sale_price=100)
    assert low["warning"] == "below_cost"
    assert sell(conn, [{"name": "Cheeni 1 kg"}])["total"] == 100      # sale uses the owner's new price


def test_bulk_price(conn):
    r = stock.bulk_price(conn, 1, "percent", 10)
    assert {c["name"]: c["new_price"] for c in r["changed"]} == {"Aata 5 kg": 1122, "Cheeni 1 kg": 170}
    r = stock.bulk_price(conn, 1, "set", 100, [1])
    assert r["warnings"] and r["warnings"][0]["name"] == "Aata 5 kg" or r["warnings"][0]["warning"] == "below_cost"
    with pytest.raises(ToolError):
        stock.bulk_price(conn, 1, "percent", 900)
    with pytest.raises(ToolError):
        stock.bulk_price(conn, 1, "bogus", 1)


def test_adjust_stock_logs_moves(conn):
    r = stock.adjust_stock(conn, 1, 1, -3, "damage", "toot gayi", now=NOW)
    assert r["stock"] == 47
    stock.adjust_stock(conn, 1, 1, 20, "purchase", now=NOW)
    moves = stock.stock_moves(conn, 1, 1)
    assert [m["delta"] for m in moves] == [20, -3] and moves[0]["stock_after"] == 67
    with pytest.raises(ToolError):
        stock.adjust_stock(conn, 1, 1, -500, "damage")
    with pytest.raises(ToolError):
        stock.adjust_stock(conn, 1, 1, 0, "damage")
    with pytest.raises(ToolError):
        stock.adjust_stock(conn, 1, 1, 1, "gift")


def test_expiry_stays_a_plain_date(conn):
    dispatch(conn, 1, "update_inventory", {"name": "Cheeni 1 kg", "expiry": "2027-03"})
    assert stock.list_stock(conn, 1)["items"][1]["expiry"] == "2027-03"
    assert not hasattr(stock, "add_batch")


# ---------------- profit reports
def test_daily_profit_arithmetic(conn):
    sell(conn, [{"name": "Cheeni 1 kg", "qty": 3}, {"name": "Aata 5 kg"}])           # 465 + 1020 = 1485, cost 420 + 960
    sell(conn, [{"name": "Cheeni 1 kg", "qty": 2}], kind="credit", customer_name="Ali", paid=100)  # 310, cost 280
    dispatch(conn, 1, "log_expense", {"category": "tea", "amount": 200}, NOW)
    r = reports.daily(conn, 1, DAY)
    assert r["sales"] == 1795 and r["cogs"] == 1660 and r["gross_profit"] == 135
    assert r["expenses"] == 200 and r["net_profit"] == -65
    assert r["cash_received"] == 1585 and r["udhaar_given"] == 210
    assert r["ledger_check"]["ok"]
    assert r["top_items"][0]["name"] == "Cheeni 1 kg" or r["top_items"][0]["profit"] >= r["top_items"][-1]["profit"]
    assert len(r["trend_7d"]) == 7 and r["trend_7d"][-1]["net_profit"] == -65
    assert "nuqsaan" in reports.closing_text(r)


def test_profit_text_positive(conn):
    sell(conn, [{"name": "Aata 5 kg", "qty": 2}])
    t = reports.closing_text(reports.daily(conn, 1, DAY), "Madina")
    assert t.startswith("Madina - ") and "Aaj ka munafa Rs. 120" in t


def test_cost_snapshot_not_rewritten(conn):
    sell(conn, [{"name": "Cheeni 1 kg", "qty": 2}])
    before = reports.daily(conn, 1, DAY)["net_profit"]
    stock.set_price(conn, 1, 1, unit_cost=400)
    stock.set_price(conn, 1, 1, sale_price=500)
    assert reports.daily(conn, 1, DAY)["net_profit"] == before == 30
    sell(conn, [{"name": "Cheeni 1 kg"}])                  # new sale uses new cost: 500 - 400
    assert reports.daily(conn, 1, DAY)["net_profit"] == 130


def test_old_rows_without_cost_fall_back(conn):
    s = sell(conn, [{"name": "Cheeni 1 kg"}])
    conn.execute("UPDATE sale_items SET unit_cost = NULL WHERE sale_id = ?", (s["sale_id"],))
    assert reports.daily(conn, 1, DAY)["cogs"] == 140


def test_returned_sale_leaves_the_profit(conn):
    s = sell(conn, [{"name": "Aata 5 kg"}])
    sell(conn, [{"name": "Cheeni 1 kg"}])
    returns.return_sale(conn, 1, s["sale_id"], now=NOW)
    r = reports.daily(conn, 1, DAY)
    assert r["sales"] == 155 and r["cogs"] == 140 and r["net_profit"] == 15
    assert r["returns"]["count"] == 1 and r["returns"]["refund_cash"] == 1020 and r["ledger_check"]["ok"]


def test_range_report_and_invariants(conn):
    for h in (9, 14):
        dispatch(conn, 1, "record_sale", {"kind": "cash", "items": [{"name": "Cheeni 1 kg"}]}, datetime(2026, 12, 14 + (h > 10), h))
    dispatch(conn, 1, "log_expense", {"category": "rent", "amount": 50}, datetime(2026, 12, 15, 8))
    r = reports.range_report(conn, 1, "2026-12-14", "2026-12-15")
    assert r["sales"] == 310 and r["net_profit"] == 310 - 280 - 50 and len(r["days"]) == 2
    assert sum(d["net_profit"] for d in r["days"]) == r["net_profit"]
    assert r["ledger_check"]["ok"]
    with pytest.raises(ToolError):
        reports.range_report(conn, 1, "2026-12-16", "2026-12-15")
    with pytest.raises(ToolError):
        reports.daily(conn, 1, "15/12/2026")


def test_shop_isolation_in_reports(conn):
    conn.execute("INSERT INTO shops (name, owner, city, login_id, password_hash, created_at) VALUES ('B','x','y','b2','h',?)",
                 (NOW.isoformat(),))
    conn.commit()
    sell(conn, [{"name": "Cheeni 1 kg"}])
    assert reports.daily(conn, 2, DAY)["sales"] == 0


def test_report_exports(conn):
    sell(conn, [{"name": "Cheeni 1 kg"}])
    r = reports.daily(conn, 1, DAY)
    csv_text = exports.report_csv(r)
    assert "net_profit,15" in csv_text
    assert exports.report_pdf("Madina", r)[:4] == b"%PDF"


# ---------------- dashboard
def test_dashboard_without_ml(conn, monkeypatch):
    import app.insights as ins
    for name in reports.ML_CALLS:
        monkeypatch.delattr(ins, name, raising=False)
    sell(conn, [{"name": "Cheeni 1 kg"}])
    d = reports.dashboard(conn, 1, date(2026, 12, 15))
    assert d["today"]["sales"] == 155 and d["stock_totals"]["items"] == 2
    assert all(v == {"error": "not available"} for v in d["ml"].values())
    assert "near_expiry_count" not in d


def test_dashboard_ml_failure_is_isolated(conn, monkeypatch):
    import app.insights as ins
    def boom(*a, **k): raise RuntimeError("model broken")
    monkeypatch.setattr(ins, "customer_risk", boom, raising=False)
    d = reports.dashboard(conn, 1, date(2026, 12, 15))
    assert d["ml"]["customer_risk"]["error"] == "model broken"


def test_dashboard_debtors_and_low_stock(conn):
    sell(conn, [{"name": "Aata 5 kg", "qty": 7}], kind="credit", customer_name="Ali", allow_over_limit=True, confirmed=True)
    d = reports.dashboard(conn, 1, date(2026, 12, 15), with_ml=False)
    assert d["top_debtors"][0]["name"] == "Ali" and d["udhaar_outstanding"] == 7140
    assert [i["name"] for i in d["low_stock"]] == ["Aata 5 kg"]       # 3 left, level 5


# ---------------- migration
OLD_SCHEMA = """
CREATE TABLE shops (id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT NOT NULL, owner TEXT NOT NULL DEFAULT '',
  contact TEXT NOT NULL DEFAULT '', city TEXT NOT NULL DEFAULT '', login_id TEXT NOT NULL UNIQUE,
  password_hash TEXT NOT NULL, is_admin INTEGER NOT NULL DEFAULT 0, is_active INTEGER NOT NULL DEFAULT 1,
  plan TEXT NOT NULL DEFAULT 'starter', voice_used INTEGER NOT NULL DEFAULT 0, created_at TEXT NOT NULL);
CREATE TABLE customers (id INTEGER PRIMARY KEY AUTOINCREMENT, shop_id INTEGER NOT NULL, code TEXT NOT NULL,
  name TEXT NOT NULL, phone TEXT NOT NULL, area TEXT, credit_limit INTEGER NOT NULL DEFAULT 0);
CREATE TABLE inventory (id INTEGER PRIMARY KEY AUTOINCREMENT, shop_id INTEGER NOT NULL, name TEXT NOT NULL,
  aliases TEXT NOT NULL DEFAULT '', unit_cost INTEGER NOT NULL DEFAULT 0, sale_price INTEGER NOT NULL DEFAULT 0,
  stock INTEGER NOT NULL DEFAULT 0, expiry TEXT);
CREATE TABLE sales (id INTEGER PRIMARY KEY AUTOINCREMENT, shop_id INTEGER NOT NULL, customer_id INTEGER,
  kind TEXT NOT NULL, total INTEGER NOT NULL, paid INTEGER NOT NULL, created_at TEXT NOT NULL);
CREATE TABLE sale_items (id INTEGER PRIMARY KEY AUTOINCREMENT, sale_id INTEGER NOT NULL, item_name TEXT NOT NULL,
  qty INTEGER NOT NULL, unit_price INTEGER NOT NULL, price_source TEXT NOT NULL);
CREATE TABLE credit_ledger (id INTEGER PRIMARY KEY AUTOINCREMENT, shop_id INTEGER NOT NULL, customer_id INTEGER NOT NULL,
  sale_id INTEGER, kind TEXT NOT NULL CHECK (kind IN ('udhaar', 'payment')), amount INTEGER NOT NULL, created_at TEXT NOT NULL);
INSERT INTO shops (name, login_id, password_hash, created_at) VALUES ('Old', 'old1', 'h', '2026-12-10T10:00:00');
INSERT INTO customers (shop_id, code, name, phone) VALUES (1, 'C001', 'Ali', '03001234567');
INSERT INTO inventory (shop_id, name, unit_cost, sale_price, stock) VALUES (1, 'Cheeni 1 kg', 140, 155, 9);
INSERT INTO sales (shop_id, customer_id, kind, total, paid, created_at) VALUES (1, 1, 'credit', 155, 0, '2026-12-10T10:00:00');
INSERT INTO sale_items (sale_id, item_name, qty, unit_price, price_source) VALUES (1, 'Cheeni 1 kg', 1, 155, 'auto');
INSERT INTO credit_ledger (shop_id, customer_id, sale_id, kind, amount, created_at) VALUES (1, 1, 1, 'udhaar', 155, '2026-12-10T10:00:00');
"""


def test_migration_from_old_schema():
    c = sqlite3.connect(":memory:")
    c.row_factory = sqlite3.Row
    c.executescript(OLD_SCHEMA)
    init_db(c)
    init_db(c)                                            # safe to run twice
    assert c.execute("SELECT version FROM schema_version").fetchone()[0] == __import__("app.db", fromlist=["x"]).SCHEMA_VERSION
    assert c.execute("SELECT status FROM sales").fetchone()[0] == "ok"
    assert c.execute("SELECT opening_capital FROM shops").fetchone()[0] is None
    assert c.execute("SELECT reorder_level FROM inventory").fetchone()[0] == 5
    c.execute("INSERT INTO credit_ledger (shop_id, customer_id, sale_id, kind, amount, created_at) "
              "VALUES (1, 1, 1, 'return', 5, '2026-12-11T10:00:00')")      # 'return' now allowed
    assert c.execute("SELECT COUNT(*) FROM credit_ledger").fetchone()[0] == 2
    r = reports.daily(c, 1, "2026-12-10")                 # old row without cost snapshot still reports
    assert r["sales"] == 155 and r["cogs"] == 140 and r["net_profit"] == 15
    assert galla.capital_setup(c, 1, 1000)["opening_capital"] == 1000
