"""The five deterministic agent tools plus the dispatcher.
Every function takes an open sqlite3 connection and the caller's shop_id, so one shop can
never touch another shop's rows. Writes happen inside one transaction (all or nothing)."""
from .db import IntegrityError
from .identity import norm_phone
import sqlite3
from datetime import datetime
from typing import Any, Optional

from pydantic import ValidationError

from .schemas import (
    TOOL_ARGS,
    GenerateStatementArgs,
    LogExpenseArgs,
    ManageCreditArgs,
    RecordSaleArgs,
    UpdateInventoryArgs,
)
from .statements import build_statement


HIGH_VALUE_LIMIT = 5000


class ToolError(Exception):
    """A business-rule problem that should be shown to the shopkeeper as is."""


def _now(now: Optional[datetime]) -> str:
    return (now or datetime.now()).isoformat(timespec="seconds")


def _norm(text: str) -> str:
    return " ".join(text.lower().split())


def _check_not_duplicate(conn, shop_id: int, name: Optional[str], phone: Optional[str], skip_id: Optional[int] = None):
    """One person, one profile: the same name (any case / spacing) or the same mobile number is refused."""
    for r in conn.execute("SELECT id, name, phone FROM customers WHERE shop_id = ?", (shop_id,)).fetchall():
        if r["id"] == skip_id:
            continue
        if name and _norm(r["name"]) == _norm(name):
            raise ToolError(f"{r['name']} pehle se register hai.")
        if phone and norm_phone(phone) and norm_phone(r["phone"]) == norm_phone(phone):
            raise ToolError(f"Yeh number {r['name']} ke naam par pehle se register hai.")


# ---------------------------------------------------------------- lookups
def find_customer(conn, shop_id: int, name: Optional[str] = None, code: Optional[str] = None):
    """Customer ID (C001) is exact and wins; otherwise match by name. Returns None if a name is unknown."""
    rows = conn.execute("SELECT * FROM customers WHERE shop_id = ?", (shop_id,)).fetchall()
    if code:
        hit = [r for r in rows if r["code"].lower() == code.strip().lower()]
        if not hit:
            raise ToolError(f"Customer ID {code} nahi mila.")
        return hit[0]
    if not name:
        raise ToolError("Customer ka naam ya ID batayein.")
    wanted = _norm(name)
    exact = [r for r in rows if _norm(r["name"]) == wanted]
    if exact:
        return exact[0]
    partial = [r for r in rows if wanted in _norm(r["name"])]
    if len(partial) == 1:
        return partial[0]
    if len(partial) > 1:
        names = ", ".join(r["name"] for r in partial)
        raise ToolError(f"Kai customers match karte hain: {names}. Poora naam batayein.")
    return None


def find_item(conn, shop_id: int, name: str):
    rows = conn.execute("SELECT * FROM inventory WHERE shop_id = ?", (shop_id,)).fetchall()
    wanted = _norm(name)
    for r in rows:
        names = [_norm(r["name"])] + [_norm(a) for a in r["aliases"].split(",") if a.strip()]
        if wanted in names:
            return r
    partial = [r for r in rows if wanted in _norm(r["name"]) or _norm(r["name"]) in wanted]
    if len(partial) == 1:
        return partial[0]
    return None


def customer_balance(conn, shop_id: int, customer_id: int) -> int:
    row = conn.execute(
        """SELECT COALESCE(SUM(CASE kind WHEN 'udhaar' THEN amount ELSE -amount END), 0) AS bal
           FROM credit_ledger WHERE shop_id = ? AND customer_id = ?""",
        (shop_id, customer_id),
    ).fetchone()
    return int(row["bal"])


def customer_balances(conn, shop_id: int) -> dict:
    """Every customer's balance in one query (the list pages used to ask once per customer)."""
    rows = conn.execute(
        """SELECT customer_id, COALESCE(SUM(CASE kind WHEN 'udhaar' THEN amount ELSE -amount END), 0) AS bal
           FROM credit_ledger WHERE shop_id = ? GROUP BY customer_id""", (shop_id,)).fetchall()
    return {r["customer_id"]: int(r["bal"]) for r in rows}


