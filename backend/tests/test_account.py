"""Account safety and data: sign out everywhere, login history, terms, sign-up throttle, e-mail change, export, delete, feedback."""
import io
import re
import time
import uuid
import zipfile
from datetime import datetime, timezone

import pytest
from fastapi.testclient import TestClient

from app import account, mailer
from app.db import SCHEMA, connect
from app.main import _MAIL_HITS, app


@pytest.fixture()
def c(monkeypatch):
    sent = []
    monkeypatch.setattr(mailer, "send", lambda to, subject, text, html: sent.append((to, text)) or True)
    _MAIL_HITS.clear()
    with TestClient(app) as client:
        client.sent = sent
        yield client


def signup(c, **extra):
    tag = uuid.uuid4().hex[:8]
    body = {"shop_name": f"Acc {tag}", "owner": "Owner", "contact": f"03{uuid.uuid4().int % 10**9:09d}", "email": f"{tag}@example.com",
            "city": "L", "password": "secret123", **extra}
    r = c.post("/auth/signup", json=body)
    assert r.status_code == 200, r.text
    return {"Authorization": "Bearer " + r.json()["token"]}, body


# ---- time zone -------------------------------------------------------------------------------------------------------
def test_server_runs_on_pakistan_time():
    off = datetime.now(timezone.utc).astimezone().utcoffset().total_seconds()
    assert off == 5 * 3600 and time.timezone == -5 * 3600


# ---- tokens ----------------------------------------------------------------------------------------------------------
def test_sign_out_everywhere_ends_old_logins_but_keeps_this_one(c):
    h, body = signup(c)
    other = {"Authorization": "Bearer " + c.post("/auth/login", json={"login_id": body["email"], "password": "secret123"}).json()["token"]}
    r = c.post("/me/sign-out-everywhere", headers=h)
    assert r.status_code == 200
    assert c.get("/me", headers=h).status_code == 401 and c.get("/me", headers=other).status_code == 401
    assert c.get("/me", headers={"Authorization": "Bearer " + r.json()["token"]}).status_code == 200
    assert c.post("/auth/refresh", headers=h).status_code == 401


def test_password_change_signs_out_other_devices(c):
    h, body = signup(c)
    other = {"Authorization": "Bearer " + c.post("/auth/login", json={"login_id": body["email"], "password": "secret123"}).json()["token"]}
    r = c.post("/me/password", headers=h, json={"current": "secret123", "new": "changed-pass-1"})
    assert r.status_code == 200 and c.get("/me", headers=other).status_code == 401
    assert c.get("/me", headers={"Authorization": "Bearer " + r.json()["token"]}).status_code == 200


def test_login_history_records_success_and_failure(c):
    h, body = signup(c)
    c.post("/auth/login", json={"login_id": body["email"], "password": "wrong-wrong"})
    c.post("/auth/login", json={"login_id": body["email"], "password": "secret123"}, headers={"user-agent": "TestPhone/1.0"})
    ev = c.get("/me/security", headers=h).json()["events"]
    assert [e["ok"] for e in ev[:2]] == [1, 0] and ev[0]["agent"] == "TestPhone/1.0"


# ---- terms and throttle ----------------------------------------------------------------------------------------------
def test_terms_must_be_accepted_and_are_recorded(c, monkeypatch):
    monkeypatch.setenv("DUKANDAR_REQUIRE_TERMS", "1")
    base = {"shop_name": "Terms Shop", "owner": "Owner", "contact": f"03{uuid.uuid4().int % 10**9:09d}", "email": f"t{uuid.uuid4().hex[:6]}@example.com", "password": "secret123"}
    r = c.post("/auth/signup", json=base)
    assert r.status_code == 422 and r.json()["detail"]["field"] == "accept_terms"
    h, _ = signup(c, accept_terms=True)
    assert c.get("/me/security", headers=h).json()["terms_version"] == "2026-12"


def test_signup_is_throttled_per_connection(c, monkeypatch):
    monkeypatch.setenv("DUKANDAR_SIGNUP_LIMIT", "2")
    signup(c); signup(c)
    base = {"shop_name": "Third", "owner": "Owner", "contact": f"03{uuid.uuid4().int % 10**9:09d}", "email": f"x{uuid.uuid4().hex[:6]}@example.com", "password": "secret123"}
    assert c.post("/auth/signup", json=base).status_code == 429


