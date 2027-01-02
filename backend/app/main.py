"""FastAPI layer: thin routes over the tested core in tools.py / galla.py.
Run:  uvicorn app.main:app --reload     (needs: pip install -r requirements.txt)
NOTE: this file could not be executed in the build sandbox (FastAPI not installed there),
so run it locally and send back any error."""
import json as _json
import re
import os
from datetime import datetime
from typing import Annotated, Any, Literal, Optional

import jwt
from time import perf_counter

from fastapi import BackgroundTasks, Depends, FastAPI, File, Form, Header, HTTPException, Path, Query, Request, Response, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field

from . import account, admin, exports, mailer, galla, stockvalue, insights, recurring, reports, returns, stock, suppliers
from .agent import LAST_USAGE, SPEECH_LANGS, default_llm, groq_transcribe, interpret
from .db import IntegrityError, connect, init_db
from .identity import norm_email, norm_phone
from .messaging import send_whatsapp
from .security import (RESET_TTL, VERIFY_TTL, bind_matches, hash_password, make_mail_token, make_token, read_mail_token,
                       read_token, verify_password)
from .statements import build_receipt
from . import tools
from .tools import TOOLS, ToolError, customer_balance, customer_balances, dispatch, verify_sale

app = FastAPI(title="Smart Dukandar AI")
_origins = [o.strip() for o in os.environ.get("DUKANDAR_CORS", "http://localhost:5173").split(",") if o.strip()]
app.add_middleware(CORSMiddleware, allow_origins=_origins, allow_methods=["*"], allow_headers=["*"])

from . import messages
from .messages import install as install_messages
install_messages(app)          # server messages follow the language of the screen (X-Lang header)

try:   # request ids and redacted JSON logs live in logging_conf.py (written separately); optional here
    from .logging_conf import setup_logging
    setup_logging(app)
except ImportError:
    pass


RowId = Annotated[int, Path(ge=1, le=9_223_372_036_854_775_807)]   # a bigger number would overflow the database column


def get_conn():
    conn = connect()
    try:
        yield conn
    finally:
        conn.close()


# ---- security headers on every response. Embedding is limited to this site and Hugging Face (its Space page frames the app).
_CSP_FRAMES = "frame-ancestors 'self' https://huggingface.co https://*.hf.space"


@app.middleware("http")
async def _security_headers(request: Request, call_next):
    resp = await call_next(request)
    h = resp.headers
    h.setdefault("X-Content-Type-Options", "nosniff")
    h.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
    h.setdefault("Permissions-Policy", "microphone=(self), camera=(), geolocation=(), payment=()")
    h.setdefault("Content-Security-Policy", _CSP_FRAMES)
    if request.headers.get("x-forwarded-proto") == "https" or request.url.scheme == "https":
        h.setdefault("Strict-Transport-Security", "max-age=31536000; includeSubDomains")
    return resp


# ---- login brute-force guard (per process): 10 wrong passwords per number+address in 5 minutes locks that pair for 5 minutes;
# 60 wrong passwords from one address in 5 minutes locks the address. A correct login clears the pair.
_FAILS: dict = {}
_WINDOW, _MAX_PAIR, _MAX_IP = 300.0, 10, 60


def _client_ip(request: Request) -> str:
    fwd = request.headers.get("x-forwarded-for", "")
    return (fwd.split(",")[0].strip() or (request.client.host if request.client else "?"))[:64]


def _recent(key: str, now: float) -> list:
    hits = [x for x in _FAILS.get(key, []) if now - x < _WINDOW]
    if hits:
        _FAILS[key] = hits
    else:
        _FAILS.pop(key, None)
    return hits


def _check_login_allowed(ip: str, ident: str) -> None:
    now = _time.time()
    pair, per_ip = _recent(f"p|{ip}|{ident}", now), _recent(f"i|{ip}", now)
    if len(pair) >= _MAX_PAIR or len(per_ip) >= _MAX_IP:
        wait = int(_WINDOW - (now - (pair or per_ip)[0])) + 1
        raise HTTPException(429, f"Too many wrong attempts. Try again in {max(1, wait // 60 + (wait % 60 > 0))} minutes.", headers={"Retry-After": str(wait)})


def _note_login_failure(ip: str, ident: str) -> None:
    now = _time.time()
    for key in (f"p|{ip}|{ident}", f"i|{ip}"):
        _FAILS.setdefault(key, []).append(now)
    if len(_FAILS) > 20000:      # never let the table grow without limit
        for k in list(_FAILS)[:5000]:
            _FAILS.pop(k, None)


# ---- short-lived response cache for the expensive read endpoints (ML cards, dashboard).
# ML views are advisory and change slowly, so they may be up to a minute old. Money screens are never cached.
import asyncio
import time as _time
_LOCKS: dict = {}

_CACHE_TTL = float(os.environ.get("DUKANDAR_CACHE_TTL", "60"))
_CACHEABLE = ("/insights/", "/ml/")   # advisory ML views; /dashboard caches only its ML part
_VERSION: dict = {}
_CACHE: dict = {}


_GATE = None


@app.middleware("http")
async def _admission(request, call_next):
    """Admit at most (pool size - 4) requests at once; the rest wait here, cheaply, in the event loop. Without this, a burst
    could fill every worker thread with requests waiting for a database connection while the requests that hold
    connections wait for a free thread: a deadlock. Excess load now just queues, and nothing fails."""
    global _GATE
    if _GATE is None:
        from .db import pool_size
        _GATE = asyncio.Semaphore(max(4, pool_size() - 4))
    async with _GATE:
        return await call_next(request)


@app.middleware("http")
async def _read_cache(request, call_next):
    sid = None
    auth = request.headers.get("authorization", "")
    if auth.startswith("Bearer "):
        try:
            sid = read_token(auth[7:])["shop_id"]
        except Exception:
            sid = None
    path = request.url.path
    root = request.scope.get("root_path", "")
    if root and path.startswith(root):   # when mounted under /api by app.serve
        path = path[len(root):]
    if sid is not None and request.method == "GET" and _CACHE_TTL > 0 and path.startswith(_CACHEABLE):
        key = (sid, _VERSION.get(sid, 0), path, request.url.query)
        hit = _CACHE.get(key)
        if hit and _time.monotonic() - hit[0] < _CACHE_TTL:
            return Response(hit[1], media_type="application/json", headers={"x-cache": "hit"})
        lock = _LOCKS.setdefault(key, asyncio.Lock())   # single flight per key
        async with lock:
            hit = _CACHE.get(key)
            if hit and _time.monotonic() - hit[0] < _CACHE_TTL:
                return Response(hit[1], media_type="application/json", headers={"x-cache": "hit"})
            resp = await call_next(request)
            if resp.status_code != 200:
                return resp
            body = b"".join([chunk async for chunk in resp.body_iterator])
            if len(_CACHE) > 400:
                _CACHE.clear()
                _LOCKS.clear()
            _CACHE[key] = (_time.monotonic(), body)
            return Response(body, status_code=200, media_type="application/json", headers={"x-cache": "miss"})
    return await call_next(request)


@app.on_event("startup")
def _startup():
    from .security import check_secret
    warn = check_secret()                  # raises on a real deployment with a weak secret
    if warn:
        import logging
        logging.getLogger("uvicorn.error").warning(warn)
    try:   # one worker thread per database connection (see db.pool_size)
        import anyio
        from .db import pool_size
        anyio.to_thread.current_default_thread_limiter().total_tokens = pool_size()
    except Exception:
        pass
    try:   # warm the model cache so the first user does not pay the file-loading cost
        for f in insights.MODELS.glob("*.joblib"):
            insights._load(f.name)
    except Exception:
        pass
    conn = connect()
    init_db(conn)
    try:
        account.housekeeping(conn)
    except Exception:    # noqa: BLE001 - cleaning up must never stop the server from starting
        pass
    conn.close()


STATUS_MESSAGES = {
    "pending": ("pending_approval", "Your account is waiting for approval from the Smart Dukandar team."),
    "suspended": ("suspended", "Your account is temporarily suspended. Please contact support."),
    "blocked": ("blocked", "Your account has been blocked."),
}


def _check_status(shop) -> None:
    """Pending, suspended and blocked accounts get no access at all, whatever token they hold. (An account that is
    being deleted may still sign in: the owner needs it to download the data.)"""
    st = shop["status"]
    if st in STATUS_MESSAGES:
        code, msg = STATUS_MESSAGES[st]
        raise HTTPException(403, {"code": code, "message": msg, "reason": shop["status_reason"] or ""})
    if not shop["is_active"] and not shop["is_admin"]:
        raise HTTPException(403, "Yeh account band hai.")


def current_shop_any(authorization: str = Header(default=""), conn=Depends(get_conn)) -> dict:
    """The signed-in shop, even when its e-mail is not confirmed yet (used by /me and the resend-link call only)."""
    token = authorization.removeprefix("Bearer ").strip()
    try:
        who = read_token(token)
    except jwt.PyJWTError:
        raise HTTPException(401, "Login dobara karein.")
    shop = conn.execute("SELECT * FROM shops WHERE id = ?", (who["shop_id"],)).fetchone()
    if shop is None:
        raise HTTPException(403, "Yeh account band hai.")
    if who["ver"] != shop["token_ver"]:          # "sign out everywhere" or a password change happened after this login
        raise HTTPException(401, "Login dobara karein.")
    _check_status(shop)
    return dict(shop)


def current_shop_data(shop: dict = Depends(current_shop_any)) -> dict:
    """Routes an account that is being deleted may still use (its own data download): e-mail must be confirmed first
    (set DUKANDAR_REQUIRE_VERIFY=0 to switch this off)."""
    if os.environ.get("DUKANDAR_REQUIRE_VERIFY", "1") != "0" and not shop["email_verified"] and not shop["is_admin"]:
        raise HTTPException(403, {"code": "email_unverified", "message": "Please confirm your e-mail address first."})
    return shop


def current_shop(shop: dict = Depends(current_shop_data)) -> dict:
    """Every other private route."""
    if shop["status"] == "deleting":
        raise HTTPException(403, {"code": "account_deleting", "message": "This account is being deleted. Download your data."})
    return shop