# ---------------------------------------------------------------- tool 1
def record_sale(conn, shop_id: int, a: RecordSaleArgs, now: Optional[datetime] = None) -> dict:
    customer = None
    if a.customer_name or a.customer_id:
        customer = find_customer(conn, shop_id, a.customer_name, a.customer_id)
        if customer is None and a.kind == "credit":
            raise ToolError(f"{a.customer_name} abhi register nahi hai. Pehle customer profile banayein.")
    if a.kind == "credit" and customer is None:
        raise ToolError("Udhaar ke liye customer ka naam zaroori hai.")

    # Dual-mode pricing: custom price wins, otherwise use the saved inventory price.
    lines, total = [], 0
    for line in a.items:
        item = find_item(conn, shop_id, line.name)
        if line.unit_price is not None:
            unit, source = line.unit_price, "custom"
        elif item is not None and item["sale_price"] > 0:
            unit, source = item["sale_price"], "auto"
        else:
            raise ToolError(f"'{line.name}' ki qeemat inventory mein nahi hai. Qeemat bata dein.")
        if item is not None and item["stock"] < line.qty:
            raise ToolError(f"{item['name']} ka stock kam hai (maujood: {item['stock']}).")
        lines.append({"name": item["name"] if item else line.name, "item_id": item["id"] if item else None,
                      "qty": line.qty, "unit_price": unit, "price_source": source, "line_total": unit * line.qty,
                      "unit_cost": item["unit_cost"] if item else None})
        total += unit * line.qty

    paid = a.paid if a.paid is not None else (total if a.kind == "cash" else 0)
    if paid > total:
        raise ToolError("Paid raqam total se zyada nahi ho sakti.")
    owed = total - paid
    if a.kind == "cash" and owed:
        raise ToolError("Cash sale mein poori raqam leni hoti hai. Baqi ho to 'credit' chunein.")

    warning = None
    previous = 0
    if customer is not None:
        previous = customer_balance(conn, shop_id, customer["id"])
        limit = customer["credit_limit"]
        if owed and limit and previous + owed > limit:
            if not a.allow_over_limit:
                raise ToolError(
                    f"Credit limit Rs. {limit} paar ho rahi hai (baqi {previous} + naya {owed}). "
                    "Confirm karna ho to allow_over_limit chunein."
                )
            warning = "over_limit"

    # Proposal safeguard: entries above Rs. 5,000 show an editable confirmation card first.
    if a.dry_run or (total > HIGH_VALUE_LIMIT and not a.confirmed):
        return {
            "needs_confirmation": True,
            "reason": "Preview, abhi save nahi hua." if a.dry_run else f"Total Rs. {total}, Rs. {HIGH_VALUE_LIMIT} se zyada hai.",
            "customer": customer["name"] if customer else None,
            "customer_id": customer["code"] if customer else None, "kind": a.kind,
            "lines": [{k: v for k, v in ln.items() if k not in ("item_id", "unit_cost")} for ln in lines],
            "total": total, "paid": paid, "owed_now": owed, "previous_balance": previous, "warning": warning,
        }

    ts = _now(now)
    with conn:
        cur = conn.execute(
            "INSERT INTO sales (shop_id, customer_id, kind, total, paid, created_at) VALUES (?,?,?,?,?,?)",
            (shop_id, customer["id"] if customer else None, a.kind, total, paid, ts),
        )
        sale_id = cur.lastrowid
        for ln in lines:
            conn.execute(
                "INSERT INTO sale_items (sale_id, item_name, qty, unit_price, price_source, unit_cost) VALUES (?,?,?,?,?,?)",
                (sale_id, ln["name"], ln["qty"], ln["unit_price"], ln["price_source"], ln["unit_cost"]),
            )
            if ln["item_id"] is not None:
                # Atomic guarded decrement: under concurrent sales the stock can never go below zero.
                got = conn.execute("UPDATE inventory SET stock = stock - ? WHERE id = ? AND shop_id = ? AND stock >= ?",
                                   (ln["qty"], ln["item_id"], shop_id, ln["qty"]))
                if got.rowcount != 1:
                    raise ToolError(f"{ln['name']} ka stock kam hai, kisi aur sale ne abhi use kar liya.")
        if owed:
            conn.execute(
                "INSERT INTO credit_ledger (shop_id, customer_id, sale_id, kind, amount, created_at) VALUES (?,?,?,?,?,?)",
                (shop_id, customer["id"], sale_id, "udhaar", owed, ts),
            )
    new_balance = previous + owed if customer is not None else 0
    return {
        "sale_id": sale_id, "kind": a.kind, "customer": customer["name"] if customer else None,
        "customer_id": customer["code"] if customer else None,
        "lines": [{k: v for k, v in ln.items() if k not in ("item_id", "unit_cost")} for ln in lines],
        "total": total, "paid": paid, "owed_now": owed,
        "previous_balance": previous, "customer_balance": new_balance, "warning": warning, "created_at": ts,
        "ledger_check": verify_sale(conn, shop_id, sale_id),
    }


