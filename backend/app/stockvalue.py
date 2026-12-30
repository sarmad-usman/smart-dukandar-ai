"""Stock value records: whenever the shopkeeper likes, he can write down how much money worth of goods is on the shelves.
Nothing here is required or asked every day. The app also shows what its own item list adds up to, so the two can be compared."""
from datetime import date, datetime
from typing import Optional

from .tools import ToolError


def system_value(conn, shop_id: int) -> dict:
    r = conn.execute("SELECT COUNT(*) AS items, COALESCE(SUM(stock),0) AS units, COALESCE(SUM(stock * COALESCE(unit_cost,0)),0) AS cost, "
                     "COALESCE(SUM(stock * sale_price),0) AS retail FROM inventory WHERE shop_id = ? AND stock > 0", (shop_id,)).fetchone()
    return {"items": r["items"], "units": r["units"], "at_cost": int(r["cost"]), "at_price": int(r["retail"])}


def history(conn, shop_id: int, limit: int = 60) -> list[dict]:
    return [dict(r) for r in conn.execute(
        "SELECT id, day, value, system_value, note, created_at FROM stock_value_records WHERE shop_id = ? ORDER BY day DESC, id DESC LIMIT ?",
        (shop_id, limit)).fetchall()]


def overview(conn, shop_id: int) -> dict:
    rows = history(conn, shop_id)
    return {"system": system_value(conn, shop_id), "last": rows[0] if rows else None, "history": rows}


def record(conn, shop_id: int, value: int, note: str = "", day: Optional[str] = None, now: Optional[datetime] = None) -> dict:
    today = (now or datetime.now()).date()
    if day:
        try:
            d = date.fromisoformat(day)
        except ValueError:
            raise ToolError("Tareekh theek nahi.")
        if d > today:
            raise ToolError("Aanay wali tareekh darj nahi ho sakti.")
    else:
        d = today
    if value < 0:
        raise ToolError("Raqam manfi nahi ho sakti.")
    sysv = system_value(conn, shop_id)["at_cost"]
    with conn:
        conn.execute("INSERT INTO stock_value_records (shop_id, day, value, system_value, note, created_at) VALUES (?,?,?,?,?,?)",
                     (shop_id, d.isoformat(), value, sysv, note.strip()[:200], (now or datetime.now()).isoformat(timespec="seconds")))
    return overview(conn, shop_id)


def delete(conn, shop_id: int, record_id: int) -> dict:
    with conn:
        cur = conn.execute("DELETE FROM stock_value_records WHERE id = ? AND shop_id = ?", (record_id, shop_id))
    if cur.rowcount == 0:
        raise ToolError("Record nahi mila.")
    return overview(conn, shop_id)
