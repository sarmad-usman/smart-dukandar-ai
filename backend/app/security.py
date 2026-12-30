"""Password hashing (scrypt, standard library) and login tokens (PyJWT)."""
import hashlib
import hmac
import os
import time

import jwt

SECRET = os.environ.get("DUKANDAR_SECRET", "change-me-in-production-use-32-plus-chars")
DEFAULT_SECRET = "change-me-in-production-use-32-plus-chars"


def check_secret() -> str | None:
    """A known default signing key lets anyone forge a login token. On a real deployment (a database URL, a Hugging Face Space,
    or DUKANDAR_ENV=production) the app refuses to start without a proper secret. On your own computer it only warns.
    Returns the warning text, or None."""
    weak = SECRET == DEFAULT_SECRET or len(SECRET) < 32
    if not weak:
        return None
    real = bool(os.environ.get("DATABASE_URL") or os.environ.get("SPACE_ID") or os.environ.get("DUKANDAR_ENV", "").lower() == "production")
    msg = "DUKANDAR_SECRET is missing, the default or shorter than 32 characters: set a long random value."
    if real:
        raise RuntimeError(msg)
    return msg


TOKEN_TTL_SECONDS = 60 * 60 * 24 * 7          # normal login
REMEMBER_TTL_SECONDS = 60 * 60 * 24 * 60       # "stay signed in": refreshed on every app start


def hash_password(password: str) -> str:
    salt = os.urandom(16)
    digest = hashlib.scrypt(password.encode(), salt=salt, n=2**14, r=8, p=1)
    return salt.hex() + "$" + digest.hex()


def verify_password(password: str, stored: str) -> bool:
    try:
        salt_hex, digest_hex = stored.split("$")
    except ValueError:
        return False
    digest = hashlib.scrypt(password.encode(), salt=bytes.fromhex(salt_hex), n=2**14, r=8, p=1)
    return hmac.compare_digest(digest.hex(), digest_hex)


def make_token(shop_id: int, is_admin: bool, remember: bool = False, ver: int = 0) -> str:
    ttl = REMEMBER_TTL_SECONDS if remember else TOKEN_TTL_SECONDS
    payload = {"sub": str(shop_id), "adm": is_admin, "rem": remember, "tv": ver, "exp": int(time.time()) + ttl}
    return jwt.encode(payload, SECRET, algorithm="HS256")


def read_token(token: str) -> dict:
    """Returns {'shop_id': int, 'is_admin': bool}. Raises jwt.PyJWTError if invalid or expired."""
    data = jwt.decode(token, SECRET, algorithms=["HS256"])
    return {"shop_id": int(data["sub"]), "is_admin": bool(data.get("adm", False)), "remember": bool(data.get("rem", False)), "ver": int(data.get("tv", 0))}


# ---- one-purpose links sent by e-mail (verify the address, reset the password). Signed, expiring, no database table.
VERIFY_TTL = 60 * 60 * 24
RESET_TTL = 60 * 60


def _fingerprint(text: str) -> str:
    return hashlib.sha256((SECRET + text).encode()).hexdigest()[:16]


def make_mail_token(purpose: str, shop_id: int, bind: str, ttl: int) -> str:
    """bind ties the link to the current e-mail (verify) or current password hash (reset), so it stops working once used."""
    return jwt.encode({"sub": str(shop_id), "pur": purpose, "b": _fingerprint(bind), "exp": int(time.time()) + ttl}, SECRET, algorithm="HS256")


def read_mail_token(token: str, purpose: str) -> tuple[int, str]:
    data = jwt.decode(token, SECRET, algorithms=["HS256"])
    if data.get("pur") != purpose:
        raise jwt.InvalidTokenError("wrong purpose")
    return int(data["sub"]), data["b"]


def bind_matches(stored_fp: str, bind: str) -> bool:
    return hmac.compare_digest(stored_fp, _fingerprint(bind))