def verify_sale(conn, shop_id: int, sale_id: int) -> dict:
    """Re-read what was stored and check it against the ledger, independent of the code path that wrote it."""
    sale = conn.execute("SELECT * FROM sales WHERE id = ? AND shop_id = ?", (sale_id, shop_id)).fetchone()
    if sale is None:
        raise ToolError("Sale nahi mili.")
    items_total = conn.execute(
        "SELECT COALESCE(SUM(qty * unit_price), 0) v FROM sale_items WHERE sale_id = ?", (sale_id,)).fetchone()["v"]
    udhaar = conn.execute(
        "SELECT COALESCE(SUM(amount), 0) v FROM credit_ledger WHERE sale_id = ? AND kind = 'udhaar'",
        (sale_id,)).fetchone()["v"]
    checks = [
        ("items add up to total", items_total == sale["total"], f"items {items_total}, total {sale['total']}"),
        ("paid is not more than total", sale["paid"] <= sale["total"], f"paid {sale['paid']}"),
        ("udhaar entry equals total minus paid", udhaar == sale["total"] - sale["paid"],
         f"ledger {udhaar}, expected {sale['total'] - sale['paid']}"),
    ]
    if sale["customer_id"] is not None:
        ledger_bal = customer_balance(conn, shop_id, sale["customer_id"])
        checks.append(("customer balance is not negative", ledger_bal >= 0, f"balance {ledger_bal}"))
    negative = conn.execute("SELECT COUNT(*) c FROM inventory WHERE shop_id = ? AND stock < 0", (shop_id,)).fetchone()["c"]
    checks.append(("no item has negative stock", negative == 0, f"{negative} item(s) below zero"))
    return {"ok": all(c[1] for c in checks),
            "checks": [{"name": n, "ok": ok, "detail": d} for n, ok, d in checks]}


# ---------------------------------------------------------------- tool 2
def update_inventory(conn, shop_id: int, a: UpdateInventoryArgs, now: Optional[datetime] = None) -> dict:
    item = find_item(conn, shop_id, a.name)
    with conn:
        if item is None:
            if a.sale_price is None:
                raise ToolError("Naya item banane ke liye sale price zaroori hai.")
            stock = a.set_stock if a.set_stock is not None else a.add_stock
            conn.execute(
                "INSERT INTO inventory (shop_id, name, aliases, unit_cost, sale_price, stock, expiry) VALUES (?,?,?,?,?,?,?)",
                (shop_id, a.name, a.aliases or "", a.unit_cost or 0, a.sale_price, stock, a.expiry),
            )
            created = True
        else:
            stock = a.set_stock if a.set_stock is not None else item["stock"] + a.add_stock
            conn.execute(
                """UPDATE inventory SET stock = ?, unit_cost = ?, sale_price = ?, expiry = ?, aliases = ?
                   WHERE id = ?""",
                (stock,
                 a.unit_cost if a.unit_cost is not None else item["unit_cost"],
                 a.sale_price if a.sale_price is not None else item["sale_price"],
                 a.expiry if a.expiry is not None else item["expiry"],
                 a.aliases if a.aliases is not None else item["aliases"],
                 item["id"]),
            )
            created = False
    row = find_item(conn, shop_id, a.name)
    return {"created": created, "name": row["name"], "stock": row["stock"],
            "unit_cost": row["unit_cost"], "sale_price": row["sale_price"], "expiry": row["expiry"]}


# ---------------------------------------------------------------- tool 3
def manage_credit(conn, shop_id: int, a: ManageCreditArgs, now: Optional[datetime] = None) -> dict:
    if a.action == "add_customer":
        if not a.phone:
            raise ToolError("Naye customer ka mobile number zaroori hai (sirf ek baar liya jata hai).")
        _check_not_duplicate(conn, shop_id, a.customer_name, a.phone)
        try:
            with conn:
                n = conn.execute("SELECT COUNT(*) c FROM customers WHERE shop_id = ?", (shop_id,)).fetchone()["c"]
                code = f"C{n + 1:03d}"
                conn.execute(
                    "INSERT INTO customers (shop_id, code, name, phone, area, credit_limit) VALUES (?,?,?,?,?,?)",
                    (shop_id, code, a.customer_name, a.phone, a.area, a.credit_limit or 0),
                )
        except IntegrityError:
            raise ToolError(f"{a.customer_name} pehle se register hai.")
        return {"action": "add_customer", "customer": a.customer_name, "customer_id": code, "balance": 0}

    customer = find_customer(conn, shop_id, a.customer_name, a.customer_id)
    if customer is None:
        raise ToolError(f"{a.customer_name} register nahi hai.")

    if a.action == "update_phone":
        # The only way a stored number ever changes: an explicit request from the shopkeeper.
        if not a.phone:
            raise ToolError("Naya mobile number batayein.")
        _check_not_duplicate(conn, shop_id, None, a.phone, skip_id=customer["id"])
        with conn:
            conn.execute("UPDATE customers SET phone = ? WHERE id = ?", (a.phone, customer["id"]))
        return {"action": "update_phone", "customer": customer["name"], "customer_id": customer["code"],
                "old_phone_last4": customer["phone"][-4:], "new_phone_last4": a.phone[-4:]}

    balance = customer_balance(conn, shop_id, customer["id"])

    if a.action == "balance":
        return {"action": "balance", "customer": customer["name"], "balance": balance,
                "credit_limit": customer["credit_limit"]}
    if a.action == "set_limit":
        if a.credit_limit is None:
            raise ToolError("Nayi limit batayein.")
        with conn:
            conn.execute("UPDATE customers SET credit_limit = ? WHERE id = ?", (a.credit_limit, customer["id"]))
        return {"action": "set_limit", "customer": customer["name"], "credit_limit": a.credit_limit}

    # payment
    if a.amount is None:
        raise ToolError("Wasooli ki raqam batayein.")
    if a.amount > balance:
        raise ToolError(f"{customer['name']} ka baqi sirf Rs. {balance} hai.")
    with conn:
        conn.execute(
            "INSERT INTO credit_ledger (shop_id, customer_id, sale_id, kind, amount, created_at) VALUES (?,?,?,?,?,?)",
            (shop_id, customer["id"], None, "payment", a.amount, _now(now)),
        )
    return {"action": "payment", "customer": customer["name"], "received": a.amount, "balance": balance - a.amount}


