"""Super admin: approval of new shops, status (suspend, block), delete with data download first, plan change, editing details,
privacy (the admin never sees a shop's business data), supplier bills with goods, edits of entries."""
import uuid

import pytest
from fastapi.testclient import TestClient

from app import mailer
from app.main import _MAIL_HITS, app


@pytest.fixture()
def c(monkeypatch):
    monkeypatch.setenv("DUKANDAR_REQUIRE_APPROVAL", "1")
    monkeypatch.setattr(mailer, "send", lambda *a, **k: True)
    _MAIL_HITS.clear()
    with TestClient(app) as client:
        yield client


@pytest.fixture()
def adm(c):
    r = c.post("/auth/login", json={"login_id": "admin", "password": "admin12345"})
    if r.status_code != 200:     # a fresh test database has no admin yet
        from app.db import connect
        from app.security import hash_password
        conn = connect()
        conn.execute("INSERT OR IGNORE INTO shops (name, login_id, password_hash, is_admin, created_at) VALUES ('Platform Admin','admin',?,1,'2026-01-01T00:00:00')", (hash_password("admin12345"),))
        conn.commit(); conn.close()
        r = c.post("/auth/login", json={"login_id": "admin", "password": "admin12345"})
    assert r.status_code == 200, r.text
    return {"Authorization": "Bearer " + r.json()["token"]}


def signup(c, **extra):
    tag = uuid.uuid4().hex[:8]
    body = {"shop_name": f"Shop {tag}", "owner": "Owner Name", "contact": f"03{uuid.uuid4().int % 10**9:09d}", "email": f"{tag}@example.com",
            "city": "Lahore", "password": "secret123", **extra}
    r = c.post("/auth/signup", json=body)
    return r, body


def new_pending(c, adm):
    r, body = signup(c)
    assert r.status_code == 200
    sid = next(s["id"] for s in c.get("/admin/shops?status=pending", headers=adm).json() if s["login_id"] == __import__("app.identity", fromlist=["x"]).norm_phone(body["contact"]))
    return sid, body


def login(c, body, pw="secret123"):
    return c.post("/auth/login", json={"login_id": body["contact"], "password": pw})


def hdr(c, body):
    return {"Authorization": "Bearer " + login(c, body).json()["token"]}


# ---- approval --------------------------------------------------------------------------------------------------------
def test_signup_waits_for_approval_and_cannot_log_in(c, adm):
    r, body = signup(c)
    assert r.status_code == 200 and r.json().get("pending") is True and "token" not in r.json()
    bad = login(c, body)
    assert bad.status_code == 403 and bad.json()["detail"]["code"] == "pending_approval"


def test_admin_approves_then_shop_can_log_in(c, adm):
    sid, body = new_pending(c, adm)
    assert c.post(f"/admin/shops/{sid}/approve", headers=adm).status_code == 200
    ok = login(c, body)
    assert ok.status_code == 200 and c.get("/me", headers={"Authorization": "Bearer " + ok.json()["token"]}).json()["status"] == "active"
    assert c.post(f"/admin/shops/{sid}/approve", headers=adm).status_code == 400          # already approved


def test_old_token_of_a_pending_account_is_refused(c, adm, monkeypatch):
    """Whatever token someone holds, a waiting account gets no access (no workaround by calling the API directly)."""
    from app.security import make_token
    sid, body = new_pending(c, adm)
    tok = {"Authorization": "Bearer " + make_token(sid, False, True, 0)}
    for path in ("/me", "/customers", "/dashboard", "/suppliers"):
        r = c.get(path, headers=tok)
        assert r.status_code == 403 and r.json()["detail"]["code"] == "pending_approval", path


def test_reject_removes_the_signup_and_allows_a_new_one(c, adm):
    sid, body = new_pending(c, adm)
    assert c.post(f"/admin/shops/{sid}/reject", headers=adm, json={"reason": "wrong details"}).status_code == 200
    assert login(c, body).status_code == 401
    r = c.post("/auth/signup", json=body)
    assert r.status_code == 200 and r.json().get("pending") is True


def test_only_admin_can_use_admin_routes(c, adm):
    sid, body = new_pending(c, adm)
    c.post(f"/admin/shops/{sid}/approve", headers=adm)
    h = hdr(c, body)
    for method, path in (("get", "/admin/shops"), ("get", "/admin/insights"), ("get", "/admin/audit"), ("post", f"/admin/shops/{sid}/approve"),
                         ("post", f"/admin/shops/{sid}/plan"), ("get", "/admin/report.pdf"), ("get", "/admin/blocked")):
        assert getattr(c, method)(path, headers=h).status_code == 403, path
        assert getattr(c, method)(path).status_code in (401, 403, 422), path


