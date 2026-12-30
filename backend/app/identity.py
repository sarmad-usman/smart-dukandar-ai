"""Normalising phone numbers and e-mail addresses so the same person cannot open two accounts."""
import re

_GMAIL = {"gmail.com", "googlemail.com"}
EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]{2,}$")


def norm_phone(raw: str | None) -> str | None:
    """Canonical digits. 0300 1112233, +92 300 1112233, 0092-300-1112233 and 3001112233 all become 03001112233."""
    digits = re.sub(r"\D", "", raw or "")
    if digits.startswith("00"):
        digits = digits[2:]
    if digits.startswith("92") and len(digits) == 12:
        digits = "0" + digits[2:]
    elif len(digits) == 10 and digits.startswith("3"):
        digits = "0" + digits
    return digits if 7 <= len(digits) <= 15 else None


def norm_email(raw: str | None) -> str | None:
    """Lower case; for Gmail also ignore dots and +tags, because they all reach the same inbox."""
    s = (raw or "").strip().lower()
    if not EMAIL_RE.match(s):
        return None
    local, domain = s.split("@", 1)
    if domain in _GMAIL:
        local, domain = local.split("+", 1)[0].replace(".", ""), "gmail.com"
    return f"{local}@{domain}"
