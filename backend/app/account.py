"""Things every real service needs and a prototype forgets: a full copy of a shop's data, deleting an account completely,
and housekeeping so logs do not grow forever."""
import csv
import io
import zipfile
from datetime import datetime, timedelta

# Children first. A test checks that every table with a shop_id column is listed here, so a new table cannot be forgotten.
SHOP_TABLES = ["usage_events", "stock_value_records", "stock_moves", "credit_ledger", "sale_returns", "sales", "recurring_expenses",
               "supplier_ledger", "galla", "cash_moves", "expenses", "plan_requests", "inventory", "customers", "login_events", "feedback",
               "idempotency_keys"]
# Tables without their own shop_id: removed through their parent first.
CHILD_DELETES = [("sale_items", "sale_id", "sales"), ("recurring_state", "recurring_id", "recurring_expenses")]
EXPORT_TABLES = ["customers", "inventory", "sales", "credit_ledger", "sale_returns", "expenses", "supplier_ledger", "galla", "cash_moves",
                 "stock_moves", "stock_value_records", "recurring_expenses"]


def _cell(v):
    return "'" + v if isinstance(v, str) and v[:1] in "=+-@" else v          # a spreadsheet must never run text as a formula


def _csv(rows: list[dict]) -> str:
    buf = io.StringIO()
    w = csv.writer(buf)
    cols = list(rows[0].keys())
    w.writerow(cols)
    for r in rows:
        w.writerow([_cell(r[c]) for c in cols])
    return "﻿" + buf.getvalue()


def export_zip(conn, shop: dict) -> bytes:
    """Every record of the shop as CSV files (open in Excel) in one zip. Password hash and internal fields are left out."""
    out = io.BytesIO()
    counts = {}
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
        for t in EXPORT_TABLES:
            rows = [dict(r) for r in conn.execute(f"SELECT * FROM {t} WHERE shop_id = ? ORDER BY id", (shop["id"],)).fetchall()]
            counts[t] = len(rows)
            if rows:
                z.writestr(f"{t}.csv", _csv(rows))
        items = [dict(r) for r in conn.execute("SELECT i.* FROM sale_items i JOIN sales s ON s.id = i.sale_id WHERE s.shop_id = ? ORDER BY i.id",
                                               (shop["id"],)).fetchall()]
        counts["sale_items"] = len(items)
        if items:
            z.writestr("sale_items.csv", _csv(items))
        profile = [{"shop": shop["name"], "owner": shop["owner"], "city": shop["city"], "phone": shop["contact"], "email": shop["email"],
                    "plan": shop["plan"], "created_at": shop["created_at"], "exported_at": datetime.now().isoformat(timespec="seconds")}]
        z.writestr("shop.csv", _csv(profile))
        z.writestr("README.txt", "Your Smart Dukandar AI data. Each .csv file opens in Excel or Google Sheets.\n\n" +
                   "\n".join(f"{k}.csv: {v} rows" for k, v in counts.items() if v) + "\n")
    return out.getvalue()