# ---- status ----------------------------------------------------------------------------------------------------------
def active_shop(c, adm):
    sid, body = new_pending(c, adm)
    c.post(f"/admin/shops/{sid}/approve", headers=adm)
    return sid, body, hdr(c, body)


def test_suspend_logs_out_and_activate_restores(c, adm):
    sid, body, h = active_shop(c, adm)
    assert c.post(f"/admin/shops/{sid}/status", headers=adm, json={"status": "suspended", "reason": "unpaid"}).status_code == 200
    r = c.get("/me", headers=h)
    assert r.status_code in (401, 403)
    lg = login(c, body)
    assert lg.status_code == 403 and lg.json()["detail"]["code"] == "suspended"
    assert c.post(f"/admin/shops/{sid}/status", headers=adm, json={"status": "active"}).status_code == 200
    assert login(c, body).status_code == 200


def test_block_stops_a_new_account_with_the_same_phone_or_email(c, adm):
    sid, body, h = active_shop(c, adm)
    assert c.post(f"/admin/shops/{sid}/status", headers=adm, json={"status": "blocked", "reason": "fraud"}).status_code == 200
    assert login(c, body).json()["detail"]["code"] == "blocked"
    # even after the account is removed the person stays blocked
    c.post(f"/admin/shops/{sid}/delete", headers=adm, json={"days": 1})
    r, _ = signup(c, contact=body["contact"])
    assert r.status_code == 403
    r, _ = signup(c, email=body["email"])
    assert r.status_code == 403
    other, _ = signup(c)                      # an unrelated person is fine
    assert other.status_code == 200
    ids = c.get("/admin/blocked", headers=adm).json()
    assert ids and c.delete(f"/admin/blocked/{ids[0]['id']}", headers=adm).status_code == 200


def test_admin_cannot_set_pending_or_unknown_status(c, adm):
    sid, body, h = active_shop(c, adm)
    for st in ("pending", "deleting", "nonsense"):
        assert c.post(f"/admin/shops/{sid}/status", headers=adm, json={"status": st}).status_code == 400


# ---- delete ----------------------------------------------------------------------------------------------------------
def test_delete_gives_the_owner_time_to_download_then_removes_everything(c, adm):
    sid, body, h = active_shop(c, adm)
    c.post("/tools/run", headers=h, json={"tool": "log_expense", "args": {"category": "tea", "amount": 100}})
    assert c.post(f"/admin/shops/{sid}/delete", headers=adm, json={"days": 7}).status_code == 200
    me = c.get("/me", headers=h).json()
    assert me["status"] == "deleting" and me["delete_at"]
    assert c.get("/dashboard", headers=h).status_code == 403            # locked: only the download is possible
    assert c.get("/me/export", headers=h).headers["content-type"] == "application/zip"
    assert c.post(f"/admin/shops/{sid}/delete/confirm", headers=adm).status_code == 200  # downloaded, so the admin may finish it now
    assert c.get("/me", headers=h).status_code in (401, 403)
    assert login(c, body).status_code == 401
    assert all(s["id"] != sid for s in c.get("/admin/shops", headers=adm).json())
    r, _ = signup(c, contact=body["contact"], email=body["email"])      # deleted (not blocked): may sign up again
    assert r.status_code == 200


def test_admin_cannot_delete_before_the_owner_downloads(c, adm):
    sid, body, h = active_shop(c, adm)
    c.post(f"/admin/shops/{sid}/delete", headers=adm, json={"days": 7})
    r = c.post(f"/admin/shops/{sid}/delete/confirm", headers=adm)
    assert r.status_code == 400
    assert c.post(f"/admin/shops/{sid}/delete/cancel", headers=adm).status_code == 200
    assert c.get("/dashboard", headers=h).status_code == 200


def test_pdf_download_also_counts_and_waiting_time_deletes_automatically(c, adm):
    from app import account
    from app.db import connect
    sid, body, h = active_shop(c, adm)
    c.post(f"/admin/shops/{sid}/delete", headers=adm, json={"days": 1})
    r = c.get("/me/export.pdf", headers=h)
    assert r.status_code == 200 and r.content.startswith(b"%PDF")
    assert c.post(f"/admin/shops/{sid}/delete/confirm", headers=adm).status_code == 200
    sid2, body2, h2 = active_shop(c, adm)
    c.post(f"/admin/shops/{sid2}/delete", headers=adm, json={"days": 1})
    conn = connect()
    conn.execute("UPDATE shops SET delete_at = '2000-01-01T00:00:00' WHERE id = ?", (sid2,)); conn.commit()
    assert account.housekeeping(conn)["accounts_removed"] == 1
    conn.close()
    assert login(c, body2).status_code == 401


