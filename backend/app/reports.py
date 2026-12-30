"""Profit reports: sales, cost of goods, expenses and net profit for a day or a date range, plus the dashboard.
Cost of goods uses the cost saved on each sale line at the time of the sale (old rows fall back to the item's current
cost), so changing a cost later never rewrites past profit. Only sales with status 'ok' count; a returned sale is
removed from sales and from cost together."""
from datetime import date, datetime, timedelta
from typing import Optional

from .tools import ToolError, customer_balance, customer_balances

_COGS = "COALESCE(si.unit_cost, inv.unit_cost, 0)"


def _day(d) -> str:
    if isinstance(d, date):
        return d.isoformat()
    try:
        return date.fromisoformat(d).isoformat()
    except (TypeError, ValueError):
        raise ToolError("Tareekh YYYY-MM-DD mein likhein.")


def _one(conn, sql, args):
    return conn.execute(sql, args).fetchone()


def summary(conn, shop_id: int, start: str, end: str) -> dict:
    """Totals for sales dated start..end inclusive (both YYYY-MM-DD)."""
    s = _one(conn, "SELECT COUNT(*) n, COALESCE(SUM(total),0) total, COALESCE(SUM(paid),0) paid FROM sales "
                   "WHERE shop_id = ? AND status = 'ok' AND substr(created_at,1,10) BETWEEN ? AND ?", (shop_id, start, end))
    cogs = _one(conn, f"""SELECT COALESCE(SUM(si.qty * {_COGS}),0) v FROM sale_items si
                          JOIN sales s ON s.id = si.sale_id
                          LEFT JOIN inventory inv ON inv.shop_id = s.shop_id AND inv.name = si.item_name
                          WHERE s.shop_id = ? AND s.status = 'ok' AND substr(s.created_at,1,10) BETWEEN ? AND ?""",
                (shop_id, start, end))["v"]
    exp_rows = conn.execute("SELECT category, SUM(amount) v FROM expenses WHERE shop_id = ? AND recurring = 0 AND "
                            "substr(created_at,1,10) BETWEEN ? AND ? GROUP BY category ORDER BY v DESC",
                            (shop_id, start, end)).fetchall()
    expenses = sum(r["v"] for r in exp_rows)
    bill_rows = conn.execute("SELECT category, SUM(amount) v FROM expenses WHERE shop_id = ? AND recurring = 1 AND "
                             "substr(created_at,1,10) BETWEEN ? AND ? GROUP BY category ORDER BY v DESC",
                             (shop_id, start, end)).fetchall()
    monthly_bills = sum(r["v"] for r in bill_rows)
    owner = {r["kind"]: r["v"] for r in conn.execute(
        "SELECT kind, SUM(amount) v FROM cash_moves WHERE shop_id = ? AND substr(created_at,1,10) BETWEEN ? AND ? GROUP BY kind",
        (shop_id, start, end))}
    ret = _one(conn, "SELECT COUNT(*) n, COALESCE(SUM(r.refund_cash),0) cash, COALESCE(SUM(s.total),0) amount "
                     "FROM sale_returns r JOIN sales s ON s.id = r.sale_id WHERE r.shop_id = ? AND "
                     "substr(r.created_at,1,10) BETWEEN ? AND ?", (shop_id, start, end))
    gross = s["total"] - cogs
    net = gross - expenses
    return {"start": start, "end": end, "sales_count": s["n"], "sales": s["total"], "cogs": cogs, "gross_profit": gross,
            "expenses": expenses, "net_profit": net,
            "monthly_bills": monthly_bills, "net_after_bills": net - monthly_bills,
            "monthly_breakdown": [{"category": r["category"], "amount": r["v"]} for r in bill_rows],
            "owner_took": owner.get("owner_draw", 0), "owner_added": owner.get("owner_add", 0),
            "margin_pct": round(net * 100 / s["total"], 1) if s["total"] else None,
            "cash_received": s["paid"], "udhaar_given": s["total"] - s["paid"],
            "expense_breakdown": [{"category": r["category"], "amount": r["v"]} for r in exp_rows],
            "returns": {"count": ret["n"], "sale_amount": ret["amount"], "refund_cash": ret["cash"]}}