def admin_only(shop: dict = Depends(current_shop)) -> dict:
    if not shop["is_admin"]:
        raise HTTPException(403, "Sirf admin ke liye.")
    return shop


def run(fn, *a, **kw):
    try:
        return fn(*a, **kw)
    except ToolError as e:
        raise HTTPException(400, str(e))


# ------------------------------------------------------------------ auth
class SignupIn(BaseModel):
    shop_name: str = Field(min_length=2, max_length=80)
    owner: str = Field(min_length=2, max_length=80)
    contact: str = Field(min_length=5, max_length=40)
    email: str = Field(min_length=5, max_length=120)
    city: str = Field(default="", max_length=60)
    password: str = Field(min_length=6, max_length=128)
    accept_terms: bool = False


TERMS_VERSION = "2026-12"


class LoginIn(BaseModel):
    login_id: str = Field(max_length=120)
    password: str = Field(max_length=128)
    remember: bool = True


def _taken(field: str, message: str) -> HTTPException:
    return HTTPException(409, {"field": field, "message": message})


def _shop_by_identifier(conn, ident: str):
    """Login works with the stored login ID, the phone number in any common format, or the e-mail address."""
    ident = ident.strip().lower()
    shop = conn.execute("SELECT * FROM shops WHERE login_id = ?", (ident,)).fetchone()
    if shop is None and (phone := norm_phone(ident)):
        shop = conn.execute("SELECT * FROM shops WHERE phone_norm = ? OR login_id = ?", (phone, phone)).fetchone()
    if shop is None and "@" in ident and (mail := norm_email(ident)):
        shop = conn.execute("SELECT * FROM shops WHERE email_norm = ?", (mail,)).fetchone()
    return shop


@app.post("/auth/signup")
def signup(body: SignupIn, request: Request, tasks: BackgroundTasks, conn=Depends(get_conn)):
    if os.environ.get("DUKANDAR_REQUIRE_TERMS", "1") != "0" and not body.accept_terms:
        raise HTTPException(422, {"field": "accept_terms", "message": "Please accept the Terms and the Privacy Policy."})
    if not _mail_allowed(f"su|{_client_ip(request)}", int(os.environ.get("DUKANDAR_SIGNUP_LIMIT", "5")), 3600):
        raise HTTPException(429, "Too many new accounts from this connection. Try again in an hour.", headers={"Retry-After": "3600"})
    phone = norm_phone(body.contact)
    if phone is None:
        raise HTTPException(422, {"field": "contact", "message": "Enter a valid mobile number."})
    mail = norm_email(body.email)
    if mail is None:
        raise HTTPException(422, {"field": "email", "message": "Enter a valid e-mail address."})
    if admin.is_blocked(conn, phone, mail):      # a blocked person cannot open a new account, and is not told why
        raise HTTPException(403, {"code": "blocked", "message": "This account cannot be created."})
    if conn.execute("SELECT 1 FROM shops WHERE phone_norm = ? OR login_id = ?", (phone, phone)).fetchone():
        raise _taken("contact", "An account with this mobile number already exists. Sign in instead.")
    if mail and conn.execute("SELECT 1 FROM shops WHERE email_norm = ?", (mail,)).fetchone():
        raise _taken("email", "An account with this e-mail already exists. Sign in instead.")
    needs_approval = os.environ.get("DUKANDAR_REQUIRE_APPROVAL", "1") != "0"     # a person at Smart Dukandar approves every new shop
    try:
        with conn:
            cur = conn.execute(
                "INSERT INTO shops (name, owner, contact, email, city, login_id, phone_norm, email_norm, password_hash, created_at, email_verified, terms_accepted_at, terms_version, status, is_active) "
                "VALUES (?,?,?,?,?,?,?,?,?,?,0,?,?,?,?)",
                (body.shop_name.strip(), body.owner.strip(), body.contact.strip(), body.email.strip() or None, body.city.strip(),
                 phone, phone, mail, hash_password(body.password), datetime.now().isoformat(timespec="seconds"),
                 datetime.now().isoformat(timespec="seconds") if body.accept_terms else None, TERMS_VERSION if body.accept_terms else None,
                 "pending" if needs_approval else "active", 0 if needs_approval else 1))
    except IntegrityError:      # two sign-ups with the same number at the same moment: the database index decides
        raise _taken("contact", "An account with this mobile number or e-mail already exists. Sign in instead.")
    _queue_verification(tasks, request, cur.lastrowid, body.owner.strip(), body.email.strip(), mail)
    if needs_approval:       # no token: the account cannot be used until the admin approves it
        return {"pending": True, "email_verified": False, "mail_configured": mailer.configured()}
    return {"token": make_token(cur.lastrowid, False), "email_verified": False, "mail_configured": mailer.configured()}


# ------------------------------------------------------------------ e-mail links
def _app_url(request: Request) -> str:
    """Address of the website that the links in e-mails point to. Set DUKANDAR_APP_URL in production; the request's own
    address is only a fallback for local use (it is not trusted for anything else)."""
    env = os.environ.get("DUKANDAR_APP_URL", "").strip().rstrip("/")
    if env:
        return env
    origin = request.headers.get("origin", "").rstrip("/")
    if origin in _origins:
        return origin
    return str(request.base_url).rstrip("/").removesuffix("/api")


def _queue_verification(tasks: BackgroundTasks, request: Request, shop_id: int, owner: str, email: str, email_norm: str) -> None:
    token = make_mail_token("verify", shop_id, email_norm, VERIFY_TTL)
    tasks.add_task(mailer.verification_mail, email, owner, f"{_app_url(request)}/verify-email?token={token}")


_MAIL_HITS: dict = {}


def _mail_allowed(key: str, limit: int, window: int) -> bool:
    now = _time.monotonic()
    hits = [t for t in _MAIL_HITS.get(key, []) if now - t < window]
    if len(hits) >= limit:
        _MAIL_HITS[key] = hits
        return False
    hits.append(now)
    _MAIL_HITS[key] = hits
    if len(_MAIL_HITS) > 5000:
        _MAIL_HITS.clear()
    return True


class TokenIn(BaseModel):
    token: str = Field(max_length=1000)


class ForgotIn(BaseModel):
    identifier: str = Field(max_length=120)


class ResetIn(BaseModel):
    token: str = Field(max_length=1000)
    password: str = Field(min_length=6, max_length=128)


@app.post("/auth/verify-email")
def verify_email(b: TokenIn, conn=Depends(get_conn)):
    try:
        shop_id, fp = read_mail_token(b.token, "verify")
    except jwt.PyJWTError:
        raise HTTPException(400, "This link is not valid or has expired. Ask for a new one from the app.")
    shop = conn.execute("SELECT * FROM shops WHERE id = ?", (shop_id,)).fetchone()
    if shop is None or not shop["email_norm"] or not bind_matches(fp, shop["email_norm"]):
        raise HTTPException(400, "This link is not valid or has expired. Ask for a new one from the app.")
    with conn:
        conn.execute("UPDATE shops SET email_verified = 1 WHERE id = ?", (shop_id,))
    return {"ok": True}


@app.post("/auth/resend-verification")
def resend_verification(request: Request, tasks: BackgroundTasks, shop=Depends(current_shop_any)):
    if shop["email_verified"]:
        return {"ok": True, "already": True}
    if not shop["email"] or not _mail_allowed(f"v|{shop['id']}", 1, 60):
        raise HTTPException(429, "Please wait a minute before asking for another e-mail.", headers={"Retry-After": "60"})
    _queue_verification(tasks, request, shop["id"], shop["owner"], shop["email"], shop["email_norm"])
    return {"ok": True, "mail_configured": mailer.configured()}


@app.post("/auth/forgot-password")
def forgot_password(b: ForgotIn, request: Request, tasks: BackgroundTasks, conn=Depends(get_conn)):
    """Always answers the same way, so nobody can use it to find out which e-mails or numbers have an account."""
    ident = b.identifier.strip().lower()[:120]
    if not _mail_allowed(f"fi|{_client_ip(request)}", 10, 900):
        raise HTTPException(429, "Too many requests. Try again in a few minutes.", headers={"Retry-After": "900"})
    shop = _shop_by_identifier(conn, ident)
    if shop and shop["email"] and shop["is_active"] and _mail_allowed(f"f|{shop['id']}", 3, 900):
        token = make_mail_token("reset", shop["id"], shop["password_hash"], RESET_TTL)
        tasks.add_task(mailer.reset_mail, shop["email"], shop["owner"], f"{_app_url(request)}/reset-password?token={token}")
    return {"ok": True}


@app.post("/auth/reset-password")
def reset_password(b: ResetIn, conn=Depends(get_conn)):
    bad = HTTPException(400, "This link is not valid or has expired. Ask for a new one.")
    try:
        shop_id, fp = read_mail_token(b.token, "reset")
    except jwt.PyJWTError:
        raise bad
    shop = conn.execute("SELECT * FROM shops WHERE id = ?", (shop_id,)).fetchone()
    if shop is None or not shop["is_active"] or not bind_matches(fp, shop["password_hash"]):    # already used once
        raise bad
    with conn:   # reaching the inbox proves the address, so a reset also confirms the e-mail
        conn.execute("UPDATE shops SET password_hash = ?, email_verified = 1, token_ver = token_ver + 1 WHERE id = ?", (hash_password(b.password), shop_id))
    for k in [k for k in _FAILS if k.startswith("p|") and k.endswith(f"|{shop['login_id']}")]:
        _FAILS.pop(k, None)
    return {"ok": True}


def _log_login(conn, shop_id: int, ok: bool, request: Request) -> None:
    try:
        with conn:
            conn.execute("INSERT INTO login_events (shop_id, ok, ip, agent, created_at) VALUES (?,?,?,?,?)",
                         (shop_id, 1 if ok else 0, _client_ip(request), request.headers.get("user-agent", "")[:160],
                          datetime.now().isoformat(timespec="seconds")))
    except Exception:    # noqa: BLE001 - the history is a convenience; it must never block a login
        pass


