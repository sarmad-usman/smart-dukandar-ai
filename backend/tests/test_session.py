import time

import jwt
import pytest

from app.security import REMEMBER_TTL_SECONDS, SECRET, TOKEN_TTL_SECONDS, make_token, read_token


def _exp(token):
    return jwt.decode(token, SECRET, algorithms=["HS256"])["exp"] - int(time.time())


def test_remember_token_lasts_longer_and_roundtrips():
    short, long_ = make_token(1, False), make_token(1, False, remember=True)
    assert abs(_exp(short) - TOKEN_TTL_SECONDS) < 5 and abs(_exp(long_) - REMEMBER_TTL_SECONDS) < 5
    assert read_token(long_) == {"shop_id": 1, "is_admin": False, "remember": True, "ver": 0}
    assert read_token(short)["remember"] is False


def test_tampered_or_expired_token_refused():
    with pytest.raises(jwt.PyJWTError):
        read_token(make_token(1, False) + "x")
    old = jwt.encode({"sub": "1", "exp": int(time.time()) - 5}, SECRET, algorithm="HS256")
    with pytest.raises(jwt.PyJWTError):
        read_token(old)
