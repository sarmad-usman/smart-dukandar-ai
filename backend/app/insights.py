"""Insights computed from the shop's REAL rows: credit risk, 7-day demand, reorder list, combo deals.

Each function uses the trained model file from ml/models/ when it exists and falls back to a plain, explainable
rule (or moving average) when it does not, so the app works before and after the owner trains the models.
Every result says which method produced it ("method"). The models were trained on SYNTHETIC data."""
import json
import math
from collections import defaultdict
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Optional

from ml.apriori import apriori_pairs

MODELS = Path(__file__).resolve().parent.parent / "ml" / "models"
RISK_FEATURES = ["balance", "credit_limit", "limit_use", "days_since_payment", "repay_ratio", "purchases_30d", "late_events"]
LABELS = ["Safe", "Medium", "High"]


_MODEL_CACHE: dict = {}


def _load(name: str):
    """Load a model file once and keep it in memory. Pasting a new file into ml/models/ is picked up
    automatically because the cache is keyed on the file's modification time."""
    path = MODELS / name
    try:
        stamp = path.stat().st_mtime_ns
    except OSError:
        return None
    hit = _MODEL_CACHE.get(name)
    if hit and hit[0] == stamp:
        return hit[1]
    try:
        import joblib
        obj = joblib.load(path)
    except Exception:
        return None
    # Single-thread inference: tiny inputs are slower with a thread pool, and many requests run in parallel anyway.
    for m in ([obj] + ([obj.get("model")] if isinstance(obj, dict) else [])):
        if m is not None and hasattr(m, "n_jobs"):
            try:
                m.n_jobs = 1
            except Exception:
                pass
    _MODEL_CACHE[name] = (stamp, obj)
    return obj


# ------------------------------------------------------------------ credit risk
DUE_DAYS = 30   # udhaar younger than this is not counted as overdue


def risk_features(conn, shop_id: int, customer, today: Optional[date] = None) -> dict:
    today = today or date.today()
    rows = conn.execute("SELECT kind, amount, created_at FROM credit_ledger WHERE shop_id = ? AND customer_id = ? "
                        "ORDER BY created_at, id", (shop_id, customer["id"])).fetchall()
    udhaar = [(r["created_at"], r["amount"]) for r in rows if r["kind"] == "udhaar"]
    total_udhaar = sum(a for _, a in udhaar)
    settled = sum(r["amount"] for r in rows if r["kind"] in ("payment", "return"))
    balance = max(0, total_udhaar - settled)
    limit = customer["credit_limit"] or 0
    limit_use = round(balance / limit, 3) if limit else (1.4 if balance else 0.0)
    pays = [r["created_at"] for r in rows if r["kind"] == "payment"]
    ref = max(pays) if pays else (udhaar[0][0] if udhaar else None)
    days_since = min(90, (today - datetime.fromisoformat(ref).date()).days) if ref else 0
    # Grace period: an udhaar is only "due" after DUE_DAYS. Fresh udhaar must not look like a bad payer.
    age = lambda ts: (today - datetime.fromisoformat(ts).date()).days
    left = settled
    open_ages = []                      # ages of udhaar entries still unpaid (payments cover the oldest first)
    for ts, amt in udhaar:
        if left >= amt:
            left -= amt
            continue
        left = 0
        open_ages.append(age(ts))
    days_since = min(days_since, max(open_ages)) if open_ages else 0
    due = sum(a for ts, a in udhaar if age(ts) > DUE_DAYS)
    repay = round(min(1.0, settled / due), 3) if due else 1.0       # nothing due yet: nothing to repay yet
    since = (today - timedelta(days=30)).isoformat()
    purchases = conn.execute("SELECT COUNT(*) c FROM sales WHERE shop_id = ? AND customer_id = ? AND status = 'ok' "
                             "AND created_at >= ?", (shop_id, customer["id"], since)).fetchone()["c"]
    # late_events: udhaar entries older than 30 days that payments/returns (applied oldest first) have not covered
    left, late = settled, 0
    for ts, amt in udhaar:
        if left >= amt:
            left -= amt
            continue
        left = 0
        if (today - datetime.fromisoformat(ts).date()).days > 30:
            late += 1
    return {"balance": balance, "credit_limit": limit, "limit_use": limit_use, "days_since_payment": days_since,
            "repay_ratio": repay, "purchases_30d": purchases, "late_events": late}