# ---------------------------------------------------------------- tool 4
def log_expense(conn, shop_id: int, a: LogExpenseArgs, now: Optional[datetime] = None) -> dict:
    with conn:
        cur = conn.execute(
            "INSERT INTO expenses (shop_id, category, amount, note, recurring, created_at) VALUES (?,?,?,?,?,?)",
            (shop_id, a.category, a.amount, a.note, 1 if a.monthly else 0, _now(now)),
        )
    return {"expense_id": cur.lastrowid, "category": a.category, "amount": a.amount}


# ---------------------------------------------------------------- tool 5
def generate_statement(conn, shop_id: int, a: GenerateStatementArgs, now: Optional[datetime] = None) -> dict:
    customer = find_customer(conn, shop_id, a.customer_name, a.customer_id)
    if customer is None:
        raise ToolError(f"{a.customer_name} register nahi hai.")
    shop = conn.execute("SELECT * FROM shops WHERE id = ?", (shop_id,)).fetchone()
    text = build_statement(conn, shop, customer, a.days, a.lang, now or datetime.now())
    return {"customer": customer["name"], "phone": customer["phone"], "lang": a.lang, "text": text}


# ---------------------------------------------------------------- router
TOOLS = {
    "record_sale": record_sale,
    "update_inventory": update_inventory,
    "manage_credit": manage_credit,
    "log_expense": log_expense,
    "generate_statement": generate_statement,
}


def dispatch(conn, shop_id: int, tool: str, raw_args: dict[str, Any], now: Optional[datetime] = None) -> dict:
    """Validate with Pydantic, then run the matching function. Anything outside the whitelist is refused."""
    if tool not in TOOLS:
        raise ToolError(f"Unknown tool: {tool}")
    try:
        args = TOOL_ARGS[tool].model_validate(raw_args)
    except ValidationError as e:
        problems = "; ".join(f"{'.'.join(map(str, err['loc']))}: {err['msg']}" for err in e.errors())
        raise ToolError(f"Arguments theek nahi: {problems}")
    return TOOLS[tool](conn, shop_id, args, now)


# ---------------------------------------------------------------- edit or remove a logged expense
EXPENSE_CATEGORIES = None   # any category the shop already uses is accepted; the list in the app is only a suggestion


def edit_expense(conn, shop_id: int, expense_id: int, category: Optional[str] = None, amount: Optional[int] = None,
                 note: Optional[str] = None, monthly: Optional[bool] = None) -> dict:
    r = conn.execute("SELECT * FROM expenses WHERE id = ? AND shop_id = ?", (expense_id, shop_id)).fetchone()
    if r is None:
        raise ToolError("Yeh kharcha nahi mila.")
    category = (category if category is not None else r["category"]).strip()
    amount = amount if amount is not None else r["amount"]
    if not category:
        raise ToolError("Kharche ki qism likhein.")
    if amount <= 0:
        raise ToolError("Raqam zero se zyada honi chahiye.")
    with conn:
        conn.execute("UPDATE expenses SET category = ?, amount = ?, note = ?, recurring = ? WHERE id = ? AND shop_id = ?",
                     (category, amount, note if note is not None else r["note"],
                      int(monthly) if monthly is not None else r["recurring"], expense_id, shop_id))
    return {"id": expense_id, "category": category, "amount": amount}


def delete_expense(conn, shop_id: int, expense_id: int) -> None:
    if conn.execute("SELECT 1 FROM expenses WHERE id = ? AND shop_id = ?", (expense_id, shop_id)).fetchone() is None:
        raise ToolError("Yeh kharcha nahi mila.")
    with conn:
        conn.execute("DELETE FROM expenses WHERE id = ? AND shop_id = ?", (expense_id, shop_id))
