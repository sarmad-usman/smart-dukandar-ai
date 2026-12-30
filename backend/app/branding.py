"""Branded PDF documents: the sale bill, the daily cash summary and the profit report.
One look for all of them: green header band with the Smart Dukandar logo, clean tables, a calm footer."""
import io
import re
from datetime import datetime
from pathlib import Path

from reportlab.lib.colors import Color, HexColor, white
from reportlab.lib.pagesizes import A4, A5
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen import canvas

FONTS = Path(__file__).parent / "fonts"
pdfmetrics.registerFont(TTFont("SD", str(FONTS / "Carlito-Regular.ttf")))
pdfmetrics.registerFont(TTFont("SD-B", str(FONTS / "Carlito-Bold.ttf")))

GREEN = HexColor("#17613B")
GREEN_DARK = HexColor("#0F4A2C")
GREEN_SOFT = HexColor("#E8F3EC")
INK = HexColor("#1C2A22")
MUTED = HexColor("#6B7A71")
LINE = HexColor("#DDE6E0")
ZEBRA = HexColor("#F6F9F7")
AMBER = HexColor("#B45309")
AMBER_SOFT = HexColor("#FEF3C7")
RED = HexColor("#B3261E")
RED_SOFT = HexColor("#FDE8E6")
PRODUCT = "Smart Dukandar AI"


def rs(n) -> str:
    return "Rs. " + f"{int(round(n or 0)):,}"


def safe(text, limit=60) -> str:
    """The bundled font covers Latin text. Other scripts (for example Urdu) would print as empty boxes, so they become '?'."""
    t = re.sub(r"[^\u0000-\u024F\u2010-\u2022\u20A8]", "?", str(text or "")).strip()
    return t if len(t) <= limit else t[: limit - 1] + "…"


def draw_logo(c, x, y, size, bg=GREEN, fg=white):
    """The app icon, drawn as vectors (so it stays sharp at any size). x, y is the bottom-left corner."""
    s = size / 512.0
    c.saveState()
    c.setFillColor(bg)
    c.roundRect(x, y, size, size, 112 * s, stroke=0, fill=1)
    c.setStrokeColor(fg)
    c.setLineWidth(28 * s)
    c.setLineCap(1)
    c.setLineJoin(1)

    def P(a, b):
        return x + a * s, y + (512 - b) * s
    p = c.beginPath()
    for seg in ([(126, 206), (146, 134), (366, 134), (386, 206)], [(126, 206), (386, 206)], [(126, 206), (126, 378), (386, 378), (386, 206)],
                [(212, 378), (212, 300), (300, 300), (300, 378)]):
        p.moveTo(*P(*seg[0]))
        for pt in seg[1:]:
            p.lineTo(*P(*pt))
    c.drawPath(p, stroke=1, fill=0)
    c.restoreState()


def _shop(shop):
    return {"name": shop} if isinstance(shop, str) else dict(shop or {})


def _header(c, W, H, shop, title, right_top, right_bottom, band=112):
    s = _shop(shop)
    c.setFillColor(GREEN)
    c.rect(0, H - band, W, band, stroke=0, fill=1)
    c.setFillColor(GREEN_DARK)                                  # soft shape so the band is not flat
    c.circle(W - 30, H - 10, 90, stroke=0, fill=1)
    draw_logo(c, 34, H - band + (band - 54) / 2, 54, bg=white, fg=GREEN)
    c.setFillColor(white)
    c.setFont("SD-B", 20)
    c.drawString(102, H - 52, safe(s.get("name") or PRODUCT, 34))
    c.setFont("SD", 10.5)
    line2 = " · ".join(x for x in (safe(s.get("city"), 24), safe(s.get("contact"), 24)) if x)
    c.drawString(102, H - 69, line2 or PRODUCT)
    if s.get("email"):
        c.drawString(102, H - 83, safe(s["email"], 40))
    c.setFont("SD-B", 11)
    c.drawRightString(W - 34, H - 40, title.upper())
    c.setFont("SD-B", 15)
    c.drawRightString(W - 34, H - 60, right_top)
    c.setFont("SD", 10.5)
    c.drawRightString(W - 34, H - 76, right_bottom)


def _footer(c, W, page, pages, note="Thank you for your business."):
    c.setStrokeColor(LINE)
    c.setLineWidth(0.8)
    c.line(34, 52, W - 34, 52)
    draw_logo(c, 34, 22, 20)
    c.setFillColor(MUTED)
    c.setFont("SD", 8.5)
    c.drawString(60, 33, f"Made with {PRODUCT}")
    c.drawString(60, 23, note)
    c.drawRightString(W - 34, 28, f"Page {page} of {pages}")