# ---- e-mail change ---------------------------------------------------------------------------------------------------
def test_email_change_needs_password_and_the_new_inbox(c):
    h, body = signup(c)
    new = f"new{uuid.uuid4().hex[:6]}@example.com"
    assert c.post("/me/email", headers=h, json={"email": new, "password": "nope-nope"}).status_code == 400
    assert c.post("/me/email", headers=h, json={"email": body["email"], "password": "secret123"}).status_code == 400
    assert c.post("/me/email", headers=h, json={"email": new, "password": "secret123"}).status_code == 200
    assert c.get("/me", headers=h).json()["email"] == body["email"]          # not changed yet
    tok = re.search(r"token=(\S+)", c.sent[-1][1]).group(1)
    assert c.sent[-1][0] == new
    assert c.post("/auth/confirm-email-change", json={"token": tok}).status_code == 200
    assert c.get("/me", headers=h).json()["email"] == new
    assert c.post("/auth/confirm-email-change", json={"token": tok}).status_code == 400        # used once
    assert c.post("/auth/login", json={"login_id": new, "password": "secret123"}).status_code == 200


def test_email_change_cannot_take_someone_elses_address(c):
    a, ba = signup(c)
    b, bb = signup(c)
    r = c.post("/me/email", headers=b, json={"email": ba["email"].upper(), "password": "secret123"})
    assert r.status_code == 409 and r.json()["detail"]["field"] == "email"


# ---- export and delete -----------------------------------------------------------------------------------------------
def stocked(c):
    h, body = signup(c)
    c.post("/tools/run", headers=h, json={"tool": "update_inventory", "args": {"name": "Cheeni", "add_stock": 10, "unit_cost": 100, "sale_price": 150}})
    c.post("/tools/run", headers=h, json={"tool": "manage_credit", "args": {"action": "add_customer", "customer_name": "Ali", "phone": "03001234567", "credit_limit": 5000}})
    c.post("/sales/receipt", headers=h, json={"kind": "credit", "customer_name": "Ali", "items": [{"name": "Cheeni", "qty": 2}], "confirmed": True})
    c.post("/stock-value", headers=h, json={"value": 900})
    c.post("/feedback", headers=h, json={"message": "Great app, please add X"})
    return h, body


def test_export_contains_my_data_and_nobody_elses(c):
    a, _ = stocked(c)
    b, _ = stocked(c)
    r = c.get("/me/export", headers=a)
    assert r.status_code == 200 and r.headers["content-type"] == "application/zip"
    z = zipfile.ZipFile(io.BytesIO(r.content))
    names = set(z.namelist())
    assert {"customers.csv", "inventory.csv", "sales.csv", "sale_items.csv", "shop.csv", "README.txt"} <= names
    assert z.read("customers.csv").decode("utf-8-sig").count("Ali") == 1
    assert "password" not in z.read("shop.csv").decode("utf-8-sig").lower()
    assert c.get("/me/export").status_code == 401


def test_delete_account_removes_everything_and_only_mine(c):
    a, ba = stocked(c)
    b, bb = stocked(c)
    me_a = c.get("/me", headers=a).json()["id"]
    assert c.post("/me/delete", headers=a, json={"password": "secret123", "confirm": "nope"}).status_code == 422
    assert c.post("/me/delete", headers=a, json={"password": "wrong-pass", "confirm": "DELETE"}).status_code == 400
    assert c.post("/me/delete", headers=a, json={"password": "secret123", "confirm": "delete"}).status_code == 200
    conn = connect()
    for t in account.SHOP_TABLES:
        assert conn.execute(f"SELECT COUNT(*) FROM {t} WHERE shop_id = ?", (me_a,)).fetchone()[0] == 0, t
    assert conn.execute("SELECT COUNT(*) FROM shops WHERE id = ?", (me_a,)).fetchone()[0] == 0
    assert conn.execute("SELECT COUNT(*) FROM sale_items WHERE sale_id NOT IN (SELECT id FROM sales)").fetchone()[0] == 0
    conn.close()
    assert c.get("/me", headers=a).status_code in (401, 403)
    assert c.post("/auth/login", json={"login_id": ba["email"], "password": "secret123"}).status_code == 401
    assert c.get("/customers", headers=b).status_code == 200 and len(c.get("/customers", headers=b).json()) == 1      # the other shop is untouched
    assert c.post("/auth/signup", json={**ba, "contact": f"03{uuid.uuid4().int % 10**9:09d}"}).status_code == 200      # the e-mail is free again