@app.post("/auth/login")
def login(body: LoginIn, request: Request, conn=Depends(get_conn)):
    ip, ident = _client_ip(request), body.login_id.strip().lower()[:120]
    _check_login_allowed(ip, ident)
    shop = _shop_by_identifier(conn, body.login_id)
    if shop is None or not verify_password(body.password, shop["password_hash"]):
        _note_login_failure(ip, ident)
        if shop is not None:
            _log_login(conn, shop["id"], False, request)
        raise HTTPException(401, "Login ID ya password ghalat hai.")
    _FAILS.pop(f"p|{ip}|{ident}", None)
    _check_status(shop)
    _log_login(conn, shop["id"], True, request)
    return {"token": make_token(shop["id"], bool(shop["is_admin"]), body.remember, shop["token_ver"]), "shop": shop["name"]}


@app.post("/auth/refresh")
def refresh(authorization: str = Header(default=""), conn=Depends(get_conn)):
    """Called when the web app or the installed app starts: a still-valid token gets a fresh one, so someone who
    uses the app regularly stays signed in. Expired tokens, closed accounts and unknown shops are refused."""
    try:
        who = read_token(authorization.removeprefix("Bearer ").strip())
    except jwt.PyJWTError:
        raise HTTPException(401, "Login dobara karein.")
    shop = conn.execute("SELECT * FROM shops WHERE id = ?", (who["shop_id"],)).fetchone()
    if shop is None:
        raise HTTPException(403, "Yeh account band hai.")
    if who["ver"] != shop["token_ver"]:
        raise HTTPException(401, "Login dobara karein.")
    _check_status(shop)
    return {"token": make_token(shop["id"], bool(shop["is_admin"]), who["remember"], shop["token_ver"]), "shop": shop["name"]}


# ------------------------------------------------------------------ the five agent tools
class ToolCall(BaseModel):
    tool: str
    args: dict[str, Any]


def _idempotent(conn, shop_id: int, key: str | None, work):
    """Run `work` at most once per (shop, Idempotency-Key). A double click or a network retry that repeats the key gets the
    first answer back instead of a second sale. The key is claimed before the work starts, so two requests at the same moment
    cannot both run. Failed or unconfirmed work releases the key so the shopkeeper can try again."""
    if not key:
        return work()
    if not re.fullmatch(r"[A-Za-z0-9_\-]{8,80}", key):
        raise HTTPException(422, "Idempotency-Key sahi nahi.")
    try:
        conn.execute("INSERT INTO idempotency_keys (shop_id, key, response, created_at) VALUES (?, ?, NULL, ?)",
                     (shop_id, key, datetime.now().isoformat(timespec="seconds")))
        conn.commit()
    except IntegrityError:
        conn.rollback()
        row = conn.execute("SELECT response FROM idempotency_keys WHERE shop_id = ? AND key = ?", (shop_id, key)).fetchone()
        if row is None or row["response"] is None:
            raise HTTPException(409, "Yeh request abhi chal rahi hai, thori der baad dekhein.")
        return _json.loads(row["response"])
    try:
        out = work()
    except BaseException:
        conn.rollback()
        conn.execute("DELETE FROM idempotency_keys WHERE shop_id = ? AND key = ?", (shop_id, key))
        conn.commit()
        raise
    if isinstance(out, dict) and out.get("needs_confirmation"):
        conn.execute("DELETE FROM idempotency_keys WHERE shop_id = ? AND key = ?", (shop_id, key))
    else:
        conn.execute("UPDATE idempotency_keys SET response = ? WHERE shop_id = ? AND key = ?",
                     (_json.dumps(out, default=str), shop_id, key))
    conn.commit()
    return out


@app.post("/tools/run")
def run_tool(call: ToolCall, shop=Depends(current_shop), conn=Depends(get_conn),
             idempotency_key: str | None = Header(default=None)):
    return _idempotent(conn, shop["id"], idempotency_key, lambda: run(dispatch, conn, shop["id"], call.tool, call.args))


@app.post("/sales/receipt")
def sale_with_receipt(args: dict[str, Any], shop=Depends(current_shop), conn=Depends(get_conn),
                      idempotency_key: str | None = Header(default=None)):
    """Record a sale and return the receipt text plus a WhatsApp link when the customer has a phone."""
    def work():
        sale = run(dispatch, conn, shop["id"], "record_sale", args)
        if sale.get("needs_confirmation"):
            return {"needs_confirmation": True, "preview": sale}   # frontend shows the card, resends with confirmed=true
        text = build_receipt(shop, sale)
        link = None
        if sale["customer"]:
            phone = conn.execute("SELECT phone FROM customers WHERE shop_id = ? AND name = ?",
                                 (shop["id"], sale["customer"])).fetchone()["phone"]
            link = send_whatsapp(phone, text)
        return {"sale": sale, "receipt_text": text, "whatsapp": link}
    return _idempotent(conn, shop["id"], idempotency_key, work)


# ------------------------------------------------------------------ simple reads
@app.get("/customers")
def customers(shop=Depends(current_shop), conn=Depends(get_conn)):
    rows = conn.execute("SELECT * FROM customers WHERE shop_id = ? ORDER BY name", (shop["id"],)).fetchall()
    bal = customer_balances(conn, shop["id"])
    return [{**dict(r), "balance": bal.get(r["id"], 0)} for r in rows]


@app.get("/customers/{code}/ledger")
def customer_ledger(code: str, limit: int = Query(200, ge=1, le=1000), shop=Depends(current_shop), conn=Depends(get_conn)):
    """Every udhaar / payment / return of one customer, newest first, with date and time."""
    try:
        cust = tools.find_customer(conn, shop["id"], code=code)
    except ToolError:
        raise HTTPException(404, f"Customer ID {code} nahi mila.")
    rows = conn.execute("SELECT id, kind, amount, created_at, sale_id FROM credit_ledger "
                        "WHERE shop_id = ? AND customer_id = ? ORDER BY created_at DESC, id DESC LIMIT ?",
                        (shop["id"], cust["id"], limit)).fetchall()
    return [dict(r) for r in rows]


@app.get("/inventory")
def inventory(shop=Depends(current_shop), conn=Depends(get_conn)):
    return [dict(r) for r in conn.execute(
        "SELECT * FROM inventory WHERE shop_id = ? ORDER BY name", (shop["id"],)).fetchall()]


# ------------------------------------------------------------------ galla
class OpenGalla(BaseModel):
    opening_cash: Optional[int] = Field(default=None, ge=0, le=1_000_000_000)   # empty: yesterday's closing cash, or the starting capital


class CloseGalla(BaseModel):
    counted_cash: int = Field(ge=0, le=1_000_000_000)


class EditGalla(BaseModel):
    opening_cash: Optional[int] = Field(default=None, ge=0, le=1_000_000_000)
    counted_cash: Optional[int] = Field(default=None, ge=0, le=1_000_000_000)
    reopen: bool = False


@app.patch("/galla/today")
def galla_edit(b: EditGalla, shop=Depends(current_shop), conn=Depends(get_conn)):
    """Fix a mistake in today's galla (also after it was closed)."""
    return run(galla.edit_day, conn, shop["id"], b.opening_cash, b.counted_cash, b.reopen)


@app.post("/galla/open")
def galla_open(b: OpenGalla, shop=Depends(current_shop), conn=Depends(get_conn)):
    return run(galla.open_day, conn, shop["id"], b.opening_cash)


@app.get("/galla/today")
def galla_today(shop=Depends(current_shop), conn=Depends(get_conn)):
    return run(galla.summary, conn, shop["id"])


@app.get("/galla/start-prompt")
def galla_start_prompt(shop=Depends(current_shop), conn=Depends(get_conn)):
    """For the optional "start your day" card: is the day open, and the cash it would open with."""
    return galla.start_prompt(conn, shop["id"])


class StockValueIn(BaseModel):
    value: int = Field(ge=0, le=1_000_000_000)
    note: str = Field(default="", max_length=200)
    day: Optional[str] = Field(default=None, max_length=10)


@app.get("/stock-value")
def stock_value_get(shop=Depends(current_shop), conn=Depends(get_conn)):
    return stockvalue.overview(conn, shop["id"])


@app.post("/stock-value")
def stock_value_add(b: StockValueIn, shop=Depends(current_shop), conn=Depends(get_conn)):
    """Optional: the shopkeeper writes down what his goods on the shelves are worth, whenever he wants."""
    return run(stockvalue.record, conn, shop["id"], b.value, b.note, b.day)


@app.delete("/stock-value/{rid}")
def stock_value_delete(rid: RowId, shop=Depends(current_shop), conn=Depends(get_conn)):
    return run(stockvalue.delete, conn, shop["id"], rid)


class CashMoveIn(BaseModel):
    kind: Literal["owner_draw", "owner_add"]
    amount: int = Field(gt=0, le=1_000_000_000)
    note: str = Field(default="", max_length=200)


@app.post("/galla/cash-move")
def galla_cash_move(b: CashMoveIn, shop=Depends(current_shop), conn=Depends(get_conn)):
    """The owner takes cash for personal use, or puts his own cash in. Profit does not change, the cash box does."""
    return run(galla.add_cash_move, conn, shop["id"], b.kind, b.amount, b.note)


@app.get("/galla/cash-moves")
def galla_cash_moves(day: Optional[str] = Query(default=None, max_length=10), shop=Depends(current_shop), conn=Depends(get_conn)):
    return galla.list_cash_moves(conn, shop["id"], day)


@app.delete("/galla/cash-move/{move_id}")
def galla_cash_move_delete(move_id: RowId, shop=Depends(current_shop), conn=Depends(get_conn)):
    run(galla.delete_cash_move, conn, shop["id"], move_id)
    return {"ok": True}


@app.get("/galla/history")
def galla_history(days: int = Query(default=30, ge=1, le=366), shop=Depends(current_shop), conn=Depends(get_conn)):
    return galla.history(conn, shop["id"], days)


@app.post("/galla/close")
def galla_close(b: CloseGalla, shop=Depends(current_shop), conn=Depends(get_conn)):
    return run(galla.close_day, conn, shop["id"], b.counted_cash)


# ------------------------------------------------------------------ super admin
# The admin works with ACCOUNTS only (who, which plan, which status). Nothing here reads a shop's sales, customers or stock.
class NewShop(BaseModel):
    shop_name: str = Field(min_length=2, max_length=80)
    login_id: str = Field(min_length=3, max_length=40)
    password: str = Field(min_length=6, max_length=128)
    city: str = Field(default="", max_length=60)


