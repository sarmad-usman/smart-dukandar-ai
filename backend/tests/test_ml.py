from datetime import date, datetime, timedelta

import pytest

from app import insights
from app.db import connect, init_db
from app.security import hash_password
from app.tools import dispatch

TODAY = date(2026, 12, 16)


@pytest.fixture()
def conn():
    c = connect(":memory:")
    init_db(c)
    c.execute("INSERT INTO shops (name, owner, city, login_id, password_hash, created_at) VALUES (?,?,?,?,?,?)",
              ("Madina", "S", "FSD", "m1", hash_password("pw"), "2026-10-01T10:00:00"))
    c.commit()
    dispatch(c, 1, "update_inventory", {"name": "Cheeni 1 kg", "sale_price": 155, "unit_cost": 148, "add_stock": 5000})
    dispatch(c, 1, "update_inventory", {"name": "Tapal Danedar patti", "sale_price": 450, "unit_cost": 300, "add_stock": 5000})
    for nm, ph in (("Ali", "0300-1111111"), ("Bilal", "0300-2222222"), ("Chand", "0300-3333333")):
        dispatch(c, 1, "manage_credit", {"action": "add_customer", "customer_name": nm, "phone": ph, "credit_limit": 5000})
    return c


def sell(c, day, qty, item="Cheeni 1 kg", **kw):
    dispatch(c, 1, "record_sale", {"kind": "cash", "items": [{"name": item, "qty": qty}], "confirmed": True, **kw},
             datetime.combine(day, datetime.min.time()).replace(hour=11))


def history(c, spike_on=None):
    for k in range(40, 0, -1):
        d = TODAY - timedelta(days=k)
        sell(c, d, 4 + (k % 3))
        sell(c, d, 1 + (k % 2), "Tapal Danedar patti")
        if spike_on and d == spike_on:
            sell(c, d, 90)


def no_models(monkeypatch, tmp_path):
    monkeypatch.setattr(insights, "MODELS", tmp_path)


def test_all_model_files_load_and_registry_complete():
    reg = insights.model_registry()
    assert len(reg) == 7 and all(r["file_present"] for r in reg)
    assert all(r["trained_on"] == "synthetic" for r in reg)
    for f in ("risk_model", "anomaly_model", "segment_model", "price_model", "sales_total"):
        assert insights._load(f + ".joblib") is not None
    assert not any("expiry" in r["name"].lower() for r in reg)


def test_sales_forecast_shape_and_band(conn):
    history(conn)
    r = insights.sales_forecast(conn, 1, TODAY)
    assert len(r["days"]) == 7 and r["total"] > 0
    assert all(d["lower"] <= d["expected"] <= d["upper"] for d in r["days"])
    assert r["method"] != "moving_average"


def test_sales_forecast_fallback_without_models(conn, monkeypatch, tmp_path):
    history(conn)
    no_models(monkeypatch, tmp_path)
    r = insights.sales_forecast(conn, 1, TODAY)
    assert len(r["days"]) == 7 and r["total"] > 0 and r["method"] == "items_moving_average"


@pytest.mark.parametrize("models", [True, False])
def test_anomaly_flags_injected_spike(conn, monkeypatch, tmp_path, models):
    spike = TODAY - timedelta(days=9)
    history(conn, spike_on=spike)
    if not models:
        no_models(monkeypatch, tmp_path)
    r = insights.anomalies(conn, 1, TODAY)
    assert r["method"] == ("isolation_forest" if models else "rules")
    days = [f["day"] for f in r["flagged"]]
    assert spike.isoformat() in days
    assert r["flagged"][0]["day"] == spike.isoformat() and r["flagged"][0]["reasons"]


def test_anomaly_needs_history(conn):
    sell(conn, TODAY - timedelta(days=1), 2)
    assert insights.anomalies(conn, 1, TODAY)["method"] == "not_enough_history"