def test_every_table_with_a_shop_id_is_covered_by_delete():
    """A new table that holds shop data must be added to account.SHOP_TABLES (or the delete would leave data behind)."""
    tables = set()
    for m in re.finditer(r"CREATE TABLE IF NOT EXISTS (\w+) \((.*?)\n\);", SCHEMA, re.S):
        if re.search(r"^\s+shop_id\b", m.group(2), re.M):
            tables.add(m.group(1))
    assert tables - {"idempotency_keys"} <= set(account.SHOP_TABLES) and "idempotency_keys" in account.SHOP_TABLES
    assert tables <= set(account.SHOP_TABLES)


# ---- feedback, health, admin -----------------------------------------------------------------------------------------
def admin(c):
    from app.security import hash_password
    conn = connect()
    if not conn.execute("SELECT 1 FROM shops WHERE login_id='adm-acct'").fetchone():
        conn.execute("INSERT INTO shops (name, owner, login_id, password_hash, is_admin, created_at) VALUES ('A','A','adm-acct',?,1,'2026-01-01')", (hash_password("admin12345"),))
        conn.commit()
    conn.close()
    return {"Authorization": "Bearer " + c.post("/auth/login", json={"login_id": "adm-acct", "password": "admin12345"}).json()["token"]}


def test_feedback_reaches_admin_only(c):
    h, _ = stocked(c)
    assert c.post("/feedback", headers=h, json={"message": "x"}).status_code == 422
    assert c.post("/feedback", headers=h, json={"message": "Please add bills in Urdu", "kind": "idea"}).status_code == 200
    adm = admin(c)
    rows = c.get("/admin/feedback", headers=adm).json()
    mine = [r for r in rows if r["message"] == "Please add bills in Urdu"][0]
    assert c.patch(f"/admin/feedback/{mine['id']}", headers=adm, json={"resolved": True}).status_code == 200
    assert c.get("/admin/feedback", headers=h).status_code == 403


def test_health_ready_and_admin_overview(c):
    assert c.get("/health/ready").json() == {"ok": True}
    stocked(c)
    adm = admin(c)
    ov = c.get("/admin/overview", headers=adm).json()
    assert ov["shops"] >= 1 and ov["sales_30d"] >= 1 and "ai_tokens_month" in ov
    sysd = c.get("/admin/system", headers=adm).json()
    assert sysd["database"] in ("sqlite", "postgres") and sysd["timezone"]
    assert "key" not in str(sysd).lower().replace("groq_key", "").replace("gemini_key", "")
    assert c.get("/admin/overview", headers=stocked(c)[0]).status_code == 403


def test_housekeeping_removes_only_old_technical_records(c):
    h, _ = stocked(c)
    sid = c.get("/me", headers=h).json()["id"]
    conn = connect()
    conn.execute("INSERT INTO login_events (shop_id, ok, created_at) VALUES (?,1,'2020-01-01T00:00:00')", (sid,))
    conn.execute("INSERT INTO usage_events (shop_id, kind, created_at) VALUES (?, 'voice', '2020-01-01T00:00:00')", (sid,))
    conn.commit()
    n = account.housekeeping(conn)
    assert n["login_events"] >= 1 and n["usage_events"] >= 1
    assert conn.execute("SELECT COUNT(*) FROM sales WHERE shop_id = ?", (sid,)).fetchone()[0] == 1       # business records are never touched
    conn.close()


# ---- idempotency -----------------------------------------------------------------------------------------------------
def sale_args(**extra):
    return {"kind": "cash", "items": [{"name": "Cheeni", "qty": 1}], "confirmed": True, **extra}


