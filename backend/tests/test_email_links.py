"""E-mail confirmation and password reset: links work once, expire, cannot be forged, and do not reveal who has an account."""
import time
import uuid

import jwt
import pytest
from fastapi.testclient import TestClient

from app import mailer
from app.main import _MAIL_HITS, app
from app.security import SECRET, make_mail_token


@pytest.fixture()
def c(monkeypatch):
    monkeypatch.setenv("DUKANDAR_REQUIRE_VERIFY", "1")
    monkeypatch.setenv("DUKANDAR_APP_URL", "https://app.example")
    sent = []
    monkeypatch.setattr(mailer, "send", lambda to, subject, text, html: sent.append((to, subject, text)) or True)
    _MAIL_HITS.clear()
    with TestClient(app) as client:
        client.sent = sent
        yield client


def signup(c, tag=None):
    tag = tag or uuid.uuid4().hex[:8]
    r = c.post("/auth/signup", json={"shop_name": f"Shop {tag}", "owner": "Owner", "contact": f"03{uuid.uuid4().int % 10**9:09d}",
                                    "email": f"{tag}@example.com", "city": "Lahore", "password": "secret123"})
    assert r.status_code == 200, r.text
    return {"Authorization": "Bearer " + r.json()["token"]}, f"{tag}@example.com"


def link_token(c):
    text = c.sent[-1][2]
    return text.split("token=")[1].split()[0]


def test_unverified_account_is_blocked_until_link_is_used(c):
    h, mail = signup(c)
    assert c.get("/me", headers=h).json()["email_verified"] is False
    r = c.get("/customers", headers=h)
    assert r.status_code == 403 and r.json()["detail"]["code"] == "email_unverified"
    assert c.sent[-1][0] == mail and "https://app.example/verify-email?token=" in c.sent[-1][2]
    assert c.post("/auth/verify-email", json={"token": link_token(c)}).status_code == 200
    assert c.get("/me", headers=h).json()["email_verified"] is True
    assert c.get("/customers", headers=h).status_code == 200


def test_bad_verification_links_are_refused(c):
    h, _ = signup(c)
    assert c.post("/auth/verify-email", json={"token": "garbage"}).status_code == 400
    me = c.get("/me", headers=h).json()
    expired = jwt.encode({"sub": str(me["id"]), "pur": "verify", "b": "x", "exp": int(time.time()) - 5}, SECRET, algorithm="HS256")
    assert c.post("/auth/verify-email", json={"token": expired}).status_code == 400
    reset_kind = make_mail_token("reset", me["id"], "whatever", 600)       # a reset link must not confirm an e-mail
    assert c.post("/auth/verify-email", json={"token": reset_kind}).status_code == 400
    wrong_mail = make_mail_token("verify", me["id"], "someone-else@example.com", 600)
    assert c.post("/auth/verify-email", json={"token": wrong_mail}).status_code == 400
    assert c.get("/me", headers=h).json()["email_verified"] is False


def test_resend_has_a_cooldown(c):
    h, _ = signup(c)
    n = len(c.sent)
    assert c.post("/auth/resend-verification", headers=h).status_code == 200
    assert c.post("/auth/resend-verification", headers=h).status_code == 429
    assert len(c.sent) == n + 1


def test_forgot_password_flow_and_single_use(c):
    h, mail = signup(c)
    c.sent.clear()
    assert c.post("/auth/forgot-password", json={"identifier": mail.upper()}).json() == {"ok": True}
    assert len(c.sent) == 1 and "/reset-password?token=" in c.sent[0][2]
    tok = link_token(c)
    assert c.post("/auth/reset-password", json={"token": tok, "password": "short"}).status_code == 422
    assert c.post("/auth/reset-password", json={"token": tok, "password": "brand-new-pass"}).status_code == 200
    assert c.post("/auth/login", json={"login_id": mail, "password": "secret123"}).status_code == 401
    new = c.post("/auth/login", json={"login_id": mail, "password": "brand-new-pass"})
    assert new.status_code == 200
    assert c.get("/me", headers=h).status_code == 401                       # the old login stopped working with the old password
    assert c.get("/me", headers={"Authorization": "Bearer " + new.json()["token"]}).json()["email_verified"] is True   # the inbox was proven
    assert c.post("/auth/reset-password", json={"token": tok, "password": "another-pass1"}).status_code == 400   # used once


