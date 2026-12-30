"""Stock management: quantities, the owner's own prices, value at cost / at sale price, and stock movements with a
reason. Expiry is only a plain optional date on the item (the batch system is deferred). Plain service code."""
from datetime import date, datetime
from typing import Optional

from .tools import ToolError

REASONS = ("purchase", "damage", "expired", "count_correction", "other")


def _ts(now: Optional[datetime]) -> str:
    return (now or datetime.now()).isoformat(timespec="seconds")


def _item(conn, shop_id: int, item_id: int):
    row = conn.execute("SELECT * FROM inventory WHERE id = ? AND shop_id = ?", (item_id, shop_id)).fetchone()
    if row is None:
        raise ToolError("Item nahi mila.")
    return row


def _margin(price: int, cost: int) -> Optional[float]:
    return round((price - cost) * 100 / price, 1) if price > 0 else None


# ------------------------------------------------------------------ listing
def list_stock(conn, shop_id: int, today: Optional[date] = None) -> dict:
    today = today or date.today()
    rows = conn.execute("SELECT * FROM inventory WHERE shop_id = ? ORDER BY name", (shop_id,)).fetchall()
    items, tot_cost, tot_sale, units = [], 0, 0, 0
    for r in rows:
        at_cost, at_sale = r["stock"] * r["unit_cost"], r["stock"] * r["sale_price"]
        tot_cost += at_cost; tot_sale += at_sale; units += r["stock"]
        items.append({"id": r["id"], "name": r["name"], "aliases": r["aliases"], "stock": r["stock"],
                      "unit_cost": r["unit_cost"], "sale_price": r["sale_price"],
                      "margin_pct": _margin(r["sale_price"], r["unit_cost"]),
                      "below_cost": 0 < r["sale_price"] < r["unit_cost"],
                      "value_at_cost": at_cost, "value_at_sale_price": at_sale,
                      "reorder_level": r["reorder_level"], "low_stock": r["stock"] <= r["reorder_level"],
                      "expiry": r["expiry"]})
    return {"items": items, "totals": {"items": len(items), "units": units, "value_at_cost": tot_cost,
                                       "value_at_sale_price": tot_sale, "expected_profit": tot_sale - tot_cost,
                                       "low_stock": sum(i["low_stock"] for i in items)}}


# ------------------------------------------------------------------ prices
def set_price(conn, shop_id: int, item_id: int, sale_price: Optional[int] = None, unit_cost: Optional[int] = None,
              reorder_level: Optional[int] = None) -> dict:
    """The owner chooses the price. Below cost is allowed but returns a warning."""
    row = _item(conn, shop_id, item_id)
    if sale_price is None and unit_cost is None and reorder_level is None:
        raise ToolError("Qeemat, lagat ya kam stock ki had batayein.")
    if sale_price is not None and sale_price <= 0:
        raise ToolError("Bechne ki qeemat zero se zyada honi chahiye.")
    if unit_cost is not None and unit_cost < 0:
        raise ToolError("Lagat manfi nahi ho sakti.")
    if reorder_level is not None and reorder_level < 0:
        raise ToolError("Kam stock ki had manfi nahi ho sakti.")
    price = sale_price if sale_price is not None else row["sale_price"]
    cost = unit_cost if unit_cost is not None else row["unit_cost"]
    with conn:
        conn.execute("UPDATE inventory SET sale_price = ?, unit_cost = ?, reorder_level = ? WHERE id = ?",
                     (price, cost, reorder_level if reorder_level is not None else row["reorder_level"], item_id))
    out = {"id": item_id, "name": row["name"], "sale_price": price, "unit_cost": cost, "margin_pct": _margin(price, cost)}
    if price < cost:
        out["warning"] = "below_cost"
        out["message"] = f"Qeemat lagat se kam hai: har piece par Rs. {cost - price} nuqsaan."
    return out


def bulk_price(conn, shop_id: int, mode: str, value: float, item_ids: Optional[list] = None) -> dict:
    """mode 'percent': raise or lower every chosen item by value %. mode 'set': give them all the same price."""
    if mode not in ("percent", "set"):
        raise ToolError("Tareeqa 'percent' ya 'set' ho sakta hai.")
    if mode == "percent" and not -90 <= value <= 500:
        raise ToolError("Percent -90 se 500 ke beech hona chahiye.")
    if mode == "set" and value <= 0:
        raise ToolError("Qeemat zero se zyada honi chahiye.")
    if item_ids:
        rows = [_item(conn, shop_id, i) for i in item_ids]
    else:
        rows = conn.execute("SELECT * FROM inventory WHERE shop_id = ?", (shop_id,)).fetchall()
    if not rows:
        raise ToolError("Koi item nahi mila.")
    changed, warnings = [], []
    with conn:
        for r in rows:
            new = max(1, round(r["sale_price"] * (1 + value / 100))) if mode == "percent" else int(round(value))
            new = min(new, 10_000_000)
            conn.execute("UPDATE inventory SET sale_price = ? WHERE id = ?", (new, r["id"]))
            changed.append({"id": r["id"], "name": r["name"], "old_price": r["sale_price"], "new_price": new})
            if new < r["unit_cost"]:
                warnings.append({"id": r["id"], "name": r["name"], "warning": "below_cost"})
    return {"changed": changed, "warnings": warnings}