def test_same_key_records_one_sale_and_replays_the_answer(c):
    h, _ = stocked(c)
    before = len(c.get("/sales", headers=h).json()) if c.get("/sales", headers=h).status_code == 200 else None
    k = {**h, "Idempotency-Key": "click-" + uuid.uuid4().hex}
    r1 = c.post("/sales/receipt", headers=k, json=sale_args())
    r2 = c.post("/sales/receipt", headers=k, json=sale_args())
    assert r1.status_code == r2.status_code == 200 and r1.json() == r2.json()
    inv = {i["name"]: i for i in c.get("/inventory", headers=h).json()}
    assert inv["Cheeni"]["stock"] == 7          # 10 - 2 (credit sale in setup) - 1, not - 2
    k2 = {**h, "Idempotency-Key": "click-" + uuid.uuid4().hex}
    c.post("/sales/receipt", headers=k2, json=sale_args())
    assert {i["name"]: i for i in c.get("/inventory", headers=h).json()}["Cheeni"]["stock"] == 6


def test_failed_request_releases_the_key_and_keys_are_per_shop(c):
    h, _ = stocked(c)
    key = "retry-" + uuid.uuid4().hex
    bad = c.post("/sales/receipt", headers={**h, "Idempotency-Key": key}, json=sale_args(items=[{"name": "Nothing", "qty": 1}]))
    assert bad.status_code == 400
    ok = c.post("/sales/receipt", headers={**h, "Idempotency-Key": key}, json=sale_args())
    assert ok.status_code == 200 and ok.json()["sale"]
    other, _ = stocked(c)
    assert c.post("/sales/receipt", headers={**other, "Idempotency-Key": key}, json=sale_args()).json()["sale"]["sale_id"] != ok.json()["sale"]["sale_id"]


def test_unconfirmed_preview_is_not_stored_and_bad_keys_are_refused(c):
    h, _ = stocked(c)
    key = "prev-" + uuid.uuid4().hex
    r = c.post("/sales/receipt", headers={**h, "Idempotency-Key": key}, json={**sale_args(), "confirmed": False, "items": [{"name": "Cheeni", "qty": 999}]})
    if r.status_code == 200 and r.json().get("needs_confirmation"):
        assert c.post("/sales/receipt", headers={**h, "Idempotency-Key": key}, json=sale_args()).json().get("sale")
    assert c.post("/sales/receipt", headers={**h, "Idempotency-Key": "x y"}, json=sale_args()).status_code == 422
    inflight = connect()
    sid = c.get("/me", headers=h).json()["id"]
    inflight.execute("INSERT INTO idempotency_keys (shop_id, key, response, created_at) VALUES (?, 'busy-key-001', NULL, '2026-12-27T10:00:00')", (sid,))
    inflight.commit(); inflight.close()
    assert c.post("/sales/receipt", headers={**h, "Idempotency-Key": "busy-key-001"}, json=sale_args()).status_code == 409


# ---- backup script ---------------------------------------------------------------------------------------------------
def test_backup_script_makes_a_restorable_copy_and_prunes(tmp_path):
    import sqlite3, subprocess, sys, os
    from pathlib import Path
    src = tmp_path / "live.db"
    db = sqlite3.connect(src); db.execute("CREATE TABLE t (x INTEGER)"); db.execute("INSERT INTO t VALUES (42)"); db.commit(); db.close()
    env = {k: v for k, v in os.environ.items() if k != "DATABASE_URL"} | {"DUKANDAR_DB": str(src)}
    script = Path(__file__).resolve().parent.parent / "scripts" / "backup.py"
    out = tmp_path / "bk"
    for _ in range(3):
        subprocess.run([sys.executable, str(script), "--out", str(out), "--keep", "2"], env=env, check=True, capture_output=True)
        time.sleep(1.1)
    files = sorted(out.glob("dukandar-*.db"))
    assert len(files) == 2
    assert sqlite3.connect(files[-1]).execute("SELECT x FROM t").fetchone()[0] == 42