class ReasonIn(BaseModel):
    reason: str = Field(default="", max_length=200)


class StatusIn(BaseModel):
    status: str
    reason: str = Field(default="", max_length=200)


class ShopPatch(BaseModel):
    name: Optional[str] = Field(default=None, max_length=80)
    owner: Optional[str] = Field(default=None, max_length=80)
    contact: Optional[str] = Field(default=None, max_length=40)
    email: Optional[str] = Field(default=None, max_length=120)
    city: Optional[str] = Field(default=None, max_length=60)
    email_verified: Optional[bool] = None


class AdminPassword(BaseModel):
    password: str = Field(min_length=6, max_length=128)


class AdminPlan(BaseModel):
    plan: str


class DeleteIn(BaseModel):
    days: int = Field(default=admin.DELETE_GRACE_DAYS, ge=1, le=60)


def _notify(tasks: BackgroundTasks, request: Request, who: dict, subject: str, heading: str, body: str) -> None:
    """E-mail the shop owner about the decision (only when mail is configured and an address exists)."""
    if who.get("email") and mailer.configured():
        link = _app_url(request) + "/login"
        tasks.add_task(mailer.send, who["email"], subject, f"{body}\n\n{link}", mailer._html(heading, body, "Open Smart Dukandar AI", link, ""))


@app.get("/admin/shops")
def admin_shops(status: Optional[str] = None, q: str = Query(default="", max_length=80), _=Depends(admin_only), conn=Depends(get_conn)):
    if status and status not in admin.STATUSES:
        raise HTTPException(422, "Unknown status.")
    return admin.list_shops(conn, status, q)


@app.post("/admin/shops")
def admin_create_shop(b: NewShop, a=Depends(admin_only), conn=Depends(get_conn)):
    if conn.execute("SELECT 1 FROM shops WHERE login_id = ?", (b.login_id.lower(),)).fetchone():
        raise HTTPException(400, "Yeh login ID pehle se maujood hai.")
    with conn:
        cur = conn.execute(
            "INSERT INTO shops (name, city, login_id, password_hash, created_at, approved_at) VALUES (?,?,?,?,?,?)",
            (b.shop_name, b.city, b.login_id.lower(), hash_password(b.password),
             datetime.now().isoformat(timespec="seconds"), datetime.now().isoformat(timespec="seconds")))
        admin.audit(conn, a["id"], {"id": cur.lastrowid, "name": b.shop_name}, "create")
    return {"shop_id": cur.lastrowid}


@app.post("/admin/shops/{shop_id}/approve")
def admin_approve(shop_id: RowId, request: Request, tasks: BackgroundTasks, a=Depends(admin_only), conn=Depends(get_conn)):
    r = run(admin.approve, conn, a["id"], shop_id)
    _notify(tasks, request, r, "Your Smart Dukandar AI account is approved", "You are approved",
            f"Hello {r['owner']}, your shop account has been approved. You can sign in now.")
    return {"id": shop_id, "status": r["status"]}


@app.post("/admin/shops/{shop_id}/reject")
def admin_reject(shop_id: RowId, b: ReasonIn, request: Request, tasks: BackgroundTasks, a=Depends(admin_only), conn=Depends(get_conn)):
    r = run(admin.reject, conn, a["id"], shop_id, b.reason)
    _notify(tasks, request, r, "About your Smart Dukandar AI sign-up", "Sign-up not approved",
            f"Hello {r['owner']}, we could not approve your sign-up this time. {b.reason} You are welcome to apply again with correct details.")
    return {"id": shop_id, "removed": True}


@app.post("/admin/shops/{shop_id}/status")
def admin_status(shop_id: RowId, b: StatusIn, a=Depends(admin_only), conn=Depends(get_conn)):
    return run(admin.set_status, conn, a["id"], shop_id, b.status, b.reason)


@app.post("/admin/shops/{shop_id}/active")
def admin_set_active(shop_id: RowId, active: bool, a=Depends(admin_only), conn=Depends(get_conn)):
    """Older switch kept for compatibility: on = active, off = suspended."""
    return run(admin.set_status, conn, a["id"], shop_id, "active" if active else "suspended", "")


@app.patch("/admin/shops/{shop_id}")
def admin_edit(shop_id: RowId, b: ShopPatch, a=Depends(admin_only), conn=Depends(get_conn)):
    return run(admin.update_details, conn, a["id"], shop_id, b.model_dump())


@app.post("/admin/shops/{shop_id}/reset-password")
def admin_reset_password(shop_id: RowId, b: AdminPassword, a=Depends(admin_only), conn=Depends(get_conn)):
    run(admin.reset_password, conn, a["id"], shop_id, b.password)
    return {"ok": True}


@app.post("/admin/shops/{shop_id}/plan")
def admin_plan(shop_id: RowId, b: AdminPlan, a=Depends(admin_only), conn=Depends(get_conn)):
    return run(admin.set_plan, conn, a["id"], shop_id, b.plan, PLANS)


@app.post("/admin/shops/{shop_id}/delete")
def admin_delete_start(shop_id: RowId, b: DeleteIn, a=Depends(admin_only), conn=Depends(get_conn)):
    return run(admin.start_deletion, conn, a["id"], shop_id, b.days)


@app.post("/admin/shops/{shop_id}/delete/cancel")
def admin_delete_cancel(shop_id: RowId, a=Depends(admin_only), conn=Depends(get_conn)):
    return run(admin.cancel_deletion, conn, a["id"], shop_id)


@app.post("/admin/shops/{shop_id}/delete/confirm")
def admin_delete_confirm(shop_id: RowId, a=Depends(admin_only), conn=Depends(get_conn)):
    return run(admin.purge, conn, a["id"], shop_id)


@app.get("/admin/shops/{shop_id}/logins")
def admin_logins(shop_id: RowId, _=Depends(admin_only), conn=Depends(get_conn)):
    return run(admin.shop_logins, conn, shop_id)


@app.get("/admin/blocked")
def admin_blocked(_=Depends(admin_only), conn=Depends(get_conn)):
    return admin.blocked_list(conn)


@app.delete("/admin/blocked/{bid}")
def admin_unblock(bid: RowId, a=Depends(admin_only), conn=Depends(get_conn)):
    run(admin.unblock_identity, conn, a["id"], bid)
    return {"ok": True}


@app.get("/admin/audit")
def admin_audit(limit: int = Query(default=200, ge=1, le=500), _=Depends(admin_only), conn=Depends(get_conn)):
    return admin.audit_list(conn, limit)


@app.get("/admin/insights")
def admin_insights(days: int = Query(default=30, ge=7, le=90), _=Depends(admin_only), conn=Depends(get_conn)):
    return admin.insights(conn, days)


@app.get("/admin/report.pdf")
def admin_report(_=Depends(admin_only), conn=Depends(get_conn)):
    return Response(admin.report_pdf(conn), media_type="application/pdf", headers={"Content-Disposition": 'attachment; filename="platform-report.pdf"'})


# ------------------------------------------------------------------ voice: transcript -> proposal -> preview
class TranscriptIn(BaseModel):
    transcript: str = Field(min_length=1, max_length=1500)


def _month() -> str:
    return datetime.now().strftime("%Y-%m")


def _voice_used(shop: dict) -> int:
    """Voice entries used in the CURRENT calendar month. The counter starts again from 0 on the 1st."""
    return shop["voice_used"] if shop.get("voice_period") == _month() else 0


def _keep_what_matches(conn, shop_id: int, proposal: dict) -> None:
    """A noisy transcript must not throw away the part that was understood. Items found in the shop's list stay (under their
    saved names), the rest are reported as `unmatched`; an unknown customer becomes a walk-in sale."""
    args = proposal["args"]
    kept, unmatched = [], list(proposal.get("unmatched") or [])
    for line in args.get("items") or []:
        row = tools.find_item(conn, shop_id, str(line.get("name", "")))
        if row is None:
            unmatched.append(str(line.get("name", ""))[:60])
        else:
            kept.append({**line, "name": row["name"]})
    proposal["unmatched"] = unmatched
    if not kept:
        proposal.update(status="error", message="Koi cheez pehchani nahi gayi. Haath se chunein ya dobara bolein.")
        return
    args["items"] = kept
    proposal["unmatched_customer"] = None
    if args.get("customer_id") or args.get("customer_name"):
        try:
            c = tools.find_customer(conn, shop_id, args.get("customer_name"), args.get("customer_id"))
        except ToolError:
            c = None
        if c is None:
            proposal["unmatched_customer"] = args.pop("customer_name", None) or args.pop("customer_id", None)
            args.pop("customer_name", None); args.pop("customer_id", None)
        else:
            args["customer_id"] = c["code"]; args.pop("customer_name", None)


def _propose(conn, shop: dict, transcript: str, started: float, kind: str = "text", audio_bytes: int = 0) -> dict:
    limit = PLANS.get(shop["plan"], PLANS["starter"])["voice_limit"]
    if limit is not None and _voice_used(shop) >= limit:
        raise HTTPException(402, "Is mahine ki voice entries khatam. Haath se entry chalti rahegi, ya plan upgrade karein.")
    customers = [dict(r) for r in conn.execute("SELECT code, name FROM customers WHERE shop_id = ?", (shop["id"],))]
    items = [dict(r) for r in conn.execute(
        "SELECT name, aliases, sale_price FROM inventory WHERE shop_id = ?", (shop["id"],))]
    LAST_USAGE.set(None)
    proposal = interpret(transcript, customers, items, default_llm)
    used = LAST_USAGE.get() or {}
    if proposal["status"] == "ok" and proposal["tool"] == "record_sale":
        _keep_what_matches(conn, shop["id"], proposal)
    out = {"transcript": transcript, "proposal": proposal, "preview": None, "preview_error": None}
    if proposal["status"] == "ok" and proposal["tool"] == "record_sale":
        try:   # priced and checked, but NOT saved. The card's Confirm button calls /tools/run without dry_run.
            out["preview"] = dispatch(conn, shop["id"], "record_sale", {**proposal["args"], "dry_run": True})
        except ToolError as e:
            out["preview_error"] = str(e)
    out["latency_ms"] = int((perf_counter() - started) * 1000)
    lang = messages.LANG.get()
    if lang:
        for key in ("message", "reason"):
            if isinstance(proposal.get(key), str):
                proposal[key] = messages.translate(proposal[key], lang)
        if isinstance(out.get("preview_error"), str):
            out["preview_error"] = messages.translate(out["preview_error"], lang)
    reached = bool(used)                         # a call that never reached the AI service (it was down) does not use up the allowance
    now, month = datetime.now(), _month()
    with conn:
        if reached:
            if shop.get("voice_period") == month:
                conn.execute("UPDATE shops SET voice_used = voice_used + 1 WHERE id = ?", (shop["id"],))
            else:
                conn.execute("UPDATE shops SET voice_used = 1, voice_period = ? WHERE id = ?", (month, shop["id"]))
        conn.execute("INSERT INTO usage_events (shop_id, kind, provider, model, tokens_in, tokens_out, audio_bytes, latency_ms, outcome, counted, created_at) "
                     "VALUES (?,?,?,?,?,?,?,?,?,?,?)",
                     (shop["id"], kind, used.get("provider", ""), used.get("model", ""), used.get("tokens_in", 0), used.get("tokens_out", 0),
                      audio_bytes, out["latency_ms"], proposal["status"], 1 if reached else 0, now.isoformat(timespec="seconds")))
    out["voice_used"] = (_voice_used(shop) + 1) if reached else _voice_used(shop)
    return out


