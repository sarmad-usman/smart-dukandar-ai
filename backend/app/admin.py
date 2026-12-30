"""Super admin services: approving new shops, account status, plan changes, editing account details, deleting accounts, audit
log and platform insights.

The admin only ever sees ACCOUNT data (name, owner, contact, plan, status, how much of the free allowance was used). Sales,
customers, stock, expenses and every other business record of a shop stay private to the shop owner: nothing in this module
reads those tables, apart from plain counts for the platform insights (number of active shops), never their contents."""
import io
from datetime import datetime, timedelta
from typing import Optional

from . import account
from .identity import norm_email, norm_phone
from .security import hash_password
from .tools import ToolError

STATUSES = ("pending", "active", "suspended", "blocked", "deleting")
SETTABLE = ("active", "suspended", "blocked")          # what the admin can switch an account to directly
DELETE_GRACE_DAYS = 7


def _now() -> str:
    return datetime.now().isoformat(timespec="seconds")


def _month() -> str:
    return datetime.now().strftime("%Y-%m")


def _shop(conn, shop_id: int) -> dict:
    r = conn.execute("SELECT * FROM shops WHERE id = ? AND is_admin = 0", (shop_id,)).fetchone()
    if r is None:
        raise ToolError("Dukaan nahi mili.")
    return dict(r)


def audit(conn, admin_id: int, shop: Optional[dict], action: str, detail: str = "") -> None:
    conn.execute("INSERT INTO admin_audit (admin_id, target_id, shop_name, action, detail, created_at) VALUES (?,?,?,?,?,?)",
                 (admin_id, shop["id"] if shop else None, shop["name"] if shop else "", action, detail[:300], _now()))


def audit_list(conn, limit: int = 200) -> list[dict]:
    return [dict(r) for r in conn.execute("SELECT id, target_id, shop_name, action, detail, created_at FROM admin_audit "
                                          "ORDER BY id DESC LIMIT ?", (limit,))]


# ------------------------------------------------------------------ listing
ACCOUNT_COLS = ("id, name, owner, contact, email, city, login_id, plan, status, status_reason, email_verified, created_at, approved_at, "
                "delete_at, export_downloaded_at, voice_used, voice_period")


def list_shops(conn, status: Optional[str] = None, q: str = "") -> list[dict]:
    sql, args = f"SELECT {ACCOUNT_COLS} FROM shops WHERE is_admin = 0", []
    if status:
        sql += " AND status = ?"
        args.append(status)
    if q.strip():
        like = f"%{q.strip().lower()}%"
        sql += " AND (LOWER(name) LIKE ? OR LOWER(owner) LIKE ? OR LOWER(login_id) LIKE ? OR LOWER(COALESCE(email,'')) LIKE ? OR contact LIKE ?)"
        args += [like, like, like, like, f"%{q.strip()}%"]
    rows = conn.execute(sql + " ORDER BY id DESC", args).fetchall()
    month = _month()
    use = {r["shop_id"]: r for r in conn.execute(
        "SELECT shop_id, COALESCE(SUM(tokens_in),0) AS ti, COALESCE(SUM(tokens_out),0) AS tout, COUNT(*) AS calls FROM usage_events "
        "WHERE created_at >= ? GROUP BY shop_id", (month + "-01",)).fetchall()}
    last = {r["shop_id"]: r["at"] for r in conn.execute(
        "SELECT shop_id, MAX(created_at) AS at FROM login_events WHERE ok = 1 GROUP BY shop_id").fetchall()}
    out = []
    for r in rows:
        d = dict(r)
        d["voice_used"] = d["voice_used"] if d.pop("voice_period") == month else 0
        d["email_verified"] = bool(d["email_verified"])
        u = use.get(d["id"])
        d["tokens_month"] = int(u["ti"] + u["tout"]) if u else 0
        d["calls_month"] = int(u["calls"]) if u else 0
        d["last_login"] = last.get(d["id"])
        out.append(d)
    return out