# ---- plan and details ------------------------------------------------------------------------------------------------
def test_admin_changes_plan_and_details(c, adm):
    sid, body, h = active_shop(c, adm)
    assert c.post(f"/admin/shops/{sid}/plan", headers=adm, json={"plan": "pro"}).status_code == 200
    assert c.get("/me", headers=h).json()["plan"] == "pro" and c.get("/me", headers=h).json()["voice_limit"] == 2000
    assert c.post(f"/admin/shops/{sid}/plan", headers=adm, json={"plan": "gold"}).status_code == 400
    r = c.patch(f"/admin/shops/{sid}", headers=adm, json={"name": "New Name Store", "city": "Karachi", "owner": "New Owner"})
    assert r.status_code == 200 and set(r.json()["changed"]) == {"name", "city", "owner"}
    row = next(s for s in c.get("/admin/shops", headers=adm).json() if s["id"] == sid)
    assert row["name"] == "New Name Store" and row["city"] == "Karachi" and row["plan"] == "pro"
    assert c.post(f"/admin/shops/{sid}/reset-password", headers=adm, json={"password": "brand-new-1"}).status_code == 200
    assert c.get("/me", headers=h).status_code == 401                  # old login ended
    assert login(c, body, "brand-new-1").status_code == 200


def test_admin_edit_rejects_a_phone_or_email_used_by_someone_else(c, adm):
    a, ba, _ = active_shop(c, adm)
    b, bb, _ = active_shop(c, adm)
    assert c.patch(f"/admin/shops/{b}", headers=adm, json={"contact": ba["contact"]}).status_code == 400
    assert c.patch(f"/admin/shops/{b}", headers=adm, json={"email": ba["email"]}).status_code == 400
    assert c.patch(f"/admin/shops/{b}", headers=adm, json={"email": "not-an-email"}).status_code == 400


# ---- privacy and insights --------------------------------------------------------------------------------------------
def test_admin_sees_accounts_not_business_data(c, adm):
    sid, body, h = active_shop(c, adm)
    c.post("/tools/run", headers=h, json={"tool": "log_expense", "args": {"category": "secret-rent", "amount": 777}})
    dump = " ".join(c.get(p, headers=adm).text for p in ("/admin/shops", "/admin/overview", "/admin/insights", "/admin/audit", f"/admin/shops/{sid}/logins"))
    assert "secret-rent" not in dump and "777" not in dump
    rows = c.get("/admin/shops", headers=adm).json()
    forbidden = {"password_hash", "sales", "customers", "revenue", "expenses"}
    assert not forbidden & set(rows[0].keys())
    assert "revenue_30d" not in c.get("/admin/overview", headers=adm).json()


def test_insights_report_and_audit_log(c, adm):
    sid, body, h = active_shop(c, adm)
    d = c.get("/admin/insights", headers=adm).json()
    assert len(d["series"]) == 30 and d["status"]["active"] >= 1 and sum(x["signups"] for x in d["series"]) >= 1
    pdf = c.get("/admin/report.pdf", headers=adm)
    assert pdf.status_code == 200 and pdf.content.startswith(b"%PDF")
    log = c.get("/admin/audit", headers=adm).json()
    assert any(x["action"] == "approve" and x["target_id"] == sid for x in log)


def test_shops_filter_and_search(c, adm):
    sid, body, h = active_shop(c, adm)
    assert any(s["id"] == sid for s in c.get("/admin/shops?status=active", headers=adm).json())
    assert not any(s["id"] == sid for s in c.get("/admin/shops?status=pending", headers=adm).json())
    assert any(s["id"] == sid for s in c.get("/admin/shops?q=" + body["shop_name"][:9], headers=adm).json())
    assert c.get("/admin/shops?status=nope", headers=adm).status_code == 422
    assert any(s["id"] == sid for s in c.get("/admin/shops?status=&q=", headers=adm).json())  # the website sends an empty filter for "All"


