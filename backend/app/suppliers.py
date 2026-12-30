"""Supplier ledger: bills received (we owe) and payments made. A bill can list the goods (item, quantity, rate), and every entry
can be edited or deleted later. Plain service code."""
import json
from datetime import datetime
from typing import Optional

from .tools import ToolError

METHODS = ("", "cash", "bank", "wallet", "other")
MAX_LINES = 40


def clean_lines(lines) -> list[dict]:
    out = []
    for ln in (lines or [])[:MAX_LINES]:
        item = str(ln.get("item", "")).strip()[:80]
        try:
            qty, rate = float(ln.get("qty", 0)), float(ln.get("rate", 0))
        except (TypeError, ValueError):
            raise ToolError("Saman ki miqdar aur rate sahi likhein.")
        if not item and not qty and not rate:
            continue
        if not item:
            raise ToolError("Har line mein saman ka naam likhein.")
        if qty <= 0 or rate < 0:
            raise ToolError("Saman ki miqdar aur rate sahi likhein.")
        out.append({"item": item, "qty": qty, "unit": str(ln.get("unit", "")).strip()[:12], "rate": rate, "amount": round(qty * rate)})
    return out


def _ts(now: Optional[datetime]) -> str:
    return (now or datetime.now()).isoformat(timespec="seconds")


def _check(supplier: str, kind: str, amount: int, method: str) -> str:
    supplier = supplier.strip()
    if not supplier:
        raise ToolError("Supplier ka naam likhein.")
    if kind not in ("bill", "payment"):
        raise ToolError("Qism 'bill' ya 'payment' ho sakti hai.")
    if amount <= 0:
        raise ToolError("Raqam zero se zyada honi chahiye.")
    if method not in METHODS:
        raise ToolError("Payment ka tareeqa theek nahi.")
    return supplier


def add_entry(conn, shop_id: int, supplier: str, kind: str, amount: int = 0, note: str = "", lines=None, method: str = "",
              paid_now: int = 0, now: Optional[datetime] = None) -> dict:
    """With `lines` the bill amount is the sum of the lines. `paid_now` records a payment for the same supplier at the same moment."""
    items = clean_lines(lines) if kind == "bill" else []
    if items:
        amount = sum(x["amount"] for x in items)
    supplier = _check(supplier, kind, amount, method)
    if paid_now and (kind != "bill" or paid_now < 0 or paid_now > amount):
        raise ToolError("Abhi di gayi raqam bill se zyada nahi ho sakti.")
    with conn:
        cur = conn.execute("INSERT INTO supplier_ledger (shop_id, supplier, kind, amount, note, lines, method, created_at) "
                           "VALUES (?,?,?,?,?,?,?,?)",
                           (shop_id, supplier, kind, amount, note, json.dumps(items) if items else "", method, _ts(now)))
        if paid_now:
            conn.execute("INSERT INTO supplier_ledger (shop_id, supplier, kind, amount, note, lines, method, created_at) VALUES (?,?,?,?,?,?,?,?)",
                         (shop_id, supplier, "payment", paid_now, "Paid with the bill", "", method, _ts(now)))
    return {"id": cur.lastrowid, "supplier": supplier, "kind": kind, "amount": amount, "paid_now": paid_now}


def _row(conn, shop_id: int, entry_id: int):
    r = conn.execute("SELECT * FROM supplier_ledger WHERE id = ? AND shop_id = ?", (entry_id, shop_id)).fetchone()
    if r is None:
        raise ToolError("Yeh entry nahi mili.")
    return r


def update_entry(conn, shop_id: int, entry_id: int, f: dict) -> dict:
    r = _row(conn, shop_id, entry_id)
    kind = f.get("kind") or r["kind"]
    supplier = (f.get("supplier") if f.get("supplier") is not None else r["supplier"])
    method = f.get("method") if f.get("method") is not None else r["method"]
    note = f.get("note") if f.get("note") is not None else r["note"]
    lines = r["lines"]
    amount = f.get("amount") if f.get("amount") is not None else r["amount"]
    if f.get("lines") is not None:
        items = clean_lines(f["lines"]) if kind == "bill" else []
        lines = json.dumps(items) if items else ""
        if items:
            amount = sum(x["amount"] for x in items)
    elif kind != "bill":
        lines = ""
    supplier = _check(supplier, kind, amount, method)
    with conn:
        conn.execute("UPDATE supplier_ledger SET supplier = ?, kind = ?, amount = ?, note = ?, lines = ?, method = ? WHERE id = ? AND shop_id = ?",
                     (supplier, kind, amount, note, lines, method, entry_id, shop_id))
    return {"id": entry_id, "supplier": supplier, "kind": kind, "amount": amount}


def delete_entry(conn, shop_id: int, entry_id: int) -> None:
    _row(conn, shop_id, entry_id)
    with conn:
        conn.execute("DELETE FROM supplier_ledger WHERE id = ? AND shop_id = ?", (entry_id, shop_id))


def rename(conn, shop_id: int, old: str, new: str) -> dict:
    new = new.strip()
    if not new:
        raise ToolError("Supplier ka naam likhein.")
    with conn:
        n = conn.execute("UPDATE supplier_ledger SET supplier = ? WHERE shop_id = ? AND supplier = ?", (new, shop_id, old)).rowcount
    if not n:
        raise ToolError("Yeh supplier nahi mila.")
    return {"supplier": new, "entries": n}


def balances(conn, shop_id: int) -> list[dict]:
    rows = conn.execute(
        """SELECT supplier, SUM(CASE kind WHEN 'bill' THEN amount ELSE -amount END) AS owed,
                  SUM(CASE kind WHEN 'bill' THEN amount ELSE 0 END) AS billed,
                  SUM(CASE kind WHEN 'payment' THEN amount ELSE 0 END) AS paid
           FROM supplier_ledger WHERE shop_id = ? GROUP BY supplier ORDER BY owed DESC""", (shop_id,)).fetchall()
    return [dict(r) for r in rows]


def history(conn, shop_id: int, supplier: str) -> list[dict]:
    out = []
    for r in conn.execute("SELECT id, kind, amount, note, lines, method, created_at FROM supplier_ledger WHERE shop_id = ? AND supplier = ? "
                          "ORDER BY created_at DESC, id DESC", (shop_id, supplier)):
        d = dict(r)
        try:
            d["lines"] = json.loads(d["lines"]) if d["lines"] else []
        except ValueError:
            d["lines"] = []
        out.append(d)
    return out