def shop_logins(conn, shop_id: int, limit: int = 30) -> list[dict]:
    _shop(conn, shop_id)
    return [dict(r) for r in conn.execute("SELECT ok, ip, agent, created_at FROM login_events WHERE shop_id = ? ORDER BY id DESC LIMIT ?",
                                          (shop_id, limit))]


# ------------------------------------------------------------------ approval and status
def approve(conn, admin_id: int, shop_id: int) -> dict:
    s = _shop(conn, shop_id)
    if s["status"] != "pending":
        raise ToolError("Yeh account intezar mein nahi hai.")
    with conn:
        conn.execute("UPDATE shops SET status = 'active', is_active = 1, approved_at = ?, status_changed_at = ?, status_reason = '' WHERE id = ?",
                     (_now(), _now(), shop_id))
        audit(conn, admin_id, s, "approve")
    return {"id": shop_id, "status": "active", "email": s["email"], "owner": s["owner"]}


def reject(conn, admin_id: int, shop_id: int, reason: str = "") -> dict:
    """A waiting sign-up is turned down: the record is removed, so the person can apply again with correct details."""
    s = _shop(conn, shop_id)
    if s["status"] != "pending":
        raise ToolError("Yeh account intezar mein nahi hai.")
    with conn:
        audit(conn, admin_id, s, "reject", reason)
        account.delete_shop(conn, shop_id)
    return {"id": shop_id, "removed": True, "email": s["email"], "owner": s["owner"]}


def set_status(conn, admin_id: int, shop_id: int, status: str, reason: str = "") -> dict:
    if status not in SETTABLE:
        raise ToolError("Status active, suspended ya blocked ho sakta hai.")
    s = _shop(conn, shop_id)
    if s["status"] == "pending":
        raise ToolError("Pehle is sign-up ko approve ya reject karein.")
    if s["status"] == "deleting":
        raise ToolError("Is account ko hatane ka amal chal raha hai.")
    if s["status"] == status:
        return {"id": shop_id, "status": status}
    with conn:
        conn.execute("UPDATE shops SET status = ?, is_active = ?, status_reason = ?, status_changed_at = ?, token_ver = token_ver + ? WHERE id = ?",
                     (status, 1 if status == "active" else 0, reason[:200], _now(), 0 if status == "active" else 1, shop_id))
        if status == "blocked":      # the identity stays blocked even if this account is deleted later
            conn.execute("INSERT INTO blocked_identities (phone_norm, email_norm, shop_name, reason, created_at) VALUES (?,?,?,?,?)",
                         (s["phone_norm"], s["email_norm"], s["name"], reason[:200], _now()))
        elif s["status"] == "blocked":
            conn.execute("DELETE FROM blocked_identities WHERE (phone_norm IS NOT NULL AND phone_norm = ?) OR (email_norm IS NOT NULL AND email_norm = ?)",
                         (s["phone_norm"], s["email_norm"]))
        audit(conn, admin_id, s, f"status:{status}", reason)
    return {"id": shop_id, "status": status}


def is_blocked(conn, phone_norm: Optional[str], email_norm: Optional[str]) -> bool:
    return bool(conn.execute("SELECT 1 FROM blocked_identities WHERE (phone_norm IS NOT NULL AND phone_norm = ?) "
                             "OR (email_norm IS NOT NULL AND email_norm = ?)", (phone_norm or "", email_norm or "")).fetchone())


def blocked_list(conn) -> list[dict]:
    return [dict(r) for r in conn.execute("SELECT id, phone_norm, email_norm, shop_name, reason, created_at FROM blocked_identities ORDER BY id DESC")]


def unblock_identity(conn, admin_id: int, bid: int) -> None:
    r = conn.execute("SELECT * FROM blocked_identities WHERE id = ?", (bid,)).fetchone()
    if r is None:
        raise ToolError("Dukaan nahi mili.")
    with conn:
        conn.execute("DELETE FROM blocked_identities WHERE id = ?", (bid,))
        audit(conn, admin_id, None, "unblock-identity", r["shop_name"])