# ---- supplier bills and entry edits (shop side) ----------------------------------------------------------------------
def test_supplier_bill_with_goods_payment_edit_and_delete(c, adm):
    sid, body, h = active_shop(c, adm)
    r = c.post("/suppliers/entry", headers=h, json={"supplier": "Ali Traders", "kind": "bill", "paid_now": 1000, "method": "cash",
                                                     "lines": [{"item": "Chawal", "qty": 10, "unit": "kg", "rate": 300}, {"item": "Cheeni", "qty": 2.5, "rate": 160}]})
    assert r.status_code == 200 and r.json()["amount"] == 3400
    bal = c.get("/suppliers", headers=h).json()[0]
    assert bal["billed"] == 3400 and bal["paid"] == 1000 and bal["owed"] == 2400
    hist = c.get("/suppliers/Ali%20Traders/history", headers=h).json()
    bill = next(x for x in hist if x["kind"] == "bill")
    assert [ln["item"] for ln in bill["lines"]] == ["Chawal", "Cheeni"]
    assert c.patch(f"/suppliers/entry/{bill['id']}", headers=h, json={"lines": [{"item": "Chawal", "qty": 10, "rate": 310}]}).json()["amount"] == 3100
    assert c.get("/suppliers", headers=h).json()[0]["owed"] == 2100
    assert c.patch("/suppliers/Ali%20Traders", headers=h, json={"new_name": "Ali Brothers"}).status_code == 200
    assert c.get("/suppliers", headers=h).json()[0]["supplier"] == "Ali Brothers"
    assert c.delete(f"/suppliers/entry/{bill['id']}", headers=h).status_code == 200
    assert c.get("/suppliers", headers=h).json()[0]["owed"] == -1000
    # validation
    assert c.post("/suppliers/entry", headers=h, json={"supplier": "X", "kind": "bill", "amount": 100, "paid_now": 500}).status_code == 400
    assert c.post("/suppliers/entry", headers=h, json={"supplier": "X", "kind": "bill", "lines": [{"item": "", "qty": 1, "rate": 5}]}).status_code == 400
    assert c.post("/suppliers/entry", headers=h, json={"supplier": "X", "kind": "payment", "amount": 0}).status_code == 400


def test_one_shop_cannot_edit_another_shops_entries(c, adm):
    a, ba, ha = active_shop(c, adm)
    b, bb, hb = active_shop(c, adm)
    r = c.post("/suppliers/entry", headers=ha, json={"supplier": "S", "kind": "bill", "amount": 500})
    eid = r.json()["id"]
    assert c.patch(f"/suppliers/entry/{eid}", headers=hb, json={"amount": 1}).status_code == 400
    assert c.delete(f"/suppliers/entry/{eid}", headers=hb).status_code == 400
    assert c.get("/suppliers", headers=ha).json()[0]["billed"] == 500


def test_expense_edit_and_delete(c, adm):
    sid, body, h = active_shop(c, adm)
    c.post("/tools/run", headers=h, json={"tool": "log_expense", "args": {"category": "tea", "amount": 100}})
    e = c.get("/expenses", headers=h).json()[0]
    assert c.patch(f"/expenses/{e['id']}", headers=h, json={"amount": 250, "note": "fixed", "category": "wages"}).status_code == 200
    e2 = c.get("/expenses", headers=h).json()[0]
    assert (e2["amount"], e2["note"], e2["category"]) == (250, "fixed", "wages")
    assert c.patch(f"/expenses/{e['id']}", headers=h, json={"amount": 0}).status_code == 422
    assert c.delete(f"/expenses/{e['id']}", headers=h).status_code == 200
    assert c.get("/expenses", headers=h).json() == [] and c.delete(f"/expenses/{e['id']}", headers=h).status_code == 400


def test_galla_edit_opening_and_reopen_closed_day(c, adm):
    sid, body, h = active_shop(c, adm)
    c.post("/capital", headers=h, json={"amount": 5000})
    c.post("/galla/open", headers=h, json={})
    assert c.get("/galla/today", headers=h).json()["opening_cash"] == 5000
    r = c.patch("/galla/today", headers=h, json={"opening_cash": 6000}).json()
    assert r["opening_cash"] == 6000 and r["expected_cash"] == 6000
    c.post("/galla/close", headers=h, json={"counted_cash": 5900})
    assert c.patch("/galla/today", headers=h, json={"counted_cash": 6000}).json()["difference"] == 0
    r = c.patch("/galla/today", headers=h, json={"reopen": True}).json()
    assert r["closed"] is False and r["counted_cash"] is None


def test_language_header_translates_new_messages(c, adm):
    r = c.post("/suppliers/entry", headers={**active_shop(c, adm)[2], "X-Lang": "ur"}, json={"supplier": "X", "kind": "payment", "amount": 0})
    assert r.status_code == 400 and any("\u0600" <= ch <= "\u06ff" for ch in r.json()["detail"])
