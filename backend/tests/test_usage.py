"""Real usage numbers: counted on the server, per calendar month, never from the browser."""
import uuid
from datetime import datetime

import pytest
from fastapi.testclient import TestClient

from app import agent, main
from app.db import connect


def fake_llm_ok(system, user):
    agent._note_usage("gemini", 120, 30, "gemini-test")
    return '{"tool":"log_expense","args":{"category":"tea","amount":50}}'


def fake_llm_down(system, user):
    raise RuntimeError("provider down")


@pytest.fixture()
def c(monkeypatch):
    monkeypatch.setattr(main, "default_llm", fake_llm_ok)
    with TestClient(main.app) as client:
        yield client


def shop(c, plan=None):
    r = c.post("/auth/signup", json={"shop_name": "Usage Shop", "owner": "Owner", "contact": f"03{uuid.uuid4().int % 10**9:09d}",
                                    "email": f"us{uuid.uuid4().hex[:8]}@example.com", "city": "L", "password": "secret123"})
    return {"Authorization": "Bearer " + r.json()["token"]}


def test_every_call_is_counted_with_tokens_and_speed(c):
    h = shop(c)
    assert c.get("/usage", headers=h).json()["voice_used"] == 0
    for _ in range(3):
        assert c.post("/voice/text", headers=h, json={"transcript": "50 ki chai"}).status_code == 200
    u = c.get("/usage", headers=h).json()
    assert u["voice_used"] == 3 and u["voice_limit"] == 50 and u["calls"] == 3
    assert u["tokens_in"] == 360 and u["tokens_out"] == 90 and u["tokens_total"] == 450
    assert u["avg_ms"] >= 0 and len(u["recent"]) == 3 and u["recent"][0]["provider"] == "gemini"
    assert u["by_day"][0]["n"] == 3 and c.get("/me", headers=h).json()["voice_used"] == 3


def test_service_outage_does_not_use_up_the_allowance(c, monkeypatch):
    h = shop(c)
    monkeypatch.setattr(main, "default_llm", fake_llm_down)
    r = c.post("/voice/text", headers=h, json={"transcript": "50 ki chai"})
    assert r.json()["proposal"]["status"] == "error"
    u = c.get("/usage", headers=h).json()
    assert u["voice_used"] == 0 and u["calls"] == 1 and u["errors"] == 1


def test_limit_stops_voice_and_counter_resets_next_month(c):
    h = shop(c)
    me = c.get("/me", headers=h).json()
    conn = connect()
    conn.execute("UPDATE shops SET voice_used = 50, voice_period = ? WHERE id = ?", (datetime.now().strftime("%Y-%m"), me["id"]))
    conn.commit()
    assert c.post("/voice/text", headers=h, json={"transcript": "x"}).status_code == 402
    assert c.get("/me", headers=h).json()["voice_used"] == 50
    conn.execute("UPDATE shops SET voice_period = '2020-01' WHERE id = ?", (me["id"],))     # the counter belongs to an old month
    conn.commit()
    conn.close()
    assert c.get("/me", headers=h).json()["voice_used"] == 0
    assert c.post("/voice/text", headers=h, json={"transcript": "50 ki chai"}).status_code == 200
    assert c.get("/usage", headers=h).json()["voice_used"] == 1


def test_usage_is_private_and_cannot_be_written(c):
    a, b = shop(c), shop(c)
    c.post("/voice/text", headers=a, json={"transcript": "50 ki chai"})
    assert c.get("/usage", headers=b).json()["calls"] == 0
    assert c.get("/usage").status_code == 401
    assert c.post("/usage", headers=a, json={"voice_used": 0}).status_code == 405


def test_admin_sees_every_shops_real_numbers(c):
    h = shop(c)
    c.post("/voice/text", headers=h, json={"transcript": "50 ki chai"})
    from app.security import hash_password
    conn = connect()
    if not conn.execute("SELECT 1 FROM shops WHERE login_id='adm-usage'").fetchone():
        conn.execute("INSERT INTO shops (name, owner, login_id, password_hash, is_admin, created_at) VALUES ('A','A','adm-usage',?,1,'2026-01-01')", (hash_password("admin12345"),))
        conn.commit()
    conn.close()
    tok = c.post("/auth/login", json={"login_id": "adm-usage", "password": "admin12345"}).json()["token"]
    rows = c.get("/admin/shops", headers={"Authorization": "Bearer " + tok}).json()
    mine = [r for r in rows if r["id"] == c.get("/me", headers=h).json()["id"]][0]
    assert mine["voice_used"] == 1 and mine["tokens_month"] == 150 and mine["calls_month"] == 1
    assert c.get("/admin/shops", headers=h).status_code == 403


def test_gemini_falls_back_to_next_model_when_one_is_retired(monkeypatch):
    import json
    import threading
    from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
    seen = []

    class H(BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def do_POST(self):
            self.rfile.read(int(self.headers.get("content-length", 0)))
            seen.append(self.path)
            if "old-model" in self.path:
                body, code = b'{"error":{"message":"no longer available"}}', 404
            else:
                body, code = json.dumps({"candidates": [{"content": {"parts": [{"text": "{}"}]}}], "usageMetadata": {"promptTokenCount": 7, "candidatesTokenCount": 2}}).encode(), 200
            self.send_response(code); self.send_header("content-type", "application/json"); self.send_header("content-length", str(len(body))); self.end_headers(); self.wfile.write(body)
    srv = ThreadingHTTPServer(("127.0.0.1", 0), H)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    monkeypatch.setenv("GEMINI_BASE_URL", f"http://127.0.0.1:{srv.server_port}/v1beta")
    monkeypatch.setenv("GEMINI_API_KEY", "k")
    monkeypatch.setenv("GEMINI_MODELS", "old-model,new-model")
    monkeypatch.setenv("DUKANDAR_LLM_RETRY_DELAY", "0.01")
    agent.LAST_USAGE.set(None)
    assert agent.gemini_json("s", "u") == "{}"
    assert any("old-model" in p for p in seen) and any("new-model" in p for p in seen)
    assert agent.LAST_USAGE.get()["tokens_in"] == 7
    srv.shutdown()