def top_items(conn, shop_id: int, start: str, end: str, limit: int = 5) -> list[dict]:
    rows = conn.execute(f"""SELECT si.item_name name, SUM(si.qty) qty, SUM(si.qty * si.unit_price) revenue,
                                   SUM(si.qty * {_COGS}) cogs
                            FROM sale_items si JOIN sales s ON s.id = si.sale_id
                            LEFT JOIN inventory inv ON inv.shop_id = s.shop_id AND inv.name = si.item_name
                            WHERE s.shop_id = ? AND s.status = 'ok' AND substr(s.created_at,1,10) BETWEEN ? AND ?
                            GROUP BY si.item_name ORDER BY (SUM(si.qty * si.unit_price) - SUM(si.qty * {_COGS})) DESC
                            LIMIT ?""", (shop_id, start, end, limit)).fetchall()
    return [{"name": r["name"], "qty": r["qty"], "revenue": r["revenue"], "cogs": r["cogs"],
             "profit": r["revenue"] - r["cogs"]} for r in rows]


def ledger_check(conn, shop_id: int, rep: dict) -> dict:
    """Recompute from the raw item rows and compare with the report."""
    s, e = rep["start"], rep["end"]
    items_rev = _one(conn, "SELECT COALESCE(SUM(si.qty * si.unit_price),0) v FROM sale_items si JOIN sales s ON s.id = si.sale_id "
                           "WHERE s.shop_id = ? AND s.status = 'ok' AND substr(s.created_at,1,10) BETWEEN ? AND ?",
                     (shop_id, s, e))["v"]
    checks = [
        ("sale lines add up to sales total", items_rev == rep["sales"], f"lines {items_rev}, sales {rep['sales']}"),
        ("net profit = sales - cost - expenses", rep["net_profit"] == rep["sales"] - rep["cogs"] - rep["expenses"],
         f"net {rep['net_profit']}"),
        ("cash + udhaar = sales", rep["cash_received"] + rep["udhaar_given"] == rep["sales"], ""),
    ]
    return {"ok": all(c[1] for c in checks), "checks": [{"name": n, "ok": ok, "detail": d} for n, ok, d in checks]}


def _trend(conn, shop_id: int, end: date, days: int = 7) -> list[dict]:
    out = []
    for i in range(days - 1, -1, -1):
        d = (end - timedelta(days=i)).isoformat()
        r = summary(conn, shop_id, d, d)
        out.append({"day": d, "sales": r["sales"], "cogs": r["cogs"], "expenses": r["expenses"], "net_profit": r["net_profit"]})
    return out


def daily(conn, shop_id: int, day=None) -> dict:
    d = _day(day or date.today())
    rep = summary(conn, shop_id, d, d)
    rep["day"] = d
    rep["top_items"] = top_items(conn, shop_id, d, d)
    rep["items_sold"] = top_items(conn, shop_id, d, d, limit=500)
    rep["items_qty"] = sum(i["qty"] for i in rep["items_sold"])
    rep["trend_7d"] = _trend(conn, shop_id, date.fromisoformat(d))
    rep["ledger_check"] = ledger_check(conn, shop_id, rep)
    return rep


def range_report(conn, shop_id: int, start, end) -> dict:
    a, b = _day(start), _day(end)
    if a > b:
        raise ToolError("Shuru ki tareekh aakhri tareekh se pehle honi chahiye.")
    if (date.fromisoformat(b) - date.fromisoformat(a)).days > 366:
        raise ToolError("Ek saal se zyada ki range nahi.")
    rep = summary(conn, shop_id, a, b)
    rep["top_items"] = top_items(conn, shop_id, a, b)
    rep["days"] = []
    d = date.fromisoformat(a)
    while d <= date.fromisoformat(b):
        r = summary(conn, shop_id, d.isoformat(), d.isoformat())
        rep["days"].append({"day": d.isoformat(), "sales": r["sales"], "cogs": r["cogs"], "expenses": r["expenses"],
                            "net_profit": r["net_profit"]})
        d += timedelta(days=1)
    rep["ledger_check"] = ledger_check(conn, shop_id, rep)
    return rep


def _rs(n: int) -> str:
    return f"Rs. {n:,}"