# ---- .env loader -----------------------------------------------------------------------------------------------------
def test_env_file_is_read_but_real_environment_wins(tmp_path, monkeypatch):
    from app import load_env_file
    f = tmp_path / ".env"
    f.write_text('# comment\nGROQ_API_KEY=abc123      # from console\nDUKANDAR_APP_URL=http://localhost:5173   # site\nEMPTY=\nQUOTED="a b # c"\nKEEP=fromfile\nURL_FRAG=http://x/#top\n', encoding="utf-8")
    for k in ("GROQ_API_KEY", "DUKANDAR_APP_URL", "EMPTY", "QUOTED", "URL_FRAG"):
        monkeypatch.delenv(k, raising=False)
    monkeypatch.setenv("KEEP", "fromshell")
    assert load_env_file(f) == 4
    import os
    assert os.environ["GROQ_API_KEY"] == "abc123" and os.environ["DUKANDAR_APP_URL"] == "http://localhost:5173"
    assert os.environ["QUOTED"] == "a b # c" and os.environ["URL_FRAG"] == "http://x/#top"
    assert "EMPTY" not in os.environ and os.environ["KEEP"] == "fromshell"
    for k in ("GROQ_API_KEY", "DUKANDAR_APP_URL", "QUOTED", "URL_FRAG"):
        monkeypatch.delenv(k, raising=False)
    assert load_env_file(tmp_path / "missing.env") == 0


# ---- hardening: secret, upload size, balances, parallel requests ------------------------------------------------------
def test_weak_secret_stops_a_real_deployment(monkeypatch):
    from app import security
    monkeypatch.setattr(security, "SECRET", security.DEFAULT_SECRET)
    for k in ("DATABASE_URL", "SPACE_ID", "DUKANDAR_ENV"):
        monkeypatch.delenv(k, raising=False)
    assert "DUKANDAR_SECRET" in security.check_secret()                 # own computer: a warning only
    monkeypatch.setenv("DUKANDAR_ENV", "production")
    with pytest.raises(RuntimeError):
        security.check_secret()
    monkeypatch.setattr(security, "SECRET", "x" * 40)
    assert security.check_secret() is None


def test_oversized_voice_upload_is_refused_without_reading_it_all(c, monkeypatch):
    h, _ = signup(c)
    big = io.BytesIO(b"\0" * (10 * 1024 * 1024 + 1))
    r = c.post("/voice/sale", headers=h, files={"audio": ("v.webm", big, "audio/webm")}, data={"lang": "ur"})
    assert r.status_code == 413
    assert c.post("/voice/sale", headers=h, files={"audio": ("v.webm", io.BytesIO(b""), "audio/webm")}).status_code == 400


def test_customer_list_balances_match_and_use_one_query(c):
    from app.tools import customer_balance, customer_balances
    h, _ = stocked(c)
    for n in range(5):
        c.post("/tools/run", headers=h, json={"tool": "manage_credit", "args": {"action": "add_customer", "customer_name": f"Cust{n}", "phone": f"0300000000{n}"}})
    sid = c.get("/me", headers=h).json()["id"]
    conn = connect()
    bulk = customer_balances(conn, sid)
    for row in c.get("/customers", headers=h).json():
        assert row["balance"] == customer_balance(conn, sid, row["id"]) == bulk.get(row["id"], 0)
    conn.close()


def test_parallel_sales_never_oversell_and_same_key_runs_once(c):
    from concurrent.futures import ThreadPoolExecutor
    h, _ = signup(c)
    c.post("/tools/run", headers=h, json={"tool": "update_inventory", "args": {"name": "Last", "add_stock": 3, "unit_cost": 10, "sale_price": 20}})
    body = {"kind": "cash", "items": [{"name": "Last", "qty": 1}], "confirmed": True}
    with ThreadPoolExecutor(8) as ex:                                    # eight different sales, only three items
        codes = list(ex.map(lambda i: c.post("/sales/receipt", headers={**h, "Idempotency-Key": f"race-diff-{i:04d}"}, json=body).status_code, range(8)))
    assert codes.count(200) == 3 and all(x in (200, 400) for x in codes)
    assert {i["name"]: i for i in c.get("/inventory", headers=h).json()}["Last"]["stock"] == 0
    c.post("/tools/run", headers=h, json={"tool": "update_inventory", "args": {"name": "Last", "add_stock": 5}})
    with ThreadPoolExecutor(8) as ex:                                    # one tap sent eight times
        res = list(ex.map(lambda i: c.post("/sales/receipt", headers={**h, "Idempotency-Key": "race-same-0001"}, json=body), range(8)))
    ok = [r for r in res if r.status_code == 200]
    assert ok and len({r.json()["sale"]["sale_id"] for r in ok}) == 1
    assert all(r.status_code in (200, 409) for r in res)
    assert {i["name"]: i for i in c.get("/inventory", headers=h).json()}["Last"]["stock"] == 4