def test_forgot_password_does_not_reveal_accounts(c):
    _, mail = signup(c)
    c.sent.clear()
    known = c.post("/auth/forgot-password", json={"identifier": mail})
    unknown = c.post("/auth/forgot-password", json={"identifier": "nobody-here@example.com"})
    assert known.status_code == unknown.status_code == 200 and known.json() == unknown.json()
    assert len(c.sent) == 1


def test_forgot_password_is_rate_limited(c):
    _, mail = signup(c)
    c.sent.clear()
    for _ in range(5):
        c.post("/auth/forgot-password", json={"identifier": mail})
    assert len(c.sent) == 3                                                   # at most 3 e-mails per 15 minutes per account


def test_reset_link_stops_working_after_password_change(c):
    h, mail = signup(c)
    c.post("/auth/verify-email", json={"token": link_token(c)})
    c.sent.clear()
    c.post("/auth/forgot-password", json={"identifier": mail})
    tok = link_token(c)
    assert c.post("/me/password", headers=h, json={"current": "secret123", "new": "changed-after-1"}).status_code == 200
    assert c.post("/auth/reset-password", json={"token": tok, "password": "attacker-pass1"}).status_code == 400
    assert c.post("/auth/login", json={"login_id": mail, "password": "changed-after-1"}).status_code == 200


def test_admin_and_older_accounts_are_not_locked_out(c):
    from app.db import connect, init_db
    from app.security import hash_password
    conn = connect()
    init_db(conn)
    if not conn.execute("SELECT 1 FROM shops WHERE login_id = 'adm-e2e'").fetchone():
        conn.execute("INSERT INTO shops (name, owner, login_id, password_hash, is_admin, created_at, email_verified) VALUES ('A','A','adm-e2e',?,1,'2026-01-01',0)", (hash_password("admin12345"),))
        conn.commit()
    conn.close()
    tok = c.post("/auth/login", json={"login_id": "adm-e2e", "password": "admin12345"}).json()["token"]
    assert c.get("/customers", headers={"Authorization": "Bearer " + tok}).status_code == 200


def test_duplicate_email_still_blocked_while_unverified(c):
    _, mail = signup(c, "dupcheck")
    r = c.post("/auth/signup", json={"shop_name": "Copy", "owner": "Copy", "contact": "0345 9990001", "email": mail.upper(), "city": "L", "password": "secret123"})
    assert r.status_code == 409 and r.json()["detail"]["field"] == "email"


def test_mailer_without_provider_logs_and_does_not_crash(monkeypatch):
    monkeypatch.delenv("BREVO_API_KEY", raising=False)
    monkeypatch.delenv("SMTP_HOST", raising=False)
    assert mailer.send("a@b.com", "s", "t", "<p>t</p>") is False


def test_mailer_smtp_failure_never_raises(monkeypatch):
    monkeypatch.setenv("SMTP_HOST", "127.0.0.1")
    monkeypatch.setenv("SMTP_PORT", "1")
    monkeypatch.setenv("SMTP_USER", "u")
    monkeypatch.setenv("SMTP_PASSWORD", "p")
    assert mailer.send("a@b.com", "s", "t", "<p>t</p>") is False


def test_mailjet_request_shape(monkeypatch):
    import base64
    import json as _json
    from app import mailer
    for k in ("BREVO_API_KEY", "SMTP_HOST", "DUKANDAR_MAIL_OUTBOX"):
        monkeypatch.delenv(k, raising=False)
    monkeypatch.setenv("MAILJET_API_KEY", "pub")
    monkeypatch.setenv("MAILJET_SECRET_KEY", "sec")
    monkeypatch.setenv("MAIL_FROM", "me@example.com")
    seen = {}

    class R:
        def __enter__(self): return self
        def __exit__(self, *a): return False

    def fake(req, timeout=0):
        seen["url"], seen["auth"], seen["body"] = req.full_url, req.get_header("Authorization"), _json.loads(req.data)
        return R()
    monkeypatch.setattr(mailer.urllib.request, "urlopen", fake)
    assert mailer.configured()
    assert mailer.send("to@example.com", "Hi", "text", "<b>html</b>") is True
    assert seen["url"] == "https://api.mailjet.com/v3.1/send"
    assert base64.b64decode(seen["auth"].split()[1]) == b"pub:sec"
    assert seen["body"]["Messages"][0]["To"][0]["Email"] == "to@example.com"