def closing_text(rep: dict, shop_name: str = "") -> str:
    """The closing statement for the owner (also fine to send as a message). Roman Urdu unless the request asked for
    English or Urdu (X-Lang, see messages.install)."""
    from .messages import LANG
    lang = LANG.get() or "roman"
    head = f"{shop_name} - " if shop_name else ""
    day = rep.get("day", rep["start"])
    best = rep["top_items"][0]["name"] if rep.get("top_items") else None
    profit, loss = rep["net_profit"] >= 0, _rs(abs(rep["net_profit"]))
    if lang == "en":
        line = f"Today's profit is {loss}" if profit else f"Today there was a loss of {loss}"
        txt = (f"{head}{day}: {line}. Sales {_rs(rep['sales'])}, cost {_rs(rep['cogs'])}, expenses {_rs(rep['expenses'])}. "
               f"Cash received {_rs(rep['cash_received'])}, credit given {_rs(rep['udhaar_given'])}.")
        return txt + (f" Most profitable item: {best}." if best else "")
    if lang == "ur":
        line = f"آج کا منافع {loss}" if profit else f"آج {loss} کا نقصان ہوا"
        txt = (f"{head}{day}: {line}۔ فروخت {_rs(rep['sales'])}، لاگت {_rs(rep['cogs'])}، خرچہ {_rs(rep['expenses'])}۔ "
               f"نقد آیا {_rs(rep['cash_received'])}، ادھار دیا {_rs(rep['udhaar_given'])}۔")
        return txt + (f" سب سے زیادہ منافع: {best}۔" if best else "")
    line = f"Aaj ka munafa {loss}" if profit else f"Aaj {loss} ka nuqsaan hua"
    txt = (f"{head}{day}: {line}. Sale {_rs(rep['sales'])}, lagat {_rs(rep['cogs'])}, "
           f"kharcha {_rs(rep['expenses'])}. Cash aaya {_rs(rep['cash_received'])}, udhaar diya {_rs(rep['udhaar_given'])}.")
    if best:
        txt += f" Sab se zyada munafa: {best}."
    return txt


# ------------------------------------------------------------------ dashboard
ML_CALLS = ("sales_forecast", "anomalies", "segments", "expiry_risk", "price_suggestions",
            "customer_risk", "reorder_suggestions", "combos")


import threading
_ML_LOCK = threading.Lock()
_ML_CACHE: dict = {}
_ML_TTL = 60.0


def _ml(conn, shop_id: int) -> dict:
    """ML cards are advisory, so they are recomputed at most once a minute per shop (the numbers change slowly).
    This keeps the dashboard fast when many requests arrive together."""
    import time
    hit = _ML_CACHE.get(shop_id)
    if hit and time.monotonic() - hit[0] < _ML_TTL:
        return hit[1]
    with _ML_LOCK:   # single flight: concurrent callers wait for one computation instead of repeating it
        hit = _ML_CACHE.get(shop_id)
        if hit and time.monotonic() - hit[0] < _ML_TTL:
            return hit[1]
        out = _ml_compute(conn, shop_id)
        if len(_ML_CACHE) > 200:
            _ML_CACHE.clear()
        _ML_CACHE[shop_id] = (time.monotonic(), out)
        return out


def _ml_compute(conn, shop_id: int) -> dict:
    """Each ML result fails on its own: a missing or broken model gives {"error": ...}, never a 500."""
    try:
        from . import insights
    except Exception as e:
        return {name: {"error": f"insights unavailable: {e}"} for name in ML_CALLS}
    out = {}
    for name in ML_CALLS:
        fn = getattr(insights, name, None)
        if fn is None:
            out[name] = {"error": "not available"}
            continue
        try:
            res = fn(conn, shop_id)
            out[name] = res[:10] if isinstance(res, list) else res
        except Exception as e:
            out[name] = {"error": str(e)[:200]}
    return out


def dashboard(conn, shop_id: int, today: Optional[date] = None, with_ml: bool = True) -> dict:
    from . import recurring, stock
    today = today or date.today()
    day = today.isoformat()
    rep = daily(conn, shop_id, day)
    g = conn.execute("SELECT * FROM galla WHERE shop_id = ? AND day = ?", (shop_id, day)).fetchone()
    cash = None
    if g is not None:
        from . import galla
        cash = galla.summary(conn, shop_id, day)
    debtors = []
    balances = customer_balances(conn, shop_id)
    for c in conn.execute("SELECT * FROM customers WHERE shop_id = ?", (shop_id,)).fetchall():
        bal = balances.get(c["id"], 0)
        if bal > 0:
            debtors.append({"customer_id": c["code"], "name": c["name"], "balance": bal})
    debtors.sort(key=lambda x: -x["balance"])
    st = stock.list_stock(conn, shop_id, today)
    out = {
        "day": day,
        "today": {k: rep[k] for k in ("sales", "sales_count", "cogs", "gross_profit", "expenses", "net_profit",
                                       "margin_pct", "cash_received", "udhaar_given")},
        "trend_7d": rep["trend_7d"], "top_items": rep["top_items"],
        "cash": cash and {"opening_cash": cash["opening_cash"], "expected_cash": cash["expected_cash"], "closed": cash["closed"]},
        "udhaar_outstanding": sum(d["balance"] for d in debtors), "top_debtors": debtors[:5],
        "low_stock": [{"id": i["id"], "name": i["name"], "stock": i["stock"], "reorder_level": i["reorder_level"]}
                      for i in st["items"] if i["low_stock"]][:10],
        "stock_totals": st["totals"],
        "recurring_due": recurring.due_items(conn, shop_id, today),
    }
    out["ml"] = _ml(conn, shop_id) if with_ml else {}
    return out