@app.post("/voice/text")
def voice_text(body: TranscriptIn, shop=Depends(current_shop), conn=Depends(get_conn)):
    """Same as voice, for a typed or hand-corrected transcript."""
    return _propose(conn, shop, body.transcript, perf_counter())


@app.post("/voice/sale")
async def voice_sale(audio: UploadFile = File(...), lang: str = Form(default="ur", max_length=8), shop=Depends(current_shop), conn=Depends(get_conn)):
    started = perf_counter()
    limit = 10 * 1024 * 1024
    data = bytearray()
    while True:                           # read piece by piece and stop at the limit, so a huge upload never fills the memory
        chunk = await audio.read(256 * 1024)
        if not chunk:
            break
        data += chunk
        if len(data) > limit:
            raise HTTPException(413, "Audio 10 MB se bara hai.")
    if not data:
        raise HTTPException(400, "Audio khali hai.")
    data = bytes(data)
    try:
        names = [r["name"] for r in conn.execute("SELECT name FROM customers WHERE shop_id = ? ORDER BY id DESC LIMIT 12", (shop["id"],))]
        names += [r["name"] for r in conn.execute("SELECT name FROM inventory WHERE shop_id = ? ORDER BY name LIMIT 20", (shop["id"],))]
        transcript = groq_transcribe(data, audio.filename or "voice.webm", audio.content_type or "audio/webm",
                                     language=lang if lang in SPEECH_LANGS else None, hint=", ".join(names))
    except Exception:
        raise HTTPException(502, "Awaz likhne wali service abhi available nahi. Likh kar try karein.")
    return _propose(conn, shop, transcript, started, kind="voice", audio_bytes=len(data))


# ------------------------------------------------------------------ recurring monthly expenses
class RecurringIn(BaseModel):
    category: str
    label: str = Field(min_length=2, max_length=80)
    day_of_month: int = Field(ge=1, le=31)
    amount_mode: str = "ask"
    fixed_amount: Optional[int] = Field(default=None, gt=0, le=10_000_000)


class RecurringPatch(BaseModel):
    day_of_month: Optional[int] = Field(default=None, ge=1, le=31)
    amount_mode: Optional[str] = None
    fixed_amount: Optional[int] = Field(default=None, gt=0, le=10_000_000)
    active: Optional[bool] = None


class AmountIn(BaseModel):
    amount: Optional[int] = Field(default=None, gt=0)


@app.get("/expenses")
def expenses_list(limit: int = Query(default=100, ge=1, le=500), shop=Depends(current_shop), conn=Depends(get_conn)):
    rows = conn.execute("SELECT id, category, amount, note, recurring, created_at FROM expenses WHERE shop_id = ? "
                        "ORDER BY created_at DESC, id DESC LIMIT ?", (shop["id"], limit)).fetchall()
    return [dict(r) for r in rows]


@app.get("/expenses/purchases")
def expense_purchases(limit: int = Query(default=100, ge=1, le=500), shop=Depends(current_shop), conn=Depends(get_conn)):
    """Goods bought for the shop (re-orders and supplier bills): what, how much, when. Shown next to the expenses.
    It is not added to the expense total, because the cost of goods is already taken off when they are sold."""
    out = []
    for r in conn.execute("SELECT id, amount, note, created_at FROM cash_moves WHERE shop_id = ? AND kind = 'purchase' "
                          "ORDER BY created_at DESC, id DESC LIMIT ?", (shop["id"], limit)):
        out.append({"id": f"c{r['id']}", "amount": r["amount"], "what": r["note"], "supplier": "", "paid": r["amount"],
                    "created_at": r["created_at"]})
    for r in conn.execute("SELECT id, supplier, amount, lines, created_at FROM supplier_ledger WHERE shop_id = ? AND kind = 'bill' "
                          "ORDER BY created_at DESC, id DESC LIMIT ?", (shop["id"], limit)):
        try:
            items = _json.loads(r["lines"]) if r["lines"] else []
        except ValueError:
            items = []
        what = ", ".join(f"{x.get('item', '')} x {x.get('qty', '')}" for x in items)
        out.append({"id": f"s{r['id']}", "amount": r["amount"], "what": what, "supplier": r["supplier"], "paid": None,
                    "created_at": r["created_at"]})
    out.sort(key=lambda x: x["created_at"], reverse=True)
    return out[:limit]


class ExpensePatch(BaseModel):
    monthly: Optional[bool] = None
    category: Optional[str] = Field(default=None, max_length=40)
    amount: Optional[int] = Field(default=None, gt=0, le=100_000_000)
    note: Optional[str] = Field(default=None, max_length=200)


@app.patch("/expenses/{expense_id}")
def expense_edit(expense_id: RowId, b: ExpensePatch, shop=Depends(current_shop), conn=Depends(get_conn)):
    return run(tools.edit_expense, conn, shop["id"], expense_id, b.category, b.amount, b.note, b.monthly)


@app.delete("/expenses/{expense_id}")
def expense_delete(expense_id: RowId, shop=Depends(current_shop), conn=Depends(get_conn)):
    run(tools.delete_expense, conn, shop["id"], expense_id)
    return {"ok": True}


@app.get("/recurring")
def recurring_list(shop=Depends(current_shop), conn=Depends(get_conn)):
    return recurring.list_recurring(conn, shop["id"])


@app.post("/recurring")
def recurring_add(b: RecurringIn, shop=Depends(current_shop), conn=Depends(get_conn)):
    return run(recurring.add_recurring, conn, shop["id"], b.category, b.label, b.day_of_month, b.amount_mode, b.fixed_amount)


@app.get("/recurring/due")
def recurring_due(shop=Depends(current_shop), conn=Depends(get_conn)):
    return recurring.due_items(conn, shop["id"])


@app.patch("/recurring/{rid}")
def recurring_patch(rid: RowId, b: RecurringPatch, shop=Depends(current_shop), conn=Depends(get_conn)):
    return run(recurring.update_recurring, conn, shop["id"], rid, b.day_of_month, b.amount_mode, b.fixed_amount, b.active)


@app.post("/recurring/{rid}/confirm")
def recurring_confirm(rid: RowId, b: AmountIn, shop=Depends(current_shop), conn=Depends(get_conn)):
    return run(recurring.confirm_recurring, conn, shop["id"], rid, b.amount)


@app.post("/recurring/{rid}/skip")
def recurring_skip(rid: RowId, shop=Depends(current_shop), conn=Depends(get_conn)):
    return run(recurring.skip_recurring, conn, shop["id"], rid)


@app.post("/recurring/{rid}/snooze")
def recurring_snooze(rid: RowId, shop=Depends(current_shop), conn=Depends(get_conn)):
    return run(recurring.snooze_recurring, conn, shop["id"], rid)


# ------------------------------------------------------------------ returns and ledger check
class ReturnIn(BaseModel):
    reason: str = Field(default="", max_length=300)


@app.get("/sales/{sale_id}/receipt.pdf")
def sale_receipt_pdf(sale_id: RowId, shop=Depends(current_shop), conn=Depends(get_conn)):
    """The bill as a branded PDF (shop name, logo, items, totals, udhaar balance)."""
    from .branding import receipt_pdf
    d = sale_read(sale_id, shop, conn)
    return Response(receipt_pdf(shop, d["sale"], d["returned"]), media_type="application/pdf",
                    headers={"Content-Disposition": f'attachment; filename="bill-{sale_id}.pdf"'})


@app.get("/sales/{sale_id}")
def sale_read(sale_id: RowId, shop=Depends(current_shop), conn=Depends(get_conn)):
    """One sale with its lines, customer and return record, shaped like the /sales/receipt response."""
    row = conn.execute("SELECT s.*, c.name AS customer, c.phone AS phone FROM sales s "
                       "LEFT JOIN customers c ON c.id = s.customer_id WHERE s.id = ? AND s.shop_id = ?",
                       (sale_id, shop["id"])).fetchone()
    if not row:
        raise HTTPException(404, "Sale nahi mili.")
    lines = [{"name": i["item_name"], "qty": i["qty"], "unit_price": i["unit_price"], "line_total": i["qty"] * i["unit_price"]}
             for i in conn.execute("SELECT * FROM sale_items WHERE sale_id = ? ORDER BY id", (sale_id,)).fetchall()]
    balance = customer_balance(conn, shop["id"], row["customer_id"]) if row["customer_id"] else 0
    sale = {"sale_id": row["id"], "kind": row["kind"], "total": row["total"], "paid": row["paid"], "status": row["status"],
            "created_at": row["created_at"], "customer": row["customer"], "customer_balance": balance, "lines": lines}
    text = build_receipt(shop, sale)
    ret = conn.execute("SELECT refund_cash, credit_reversed, reason, created_at FROM sale_returns WHERE sale_id = ?", (sale_id,)).fetchone()
    link = send_whatsapp(row["phone"], text) if row["phone"] else None
    return {"sale": sale, "receipt_text": text, "whatsapp": link, "returned": dict(ret) if ret else None}