def export_pdf(conn, shop: dict) -> bytes:
    """A readable PDF copy of the shop's records (the zip of CSV files has every row; this one is for reading and printing).
    Text that is not Latin (for example Urdu script) cannot be drawn by the PDF font and is shown as '?'."""
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.styles import ParagraphStyle
    from reportlab.lib.units import mm
    from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle
    from . import branding   # registers the fonts
    from .tools import customer_balances

    def t(v):
        return "".join(ch if ord(ch) < 0x250 else "?" for ch in str(v if v is not None else ""))[:70]

    sid = shop["id"]
    H = ParagraphStyle("h", fontName="SD-B", fontSize=14, leading=18, textColor=branding.GREEN, spaceBefore=10, spaceAfter=4)
    P = ParagraphStyle("p", fontName="SD", fontSize=10, leading=13)

    def table(head, rows, widths):
        data = [head] + (rows or [["none"] + [""] * (len(head) - 1)])
        tb = Table(data, colWidths=[w * mm for w in widths], repeatRows=1)
        tb.setStyle(TableStyle([("FONTNAME", (0, 0), (-1, -1), "SD"), ("FONTNAME", (0, 0), (-1, 0), "SD-B"), ("FONTSIZE", (0, 0), (-1, -1), 8.5),
                                ("BACKGROUND", (0, 0), (-1, 0), branding.GREEN_SOFT), ("GRID", (0, 0), (-1, -1), 0.3, colors.HexColor("#c9d0cc")),
                                ("VALIGN", (0, 0), (-1, -1), "TOP")]))
        return tb

    out = io.BytesIO()
    doc = SimpleDocTemplate(out, pagesize=A4, leftMargin=16 * mm, rightMargin=16 * mm, topMargin=16 * mm, bottomMargin=16 * mm,
                            title="Smart Dukandar AI data copy", author="Smart Dukandar AI")
    el = [Paragraph("Smart Dukandar AI: copy of your data", ParagraphStyle("t", fontName="SD-B", fontSize=20, leading=24, textColor=branding.GREEN)),
          Paragraph(f"{t(shop['name'])} | owner {t(shop['owner'])} | {t(shop['contact'])} | {t(shop['city'])}", P),
          Paragraph(f"Created {datetime.now():%d %b %Y %H:%M}. Full rows are in the CSV zip file.", P)]
    bal = customer_balances(conn, sid)
    cust = conn.execute("SELECT id, code, name, phone FROM customers WHERE shop_id = ? ORDER BY name", (sid,)).fetchall()
    el += [Paragraph("Customers and credit balance", H),
           table(["Code", "Name", "Phone", "Balance (Rs.)"], [[c["code"], t(c["name"]), t(c["phone"]), f"{bal.get(c['id'], 0):,}"] for c in cust], [25, 70, 45, 35])]
    inv = conn.execute("SELECT name, stock, unit_cost, sale_price FROM inventory WHERE shop_id = ? ORDER BY name", (sid,)).fetchall()
    el += [Paragraph("Stock", H), table(["Item", "In stock", "Cost", "Price"], [[t(i["name"]), i["stock"], i["unit_cost"], i["sale_price"]] for i in inv], [80, 30, 30, 35])]
    days = conn.execute("SELECT SUBSTR(created_at,1,10) AS d, COUNT(*) AS n, SUM(total) AS tot FROM sales WHERE shop_id = ? AND status = 'ok' "
                        "GROUP BY d ORDER BY d DESC LIMIT 120", (sid,)).fetchall()
    el += [Paragraph("Sales by day (latest 120 days)", H), table(["Day", "Sales", "Total (Rs.)"], [[d["d"], d["n"], f"{int(d['tot'] or 0):,}"] for d in days], [40, 30, 40])]
    exp = conn.execute("SELECT category, COUNT(*) AS n, SUM(amount) AS tot FROM expenses WHERE shop_id = ? GROUP BY category ORDER BY tot DESC", (sid,)).fetchall()
    el += [Paragraph("Expenses by category", H), table(["Category", "Entries", "Total (Rs.)"], [[t(e["category"]), e["n"], f"{int(e['tot'] or 0):,}"] for e in exp], [60, 30, 40])]
    sup = conn.execute("SELECT supplier, SUM(CASE kind WHEN 'bill' THEN amount ELSE -amount END) AS owed FROM supplier_ledger WHERE shop_id = ? "
                       "GROUP BY supplier ORDER BY supplier", (sid,)).fetchall()
    el += [Paragraph("Suppliers (we owe)", H), table(["Supplier", "Owed (Rs.)"], [[t(x["supplier"]), f"{int(x['owed'] or 0):,}"] for x in sup], [90, 40]), Spacer(1, 6)]
    doc.build(el)
    return out.getvalue()


def delete_shop(conn, shop_id: int) -> None:
    """Remove the shop and everything it owns. Cannot be undone."""
    with conn:
        for child, col, parent in CHILD_DELETES:
            conn.execute(f"DELETE FROM {child} WHERE {col} IN (SELECT id FROM {parent} WHERE shop_id = ?)", (shop_id,))
        for t in SHOP_TABLES:
            conn.execute(f"DELETE FROM {t} WHERE shop_id = ?", (shop_id,))
        conn.execute("DELETE FROM shops WHERE id = ?", (shop_id,))


def housekeeping(conn, now: datetime | None = None) -> dict:
    """Old technical records are removed: usage log after 13 months, login log after 6 months, duplicate-protection keys after 3 days."""
    now = now or datetime.now()
    cut = lambda days: (now - timedelta(days=days)).isoformat(timespec="seconds")
    n = {}
    with conn:
        for table, days in (("usage_events", 400), ("login_events", 180), ("idempotency_keys", 3)):
            n[table] = conn.execute(f"DELETE FROM {table} WHERE created_at < ?", (cut(days),)).rowcount
    from . import admin
    n["accounts_removed"] = admin.purge_due(conn)       # accounts whose deletion waiting time is over
    return n
