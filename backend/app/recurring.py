"""Monthly recurring expenses (rent, electricity, wages ...).

The shopkeeper picks a day of the month once. On that day (and any later day until handled) the item shows up as
"due". Nothing is asked on other days. The amount is fixed or "ask" (a bill that changes every month, like electricity),
and in both cases the shopkeeper can edit the amount on the due day. Day, mode and amount can be changed at any time.
This is plain service code, not an agent tool: the agent stays at the five tools in the proposal.
"""
import calendar
from datetime import date, datetime, timedelta
from typing import Literal, Optional

from .schemas import LogExpenseArgs
from .tools import ToolError, log_expense

CATEGORIES = ("rent", "electricity", "wages", "tea", "transport", "other")


def _period(d: date) -> str:
    return d.strftime("%Y-%m")


def _effective_day(day: int, d: date) -> int:
    """Day 31 in a 30 day month (or 29 and 30 in February) means the last day of that month."""
    return min(day, calendar.monthrange(d.year, d.month)[1])


def _get(conn, shop_id: int, rid: int):
    row = conn.execute("SELECT * FROM recurring_expenses WHERE id = ? AND shop_id = ?", (rid, shop_id)).fetchone()
    if row is None:
        raise ToolError("Yeh mahana kharcha nahi mila.")
    return row


def add_recurring(conn, shop_id: int, category: str, label: str, day_of_month: int,
                  amount_mode: Literal["fixed", "ask"], fixed_amount: Optional[int] = None) -> dict:
    if category not in CATEGORIES:
        raise ToolError("Kharche ki qism theek nahi.")
    if not 1 <= day_of_month <= 31:
        raise ToolError("Din 1 se 31 ke beech hona chahiye.")
    if amount_mode == "fixed" and (not fixed_amount or fixed_amount <= 0):
        raise ToolError("Tay shuda raqam batayein.")
    if amount_mode not in ("fixed", "ask"):
        raise ToolError("Raqam ka tareeqa 'fixed' ya 'ask' ho sakta hai.")
    with conn:
        cur = conn.execute(
            "INSERT INTO recurring_expenses (shop_id, category, label, day_of_month, amount_mode, fixed_amount) "
            "VALUES (?,?,?,?,?,?)",
            (shop_id, category, label, day_of_month, amount_mode, fixed_amount if amount_mode == "fixed" else None))
    return {"id": cur.lastrowid, "label": label, "day_of_month": day_of_month, "amount_mode": amount_mode}


def update_recurring(conn, shop_id: int, rid: int, day_of_month: Optional[int] = None,
                     amount_mode: Optional[str] = None, fixed_amount: Optional[int] = None,
                     active: Optional[bool] = None) -> dict:
    row = _get(conn, shop_id, rid)
    day = day_of_month if day_of_month is not None else row["day_of_month"]
    mode = amount_mode or row["amount_mode"]
    amount = fixed_amount if fixed_amount is not None else row["fixed_amount"]
    if not 1 <= day <= 31:
        raise ToolError("Din 1 se 31 ke beech hona chahiye.")
    if mode not in ("fixed", "ask"):
        raise ToolError("Raqam ka tareeqa 'fixed' ya 'ask' ho sakta hai.")
    if mode == "fixed" and (not amount or amount <= 0):
        raise ToolError("Tay shuda raqam batayein.")
    with conn:
        conn.execute("UPDATE recurring_expenses SET day_of_month = ?, amount_mode = ?, fixed_amount = ?, active = ? "
                     "WHERE id = ?", (day, mode, amount if mode == "fixed" else None,
                                      int(active) if active is not None else row["active"], rid))
    return {"id": rid, "day_of_month": day, "amount_mode": mode, "fixed_amount": amount if mode == "fixed" else None}


def list_recurring(conn, shop_id: int) -> list[dict]:
    return [dict(r) for r in conn.execute(
        "SELECT * FROM recurring_expenses WHERE shop_id = ? ORDER BY day_of_month, label", (shop_id,))]


def due_items(conn, shop_id: int, today: Optional[date] = None) -> list[dict]:
    """Items to show now: active, this month's day has arrived, and not already done, skipped or snoozed."""
    today = today or date.today()
    period = _period(today)
    out = []
    for r in conn.execute("SELECT * FROM recurring_expenses WHERE shop_id = ? AND active = 1", (shop_id,)):
        due_day = _effective_day(r["day_of_month"], today)
        if due_day > today.day:
            continue
        st = conn.execute("SELECT * FROM recurring_state WHERE recurring_id = ? AND period = ?",
                          (r["id"], period)).fetchone()
        if st is not None:
            if st["status"] in ("done", "skipped"):
                continue
            if st["status"] == "snoozed" and st["snooze_until"] and st["snooze_until"] > today.isoformat():
                continue
        suggested = r["fixed_amount"] if r["amount_mode"] == "fixed" else r["last_amount"]
        out.append({"id": r["id"], "label": r["label"], "category": r["category"], "amount_mode": r["amount_mode"],
                    "suggested_amount": suggested, "needs_amount": suggested is None,
                    "due_day": due_day, "overdue_days": today.day - due_day})
    return out


def confirm_recurring(conn, shop_id: int, rid: int, amount: Optional[int] = None,
                      today: Optional[date] = None, now: Optional[datetime] = None) -> dict:
    """Records the expense. `amount` overrides the suggestion, so the owner can edit it on the day."""
    today = today or date.today()
    row = _get(conn, shop_id, rid)
    period = _period(today)
    done = conn.execute("SELECT status FROM recurring_state WHERE recurring_id = ? AND period = ?",
                        (rid, period)).fetchone()
    if done is not None and done["status"] == "done":
        raise ToolError("Is mahine ka yeh kharcha pehle se darj hai.")
    value = amount if amount is not None else (row["fixed_amount"] if row["amount_mode"] == "fixed" else row["last_amount"])
    if not value or value <= 0:
        raise ToolError("Is mahine ki raqam batayein.")
    exp = log_expense(conn, shop_id, LogExpenseArgs(category=row["category"], amount=value, note=row["label"], monthly=True),
                      now or datetime.combine(today, datetime.now().time()))
    with conn:
        conn.execute("UPDATE recurring_expenses SET last_amount = ? WHERE id = ?", (value, rid))
        conn.execute("INSERT OR REPLACE INTO recurring_state (recurring_id, period, status, expense_id) "
                     "VALUES (?,?,?,?)", (rid, period, "done", exp["expense_id"]))
    return {"recurring_id": rid, "label": row["label"], "amount": value, "expense_id": exp["expense_id"]}


def skip_recurring(conn, shop_id: int, rid: int, today: Optional[date] = None) -> dict:
    today = today or date.today()
    _get(conn, shop_id, rid)
    with conn:
        conn.execute("INSERT OR REPLACE INTO recurring_state (recurring_id, period, status) VALUES (?,?,?)",
                     (rid, _period(today), "skipped"))
    return {"recurring_id": rid, "status": "skipped"}


def snooze_recurring(conn, shop_id: int, rid: int, today: Optional[date] = None, days: int = 1) -> dict:
    """'Kal batana': hide until tomorrow (or `days` later)."""
    today = today or date.today()
    _get(conn, shop_id, rid)
    until = (today + timedelta(days=days)).isoformat()
    with conn:
        conn.execute("INSERT OR REPLACE INTO recurring_state (recurring_id, period, status, snooze_until) "
                     "VALUES (?,?,?,?)", (rid, _period(today), "snoozed", until))
    return {"recurring_id": rid, "status": "snoozed", "until": until}
