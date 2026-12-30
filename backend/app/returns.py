"""Whole-sale returns. Stock goes back, cash is refunded, and the unpaid (udhaar) part is taken off the customer's
balance with a 'return' ledger entry (kept separate from 'payment', so it never counts as cash received).
Plain service code, not an agent tool."""
from datetime import datetime
from typing import Optional

from .tools import ToolError


def return_sale(conn, shop_id: int, sale_id: int, reason: str = "", now: Optional[datetime] = None) -> dict:
    sale = conn.execute("SELECT * FROM sales WHERE id = ? AND shop_id = ?", (sale_id, shop_id)).fetchone()
    if sale is None:
        raise ToolError("Sale nahi mili.")
    if sale["status"] == "returned":
        raise ToolError("Yeh sale pehle hi wapas ho chuki hai.")
    owed = conn.execute("SELECT COALESCE(SUM(amount),0) v FROM credit_ledger WHERE sale_id = ? AND kind = 'udhaar'",
                        (sale_id,)).fetchone()["v"]
    ts = (now or datetime.now()).isoformat(timespec="seconds")
    with conn:
        for it in conn.execute("SELECT item_name, qty FROM sale_items WHERE sale_id = ?", (sale_id,)).fetchall():
            conn.execute("UPDATE inventory SET stock = stock + ? WHERE shop_id = ? AND name = ?",
                         (it["qty"], shop_id, it["item_name"]))
        conn.execute("UPDATE sales SET status = 'returned' WHERE id = ?", (sale_id,))
        conn.execute("INSERT INTO sale_returns (shop_id, sale_id, refund_cash, credit_reversed, reason, created_at) "
                     "VALUES (?,?,?,?,?,?)", (shop_id, sale_id, sale["paid"], owed, reason, ts))
        if owed and sale["customer_id"] is not None:
            conn.execute("INSERT INTO credit_ledger (shop_id, customer_id, sale_id, kind, amount, created_at) "
                         "VALUES (?,?,?,?,?,?)", (shop_id, sale["customer_id"], sale_id, "return", owed, ts))
    return {"sale_id": sale_id, "refund_cash": sale["paid"], "credit_reversed": owed, "status": "returned"}
