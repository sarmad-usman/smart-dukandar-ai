"""Daily Galla: opening cash + cash in - expenses = expected closing cash. Plain SQL arithmetic."""
from datetime import date, datetime, timedelta
from typing import Optional

from .tools import ToolError


def get_capital(conn, shop_id: int) -> dict:
    r = conn.execute("SELECT opening_capital, capital_set_at FROM shops WHERE id = ?", (shop_id,)).fetchone()
    return {"opening_capital": r["opening_capital"], "set_at": r["capital_set_at"], "is_set": r["opening_capital"] is not None}


def capital_setup(conn, shop_id: int, amount: int, change: bool = False, now: Optional[datetime] = None) -> dict:
    """Cash the shop had when it started. Set once; changing it later needs change=True on purpose."""
    if amount < 0:
        raise ToolError("Shuru ka cash manfi nahi ho sakta.")
    cur = get_capital(conn, shop_id)
    if cur["is_set"] and not change:
        raise ToolError("Shuru ka cash pehle se darj hai. Badalna ho to 'change' chunein.")
    with conn:
        conn.execute("UPDATE shops SET opening_capital = ?, capital_set_at = ? WHERE id = ?",
                     (amount, (now or datetime.now()).isoformat(timespec="seconds"), shop_id))
    return get_capital(conn, shop_id)


def default_opening(conn, shop_id: int, day: str) -> int:
    """Opening cash for a new day: yesterday's (latest earlier day) counted cash, else its expected cash, else the
    shop's starting capital."""
    prev = conn.execute("SELECT day, counted_cash FROM galla WHERE shop_id = ? AND day < ? ORDER BY day DESC LIMIT 1",
                        (shop_id, day)).fetchone()
    if prev is not None:
        if prev["counted_cash"] is not None:
            return prev["counted_cash"]
        return summary(conn, shop_id, prev["day"])["expected_cash"]
    cap = get_capital(conn, shop_id)
    if cap["is_set"]:
        return cap["opening_capital"]
    raise ToolError("Shuru ka cash batayein (pehli dafa galla khol rahe hain).")


def open_day(conn, shop_id: int, opening_cash: Optional[int] = None, day: Optional[str] = None) -> dict:
    day = day or date.today().isoformat()
    if opening_cash is None:
        opening_cash = default_opening(conn, shop_id, day)
    try:
        with conn:
            conn.execute("INSERT INTO galla (shop_id, day, opening_cash) VALUES (?,?,?)", (shop_id, day, opening_cash))
    except Exception:
        raise ToolError("Is din ka galla pehle se khula hai.")
    return summary(conn, shop_id, day)


def summary(conn, shop_id: int, day: Optional[str] = None) -> dict:
    day = day or date.today().isoformat()
    g = conn.execute("SELECT * FROM galla WHERE shop_id = ? AND day = ?", (shop_id, day)).fetchone()
    if g is None:
        raise ToolError("Is din ka galla abhi khula nahi. Pehle shuru ka cash darj karein.")
    like = day + "%"
    # cash that actually reached the box = paid on sales (cash and part-paid credit) + later udhaar payments
    sales_cash = conn.execute(
        "SELECT COALESCE(SUM(paid),0) v FROM sales WHERE shop_id = ? AND created_at LIKE ?", (shop_id, like)).fetchone()["v"]
    recovered = conn.execute(
        "SELECT COALESCE(SUM(amount),0) v FROM credit_ledger WHERE shop_id = ? AND kind='payment' "
        "AND sale_id IS NULL AND created_at LIKE ?", (shop_id, like)).fetchone()["v"]
    refunds = conn.execute(
        "SELECT COALESCE(SUM(refund_cash),0) v FROM sale_returns WHERE shop_id = ? AND created_at LIKE ?",
        (shop_id, like)).fetchone()["v"]
    spent = conn.execute(
        "SELECT COALESCE(SUM(amount),0) v FROM expenses WHERE shop_id = ? AND recurring = 0 AND created_at LIKE ?",
        (shop_id, like)).fetchone()["v"]
    moves = {r["kind"]: r["v"] for r in conn.execute(
        "SELECT kind, SUM(amount) v FROM cash_moves WHERE shop_id = ? AND created_at LIKE ? GROUP BY kind", (shop_id, like))}
    supplier_cash = conn.execute(
        "SELECT COALESCE(SUM(amount),0) v FROM supplier_ledger WHERE shop_id = ? AND kind = 'payment' AND method = 'cash' "
        "AND created_at LIKE ?", (shop_id, like)).fetchone()["v"]
    stock_cash = moves.get("purchase", 0) + supplier_cash       # goods paid for from the cash box
    took, added = moves.get("owner_draw", 0), moves.get("owner_add", 0)
    expected = g["opening_cash"] + sales_cash + recovered + added - refunds - spent - stock_cash - took
    out = {"day": day, "opening_cash": g["opening_cash"], "cash_sales": sales_cash, "udhaar_recovered": recovered,
           "refunds": refunds, "expenses": spent, "stock_cash": stock_cash, "owner_took": took, "owner_added": added,
           "expected_cash": expected, "closed": bool(g["closed"]),
           "counted_cash": g["counted_cash"], "difference": None}
    if g["counted_cash"] is not None:
        out["difference"] = g["counted_cash"] - expected
    return out


def close_day(conn, shop_id: int, counted_cash: int, day: Optional[str] = None) -> dict:
    s = summary(conn, shop_id, day)
    if s["closed"]:
        raise ToolError("Galla pehle se band hai.")
    with conn:
        conn.execute("UPDATE galla SET counted_cash = ?, closed = 1 WHERE shop_id = ? AND day = ?",
                     (counted_cash, shop_id, s["day"]))
    out = summary(conn, shop_id, s["day"])
    from . import reports   # profit of the same day, so closing the galla also tells the owner how the day went
    rep = reports.daily(conn, shop_id, s["day"])
    out["profit"] = {k: rep[k] for k in ("sales", "cogs", "gross_profit", "expenses", "net_profit", "margin_pct")}
    out["profit"]["text"] = reports.closing_text(rep)
    return out