@pytest.mark.parametrize("models", [True, False])
def test_segments_cover_every_customer(conn, monkeypatch, tmp_path, models):
    if not models:
        no_models(monkeypatch, tmp_path)
    for k in range(60, 0, -2):                                   # Ali: long, regular history
        sell(conn, TODAY - timedelta(days=k), 3, customer_name="Ali")
    sell(conn, TODAY - timedelta(days=80), 3, customer_name="Bilal")   # Bilal: old, stopped coming
    for k in (50, 40, 30, 20, 10):
        sell(conn, TODAY - timedelta(days=k), 1, customer_name="Chand")
    out = insights.segments(conn, 1, TODAY)
    assert {r["name"] for r in out} == {"Ali", "Bilal", "Chand"}
    assert all(r["segment"] in ("loyal", "regular", "at_risk", "new") for r in out)
    assert {r["name"]: r["segment"] for r in out}["Bilal"] != "loyal"


def test_new_customer_without_purchases_is_new(conn):
    assert all(r["segment"] == "new" for r in insights.segments(conn, 1, TODAY))


@pytest.mark.parametrize("models", [True, False])
def test_price_never_below_cost(conn, monkeypatch, tmp_path, models):
    if not models:
        no_models(monkeypatch, tmp_path)
    history(conn)
    dispatch(conn, 1, "update_inventory", {"name": "Cheeni 1 kg", "sale_price": 150, "unit_cost": 149})
    for r in insights.price_suggestions(conn, 1, TODAY, min_gain=0.0):
        assert r["suggested_price"] >= r["cost"] * 1.03 - 1e-9
        assert r["suggested_price"] <= (150 if r["item"] == "Cheeni 1 kg" else 450) * 1.1 + 1
        assert r["expected_gain"] >= 0


def test_price_skips_items_without_cost(conn):
    history(conn)
    dispatch(conn, 1, "update_inventory", {"name": "Namak", "sale_price": 60, "unit_cost": 0, "add_stock": 10})
    assert all(r["item"] != "Namak" for r in insights.price_suggestions(conn, 1, TODAY, min_gain=0.0))


def test_risk_model_predicts_sensible_classes():
    b = insights._load("risk_model.joblib")
    import pandas as pd
    good = pd.DataFrame([[0, 3000, 0.0, 3, 1.0, 9, 0]], columns=b["features"])
    bad = pd.DataFrame([[4200, 3000, 1.4, 80, 0.1, 1, 4]], columns=b["features"])
    assert b["classes"][int(b["model"].predict(good)[0])] == "Safe"
    assert b["classes"][int(b["model"].predict(bad)[0])] == "High"


def test_fresh_udhaar_is_not_high_risk(conn):
    """Limit 5,000, Rs 620 udhaar taken today, nothing repaid yet: Safe, and no scary reasons."""
    dispatch(conn, 1, "record_sale", {"kind": "credit", "customer_name": "Ali", "confirmed": True,
                                      "items": [{"name": "Cheeni 1 kg", "qty": 4}]},
             datetime.combine(TODAY, datetime.min.time()).replace(hour=11))
    r = next(x for x in insights.customer_risk(conn, 1, TODAY) if x["name"] == "Ali")
    f = r["features"]
    assert f["balance"] == 620 and f["days_since_payment"] == 0 and f["repay_ratio"] == 1.0
    assert r["risk"] == "Safe" and r["reasons"] == ["Hisab theek chal raha hai"]


def test_old_unpaid_udhaar_still_counts(conn):
    old = datetime.combine(TODAY - timedelta(days=50), datetime.min.time()).replace(hour=11)
    dispatch(conn, 1, "record_sale", {"kind": "credit", "customer_name": "Bilal", "confirmed": True,
                                      "items": [{"name": "Cheeni 1 kg", "qty": 20}]}, old)
    f = next(x for x in insights.customer_risk(conn, 1, TODAY) if x["name"] == "Bilal")["features"]
    assert f["days_since_payment"] == 50 and f["repay_ratio"] == 0.0 and f["late_events"] == 1