def _chip(c, x, y, text, fg, bg):
    c.setFont("SD-B", 9)
    w = c.stringWidth(text, "SD-B", 9) + 18
    c.setFillColor(bg)
    c.roundRect(x, y - 5, w, 18, 9, stroke=0, fill=1)
    c.setFillColor(fg)
    c.drawString(x + 9, y + 1, text)
    return w


def _fmt_when(iso: str) -> tuple[str, str]:
    try:
        d = datetime.fromisoformat(str(iso))
        return d.strftime("%d %b %Y"), d.strftime("%I:%M %p").lstrip("0")
    except ValueError:
        return str(iso)[:10], str(iso)[11:16]


def receipt_pdf(shop, sale: dict, returned: dict | None = None) -> bytes:
    """A5 bill: header, customer and status, item table (pages repeat the header), totals, footer."""
    _, pages = _receipt(shop, sale, returned, 0)         # first pass only counts the pages, so every footer can say "of N"
    data, _ = _receipt(shop, sale, returned, pages)
    return data


def _receipt(shop, sale, returned, total_pages):
    W, H = A5
    buf = io.BytesIO()
    c = canvas.Canvas(buf, pagesize=A5)
    c.setTitle(f"Bill {sale['sale_id']}")
    c.setAuthor(PRODUCT)
    day, clock = _fmt_when(sale["created_at"])
    lines = sale["lines"]
    first_rows, other_rows = 11, 16           # rows that fit under the header block / on a continuation page
    cols = {"n": 34, "item": 62, "qty": W - 210, "rate": W - 140, "amt": W - 34}

    def table_head(y):
        c.setFillColor(GREEN_SOFT)
        c.roundRect(34, y - 6, W - 68, 22, 6, stroke=0, fill=1)
        c.setFillColor(GREEN)
        c.setFont("SD-B", 9)
        c.drawString(cols["n"] + 8, y + 1, "#")
        c.drawString(cols["item"], y + 1, "ITEM")
        c.drawRightString(cols["qty"], y + 1, "QTY")
        c.drawRightString(cols["rate"], y + 1, "RATE")
        c.drawRightString(cols["amt"] - 8, y + 1, "AMOUNT")
        return y - 24

    idx, page = 0, 1
    while True:
        _header(c, W, H, shop, "Bill", f"No. {sale['sale_id']}", f"{day}  {clock}", band=108)
        y = H - 108 - 26 if page == 1 else H - 108 - 14
        if page == 1:
            c.setFillColor(MUTED)
            c.setFont("SD", 8.5)
            c.drawString(34, y + 8, "BILLED TO")
            c.setFillColor(INK)
            c.setFont("SD-B", 13)
            c.drawString(34, y - 8, safe(sale.get("customer") or "Walk-in customer", 30))
            status = "RETURNED" if (returned or sale.get("status") == "returned") else ("PAID" if sale["paid"] >= sale["total"] else "UDHAAR")
            fg, bg = (AMBER, AMBER_SOFT) if status == "RETURNED" else (GREEN, GREEN_SOFT) if status == "PAID" else (RED, RED_SOFT)
            w = c.stringWidth(status, "SD-B", 9) + 18
            _chip(c, W - 34 - w, y - 4, status, fg, bg)
            y -= 38
        y = table_head(y)
        cap = first_rows if page == 1 else other_rows
        for ln in lines[idx: idx + cap]:
            if (idx % 2) == 0:
                c.setFillColor(ZEBRA)
                c.rect(34, y - 7, W - 68, 22, stroke=0, fill=1)
            c.setFillColor(MUTED)
            c.setFont("SD", 9)
            c.drawString(cols["n"] + 8, y, str(idx + 1))
            c.setFillColor(INK)
            c.setFont("SD", 10.5)
            c.drawString(cols["item"], y, safe(ln["name"], 28))
            c.drawRightString(cols["qty"], y, f"{ln['qty']:g}")
            c.drawRightString(cols["rate"], y, f"{int(ln['unit_price']):,}")
            c.setFont("SD-B", 10.5)
            c.drawRightString(cols["amt"] - 8, y, f"{int(ln['line_total']):,}")
            y -= 22
            idx += 1
        if idx >= len(lines):
            break
        _footer(c, W, page, total_pages)
        c.showPage()
        page += 1
    # totals card
    y -= 6
    box_h = 74 + (22 if sale.get("customer") else 0)
    if y - box_h < 70:                                  # not enough room: totals go on their own last page
        _footer(c, W, page, total_pages)
        c.showPage()
        page += 1
        _header(c, W, H, shop, "Bill", f"No. {sale['sale_id']}", f"{day}  {clock}", band=108)
        y = H - 108 - 30
    x0 = W - 34 - 190
    c.setFillColor(ZEBRA)
    c.roundRect(x0, y - box_h + 16, 190, box_h, 10, stroke=0, fill=1)
    c.setFillColor(MUTED)
    c.setFont("SD", 10)
    row = y - 6
    c.drawString(x0 + 14, row, "Total")
    c.setFillColor(INK)
    c.setFont("SD-B", 14)
    c.drawRightString(x0 + 176, row - 1, rs(sale["total"]))
    row -= 20
    c.setFillColor(MUTED)
    c.setFont("SD", 10)
    c.drawString(x0 + 14, row, "Paid")
    c.setFillColor(INK)
    c.setFont("SD-B", 11)
    c.drawRightString(x0 + 176, row, rs(sale["paid"]))
    row -= 20
    due = max(0, sale["total"] - sale["paid"])
    c.setFillColor(MUTED)
    c.setFont("SD", 10)
    c.drawString(x0 + 14, row, "This bill on udhaar")
    c.setFillColor(RED if due else GREEN)
    c.setFont("SD-B", 11)
    c.drawRightString(x0 + 176, row, rs(due))
    if sale.get("customer"):
        row -= 22
        c.setStrokeColor(LINE)
        c.line(x0 + 14, row + 14, x0 + 176, row + 14)
        c.setFillColor(MUTED)
        c.setFont("SD", 10)
        c.drawString(x0 + 14, row, "Total udhaar balance")
        c.setFillColor(INK)
        c.setFont("SD-B", 11)
        c.drawRightString(x0 + 176, row, rs(sale.get("customer_balance", 0)))
    if returned:
        c.setFillColor(AMBER)
        c.setFont("SD-B", 10)
        c.drawString(34, y - 6, "Returned" + (f": {safe(returned.get('reason'), 22)}" if returned.get("reason") else ""))
        c.setFont("SD", 10)
        c.drawString(34, y - 22, f"Cash refunded {rs(returned.get('refund_cash', 0))}")
        c.drawString(34, y - 36, f"Udhaar reversed {rs(returned.get('credit_reversed', 0))}")
    if sale.get("status") == "returned" or returned:
        c.saveState()
        c.setFillColor(Color(0.70, 0.15, 0.12, alpha=0.10))
        c.setFont("SD-B", 70)
        c.translate(W / 2, H / 2 - 20)
        c.rotate(30)
        c.drawCentredString(0, 0, "RETURNED")
        c.restoreState()
    _footer(c, W, page, total_pages)
    c.save()
    return buf.getvalue(), page


