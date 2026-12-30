"""Synthetic data generators. Everything here is FAKE, made for demo and training.
State this clearly in the report: the models are trained on synthetic data, not real shop records."""
import numpy as np
import pandas as pd

RNG_SEED = 42


SKUS = [
    "Cheeni 1 kg", "Aata 5 kg", "Tapal Danedar patti", "Cooking oil 1 L", "Chawal 1 kg", "Daal Masoor 1 kg",
    "Daal Chana 1 kg", "Namak 800 g", "Doodh 1 L", "Bread", "Anday dozen", "Surf Excel 1 kg", "Lux soap",
    "Lifebuoy soap", "Biscuit pack", "Rusk", "Sooji 1 kg", "Besan 500 g", "Lal mirch 200 g", "Haldi 200 g",
    "Chai whitener", "Maggi noodles", "Ghee 1 kg", "Matches", "Candle pack",
]  # 25 staple SKUs, as in the proposal


def make_credit_customers(n: int = 80, seed: int = RNG_SEED) -> pd.DataFrame:
    """One row per customer. Label: 0 Safe, 1 Medium, 2 High default risk."""
    rng = np.random.default_rng(seed)
    credit_limit = rng.choice([500, 1000, 1500, 2000, 3000, 5000], n)
    limit_use = np.clip(rng.beta(2, 3, n) * 1.3, 0, 1.4)             # balance / limit
    balance = (limit_use * credit_limit).round()
    days_since_payment = rng.integers(0, 90, n)
    repay_ratio = np.clip(rng.beta(3, 2, n), 0, 1)                    # share of past udhaar repaid
    purchases_30d = rng.poisson(6, n)
    late_events = rng.poisson(1.2, n)
    # hidden rule + noise so the model has something real but imperfect to learn
    score = (1.8 * limit_use + 0.025 * days_since_payment - 2.2 * repay_ratio + 0.25 * late_events
             - 0.03 * purchases_30d + rng.normal(0, 0.35, n))
    lo, hi = np.quantile(score, [0.55, 0.85])
    label = np.where(score < lo, 0, np.where(score < hi, 1, 2))
    return pd.DataFrame({
        "balance": balance, "credit_limit": credit_limit, "limit_use": limit_use.round(3),
        "days_since_payment": days_since_payment, "repay_ratio": repay_ratio.round(3),
        "purchases_30d": purchases_30d, "late_events": late_events, "risk": label,
    })


def make_daily_sales(skus=SKUS, days: int = 90, seed: int = RNG_SEED) -> pd.DataFrame:
    """Daily units sold per SKU (25 SKUs x 90 days = 2,250 rows) with a weekly pattern and a slow trend."""
    rng = np.random.default_rng(seed)
    dates = pd.date_range("2026-09-15", periods=days, freq="D")
    rows = []
    for i, sku in enumerate(skus):
        base = float(rng.choice([2.0, 3.0, 4.0, 6.0, 8.0]))
        week = np.array([0.9, 0.9, 0.95, 1.0, 1.2, 1.4, 1.1])
        for k, d in enumerate(dates):
            mean = base * week[d.dayofweek] * (1 + 0.002 * k)
            rows.append({"date": d, "sku": sku, "units": int(rng.poisson(mean))})
    return pd.DataFrame(rows)


def make_baskets(n: int = 3000, seed: int = RNG_SEED) -> list[list[str]]:
    """Shopping baskets with a few built-in 'go together' pairs."""
    rng = np.random.default_rng(seed)
    items = ["Cheeni 1 kg", "Chai patti", "Doodh", "Bread", "Aata 5 kg", "Cooking oil 1 L",
             "Daal", "Chawal", "Namak", "Biscuit"]
    pairs = [("Cheeni 1 kg", "Chai patti", 0.7), ("Aata 5 kg", "Cooking oil 1 L", 0.55),
             ("Doodh", "Bread", 0.5), ("Daal", "Chawal", 0.45)]
    baskets = []
    for _ in range(n):
        b = set(rng.choice(items, size=rng.integers(1, 4), replace=False))
        for a, c, p in pairs:
            if a in b and rng.random() < p:
                b.add(c)
        baskets.append(sorted(b))
    return baskets


