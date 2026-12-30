"""Deterministic baseline parser for OCR text of supplier bills (text only, no images).

Used as the "model" for receipt cases in stub mode. It is a regex baseline, NOT a trained OCR/extraction model,
so its score must never be quoted as model accuracy. Three line layouts are understood:
  1) "<name> x <qty> @ <rate> = <amount>"
  2) "<qty> x <name> Rs <amount>"
  3) "<name> <qty> <rate> <amount>"   (column style)
and a total line starting with TOTAL / Kul / Jama.
"""
import re

_NUM = r"[\d,]+"
_RS = r"(?:rs\.?\s*)?"
L1 = re.compile(rf"^(?P<n>.+?)\s+x\s*(?P<q>\d+)\s*@\s*{_RS}(?P<r>{_NUM})\s*=\s*{_RS}(?P<a>{_NUM})$", re.I)
L2 = re.compile(rf"^(?P<q>\d+)\s*x\s+(?P<n>.+?)\s+{_RS}(?P<a>{_NUM})$", re.I)
L3 = re.compile(rf"^(?P<n>.+?)\s+(?P<q>\d+)\s+(?P<r>{_NUM})\s+(?P<a>{_NUM})$")
TOTAL = re.compile(rf"^(?:total|kul|jama)(?:\s+jama)?\s*:?\s*{_RS}(?P<t>{_NUM})$", re.I)


def _n(s: str) -> int:
    return int(s.replace(",", ""))


def parse_receipt(text: str) -> dict:
    items, total = [], None
    for raw in text.splitlines():
        line = raw.strip()
        if not line:
            continue
        m = TOTAL.match(line)
        if m:
            total = _n(m["t"])
            continue
        m = L1.match(line)
        if m:
            q, a = int(m["q"]), _n(m["a"])
            items.append({"name": m["n"].strip(), "qty": q, "unit_price": _n(m["r"]), "line_total": a})
            continue
        m = L2.match(line)
        if m:
            q, a = int(m["q"]), _n(m["a"])
            items.append({"name": m["n"].strip(), "qty": q, "unit_price": a // q if q and a % q == 0 else a / q,
                          "line_total": a})
            continue
        m = L3.match(line)
        if m and not line.lower().startswith("item "):
            items.append({"name": m["n"].strip(), "qty": int(m["q"]), "unit_price": _n(m["r"]),
                          "line_total": _n(m["a"])})
    return {"items": items, "total": total}