def _kpi(c, x, y, w, label, value, tone=GREEN):
    c.setFillColor(ZEBRA)
    c.setStrokeColor(LINE)
    c.roundRect(x, y - 58, w, 58, 10, stroke=1, fill=1)
    c.setFillColor(MUTED)
    c.setFont("SD", 9)
    c.drawString(x + 12, y - 18, label.upper())
    c.setFillColor(tone)
    c.setFont("SD-B", 16)
    c.drawString(x + 12, y - 42, value)


def _rows(c, W, y, title, rows, bold_last=False):
    c.setFillColor(INK)
    c.setFont("SD-B", 12)
    c.drawString(34, y, title)
    y -= 12
    c.setStrokeColor(GREEN)
    c.setLineWidth(1.5)
    c.line(34, y, 74, y)
    y -= 20
    for i, (label, value, tone) in enumerate(rows):
        if i % 2 == 0:
            c.setFillColor(ZEBRA)
            c.rect(34, y - 7, W - 68, 22, stroke=0, fill=1)
        c.setFillColor(MUTED if not (bold_last and i == len(rows) - 1) else INK)
        c.setFont("SD" if not (bold_last and i == len(rows) - 1) else "SD-B", 11)
        c.drawString(44, y, label)
        c.setFillColor(tone or INK)
        c.setFont("SD-B", 11)
        c.drawRightString(W - 44, y, value)
        y -= 22
    return y - 10