def _rule_risk(f: dict) -> str:
    score = (1.8 * f["limit_use"] + 0.025 * f["days_since_payment"] - 2.2 * f["repay_ratio"]
             + 0.25 * f["late_events"] - 0.03 * f["purchases_30d"])
    return "Safe" if score < 0.9 else ("Medium" if score < 1.6 else "High")


def _reasons(f: dict) -> list[str]:
    out = []
    if f["limit_use"] >= 0.9:
        out.append("Limit lagbhag poori ho chuki hai")
    if f["days_since_payment"] >= 30:
        out.append(f"{f['days_since_payment']} din se koi wasooli nahi")
    if f["late_events"]:
        out.append(f"{f['late_events']} purana udhaar abhi baqi hai")
    if f["repay_ratio"] < 0.5 and f["balance"]:
        out.append("Ab tak aadha se kam udhaar wapas kiya")
    return out or ["Hisab theek chal raha hai"]


def customer_risk(conn, shop_id: int, today: Optional[date] = None) -> list[dict]:
    bundle = _load("risk_model.joblib")
    out = []
    for c in conn.execute("SELECT * FROM customers WHERE shop_id = ? ORDER BY name", (shop_id,)).fetchall():
        f = risk_features(conn, shop_id, c, today)
        if f["balance"] == 0 and f["late_events"] == 0:
            label, method = "Safe", "no_balance"
        elif bundle is not None:
            import pandas as pd
            row = pd.DataFrame([[f[k] for k in bundle["features"]]], columns=bundle["features"])
            label, method = bundle["classes"][int(bundle["model"].predict(row)[0])], "random_forest"
        else:
            label, method = _rule_risk(f), "rules"
        out.append({"customer_id": c["code"], "name": c["name"], "risk": label, "method": method,
                    "balance": f["balance"], "reasons": _reasons(f), "features": f})
    order = {"High": 0, "Medium": 1, "Safe": 2}
    return sorted(out, key=lambda r: (order[r["risk"]], -r["balance"]))


# ------------------------------------------------------------------ demand forecast and reorder
def _daily_units(conn, shop_id: int, item: str, today: date, days: int) -> list[float]:
    start = today - timedelta(days=days)
    rows = conn.execute(
        """SELECT substr(s.created_at,1,10) d, SUM(si.qty) q FROM sale_items si JOIN sales s ON s.id = si.sale_id
           WHERE s.shop_id = ? AND si.item_name = ? AND s.status = 'ok' AND s.created_at >= ? GROUP BY d""",
        (shop_id, item, start.isoformat())).fetchall()
    got = {r["d"]: r["q"] for r in rows}
    return [float(got.get((start + timedelta(days=i)).isoformat(), 0)) for i in range(days)]


def _forecast_daily(conn, shop_id: int, item: str, today: date) -> tuple[list[float], str]:
    """7 daily unit forecasts for one item (Ridge model if its file exists, else moving average)."""
    hist = _daily_units(conn, shop_id, item, today, 28)
    bundle = _load(f"forecast_{item.replace(' ', '_')}.joblib")
    if bundle is not None and sum(hist) > 0:
        try:
            import numpy as np
            lags, model = bundle["lags"], bundle["model"]
            h, out = list(hist), []
            for k in range(1, 8):
                dow = (today + timedelta(days=k - 1)).weekday()
                x = np.concatenate([h[-lags:], np.eye(7)[dow]]).reshape(1, -1)
                p = max(0.0, float(model.predict(x)[0]))
                h.append(p)
                out.append(p)
            return out, "ridge"
        except Exception:
            pass
    return [sum(hist[-14:]) / 14] * 7, "moving_average"


def forecast_7d(conn, shop_id: int, item: str, today: Optional[date] = None) -> dict:
    today = today or date.today()
    daily, method = _forecast_daily(conn, shop_id, item, today)
    return {"item": item, "expected_7d": round(sum(daily), 1), "method": method}