# ------------------------------------------------------------------ deleting an account
def start_deletion(conn, admin_id: int, shop_id: int, days: int = DELETE_GRACE_DAYS) -> dict:
    """The owner keeps access to download the data for `days` days; the account and all its records are removed after that
    (or sooner, once the owner has downloaded the data and the admin confirms)."""
    s = _shop(conn, shop_id)
    if s["status"] == "deleting":
        raise ToolError("Is account ko hatane ka amal chal raha hai.")
    if s["status"] == "pending":
        raise ToolError("Pehle is sign-up ko approve ya reject karein.")
    days = max(1, min(int(days), 60))
    at = (datetime.now() + timedelta(days=days)).isoformat(timespec="seconds")
    with conn:
        conn.execute("UPDATE shops SET status = 'deleting', is_active = 1, delete_at = ?, status_changed_at = ?, export_downloaded_at = NULL WHERE id = ?",
                     (at, _now(), shop_id))
        audit(conn, admin_id, s, "delete-start", f"{days} days")
    return {"id": shop_id, "status": "deleting", "delete_at": at}


def cancel_deletion(conn, admin_id: int, shop_id: int) -> dict:
    s = _shop(conn, shop_id)
    if s["status"] != "deleting":
        raise ToolError("Is account ko hatane ka amal shuru nahi hua.")
    with conn:
        conn.execute("UPDATE shops SET status = 'active', delete_at = NULL, status_changed_at = ? WHERE id = ?", (_now(), shop_id))
        audit(conn, admin_id, s, "delete-cancel")
    return {"id": shop_id, "status": "active"}


def purge(conn, admin_id: int, shop_id: int) -> dict:
    """Remove the account for good. Allowed once the owner has downloaded the data, or when the waiting time is over."""
    s = _shop(conn, shop_id)
    if s["status"] != "deleting":
        raise ToolError("Is account ko hatane ka amal shuru nahi hua.")
    over = bool(s["delete_at"]) and s["delete_at"] <= _now()
    if not (s["export_downloaded_at"] or over):
        raise ToolError("Dukaan malik ne abhi data download nahi kiya. Intezar karein.")
    with conn:
        audit(conn, admin_id, s, "deleted", "after download" if s["export_downloaded_at"] else "waiting time over")
        account.delete_shop(conn, shop_id)
    return {"id": shop_id, "removed": True}


def purge_due(conn) -> int:
    """Called by housekeeping: accounts whose waiting time is over are removed."""
    rows = conn.execute("SELECT id, name FROM shops WHERE status = 'deleting' AND delete_at IS NOT NULL AND delete_at <= ?", (_now(),)).fetchall()
    for r in rows:
        with conn:
            audit(conn, 0, dict(r), "deleted", "waiting time over (automatic)")
            account.delete_shop(conn, r["id"])
    return len(rows)


# ------------------------------------------------------------------ editing
def update_details(conn, admin_id: int, shop_id: int, f: dict) -> dict:
    s = _shop(conn, shop_id)
    sets, args, changed = [], [], []
    for key in ("name", "owner", "city"):
        if f.get(key) is not None and f[key].strip() != s[key]:
            if key != "city" and len(f[key].strip()) < 2:
                raise ToolError("Naam kam az kam 2 harf ka ho.")
            sets.append(f"{key} = ?"); args.append(f[key].strip()); changed.append(key)
    if f.get("contact") is not None and f["contact"].strip() != s["contact"]:
        phone = norm_phone(f["contact"])
        if phone is None:
            raise ToolError("Sahi mobile number likhein.")
        if conn.execute("SELECT 1 FROM shops WHERE (phone_norm = ? OR login_id = ?) AND id != ?", (phone, phone, shop_id)).fetchone():
            raise ToolError("Yeh number pehle se kisi aur account par hai.")
        sets += ["contact = ?", "phone_norm = ?"]; args += [f["contact"].strip(), phone]; changed.append("contact")
        if s["login_id"] == s["phone_norm"]:       # the phone number is also the login ID of normal sign-ups
            sets.append("login_id = ?"); args.append(phone)
    if f.get("email") is not None and (f["email"].strip() or None) != s["email"]:
        mail = norm_email(f["email"])
        if f["email"].strip() and mail is None:
            raise ToolError("Sahi e-mail likhein.")
        if mail and conn.execute("SELECT 1 FROM shops WHERE email_norm = ? AND id != ?", (mail, shop_id)).fetchone():
            raise ToolError("Yeh e-mail pehle se kisi aur account par hai.")
        sets += ["email = ?", "email_norm = ?"]; args += [f["email"].strip() or None, mail]; changed.append("email")
    if f.get("email_verified") is not None and bool(f["email_verified"]) != bool(s["email_verified"]):
        sets.append("email_verified = ?"); args.append(1 if f["email_verified"] else 0); changed.append("email_verified")
    if not sets:
        return {"id": shop_id, "changed": []}
    with conn:
        conn.execute(f"UPDATE shops SET {', '.join(sets)} WHERE id = ?", (*args, shop_id))
        audit(conn, admin_id, s, "edit", ", ".join(changed))
    return {"id": shop_id, "changed": changed}