def daily_summary_pdf(shop, g: dict) -> bytes:
    W, H = A4
    buf = io.BytesIO()
    c = canvas.Canvas(buf, pagesize=A4)
    c.setTitle(f"Daily summary {g['day']}")
    c.setAuthor(PRODUCT)
    _header(c, W, H, shop, "Daily cash summary", g["day"], "Galla (cash drawer)")
    y = H - 112 - 30
    cw = (W - 68 - 24) / 3
    _kpi(c, 34, y, cw, "Cash sales", rs(g.get("cash_sales")))
    _kpi(c, 34 + cw + 12, y, cw, "Expected cash", rs(g.get("expected_cash")))
    diff = g.get("difference")
    _kpi(c, 34 + 2 * (cw + 12), y, cw, "Difference", "-" if diff is None else rs(diff), tone=GREEN if not diff else (RED if diff < 0 else AMBER))
    y -= 58 + 34
    val = lambda k: "-" if g.get(k) is None else rs(g[k])
    _rows(c, W, y, "Cash drawer", [("Opening cash", val("opening_cash"), None), ("Cash sales", val("cash_sales"), None),
                                   ("Udhaar recovered", val("udhaar_recovered"), None), ("Refunds", val("refunds"), RED if g.get("refunds") else None),
                                   ("Expenses", val("expenses"), None), ("Expected cash", val("expected_cash"), GREEN),
                                   ("Counted cash", val("counted_cash"), None), ("Difference", val("difference"), None)], bold_last=True)
    _footer(c, W, 1, 1, "Keep this page with your daily records.")
    c.save()
    return buf.getvalue()


def profit_report_pdf(shop, rep: dict) -> bytes:
    W, H = A4
    buf = io.BytesIO()
    c = canvas.Canvas(buf, pagesize=A4)
    period = rep.get("day") or f"{rep['start']} to {rep['end']}"
    c.setTitle(f"Profit report {period}")
    c.setAuthor(PRODUCT)
    _header(c, W, H, shop, "Profit report", period, f"{rep.get('sales_count', 0)} sales")
    y = H - 112 - 30
    cw = (W - 68 - 36) / 4
    net = rep["net_profit"]
    for i, (lab, v, tone) in enumerate([("Sales", rep["sales"], GREEN), ("Gross profit", rep["gross_profit"], GREEN),
                                       ("Expenses", rep["expenses"], AMBER), ("Net profit", net, GREEN if net >= 0 else RED)]):
        _kpi(c, 34 + i * (cw + 12), y, cw, lab, rs(v), tone)
    y -= 58 + 34
    y = _rows(c, W, y, "Summary", [("Sales", rs(rep["sales"]), None), ("Cost of goods sold", rs(rep["cogs"]), None),
                                   ("Gross profit", rs(rep["gross_profit"]), GREEN), ("Expenses", rs(rep["expenses"]), None),
                                   ("Net profit", rs(net), GREEN if net >= 0 else RED), ("Cash received", rs(rep["cash_received"]), None),
                                   ("Udhaar given", rs(rep["udhaar_given"]), None)])
    items = rep.get("top_items", [])[:12]
    if items:
        c.setFillColor(INK)
        c.setFont("SD-B", 12)
        c.drawString(34, y, "Top items by profit")
        y -= 12
        c.setStrokeColor(GREEN)
        c.setLineWidth(1.5)
        c.line(34, y, 74, y)
        y -= 22
        c.setFillColor(GREEN_SOFT)
        c.roundRect(34, y - 6, W - 68, 22, 6, stroke=0, fill=1)
        c.setFillColor(GREEN)
        c.setFont("SD-B", 9)
        c.drawString(44, y + 1, "ITEM")
        for x, lab in ((W - 250, "QTY"), (W - 170, "REVENUE"), (W - 44, "PROFIT")):
            c.drawRightString(x, y + 1, lab)
        y -= 24
        for i, t in enumerate(items):
            if y < 90:
                break
            if i % 2 == 0:
                c.setFillColor(ZEBRA)
                c.rect(34, y - 7, W - 68, 22, stroke=0, fill=1)
            c.setFillColor(INK)
            c.setFont("SD", 10.5)
            c.drawString(44, y, safe(t["name"], 40))
            c.drawRightString(W - 250, y, f"{t['qty']:g}")
            c.drawRightString(W - 170, y, f"{int(t['revenue']):,}")
            c.setFont("SD-B", 10.5)
            c.drawRightString(W - 44, y, f"{int(t['profit']):,}")
            y -= 22
    _footer(c, W, 1, 1, "Figures are taken from your recorded sales and expenses.")
    c.save()
    return buf.getvalue()