def reorder_suggestions(conn, shop_id: int, today: Optional[date] = None) -> list[dict]:
    out = []
    for r in conn.execute("SELECT * FROM inventory WHERE shop_id = ? ORDER BY name", (shop_id,)).fetchall():
        fc = forecast_7d(conn, shop_id, r["name"], today)
        need = max(0, math.ceil(fc["expected_7d"] - r["stock"]))
        if need == 0:
            continue
        per_day = fc["expected_7d"] / 7
        out.append({"item": r["name"], "stock": r["stock"], "expected_7d": fc["expected_7d"], "suggested_qty": need,
                    "days_left": round(r["stock"] / per_day, 1) if per_day else None,
                    "est_cost": need * r["unit_cost"], "method": fc["method"]})
    return sorted(out, key=lambda x: (x["days_left"] is None, x["days_left"] or 0))


# ------------------------------------------------------------------ combo deals
def combos(conn, shop_id: int, min_sales: int = 30, top: int = 5) -> dict:
    sales = conn.execute("SELECT id FROM sales WHERE shop_id = ? AND status = 'ok'", (shop_id,)).fetchall()
    if len(sales) >= min_sales:
        baskets = defaultdict(set)
        for r in conn.execute("SELECT si.sale_id, si.item_name FROM sale_items si JOIN sales s ON s.id = si.sale_id "
                              "WHERE s.shop_id = ? AND s.status = 'ok'", (shop_id,)):
            baskets[r["sale_id"]].add(r["item_name"])
        rules = [r for r in apriori_pairs([sorted(b) for b in baskets.values()], 0.05, 0.4) if r["lift"] > 1.1]
        if rules:
            return {"source": "your_sales", "rules": rules[:top]}
    path = MODELS / "rules.json"
    rules = json.loads(path.read_text()) if path.exists() else []
    return {"source": "synthetic_demo" if rules else "none", "rules": rules[:top]}


# ====================================================================== sales forecast (dashboard chart)
def _daily_revenue(conn, shop_id: int, today: date, days: int = 28) -> list[float]:
    start = today - timedelta(days=days)
    rows = conn.execute("SELECT substr(created_at,1,10) d, SUM(total) t FROM sales WHERE shop_id = ? AND status = 'ok' "
                        "AND created_at >= ? GROUP BY d", (shop_id, start.isoformat())).fetchall()
    got = {r["d"]: r["t"] for r in rows}
    return [float(got.get((start + timedelta(days=i)).isoformat(), 0)) for i in range(days)]


def sales_forecast(conn, shop_id: int, today: Optional[date] = None) -> dict:
    """Next 7 days of revenue: per-item Ridge forecasts x price, blended with a scale-free total-revenue Ridge."""
    today = today or date.today()
    items = conn.execute("SELECT name, sale_price FROM inventory WHERE shop_id = ?", (shop_id,)).fetchall()
    by_item, methods = [0.0] * 7, set()
    for r in items:
        daily, m = _forecast_daily(conn, shop_id, r["name"], today)
        methods.add(m)
        for k in range(7):
            by_item[k] += daily[k] * r["sale_price"]
    hist = _daily_revenue(conn, shop_id, today)
    total_model = _load("sales_total.joblib")
    rel_std, series, method = 0.25, by_item, "items_" + ("ridge" if "ridge" in methods else "moving_average")
    if total_model is not None and sum(1 for v in hist if v > 0) >= 14:
        try:
            from ml.features import norm_lag_row
            h, tot = list(hist), []
            for k in range(7):
                x, scale = norm_lag_row(h, (today + timedelta(days=k)).weekday(), total_model["lags"])
                p = max(0.0, float(total_model["model"].predict(x.reshape(1, -1))[0]) * scale)
                tot.append(p)
                h.append(p)
            series = [(a + b) / 2 if a > 0 else b for a, b in zip(by_item, tot)]
            rel_std, method = max(0.1, total_model.get("rel_std", 0.25)), "ridge_items+total_blend"
        except Exception:
            pass
    elif sum(hist) > 0 and sum(by_item) == 0:
        series, method = [sum(hist[-14:]) / 14] * 7, "moving_average"
    days = []
    for k, v in enumerate(series):
        band = 1.28 * rel_std * v
        days.append({"date": (today + timedelta(days=k)).isoformat(), "expected": round(v), "lower": round(max(0, v - band)),
                     "upper": round(v + band)})
    return {"days": days, "total": sum(d["expected"] for d in days), "method": method, "trained_on": "synthetic"}