@app.post("/sales/{sale_id}/return")
def sale_return(sale_id: RowId, b: ReturnIn, shop=Depends(current_shop), conn=Depends(get_conn)):
    return run(returns.return_sale, conn, shop["id"], sale_id, b.reason)


@app.get("/sales/{sale_id}/verify")
def sale_verify(sale_id: RowId, shop=Depends(current_shop), conn=Depends(get_conn)):
    return run(verify_sale, conn, shop["id"], sale_id)


# ------------------------------------------------------------------ suppliers
class SupplierLine(BaseModel):
    item: str = Field(default="", max_length=80)
    qty: float = Field(default=0, ge=0, le=1_000_000)
    unit: str = Field(default="", max_length=12)
    rate: float = Field(default=0, ge=0, le=100_000_000)


class SupplierEntry(BaseModel):
    supplier: str = Field(min_length=1, max_length=80)
    kind: str
    amount: int = Field(default=0, ge=0, le=100_000_000)
    note: str = Field(default="", max_length=300)
    lines: list[SupplierLine] = Field(default_factory=list, max_length=40)
    method: str = Field(default="", max_length=10)
    paid_now: int = Field(default=0, ge=0, le=100_000_000)


class SupplierPatch(BaseModel):
    supplier: Optional[str] = Field(default=None, max_length=80)
    kind: Optional[str] = None
    amount: Optional[int] = Field(default=None, gt=0, le=100_000_000)
    note: Optional[str] = Field(default=None, max_length=300)
    lines: Optional[list[SupplierLine]] = Field(default=None, max_length=40)
    method: Optional[str] = Field(default=None, max_length=10)


class SupplierRename(BaseModel):
    new_name: str = Field(min_length=1, max_length=80)


@app.get("/suppliers")
def suppliers_list(shop=Depends(current_shop), conn=Depends(get_conn)):
    return suppliers.balances(conn, shop["id"])


@app.post("/suppliers/entry")
def suppliers_add(b: SupplierEntry, shop=Depends(current_shop), conn=Depends(get_conn)):
    return run(suppliers.add_entry, conn, shop["id"], b.supplier, b.kind, b.amount, b.note, [x.model_dump() for x in b.lines], b.method, b.paid_now)


@app.patch("/suppliers/entry/{entry_id}")
def suppliers_edit(entry_id: RowId, b: SupplierPatch, shop=Depends(current_shop), conn=Depends(get_conn)):
    f = b.model_dump(exclude_unset=True)
    if "lines" in f and f["lines"] is not None:
        f["lines"] = [x if isinstance(x, dict) else x.model_dump() for x in f["lines"]]
    return run(suppliers.update_entry, conn, shop["id"], entry_id, f)


@app.delete("/suppliers/entry/{entry_id}")
def suppliers_delete(entry_id: RowId, shop=Depends(current_shop), conn=Depends(get_conn)):
    run(suppliers.delete_entry, conn, shop["id"], entry_id)
    return {"ok": True}


@app.patch("/suppliers/{name}")
def suppliers_rename(name: str, b: SupplierRename, shop=Depends(current_shop), conn=Depends(get_conn)):
    return run(suppliers.rename, conn, shop["id"], name, b.new_name)


@app.get("/suppliers/{name}/history")
def suppliers_history(name: str, shop=Depends(current_shop), conn=Depends(get_conn)):
    return suppliers.history(conn, shop["id"], name)


# ------------------------------------------------------------------ insights
@app.get("/insights/risk")
def insights_risk(shop=Depends(current_shop), conn=Depends(get_conn)):
    return insights.customer_risk(conn, shop["id"])


@app.get("/insights/reorder")
def insights_reorder(shop=Depends(current_shop), conn=Depends(get_conn)):
    return insights.reorder_suggestions(conn, shop["id"])


@app.get("/insights/forecast")
def insights_forecast(item: str, shop=Depends(current_shop), conn=Depends(get_conn)):
    return insights.forecast_7d(conn, shop["id"], item)


@app.get("/insights/combos")
def insights_combos(shop=Depends(current_shop), conn=Depends(get_conn)):
    return insights.combos(conn, shop["id"])


# ------------------------------------------------------------------ exports
@app.get("/export/{table}.csv")
def export_csv(table: str, shop=Depends(current_shop), conn=Depends(get_conn)):
    if table not in exports.QUERIES:
        raise HTTPException(404, "Aisa export nahi.")
    return Response(exports.to_csv(conn, shop["id"], table), media_type="text/csv; charset=utf-8",
                    headers={"Content-Disposition": f'attachment; filename="{table}.csv"'})


@app.get("/export/daily.pdf")
def export_daily_pdf(shop=Depends(current_shop), conn=Depends(get_conn)):
    g = run(galla.summary, conn, shop["id"])
    return Response(exports.daily_pdf(shop, g), media_type="application/pdf",
                    headers={"Content-Disposition": 'attachment; filename="daily.pdf"'})


# ------------------------------------------------------------------ health, capital, stock, reports, dashboard
@app.get("/health")
def health(conn=Depends(get_conn)):
    conn.execute("SELECT 1")
    return {"status": "ok"}


class CapitalIn(BaseModel):
    amount: int = Field(ge=0, le=1_000_000_000)
    change: bool = False


@app.get("/capital")
def capital_get(shop=Depends(current_shop), conn=Depends(get_conn)):
    return galla.get_capital(conn, shop["id"])


@app.post("/capital")
def capital_set(b: CapitalIn, shop=Depends(current_shop), conn=Depends(get_conn)):
    return run(galla.capital_setup, conn, shop["id"], b.amount, b.change)


class PriceIn(BaseModel):
    sale_price: Optional[int] = Field(default=None, gt=0, le=10_000_000)
    unit_cost: Optional[int] = Field(default=None, ge=0, le=10_000_000)
    reorder_level: Optional[int] = Field(default=None, ge=0, le=1_000_000)


class BulkPriceIn(BaseModel):
    mode: str = Field(max_length=20)
    value: float = Field(ge=-100, le=10_000_000)
    item_ids: Optional[list[int]] = None


class AdjustIn(BaseModel):
    delta: int = Field(ge=-1_000_000, le=1_000_000)
    reason: str = Field(max_length=40)
    note: str = Field(default="", max_length=300)


@app.get("/stock")
def stock_list(shop=Depends(current_shop), conn=Depends(get_conn)):
    return stock.list_stock(conn, shop["id"])


@app.get("/stock/moves")
def stock_moves(item_id: Optional[int] = None, shop=Depends(current_shop), conn=Depends(get_conn)):
    return stock.stock_moves(conn, shop["id"], item_id)


@app.post("/stock/bulk-price")
def stock_bulk_price(b: BulkPriceIn, shop=Depends(current_shop), conn=Depends(get_conn)):
    return run(stock.bulk_price, conn, shop["id"], b.mode, b.value, b.item_ids)


@app.patch("/stock/{item_id}/price")
def stock_price(item_id: RowId, b: PriceIn, shop=Depends(current_shop), conn=Depends(get_conn)):
    return run(stock.set_price, conn, shop["id"], item_id, b.sale_price, b.unit_cost, b.reorder_level)


@app.post("/stock/{item_id}/adjust")
def stock_adjust(item_id: RowId, b: AdjustIn, shop=Depends(current_shop), conn=Depends(get_conn)):
    return run(stock.adjust_stock, conn, shop["id"], item_id, b.delta, b.reason, b.note)


class RestockIn(BaseModel):
    qty: int = Field(gt=0, le=1_000_000)
    unit_cost: Optional[int] = Field(default=None, gt=0, le=10_000_000)
    pay: Literal["cash", "credit", "part"] = "cash"
    paid: Optional[int] = Field(default=None, gt=0, le=1_000_000_000)
    supplier: str = Field(default="", max_length=80)
    note: str = Field(default="", max_length=200)


@app.post("/stock/{item_id}/restock")
def stock_restock(item_id: RowId, b: RestockIn, shop=Depends(current_shop), conn=Depends(get_conn)):
    """Buy goods again: stock goes up, and the money is taken from the cash box (cash) or written as owed to the supplier (credit)."""
    return run(stock.restock, conn, shop["id"], item_id, b.qty, b.unit_cost, b.pay, b.paid, b.supplier, b.note)


@app.get("/reports/daily")
def report_daily(day: Optional[str] = None, shop=Depends(current_shop), conn=Depends(get_conn)):
    return run(reports.daily, conn, shop["id"], day)


@app.get("/reports/range")
def report_range(from_: str = Query(alias="from"), to: str = Query(), shop=Depends(current_shop), conn=Depends(get_conn)):
    return run(reports.range_report, conn, shop["id"], from_, to)


@app.get("/reports/closing-text")
def report_closing_text(day: Optional[str] = None, shop=Depends(current_shop), conn=Depends(get_conn)):
    rep = run(reports.daily, conn, shop["id"], day)
    return {"day": rep["day"], "text": reports.closing_text(rep, shop["name"]), "net_profit": rep["net_profit"]}


@app.get("/reports/daily.csv")
def report_daily_csv(day: Optional[str] = None, shop=Depends(current_shop), conn=Depends(get_conn)):
    rep = run(reports.daily, conn, shop["id"], day)
    return Response(exports.report_csv(rep), media_type="text/csv; charset=utf-8",
                    headers={"Content-Disposition": 'attachment; filename="profit.csv"'})


@app.get("/reports/daily.pdf")
def report_daily_pdf(day: Optional[str] = None, shop=Depends(current_shop), conn=Depends(get_conn)):
    rep = run(reports.daily, conn, shop["id"], day)
    return Response(exports.report_pdf(shop, rep), media_type="application/pdf",
                    headers={"Content-Disposition": 'attachment; filename="profit.pdf"'})


@app.get("/dashboard")
def dashboard(shop=Depends(current_shop), conn=Depends(get_conn)):
    return reports.dashboard(conn, shop["id"])


try:   # ML endpoints (forecast, anomalies, segments ...) are a separate module
    from .routes_ml import make_router
    app.include_router(make_router(get_conn, current_shop))
except ImportError:
    pass