# ====================================================================== more synthetic generators (all FAKE)
SKU_PRICES = {  # rough Rs. prices used only to turn synthetic units into synthetic revenue
    "Cheeni 1 kg": 155, "Aata 5 kg": 1020, "Tapal Danedar patti": 450, "Cooking oil 1 L": 520, "Chawal 1 kg": 290,
    "Daal Masoor 1 kg": 300, "Daal Chana 1 kg": 270, "Namak 800 g": 60, "Doodh 1 L": 220, "Bread": 120,
    "Anday dozen": 330, "Surf Excel 1 kg": 600, "Lux soap": 110, "Lifebuoy soap": 100, "Biscuit pack": 50,
    "Rusk": 140, "Sooji 1 kg": 180, "Besan 500 g": 190, "Lal mirch 200 g": 260, "Haldi 200 g": 240,
    "Chai whitener": 380, "Maggi noodles": 70, "Ghee 1 kg": 1100, "Matches": 10, "Candle pack": 60,
}


def make_credit_snapshots(n_customers: int = 80, months: int = 10, seed: int = RNG_SEED) -> pd.DataFrame:
    """Monthly snapshots per customer (n_customers x months rows) with a customer_id column, so the
    train/test split can be done BY CUSTOMER. Label: 0 Safe, 1 Medium, 2 High. Same hidden rule + noise as
    make_credit_customers; each customer has stable traits (reliability, usage) that drift a little each month."""
    rng = np.random.default_rng(seed)
    rows = []
    for cid in range(n_customers):
        limit = int(rng.choice([500, 1000, 1500, 2000, 3000, 5000]))
        reliab = float(rng.beta(3, 2))                 # how reliably this person repays
        util = float(rng.beta(2, 3) * 1.2)             # how much of the limit they usually use
        buy = float(rng.uniform(3, 10))                # shopping frequency
        for m in range(months):
            limit_use = float(np.clip(util + rng.normal(0, 0.12), 0, 1.4))
            repay = float(np.clip(reliab + rng.normal(0, 0.12), 0, 1))
            days = int(np.clip((1 - reliab) * 70 + rng.normal(0, 15), 0, 90))
            purchases = int(rng.poisson(buy))
            late = int(rng.poisson(max(0.05, 2.4 * (1 - reliab))))
            score = (1.8 * limit_use + 0.025 * days - 2.2 * repay + 0.25 * late - 0.03 * purchases
                     + rng.normal(0, 0.35))
            rows.append({"customer_id": cid, "month": m, "balance": round(limit_use * limit),
                         "credit_limit": limit, "limit_use": round(limit_use, 3), "days_since_payment": days,
                         "repay_ratio": round(repay, 3), "purchases_30d": purchases, "late_events": late,
                         "score": score})
    df = pd.DataFrame(rows)
    lo, hi = np.quantile(df["score"], [0.55, 0.85])
    df["risk"] = np.where(df["score"] < lo, 0, np.where(df["score"] < hi, 1, 2))
    return df.drop(columns=["score"])


def make_shop_revenue(days: int = 420, seed: int = RNG_SEED) -> pd.Series:
    """One synthetic shop's daily revenue (Rs.): weekly pattern, slow trend, month-start/payday bump, noise."""
    rng = np.random.default_rng(seed)
    dates = pd.date_range("2025-10-01", periods=days, freq="D")
    week = np.array([0.9, 0.9, 0.95, 1.0, 1.2, 1.4, 1.1])
    base = 24000.0
    vals = []
    for k, d in enumerate(dates):
        bump = 1.15 if d.day in (1, 2, 3, 28, 29, 30) else 1.0
        mean = base * week[d.dayofweek] * (1 + 0.0008 * k) * bump
        vals.append(max(0.0, rng.normal(mean, mean * 0.12)))
    return pd.Series(vals, index=dates)