def start_prompt(conn, shop_id: int, day: Optional[str] = None) -> dict:
    """What the app needs to gently offer "start your day": is today's galla open, and what would the opening cash be."""
    day = day or date.today().isoformat()
    if conn.execute("SELECT 1 FROM galla WHERE shop_id = ? AND day = ?", (shop_id, day)).fetchone():
        return {"opened": True, "suggested": None, "first_time": False}
    try:
        return {"opened": False, "suggested": default_opening(conn, shop_id, day), "first_time": False}
    except ToolError:
        return {"opened": False, "suggested": None, "first_time": True}      # no yesterday and no starting capital yet


def edit_day(conn, shop_id: int, opening_cash: Optional[int] = None, counted_cash: Optional[int] = None,
             reopen: bool = False, day: Optional[str] = None) -> dict:
    """Correct a mistake in today's galla: the opening cash, the counted cash, or open a closed day again."""
    s = summary(conn, shop_id, day)
    if opening_cash is not None and opening_cash < 0 or counted_cash is not None and counted_cash < 0:
        raise ToolError("Raqam manfi nahi ho sakti.")
    with conn:
        if opening_cash is not None:
            conn.execute("UPDATE galla SET opening_cash = ? WHERE shop_id = ? AND day = ?", (opening_cash, shop_id, s["day"]))
        if counted_cash is not None:
            conn.execute("UPDATE galla SET counted_cash = ?, closed = 1 WHERE shop_id = ? AND day = ?", (counted_cash, shop_id, s["day"]))
        if reopen:
            conn.execute("UPDATE galla SET counted_cash = NULL, closed = 0 WHERE shop_id = ? AND day = ?", (shop_id, s["day"]))
    return summary(conn, shop_id, s["day"])


# ------------------------------------------------------------------ owner's own cash, and goods bought with cash
KINDS = ("owner_draw", "owner_add", "purchase")


def add_cash_move(conn, shop_id: int, kind: str, amount: int, note: str = "", now: Optional[datetime] = None) -> dict:
    """Cash the owner took out for himself (owner_draw), put in (owner_add), or paid for goods (purchase).
    None of these is an expense, so profit does not change, only the cash box does."""
    if kind not in KINDS:
        raise ToolError("Qism 'owner_draw', 'owner_add' ya 'purchase' ho sakti hai.")
    if not isinstance(amount, int) or amount <= 0:
        raise ToolError("Raqam zero se zyada honi chahiye.")
    with conn:
        cur = conn.execute("INSERT INTO cash_moves (shop_id, kind, amount, note, created_at) VALUES (?,?,?,?,?)",
                           (shop_id, kind, amount, note.strip()[:200], (now or datetime.now()).isoformat(timespec="seconds")))
    return {"id": cur.lastrowid, "kind": kind, "amount": amount}


def list_cash_moves(conn, shop_id: int, day: Optional[str] = None, limit: int = 100) -> list[dict]:
    day = day or date.today().isoformat()
    return [dict(r) for r in conn.execute(
        "SELECT id, kind, amount, note, created_at FROM cash_moves WHERE shop_id = ? AND created_at LIKE ? "
        "ORDER BY id DESC LIMIT ?", (shop_id, day + "%", limit))]


def delete_cash_move(conn, shop_id: int, move_id: int) -> None:
    if conn.execute("SELECT 1 FROM cash_moves WHERE id = ? AND shop_id = ?", (move_id, shop_id)).fetchone() is None:
        raise ToolError("Yeh entry nahi mili.")
    with conn:
        conn.execute("DELETE FROM cash_moves WHERE id = ? AND shop_id = ?", (move_id, shop_id))


def history(conn, shop_id: int, days: int = 30) -> list[dict]:
    """One row per day that had any activity, newest first: sales, number of sales, cost, daily expenses, profit,
    monthly bills, and the owner's own cash. Items of one day come from /reports/daily?day=."""
    from . import reports
    days = max(1, min(int(days), 366))
    start = (date.today() - timedelta(days=days - 1)).isoformat()
    seen = set()
    for sql in ("SELECT DISTINCT substr(created_at,1,10) d FROM sales WHERE shop_id = ? AND substr(created_at,1,10) >= ?",
                "SELECT DISTINCT substr(created_at,1,10) d FROM expenses WHERE shop_id = ? AND substr(created_at,1,10) >= ?",
                "SELECT DISTINCT substr(created_at,1,10) d FROM cash_moves WHERE shop_id = ? AND substr(created_at,1,10) >= ?",
                "SELECT day d FROM galla WHERE shop_id = ? AND day >= ?"):
        seen.update(r["d"] for r in conn.execute(sql, (shop_id, start)))
    out = []
    for d in sorted(seen, reverse=True):
        r = reports.summary(conn, shop_id, d, d)
        row = {k: r[k] for k in ("sales_count", "sales", "cogs", "expenses", "net_profit", "monthly_bills", "owner_took", "owner_added")}
        row["day"] = d
        g = conn.execute("SELECT opening_cash, counted_cash, closed FROM galla WHERE shop_id = ? AND day = ?", (shop_id, d)).fetchone()
        row["opening_cash"] = g["opening_cash"] if g else None
        row["counted_cash"] = g["counted_cash"] if g else None
        row["closed"] = bool(g["closed"]) if g else False
        out.append(row)
    return out