# ------------------------------------------------------------------ account: profile, password, plan
PLANS = {
    "starter":  {"price": 0,    "voice_limit": 50,   "shops": 1,  "available": True},
    "standard": {"price": 2500, "voice_limit": 500,  "shops": 1,  "available": False},
    "pro":      {"price": 3500, "voice_limit": 2000, "shops": 3,  "available": False},
    "business": {"price": 6000, "voice_limit": None, "shops": 10, "available": False},
}


class ProfilePatch(BaseModel):
    shop_name: Optional[str] = Field(default=None, min_length=2)
    owner: Optional[str] = Field(default=None, min_length=2)
    city: Optional[str] = None


class PasswordIn(BaseModel):
    current: str
    new: str = Field(min_length=6)


class ContactIn(BaseModel):
    contact: str = Field(min_length=5)
    password: str   # re-enter password: the contact number is also the login ID, so changing it is deliberate


class PlanRequestIn(BaseModel):
    plan: str


def _me(shop: dict) -> dict:
    plan = PLANS.get(shop["plan"], PLANS["starter"])
    return {"id": shop["id"], "shop_name": shop["name"], "owner": shop["owner"], "contact": shop["contact"],
            "city": shop["city"], "login_id": shop["login_id"], "is_admin": bool(shop["is_admin"]),
            "email": shop["email"], "email_verified": bool(shop["email_verified"]) or bool(shop["is_admin"]), "plan": shop["plan"], "plan_chosen": bool(shop["plan_chosen"]) or bool(shop["is_admin"]),
            "voice_used": _voice_used(shop), "voice_limit": plan["voice_limit"], "shops_limit": plan["shops"],
            "status": shop["status"], "delete_at": shop["delete_at"], "export_downloaded": bool(shop["export_downloaded_at"]),
            "created_at": shop["created_at"]}


@app.get("/me")
def me(shop=Depends(current_shop_any)):
    return _me(shop)


@app.patch("/me")
def me_update(b: ProfilePatch, shop=Depends(current_shop), conn=Depends(get_conn)):
    vals = {"name": b.shop_name, "owner": b.owner, "city": b.city}
    vals = {k: v.strip() for k, v in vals.items() if v is not None}
    if vals:
        with conn:
            conn.execute("UPDATE shops SET " + ", ".join(f"{k} = ?" for k in vals) + " WHERE id = ?",
                         (*vals.values(), shop["id"]))
    return _me(dict(conn.execute("SELECT * FROM shops WHERE id = ?", (shop["id"],)).fetchone()))


@app.post("/me/password")
def me_password(b: PasswordIn, shop=Depends(current_shop), conn=Depends(get_conn)):
    if not verify_password(b.current, shop["password_hash"]):
        raise HTTPException(400, "Maujooda password ghalat hai.")
    with conn:
        conn.execute("UPDATE shops SET password_hash = ?, token_ver = token_ver + 1 WHERE id = ?", (hash_password(b.new), shop["id"]))
    # every other device is signed out; this one gets a fresh token so the person is not thrown out of the app
    return {"ok": True, "token": make_token(shop["id"], bool(shop["is_admin"]), True, shop["token_ver"] + 1)}


@app.post("/me/contact")
def me_contact(b: ContactIn, shop=Depends(current_shop), conn=Depends(get_conn)):
    if not verify_password(b.password, shop["password_hash"]):
        raise HTTPException(400, "Password ghalat hai.")
    phone = norm_phone(b.contact)
    if phone is None:
        raise HTTPException(422, "Enter a valid mobile number.")
    if conn.execute("SELECT 1 FROM shops WHERE (phone_norm = ? OR login_id = ?) AND id != ?", (phone, phone, shop["id"])).fetchone():
        raise HTTPException(400, "Yeh number pehle se kisi aur account par hai.")
    try:
        with conn:
            conn.execute("UPDATE shops SET contact = ?, login_id = ?, phone_norm = ? WHERE id = ?", (b.contact.strip(), phone, phone, shop["id"]))
    except IntegrityError:
        raise HTTPException(400, "Yeh number pehle se kisi aur account par hai.")
    return _me(dict(conn.execute("SELECT * FROM shops WHERE id = ?", (shop["id"],)).fetchone()))


# ------------------------------------------------------------------ account: security, data, e-mail change, delete
@app.get("/me/security")
def me_security(shop=Depends(current_shop), conn=Depends(get_conn)):
    """Recent sign-ins (successful and failed) so the owner can spot a stranger."""
    rows = conn.execute("SELECT ok, ip, agent, created_at FROM login_events WHERE shop_id = ? ORDER BY id DESC LIMIT 20", (shop["id"],)).fetchall()
    return {"events": [dict(r) for r in rows], "terms_accepted_at": shop["terms_accepted_at"], "terms_version": shop["terms_version"],
            "pending_email": shop["pending_email"]}


@app.post("/me/sign-out-everywhere")
def me_sign_out_everywhere(shop=Depends(current_shop), conn=Depends(get_conn)):
    """Every token issued so far stops working (lost phone, shared computer). The caller gets a new token and stays signed in."""
    with conn:
        conn.execute("UPDATE shops SET token_ver = token_ver + 1 WHERE id = ?", (shop["id"],))
    return {"ok": True, "token": make_token(shop["id"], bool(shop["is_admin"]), True, shop["token_ver"] + 1)}


def _mark_downloaded(conn, shop) -> None:
    if shop["status"] == "deleting":
        with conn:
            conn.execute("UPDATE shops SET export_downloaded_at = ? WHERE id = ?", (datetime.now().isoformat(timespec="seconds"), shop["id"]))


@app.get("/me/export")
def me_export(shop=Depends(current_shop_data), conn=Depends(get_conn)):
    """All of the shop's records as a zip of CSV files."""
    if not _mail_allowed(f"ex|{shop['id']}", 5, 3600):
        raise HTTPException(429, "Too many downloads. Try again in an hour.", headers={"Retry-After": "3600"})
    data = account.export_zip(conn, shop)
    _mark_downloaded(conn, shop)
    return Response(data, media_type="application/zip", headers={"Content-Disposition": 'attachment; filename="smart-dukandar-data.zip"'})


@app.get("/me/export.pdf")
def me_export_pdf(shop=Depends(current_shop_data), conn=Depends(get_conn)):
    """A readable PDF copy of the shop's records."""
    if not _mail_allowed(f"ex|{shop['id']}", 5, 3600):
        raise HTTPException(429, "Too many downloads. Try again in an hour.", headers={"Retry-After": "3600"})
    data = account.export_pdf(conn, shop)
    _mark_downloaded(conn, shop)
    return Response(data, media_type="application/pdf", headers={"Content-Disposition": 'attachment; filename="smart-dukandar-data.pdf"'})


class DeleteAccountIn(BaseModel):
    password: str = Field(max_length=128)
    confirm: str = Field(max_length=20)


@app.post("/me/delete")
def me_delete(b: DeleteAccountIn, shop=Depends(current_shop), conn=Depends(get_conn)):
    """Deletes the account and every record for good. Needs the password and the word DELETE."""
    if shop["is_admin"]:
        raise HTTPException(400, "The admin account cannot be deleted here.")
    if b.confirm.strip().upper() != "DELETE":
        raise HTTPException(422, {"field": "confirm", "message": "Type DELETE to confirm."})
    if not verify_password(b.password, shop["password_hash"]):
        raise HTTPException(400, "Password ghalat hai.")
    account.delete_shop(conn, shop["id"])
    return {"ok": True}


class EmailChangeIn(BaseModel):
    email: str = Field(min_length=5, max_length=120)
    password: str = Field(max_length=128)


@app.post("/me/email")
def me_email(b: EmailChangeIn, request: Request, tasks: BackgroundTasks, shop=Depends(current_shop), conn=Depends(get_conn)):
    """The new address only replaces the old one after its owner opens the link sent there."""
    if not verify_password(b.password, shop["password_hash"]):
        raise HTTPException(400, "Password ghalat hai.")
    mail = norm_email(b.email)
    if mail is None:
        raise HTTPException(422, {"field": "email", "message": "Enter a valid e-mail address."})
    if mail == shop["email_norm"]:
        raise HTTPException(400, "This is already your e-mail.")
    if conn.execute("SELECT 1 FROM shops WHERE email_norm = ? OR pending_email_norm = ?", (mail, mail)).fetchone():
        raise _taken("email", "An account with this e-mail already exists.")
    if not _mail_allowed(f"ec|{shop['id']}", 3, 3600):
        raise HTTPException(429, "Too many changes. Try again later.", headers={"Retry-After": "3600"})
    with conn:
        conn.execute("UPDATE shops SET pending_email = ?, pending_email_norm = ? WHERE id = ?", (b.email.strip(), mail, shop["id"]))
    token = make_mail_token("email-change", shop["id"], mail, VERIFY_TTL)
    tasks.add_task(mailer.verification_mail, b.email.strip(), shop["owner"], f"{_app_url(request)}/verify-email?change=1&token={token}")
    return {"ok": True, "pending_email": b.email.strip(), "mail_configured": mailer.configured()}


@app.post("/auth/confirm-email-change")
def confirm_email_change(b: TokenIn, conn=Depends(get_conn)):
    bad = HTTPException(400, "This link is not valid or has expired. Ask for a new one from the app.")
    try:
        shop_id, fp = read_mail_token(b.token, "email-change")
    except jwt.PyJWTError:
        raise bad
    shop = conn.execute("SELECT * FROM shops WHERE id = ?", (shop_id,)).fetchone()
    if shop is None or not shop["pending_email_norm"] or not bind_matches(fp, shop["pending_email_norm"]):
        raise bad
    try:
        with conn:
            conn.execute("UPDATE shops SET email = pending_email, email_norm = pending_email_norm, email_verified = 1, "
                         "pending_email = NULL, pending_email_norm = NULL WHERE id = ?", (shop_id,))
    except IntegrityError:
        raise _taken("email", "An account with this e-mail already exists.")
    return {"ok": True}


# ------------------------------------------------------------------ feedback, health, admin overview
class FeedbackIn(BaseModel):
    message: str = Field(min_length=5, max_length=1000)
    kind: str = Field(default="other", pattern="^(idea|problem|other)$")
    page: str = Field(default="", max_length=80)


