"""Customer statement text (Roman Urdu default, English optional), receipts and wa.me links."""
from datetime import datetime, timedelta
from urllib.parse import quote


def _rs(n: int) -> str:
    return f"Rs. {n:,}"


def build_statement(conn, shop, customer, days: int, lang: str, now: datetime) -> str:
    since = (now - timedelta(days=days)).isoformat(timespec="seconds")
    sales = conn.execute(
        """SELECT s.id, s.created_at, s.total, s.paid FROM sales s
           WHERE s.shop_id = ? AND s.customer_id = ? AND s.status = 'ok' AND s.created_at >= ? ORDER BY s.created_at""",
        (shop["id"], customer["id"], since),
    ).fetchall()
    parts = []
    for s in sales:
        items = conn.execute("SELECT item_name, qty FROM sale_items WHERE sale_id = ?", (s["id"],)).fetchall()
        what = ", ".join(f"{i['qty']}x {i['item_name']}" for i in items)
        day = datetime.fromisoformat(s["created_at"]).strftime("%d %b")
        parts.append(f"[{day}: {what} - {_rs(s['total'])}]")
    received = conn.execute(
        """SELECT COALESCE(SUM(amount), 0) AS t FROM credit_ledger
           WHERE shop_id = ? AND customer_id = ? AND kind = 'payment' AND created_at >= ?""",
        (shop["id"], customer["id"], since),
    ).fetchone()["t"]
    bal = conn.execute(
        """SELECT COALESCE(SUM(CASE kind WHEN 'udhaar' THEN amount ELSE -amount END), 0) AS b
           FROM credit_ledger WHERE shop_id = ? AND customer_id = ?""",
        (shop["id"], customer["id"]),
    ).fetchone()["b"]
    body = " | ".join(parts) if parts else ("Is dauran koi kharidari nahi" if lang == "ur" else "No purchases in this period")
    if lang == "ur":
        return (f"Assalam-o-Alaikum {customer['name']} Sahab! {shop['name']} ({shop['city']}) ki janib se aap ka "
                f"hisab: {body} | Wasool Shuda: {_rs(received)} | Kul Baqi Udhaar: {_rs(bal)}. Shukriya!")
    return (f"Hello {customer['name']}! Statement from {shop['name']} ({shop['city']}): {body} | "
            f"Received: {_rs(received)} | Total Outstanding: {_rs(bal)}. Thank you!")


def build_receipt(shop, sale: dict) -> str:
    lines = [f"{shop['name']} - {shop['city']}", sale["created_at"].replace("T", " ")]
    if sale.get("customer"):
        lines.append(f"Customer: {sale['customer']}")
    for ln in sale["lines"]:
        lines.append(f"{ln['name']} x{ln['qty']} @ {_rs(ln['unit_price'])} = {_rs(ln['line_total'])}")
    lines.append(f"Total: {_rs(sale['total'])}")
    lines.append(f"Paid: {_rs(sale['paid'])}")
    if sale.get("customer"):
        lines.append(f"Baqi udhaar: {_rs(sale['customer_balance'])}")
    return "\n".join(lines)


def whatsapp_link(phone: str, text: str, default_country: str = "92") -> str:
    digits = "".join(c for c in phone if c.isdigit())
    if digits.startswith("0"):
        digits = default_country + digits[1:]
    return f"https://wa.me/{digits}?text={quote(text)}"