# ====================================================================== anomaly detection
def _day_rows(conn, shop_id: int, today: date, window: int = 90) -> list[dict]:
    start = (today - timedelta(days=window)).isoformat()
    sales = {r["d"]: r for r in conn.execute(
        "SELECT substr(created_at,1,10) d, SUM(total) t, COUNT(*) n FROM sales WHERE shop_id = ? AND status = 'ok' "
        "AND created_at >= ? GROUP BY d", (shop_id, start))}
    custom = {r["d"]: r for r in conn.execute(
        "SELECT substr(s.created_at,1,10) d, SUM(CASE WHEN si.price_source='custom' THEN 1 ELSE 0 END) c, COUNT(*) n FROM sale_items si "
        "JOIN sales s ON s.id = si.sale_id WHERE s.shop_id = ? AND s.status = 'ok' AND s.created_at >= ? GROUP BY d",
        (shop_id, start))}
    exps = {r["d"]: r["t"] for r in conn.execute(
        "SELECT substr(created_at,1,10) d, SUM(amount) t FROM expenses WHERE shop_id = ? AND created_at >= ? GROUP BY d",
        (shop_id, start))}
    rets = {r["d"]: r["n"] for r in conn.execute(
        "SELECT substr(created_at,1,10) d, COUNT(*) n FROM sale_returns WHERE shop_id = ? AND created_at >= ? GROUP BY d",
        (shop_id, start))}
    out = []
    for d, r in sorted(sales.items()):
        c = custom.get(d)
        out.append({"day": d, "sales": r["t"], "n": r["n"], "basket": r["t"] / r["n"], "expenses": exps.get(d, 0),
                    "custom_share": (c["c"] / c["n"]) if c and c["n"] else 0.0, "returns_share": min(1.0, rets.get(d, 0) / r["n"])})
    return out