# ------------------------------------------------------------------ movements
def adjust_stock(conn, shop_id: int, item_id: int, delta: int, reason: str, note: str = "",
                 now: Optional[datetime] = None) -> dict:
    row = _item(conn, shop_id, item_id)
    if reason not in REASONS:
        raise ToolError("Wajah in mein se ho: " + ", ".join(REASONS))
    if not isinstance(delta, int) or delta == 0:
        raise ToolError("Tabdeeli zero nahi ho sakti.")
    after = row["stock"] + delta
    if after < 0:
        raise ToolError(f"Stock manfi nahi ho sakta (maujood: {row['stock']}).")
    with conn:
        got = conn.execute("UPDATE inventory SET stock = stock + ? WHERE id = ? AND shop_id = ? AND stock + ? >= 0",
                           (delta, item_id, shop_id, delta))
        if got.rowcount != 1:
            raise ToolError("Stock manfi nahi ho sakta (kisi aur tabdeeli ke baad stock badal gaya).")
        after = conn.execute("SELECT stock FROM inventory WHERE id = ?", (item_id,)).fetchone()["stock"]
        cur = conn.execute("INSERT INTO stock_moves (shop_id, item_id, delta, reason, note, stock_after, created_at) "
                           "VALUES (?,?,?,?,?,?,?)", (shop_id, item_id, delta, reason, note, after, _ts(now)))
    return {"move_id": cur.lastrowid, "item": row["name"], "delta": delta, "reason": reason, "stock": after}


def stock_moves(conn, shop_id: int, item_id: Optional[int] = None, limit: int = 100) -> list[dict]:
    sql = ("SELECT m.*, i.name item FROM stock_moves m JOIN inventory i ON i.id = m.item_id WHERE m.shop_id = ?")
    args: list = [shop_id]
    if item_id is not None:
        sql += " AND m.item_id = ?"; args.append(item_id)
    sql += " ORDER BY m.id DESC LIMIT ?"; args.append(limit)
    return [dict(r) for r in conn.execute(sql, args)]


# ------------------------------------------------------------------ buying goods again (re-order)
def restock(conn, shop_id: int, item_id: int, qty: int, unit_cost: Optional[int] = None, pay: str = "cash",
            paid: Optional[int] = None, supplier: str = "", note: str = "", now: Optional[datetime] = None) -> dict:
    """Stock comes in and the money is recorded in one step.
    pay 'cash'   : paid from the cash box now (with a supplier name it is also written in that supplier's ledger).
    pay 'credit' : nothing paid, the amount is owed to the supplier (a supplier name is required).
    pay 'part'   : `paid` now from the cash box, the rest owed to the supplier (a supplier name is required)."""
    from . import galla, suppliers
    row = _item(conn, shop_id, item_id)
    if not isinstance(qty, int) or qty <= 0:
        raise ToolError("Tadad zero se zyada honi chahiye.")
    if pay not in ("cash", "credit", "part"):
        raise ToolError("Adaigi 'cash', 'credit' ya 'part' ho sakti hai.")
    cost = unit_cost if unit_cost is not None else row["unit_cost"]
    if cost is None or cost <= 0:
        raise ToolError("Khareed ki qeemat batayein.")
    total = qty * cost
    supplier = (supplier or "").strip()
    if pay != "cash" and not supplier:
        raise ToolError("Supplier ka naam batayein.")
    paid_now = total if pay == "cash" else 0 if pay == "credit" else (paid or 0)
    if pay == "part" and not 0 < paid_now < total:
        raise ToolError("Abhi di gayi raqam poore bill se kam aur zero se zyada ho.")
    move = adjust_stock(conn, shop_id, item_id, qty, "purchase", note or "Re-order", now)
    with conn:
        conn.execute("UPDATE inventory SET unit_cost = ? WHERE id = ? AND shop_id = ?", (cost, item_id, shop_id))
    line = {"item": row["name"], "qty": qty, "unit": "", "rate": cost}
    if supplier:
        suppliers.add_entry(conn, shop_id, supplier, "bill", 0, note, [line], "cash" if paid_now else "", paid_now, now)
    elif paid_now:
        galla.add_cash_move(conn, shop_id, "purchase", paid_now, f"{row['name']} x {qty}", now)
    return {"item": row["name"], "qty": qty, "stock": move["stock"], "unit_cost": cost, "total": total,
            "paid": paid_now, "owed": total - paid_now, "supplier": supplier}