def make_shop_days(days: int = 600, seed: int = RNG_SEED + 1) -> pd.DataFrame:
    """Scale-free daily behaviour features (each value is relative to the shop's own normal) with ~4% injected
    anomalies of 6 kinds. Columns: sales_ratio, n_ratio, basket_ratio, expense_ratio, custom_share, returns_share,
    is_anomaly, kind."""
    rng = np.random.default_rng(seed)
    rows = []
    for _ in range(days):
        s = float(np.exp(rng.normal(0, 0.22)))
        n = float(np.clip(s ** 0.8 * np.exp(rng.normal(0, 0.1)), 0.2, None))
        basket = s / n
        exp_r = float(rng.choice([0.0, 0.03, 0.06, 0.1, 0.18], p=[0.35, 0.25, 0.2, 0.15, 0.05]))
        custom = float(np.clip(rng.beta(1, 14), 0, 1))
        ret = float(rng.choice([0.0, 0.0, 0.0, 0.04, 0.08], p=[0.5, 0.2, 0.15, 0.1, 0.05]))
        kind = "normal"
        if rng.random() < 0.04:
            kind = str(rng.choice(["sales_spike", "sales_crash", "big_basket", "expense_spike", "custom_prices", "returns_burst"]))
            if kind == "sales_spike":
                s, n = s * rng.uniform(2.8, 5), n * rng.uniform(2.2, 4); basket = s / n
            elif kind == "sales_crash":
                s, n = s * rng.uniform(0.05, 0.3), n * rng.uniform(0.05, 0.3); basket = s / n
            elif kind == "big_basket":
                basket = basket * rng.uniform(3.5, 7); s = basket * n
            elif kind == "expense_spike":
                exp_r = float(rng.uniform(0.7, 1.6))
            elif kind == "custom_prices":
                custom = float(rng.uniform(0.55, 0.95))
            else:
                ret = float(rng.uniform(0.3, 0.6))
        rows.append({"sales_ratio": s, "n_ratio": n, "basket_ratio": basket, "expense_ratio": exp_r,
                     "custom_share": custom, "returns_share": ret, "is_anomaly": int(kind != "normal"), "kind": kind})
    return pd.DataFrame(rows)


def make_rfm_customers(n: int = 480, seed: int = RNG_SEED + 2) -> pd.DataFrame:
    """Recency (days since last purchase), frequency (purchases in 90 d), monetary (Rs. in 90 d) for 4 archetypes."""
    rng = np.random.default_rng(seed)
    spec = {  # archetype: (recency mean, freq mean, spend per visit mean, share)
        "loyal": (4, 30, 420, 0.25), "regular": (14, 11, 300, 0.35), "at_risk": (58, 5, 280, 0.25), "new": (6, 2.5, 220, 0.15)}
    rows = []
    for name, (r, f, spend, share) in spec.items():
        for _ in range(int(n * share)):
            rec = float(np.clip(rng.normal(r, max(2, r * 0.35)), 0, 90))
            freq = int(max(1, rng.poisson(f)))
            mon = float(freq * np.clip(rng.normal(spend, spend * 0.25), 60, None))
            rows.append({"recency": rec, "frequency": freq, "monetary": mon, "archetype": name})
    return pd.DataFrame(rows).sample(frac=1, random_state=seed).reset_index(drop=True)


def make_price_demand(n: int = 8000, seed: int = RNG_SEED + 4) -> pd.DataFrame:
    """Synthetic price experiments: staples (high volume, low price) are price-inelastic, luxury items elastic.
    log_ratio = log(units at tried price / units at reference price)."""
    rng = np.random.default_rng(seed)
    rows = []
    for _ in range(n):
        staple = rng.random() < 0.5
        if staple:
            base = float(np.exp(rng.uniform(np.log(2), np.log(12)))); ref = float(np.exp(rng.uniform(np.log(30), np.log(350))))
            e = float(rng.uniform(0.4, 0.95))
        else:
            base = float(np.exp(rng.uniform(np.log(0.3), np.log(5)))); ref = float(np.exp(rng.uniform(np.log(80), np.log(1200))))
            e = float(rng.uniform(1.1, 2.3))
        lr = float(rng.uniform(np.log(0.85), np.log(1.18)))        # tried price / reference price
        noise = float(rng.normal(0, 0.06))
        rows.append({"lr": lr, "log_base": float(np.log(base + 0.5)), "log_price": float(np.log(ref)),
                     "true_elasticity": e, "y": -e * lr + noise})
    return pd.DataFrame(rows)
