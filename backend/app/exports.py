"""CSV exports (open in Excel) and the PDF documents (see branding.py). Read-only."""
import csv
import io

QUERIES = {
    "sales": ("SELECT s.id, s.created_at, COALESCE(c.code,'') customer, s.kind, s.total, s.paid, s.status "
              "FROM sales s LEFT JOIN customers c ON c.id = s.customer_id WHERE s.shop_id = ? ORDER BY s.id",
              ["sale_id", "time", "customer_id", "kind", "total", "paid", "status"]),
    "customers": ("SELECT code, name, phone, area, credit_limit FROM customers WHERE shop_id = ? ORDER BY code",
                  ["customer_id", "name", "phone", "area", "credit_limit"]),
    "expenses": ("SELECT created_at, category, amount, note FROM expenses WHERE shop_id = ? ORDER BY id",
                 ["time", "category", "amount", "note"]),
    "inventory": ("SELECT name, unit_cost, sale_price, stock, expiry FROM inventory WHERE shop_id = ? ORDER BY name",
                  ["item", "unit_cost", "sale_price", "stock", "expiry"]),
}


def to_csv(conn, shop_id: int, table: str) -> str:
    sql, header = QUERIES[table]
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(header)
    for r in conn.execute(sql, (shop_id,)):
        w.writerow([("'" + str(v) if isinstance(v, str) and v[:1] in "=+-@" else v) for v in tuple(r)])  # no CSV formula injection
    return "﻿" + buf.getvalue()   # BOM so Excel shows Urdu correctly


def daily_pdf(shop, g: dict) -> bytes:
    """One-page cash summary. `shop` is the shop row (or just its name)."""
    from .branding import daily_summary_pdf
    return daily_summary_pdf(shop, g)


def report_csv(rep: dict) -> str:
    """Daily (or range) profit report as CSV: summary rows, then top items."""
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(["field", "value"])
    for k in ("start", "end", "sales_count", "sales", "cogs", "gross_profit", "expenses", "net_profit", "margin_pct",
              "cash_received", "udhaar_given"):
        w.writerow([k, rep.get(k)])
    for e in rep.get("expense_breakdown", []):
        w.writerow([f"expense_{e['category']}", e["amount"]])
    w.writerow([])
    w.writerow(["top_item", "qty", "revenue", "cogs", "profit"])
    for t in rep.get("top_items", []):
        w.writerow([("'" + t["name"]) if t["name"][:1] in "=+-@" else t["name"], t["qty"], t["revenue"], t["cogs"], t["profit"]])
    return "﻿" + buf.getvalue()


def report_pdf(shop, rep: dict) -> bytes:
    from .branding import profit_report_pdf
    return profit_report_pdf(shop, rep)