def reset_password(conn, admin_id: int, shop_id: int, password: str) -> None:
    s = _shop(conn, shop_id)
    if len(password) < 6:
        raise ToolError("Password kam az kam 6 harf ka ho.")
    with conn:
        conn.execute("UPDATE shops SET password_hash = ?, token_ver = token_ver + 1 WHERE id = ?", (hash_password(password), shop_id))
        audit(conn, admin_id, s, "password-reset")


def set_plan(conn, admin_id: int, shop_id: int, plan: str, plans: dict) -> dict:
    if plan not in plans:
        raise ToolError("Yeh plan chuna nahi ja sakta.")
    s = _shop(conn, shop_id)
    with conn:
        conn.execute("UPDATE shops SET plan = ?, plan_chosen = 1 WHERE id = ?", (plan, shop_id))
        conn.execute("UPDATE plan_requests SET status = 'approved' WHERE shop_id = ? AND status = 'pending' AND plan = ?", (shop_id, plan))
        audit(conn, admin_id, s, "plan", f"{s['plan']} -> {plan}")
    return {"id": shop_id, "plan": plan}


# ------------------------------------------------------------------ insights (counts only, no shop records)
def insights(conn, days: int = 30) -> dict:
    now = datetime.now()
    start = (now - timedelta(days=days - 1)).strftime("%Y-%m-%d")
    labels = [(now - timedelta(days=days - 1 - i)).strftime("%Y-%m-%d") for i in range(days)]

    def by_day(sql, args=()):
        got = {r["d"]: r for r in conn.execute(sql, args).fetchall()}
        return got

    su = by_day("SELECT SUBSTR(created_at,1,10) AS d, COUNT(*) AS n FROM shops WHERE is_admin = 0 AND created_at >= ? GROUP BY d", (start,))
    ai = by_day("SELECT SUBSTR(created_at,1,10) AS d, COUNT(*) AS n, COALESCE(SUM(tokens_in + tokens_out),0) AS tok, "
                "SUM(CASE WHEN outcome = 'error' THEN 1 ELSE 0 END) AS err FROM usage_events WHERE created_at >= ? GROUP BY d", (start,))
    lg = by_day("SELECT SUBSTR(created_at,1,10) AS d, COUNT(DISTINCT shop_id) AS n FROM login_events WHERE ok = 1 AND created_at >= ? GROUP BY d", (start,))
    series = [{"day": d, "signups": int(su[d]["n"]) if d in su else 0, "ai_calls": int(ai[d]["n"]) if d in ai else 0,
               "ai_tokens": int(ai[d]["tok"]) if d in ai else 0, "ai_errors": int(ai[d]["err"] or 0) if d in ai else 0,
               "active_shops": int(lg[d]["n"]) if d in lg else 0} for d in labels]
    count = lambda col: {r[col]: r["n"] for r in conn.execute(f"SELECT {col}, COUNT(*) AS n FROM shops WHERE is_admin = 0 GROUP BY {col}")}
    status, plan = count("status"), count("plan")
    one = lambda sql, *a: conn.execute(sql, a).fetchone()[0] or 0
    month = _month() + "-01"
    lat = conn.execute("SELECT AVG(latency_ms) FROM usage_events WHERE created_at >= ? AND latency_ms > 0", (month,)).fetchone()[0]
    return {"days": days, "series": series,
            "status": {k: status.get(k, 0) for k in STATUSES}, "plans": plan,
            "totals": {"shops": sum(status.values()), "verified": one("SELECT COUNT(*) FROM shops WHERE is_admin = 0 AND email_verified = 1"),
                       "waiting": status.get("pending", 0), "ai_calls_month": one("SELECT COUNT(*) FROM usage_events WHERE created_at >= ?", month),
                       "ai_tokens_month": one("SELECT COALESCE(SUM(tokens_in + tokens_out),0) FROM usage_events WHERE created_at >= ?", month),
                       "ai_errors_month": one("SELECT COUNT(*) FROM usage_events WHERE created_at >= ? AND outcome = 'error'", month),
                       "open_feedback": one("SELECT COUNT(*) FROM feedback WHERE resolved = 0"),
                       "pending_plans": one("SELECT COUNT(*) FROM plan_requests WHERE status = 'pending'"),
                       "avg_ai_ms": round(lat) if lat else None}}


