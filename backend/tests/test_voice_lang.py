"""The speech language chosen in the app reaches the transcriber; the shop's own names are passed as a spelling hint."""
import uuid

import pytest
from fastapi.testclient import TestClient

from app import main


@pytest.fixture()
def c(monkeypatch):
    seen = {}

    def fake_transcribe(audio, filename="v.webm", content_type="audio/webm", language=None, hint=""):
        seen.update(language=language, hint=hint)
        return "علی کو دو کلو چینی ادھار"
    monkeypatch.setattr(main, "groq_transcribe", fake_transcribe)
    monkeypatch.setattr(main, "default_llm", lambda s, u: '{"tool":"record_sale","args":{"kind":"credit","customer_name":"Ali","items":[{"name":"Cheeni","qty":2}]}}')
    with TestClient(main.app) as client:
        client.seen = seen
        yield client


def shop(c):
    r = c.post("/auth/signup", json={"shop_name": "Voice Shop", "owner": "Owner", "contact": f"03{uuid.uuid4().int % 10**9:09d}",
                                    "email": f"v{uuid.uuid4().hex[:6]}@example.com", "city": "L", "password": "secret123"})
    h = {"Authorization": "Bearer " + r.json()["token"]}
    c.post("/tools/run", headers=h, json={"tool": "update_inventory", "args": {"name": "Cheeni", "add_stock": 20, "unit_cost": 100, "sale_price": 150}})
    c.post("/tools/run", headers=h, json={"tool": "manage_credit", "args": {"action": "add_customer", "customer_name": "Ali", "phone": "03001234567", "credit_limit": 5000}})
    return h


def test_default_language_is_urdu_and_names_are_hinted(c):
    h = shop(c)
    r = c.post("/voice/sale", headers=h, files={"audio": ("v.webm", b"abc", "audio/webm")})
    assert r.status_code == 200, r.text
    assert c.seen["language"] == "ur" and "Cheeni" in c.seen["hint"] and "Ali" in c.seen["hint"]
    assert r.json()["transcript"].startswith("علی") and r.json()["proposal"]["status"] == "ok"


@pytest.mark.parametrize("lang", ["pa", "en", "ps", "sd", "auto"])
def test_chosen_language_is_used(c, lang):
    h = shop(c)
    c.post("/voice/sale", headers=h, data={"lang": lang}, files={"audio": ("v.webm", b"abc", "audio/webm")})
    assert c.seen["language"] == lang


def test_unknown_language_falls_back_without_error(c):
    h = shop(c)
    r = c.post("/voice/sale", headers=h, data={"lang": "xx"}, files={"audio": ("v.webm", b"abc", "audio/webm")})
    assert r.status_code == 200 and c.seen["language"] is None


def test_urdu_script_text_goes_through_the_text_path(c):
    h = shop(c)
    r = c.post("/voice/text", headers=h, json={"transcript": "علی کو دو کلو چینی ادھار"})
    assert r.status_code == 200 and r.json()["proposal"]["tool"] == "record_sale"