def _median(v):
    v = sorted(v)
    return v[len(v) // 2] if v else 0.0


_REASONS = [
    ("sales_ratio", lambda x: x > 2.5, "Aaj ki sale normal se {x:.1f} guna zyada"),
    ("sales_ratio", lambda x: x < 0.35, "Aaj ki sale normal se bohat kam"),
    ("basket_ratio", lambda x: x > 2.5, "Ek bill normal se bohat bara ({x:.1f} guna)"),
    ("expense_ratio", lambda x: x > 0.6, "Kharcha aam sale ke muqable bohat zyada"),
    ("custom_share", lambda x: x > 0.5, "Bohat si cheezein custom qeemat par bechi gayin"),
    ("returns_share", lambda x: x > 0.25, "Is din returns bohat zyada hue"),
]


def anomalies(conn, shop_id: int, today: Optional[date] = None, min_days: int = 10) -> dict:
    """Unusual days in the last 90 days (sale spike or crash, huge bills, odd expenses, many custom prices, returns)."""
    today = today or date.today()
    rows = _day_rows(conn, shop_id, today)
    if len(rows) < min_days:
        return {"flagged": [], "method": "not_enough_history", "days_checked": len(rows), "trained_on": "synthetic"}
    med_s, med_n = _median([r["sales"] for r in rows]) or 1.0, _median([r["n"] for r in rows]) or 1.0
    med_b = _median([r["basket"] for r in rows]) or 1.0
    feats = []
    for r in rows:
        feats.append({"sales_ratio": r["sales"] / med_s, "n_ratio": r["n"] / med_n, "basket_ratio": r["basket"] / med_b,
                      "expense_ratio": r["expenses"] / med_s, "custom_share": r["custom_share"], "returns_share": r["returns_share"]})
    bundle = _load("anomaly_model.joblib")
    if bundle is not None:
        import pandas as pd
        X = pd.DataFrame([[f[k] for k in bundle["features"]] for f in feats], columns=bundle["features"])
        flags, scores, method = bundle["model"].predict(X) == -1, -bundle["model"].score_samples(X), "isolation_forest"
    else:   # transparent fallback: a day is odd when any ratio is far outside the normal range
        flags = [any(cond(f[k]) for k, cond, _ in _REASONS) for f in feats]
        scores, method = [max(f["sales_ratio"], 1 / max(f["sales_ratio"], 0.01)) for f in feats], "rules"
    flagged = []
    for r, f, flag, sc in zip(rows, feats, flags, scores):
        if not flag:
            continue
        why = [msg.format(x=f[k]) for k, cond, msg in _REASONS if cond(f[k])] or ["Din ka pattern aam dino se alag hai"]
        flagged.append({"day": r["day"], "sales": r["sales"], "score": round(float(sc), 3), "reasons": why})
    flagged.sort(key=lambda x: -x["score"])
    return {"flagged": flagged, "method": method, "days_checked": len(rows), "trained_on": "synthetic"}


# ====================================================================== customer segments
def segments(conn, shop_id: int, today: Optional[date] = None) -> list[dict]:
    """loyal / regular / at_risk / new for EVERY customer (KMeans on recency, frequency, spend)."""
    today = today or date.today()
    since = (today - timedelta(days=90)).isoformat()
    bundle = _load("segment_model.joblib")
    out, pending = [], []
    for c in conn.execute("SELECT * FROM customers WHERE shop_id = ? ORDER BY name", (shop_id,)).fetchall():
        r = conn.execute("SELECT MIN(created_at) first, MAX(created_at) last, COUNT(*) n, COALESCE(SUM(total),0) t FROM sales "
                         "WHERE shop_id = ? AND customer_id = ? AND status = 'ok'", (shop_id, c["id"])).fetchone()
        base = {"customer_id": c["code"], "name": c["name"]}
        if not r["n"]:
            out.append({**base, "segment": "new", "reason": "Abhi tak koi kharidari nahi", "method": "rules"})
            continue
        first = datetime.fromisoformat(r["first"]).date()
        last = datetime.fromisoformat(r["last"]).date()
        rec = (today - last).days
        recent = conn.execute("SELECT COUNT(*) n, COALESCE(SUM(total),0) t FROM sales WHERE shop_id = ? AND customer_id = ? "
                              "AND status = 'ok' AND created_at >= ?", (shop_id, c["id"], since)).fetchone()
        if (today - first).days <= 30 and r["n"] <= 3:
            out.append({**base, "segment": "new", "recency_days": rec, "purchases_90d": recent["n"], "spend_90d": recent["t"],
                        "reason": "Pehli kharidari 30 din ke andar", "method": "rules"})
            continue
        pending.append((base, rec, max(1, recent["n"]) if recent["n"] else 0, recent["t"]))
    if pending:
        import numpy as np
        from ml.features import rfm_matrix
        if bundle is not None:
            Z = bundle["scaler"].transform(rfm_matrix(*map(np.array, zip(*[(p[1], p[2], p[3]) for p in pending]))))
            labels = [bundle["labels"][int(k)] for k in bundle["model"].predict(Z)]
            method = "kmeans"
        else:
            labels = ["at_risk" if p[1] > 45 else "loyal" if p[2] >= 15 else "regular" for p in pending]
            method = "rules"
        for (base, rec, n, t), lab in zip(pending, labels):
            out.append({**base, "segment": lab, "recency_days": rec, "purchases_90d": n, "spend_90d": t,
                        "reason": {"loyal": "Aksar aur zyada kharidta hai", "regular": "Baqaidgi se kharidta hai",
                                   "at_risk": f"{rec} din se nahi aaya", "new": "Kam kharidari, haal hi mein"}[lab], "method": method})
    return sorted(out, key=lambda x: x["customer_id"])


# ====================================================================== price suggestions
def price_suggestions(conn, shop_id: int, today: Optional[date] = None, min_gain: float = 0.02) -> list[dict]:
    """Weekly-profit-maximising price within -10% / +10% of today's price and NEVER below cost (floor cost x 1.03)."""
    import math
    today = today or date.today()
    bundle = _load("price_model.joblib")
    out = []
    for r in conn.execute("SELECT * FROM inventory WHERE shop_id = ? AND unit_cost > 0 AND sale_price > 0", (shop_id,)).fetchall():
        price, cost = r["sale_price"], r["unit_cost"]
        daily, _ = _forecast_daily(conn, shop_id, r["name"], today)
        base = sum(daily) / 7
        if base <= 0:
            continue
        lo = max(math.ceil(cost * 1.03), math.floor(price * 0.9))
        hi = math.floor(price * 1.1)
        if lo > hi:
            continue
        step = max(1, round(price * 0.01))
        cands = sorted(set(range(lo, hi + 1, step)) | {price} if lo <= price <= hi else set(range(lo, hi + 1, step)))
        if bundle is not None:
            from ml.features import price_row
            lb, lp = math.log(base + 0.5), math.log(price)
            coef = bundle["model"].coef_
            el = -(coef[0] + coef[1] * lb + coef[2] * lp)
            demand = lambda p: base * math.exp(float(sum(c * x for c, x in zip(coef, price_row(math.log(p / price), lb, lp)))))
            method = "ridge_demand_model"
        else:   # rules: assume moderate elasticity 1.0 so only a thin margin is nudged up
            el = 1.0
            demand = lambda p: base * (p / price) ** -1.0
            method = "rules"
        profit = lambda p: (p - cost) * 7 * demand(p)
        now = profit(price)
        best = max(cands, key=profit)
        if best == price or now <= 0 or (profit(best) - now) / now < min_gain:
            continue
        out.append({"item": r["name"], "current_price": price, "suggested_price": best,
                    "change_pct": round((best - price) / price * 100, 1), "cost": cost,
                    "est_elasticity": round(el, 2), "weekly_profit_now": round(now), "weekly_profit_new": round(profit(best)),
                    "expected_gain": round(profit(best) - now), "method": method, "trained_on": "synthetic"})
    return sorted(out, key=lambda x: -x["expected_gain"])


# ====================================================================== model registry (for /ml/models)
REGISTRY = [
    ("Credit risk", "Random Forest", ["risk_model.joblib"], "risk_random_forest", ["holdout_macro_f1", "group_cv5_macro_f1_mean"]),
    ("Item demand forecast", "Ridge regression (per item)", ["forecast_<ITEM>.joblib"], "forecast_ridge", ["summary"]),
    ("Sales total forecast", "Ridge regression (scale free)", ["sales_total.joblib"], "sales_total_ridge", ["mape_7day_total_pct", "mape_daily_pct"]),
    ("Anomaly detection", "Isolation Forest", ["anomaly_model.joblib"], "anomaly_isolation_forest", ["precision", "recall", "f1"]),
    ("Customer segments", "KMeans (RFM)", ["segment_model.joblib"], "segments_kmeans", ["silhouette", "adjusted_rand_vs_true_archetype"]),
    ("Price suggestion", "Ridge log-log demand model", ["price_model.joblib"], "price_ridge", ["r2_log_demand", "elasticity_corr"]),
    ("Combo deals", "Apriori (own implementation)", ["rules.json"], "apriori_n_rules", []),
]


def model_registry() -> list[dict]:
    path = MODELS / "metrics.json"
    metrics = json.loads(path.read_text()) if path.exists() else {}
    out = []
    for name, algo, files, key, wanted in REGISTRY:
        m = metrics.get(key)
        if isinstance(m, dict):
            m = m.get("summary", m) if wanted == ["summary"] else {k: m[k] for k in wanted if k in m}
        present = all(any(MODELS.glob(f.replace("<ITEM>", "*"))) if "<" in f else (MODELS / f).exists() for f in files)
        out.append({"name": name, "algorithm": algo, "files": files, "file_present": present,
                    "trained_on": "synthetic", "metrics": m})
    return out