def report_pdf(conn) -> bytes:
    """One-page platform report: numbers about the service itself, nothing from inside any shop."""
    from reportlab.lib.pagesizes import A4
    from reportlab.pdfgen import canvas
    from .branding import GREEN, draw_logo
    SD_FONT, SD_BOLD = "SD", "SD-B"
    data = insights(conn, 30)
    buf = io.BytesIO()
    c = canvas.Canvas(buf, pagesize=A4)
    W, H = A4
    draw_logo(c, 40, H - 78, 36)
    c.setFont(SD_BOLD, 18); c.setFillColor(GREEN); c.drawString(88, H - 58, "Smart Dukandar AI: platform report")
    c.setFont(SD_FONT, 10); c.setFillColorRGB(.35, .4, .37); c.drawString(88, H - 74, f"Created {datetime.now():%d %b %Y %H:%M}   |   last {data['days']} days")
    y = H - 120
    def block(title, rows):
        nonlocal y
        c.setFont(SD_BOLD, 12); c.setFillColor(GREEN); c.drawString(40, y, title); y -= 16
        c.setFont(SD_FONT, 10.5); c.setFillColorRGB(.1, .15, .12)
        for k, v in rows:
            c.drawString(52, y, k); c.drawRightString(W - 50, y, str(v)); y -= 15
        y -= 10
    t = data["totals"]
    block("Accounts", [("Shops in total", t["shops"]), ("Waiting for approval", t["waiting"]), ("E-mail verified", t["verified"])] +
          [(f"Status: {k}", v) for k, v in data["status"].items()])
    block("Plans", [(k, v) for k, v in sorted(data["plans"].items())] or [("none yet", 0)])
    block("AI usage this month", [("Calls", t["ai_calls_month"]), ("Tokens", f"{t['ai_tokens_month']:,}"), ("Errors", t["ai_errors_month"]),
                                  ("Average answer time (ms)", t["avg_ai_ms"] if t["avg_ai_ms"] is not None else "n/a")])
    s = data["series"]
    block("Last 30 days", [("New sign-ups", sum(x["signups"] for x in s)), ("AI calls", sum(x["ai_calls"] for x in s)),
                           ("Open feedback", t["open_feedback"]), ("Plan requests waiting", t["pending_plans"])])
    c.setFont(SD_FONT, 8.5); c.setFillColorRGB(.5, .55, .52)
    c.drawString(40, 30, "This report contains service numbers only. No shop's sales, customers or stock are included.")
    c.showPage(); c.save()
    return buf.getvalue()