@app.post("/feedback")
def feedback_add(b: FeedbackIn, shop=Depends(current_shop), conn=Depends(get_conn)):
    if not _mail_allowed(f"fb|{shop['id']}", 10, 86400):
        raise HTTPException(429, "Thank you. Please send more tomorrow.", headers={"Retry-After": "3600"})
    with conn:
        conn.execute("INSERT INTO feedback (shop_id, kind, message, page, created_at) VALUES (?,?,?,?,?)",
                     (shop["id"], b.kind, b.message.strip(), b.page.strip(), datetime.now().isoformat(timespec="seconds")))
    return {"ok": True}


@app.get("/admin/feedback")
def admin_feedback(_=Depends(admin_only), conn=Depends(get_conn)):
    rows = conn.execute("SELECT f.id, f.kind, f.message, f.page, f.resolved, f.created_at, s.name AS shop, s.contact AS phone "
                        "FROM feedback f JOIN shops s ON s.id = f.shop_id ORDER BY f.resolved, f.id DESC LIMIT 200").fetchall()
    return [dict(r) for r in rows]


class ResolveIn(BaseModel):
    resolved: bool = True


@app.patch("/admin/feedback/{fid}")
def admin_feedback_resolve(fid: RowId, b: ResolveIn, _=Depends(admin_only), conn=Depends(get_conn)):
    with conn:
        cur = conn.execute("UPDATE feedback SET resolved = ? WHERE id = ?", (1 if b.resolved else 0, fid))
    if cur.rowcount == 0:
        raise HTTPException(404, "Not found.")
    return {"ok": True}


@app.get("/health/ready")
def health_ready(conn=Depends(get_conn)):
    """For uptime monitors: answers 200 only when the database really answers."""
    try:
        conn.execute("SELECT 1").fetchone()
    except Exception:    # noqa: BLE001
        raise HTTPException(503, "database unavailable")
    return {"ok": True}


@app.get("/admin/system")
def admin_system(_=Depends(admin_only), conn=Depends(get_conn)):
    """What is configured on this server (yes or no only; never the secrets themselves)."""
    from .db import database_url
    return {"database": "postgres" if database_url() else "sqlite", "secret_set": os.environ.get("DUKANDAR_SECRET", "") not in ("", "change-me-in-production-use-32-plus-chars"),
            "groq_key": bool(os.environ.get("GROQ_API_KEY")), "gemini_key": bool(os.environ.get("GEMINI_API_KEY")),
            "mail": mailer.configured(), "app_url": bool(os.environ.get("DUKANDAR_APP_URL")), "models_trained": len(list(insights.MODELS.glob("*.joblib"))),
            "timezone": datetime.now().astimezone().tzname(), "schema_version": conn.execute("SELECT version FROM schema_version").fetchone()["version"]}


@app.get("/admin/overview")
def admin_overview(_=Depends(admin_only), conn=Depends(get_conn)):
    """Numbers for the person running the service."""
    now = datetime.now()
    d = lambda n: (now - __import__("datetime").timedelta(days=n)).isoformat(timespec="seconds")
    one = lambda sql, *a: conn.execute(sql, a).fetchone()[0] or 0
    month = _month() + "-01"
    return {"shops": one("SELECT COUNT(*) FROM shops WHERE is_admin = 0"),
            "verified": one("SELECT COUNT(*) FROM shops WHERE is_admin = 0 AND email_verified = 1"),
            "signups_7d": one("SELECT COUNT(*) FROM shops WHERE is_admin = 0 AND created_at >= ?", d(7)),
            "signups_30d": one("SELECT COUNT(*) FROM shops WHERE is_admin = 0 AND created_at >= ?", d(30)),
            "active_7d": one("SELECT COUNT(DISTINCT shop_id) FROM sales WHERE created_at >= ?", d(7)),
            "sales_30d": one("SELECT COUNT(*) FROM sales WHERE created_at >= ?", d(30)),
            "waiting": one("SELECT COUNT(*) FROM shops WHERE status = 'pending'"),
            "suspended": one("SELECT COUNT(*) FROM shops WHERE is_admin = 0 AND status IN ('suspended','blocked')"),
            "ai_calls_month": one("SELECT COUNT(*) FROM usage_events WHERE created_at >= ?", month),
            "ai_tokens_month": one("SELECT COALESCE(SUM(tokens_in + tokens_out),0) FROM usage_events WHERE created_at >= ?", month),
            "ai_errors_month": one("SELECT COUNT(*) FROM usage_events WHERE created_at >= ? AND outcome = 'error'", month),
            "open_feedback": one("SELECT COUNT(*) FROM feedback WHERE resolved = 0"),
            "pending_plans": one("SELECT COUNT(*) FROM plan_requests WHERE status = 'pending'")}


@app.get("/usage")
def usage(shop=Depends(current_shop), conn=Depends(get_conn)):
    """What this shop has really used this month: voice entries against the plan limit, AI tokens and speed. Numbers come from
    the usage_events table, written by the server on every call, so they cannot be edited from the browser."""
    now = datetime.now()
    month = _month()
    start = month + "-01"
    nxt = datetime(now.year + (now.month == 12), now.month % 12 + 1, 1)
    plan = PLANS.get(shop["plan"], PLANS["starter"])
    agg = conn.execute("SELECT COUNT(*) AS calls, COALESCE(SUM(tokens_in),0) AS ti, COALESCE(SUM(tokens_out),0) AS tout, "
                       "COALESCE(AVG(NULLIF(latency_ms,0)),0) AS avg_ms, COALESCE(SUM(audio_bytes),0) AS audio, "
                       "COALESCE(SUM(CASE WHEN kind = 'voice' THEN 1 ELSE 0 END),0) AS voice_calls, "
                       "COALESCE(SUM(CASE WHEN outcome = 'error' THEN 1 ELSE 0 END),0) AS errors "
                       "FROM usage_events WHERE shop_id = ? AND created_at >= ?", (shop["id"], start)).fetchone()
    days = conn.execute("SELECT substr(created_at, 1, 10) AS day, COUNT(*) AS n FROM usage_events WHERE shop_id = ? AND created_at >= ? "
                        "GROUP BY substr(created_at, 1, 10) ORDER BY day", (shop["id"], start)).fetchall()
    recent = conn.execute("SELECT created_at, kind, provider, model, tokens_in, tokens_out, latency_ms, outcome, counted FROM usage_events "
                          "WHERE shop_id = ? ORDER BY id DESC LIMIT 15", (shop["id"],)).fetchall()
    return {"month": month, "plan": shop["plan"], "voice_used": _voice_used(shop), "voice_limit": plan["voice_limit"],
            "resets_on": nxt.date().isoformat(), "calls": int(agg["calls"]), "voice_calls": int(agg["voice_calls"]),
            "tokens_in": int(agg["ti"]), "tokens_out": int(agg["tout"]), "tokens_total": int(agg["ti"] + agg["tout"]),
            "avg_ms": int(agg["avg_ms"]), "audio_kb": int(agg["audio"] / 1024), "errors": int(agg["errors"]),
            "by_day": [dict(d) for d in days], "recent": [dict(r) for r in recent]}


@app.get("/plans")
def plans(shop=Depends(current_shop), conn=Depends(get_conn)):
    pending = conn.execute("SELECT plan FROM plan_requests WHERE shop_id = ? AND status = 'pending'", (shop["id"],)).fetchone()
    return {"current": shop["plan"], "pending": pending["plan"] if pending else None, "plans": PLANS}


@app.post("/me/choose-plan")
def choose_plan(b: PlanRequestIn, shop=Depends(current_shop), conn=Depends(get_conn)):
    """First screen after sign-up: only the Free plan can be started today; paid plans answer 409 'coming soon'."""
    if b.plan not in PLANS:
        raise HTTPException(400, "Yeh plan chuna nahi ja sakta.")
    if not PLANS[b.plan]["available"]:
        raise HTTPException(409, "This plan is coming soon. Continue with the Free plan for now.")
    with conn:
        conn.execute("UPDATE shops SET plan = ?, plan_chosen = 1 WHERE id = ?", (b.plan, shop["id"]))
    return _me(dict(conn.execute("SELECT * FROM shops WHERE id = ?", (shop["id"],)).fetchone()))


@app.post("/me/plan-request")
def plan_request(b: PlanRequestIn, shop=Depends(current_shop), conn=Depends(get_conn)):
    if b.plan not in PLANS or b.plan == shop["plan"]:
        raise HTTPException(400, "Yeh plan chuna nahi ja sakta.")
    with conn:
        conn.execute("UPDATE plan_requests SET status = 'rejected' WHERE shop_id = ? AND status = 'pending'", (shop["id"],))
        conn.execute("INSERT INTO plan_requests (shop_id, plan, created_at) VALUES (?,?,?)",
                     (shop["id"], b.plan, datetime.now().isoformat(timespec="seconds")))
    return {"requested": b.plan}


@app.get("/admin/plan-requests")
def admin_plan_requests(_=Depends(admin_only), conn=Depends(get_conn)):
    rows = conn.execute("SELECT r.id, r.shop_id, s.name AS shop_name, s.plan AS current, r.plan AS requested, r.created_at "
                        "FROM plan_requests r JOIN shops s ON s.id = r.shop_id WHERE r.status = 'pending' ORDER BY r.id").fetchall()
    return [dict(r) for r in rows]


@app.post("/admin/plan-requests/{rid}/{decision}")
def admin_plan_decide(rid: RowId, decision: str, _=Depends(admin_only), conn=Depends(get_conn)):
    if decision not in ("approve", "reject"):
        raise HTTPException(400, "approve ya reject")
    req = conn.execute("SELECT * FROM plan_requests WHERE id = ? AND status = 'pending'", (rid,)).fetchone()
    if req is None:
        raise HTTPException(404, "Request nahi mili.")
    with conn:
        conn.execute("UPDATE plan_requests SET status = ? WHERE id = ?", ("approved" if decision == "approve" else "rejected", rid))
        if decision == "approve":
            conn.execute("UPDATE shops SET plan = ?, voice_used = 0 WHERE id = ?", (req["plan"], req["shop_id"]))
    return {"id": rid, "decision": decision}
