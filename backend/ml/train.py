"""Train every ML model of Smart Dukandar AI on SYNTHETIC data and write honest metrics.

Run from the backend folder:   python -m ml.train
Outputs in ml/models/: risk_model.joblib, forecast_<SKU>.joblib x25, sales_total.joblib, anomaly_model.joblib,
segment_model.joblib, price_model.joblib, rules.json, metrics.json
ALL training data is synthetic (ml/synth.py). Real shop data is never used to train.
"""
import json
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
from sklearn.cluster import KMeans
from sklearn.ensemble import IsolationForest, RandomForestClassifier
from sklearn.linear_model import Ridge
from sklearn.metrics import (accuracy_score, adjusted_rand_score, classification_report, confusion_matrix, f1_score,
                             mean_absolute_error, precision_score, r2_score, recall_score, silhouette_score)
from sklearn.model_selection import GridSearchCV, GroupKFold, GroupShuffleSplit, cross_val_score
from sklearn.preprocessing import StandardScaler

from .apriori import apriori_pairs
from .features import (ANOMALY_FEATURES, LAGS, PRICE_FEATURES, RFM_FEATURES, RISK_CLASSES,
                       RISK_FEATURES, norm_lag_row, price_row, rfm_matrix)
from .synth import (SKU_PRICES, make_baskets, make_credit_snapshots, make_daily_sales, make_price_demand, make_rfm_customers, make_shop_days, make_shop_revenue)

OUT = Path(__file__).parent / "models"
DATA_NOTE = "SYNTHETIC (generated in ml/synth.py, not real shop data)"


# ---------------------------------------------------------------- 1. credit default risk (Random Forest)
def train_risk() -> dict:
    """800 monthly snapshots (80 customers x 10 months). Split BY CUSTOMER so the same person never sits in both
    train and test. Hyper-parameters are picked with group cross validation on the training customers only."""
    df = make_credit_snapshots()
    X, y, g = df[RISK_FEATURES], df["risk"], df["customer_id"]
    tr, te = next(GroupShuffleSplit(n_splits=1, test_size=0.2, random_state=42).split(X, y, g))
    grid = GridSearchCV(RandomForestClassifier(n_estimators=250, class_weight="balanced", random_state=42, n_jobs=-1),
                        {"max_depth": [4, 6, 8], "min_samples_leaf": [3, 8, 15]},
                        cv=GroupKFold(5), scoring="f1_macro")
    grid.fit(X.iloc[tr], y.iloc[tr], groups=g.iloc[tr])
    model = grid.best_estimator_
    pred = model.predict(X.iloc[te])
    cv = cross_val_score(RandomForestClassifier(n_estimators=250, class_weight="balanced", random_state=42, n_jobs=-1,
                                                **grid.best_params_), X, y, groups=g, cv=GroupKFold(5), scoring="f1_macro")
    deployed = RandomForestClassifier(n_estimators=250, class_weight="balanced", random_state=42, n_jobs=-1,
                                      **grid.best_params_).fit(X, y)     # final model sees all customers
    joblib.dump({"model": deployed, "features": RISK_FEATURES, "classes": RISK_CLASSES}, OUT / "risk_model.joblib")
    return {
        "n_rows": len(df), "n_customers": int(g.nunique()), "split": "by customer (GroupShuffleSplit 80/20)",
        "test_rows": len(te), "test_customers": int(g.iloc[te].nunique()), "target_macro_f1": 0.82,
        "best_params": grid.best_params_,
        "holdout_macro_f1": round(float(f1_score(y.iloc[te], pred, average="macro")), 3),
        "group_cv5_macro_f1_mean": round(float(cv.mean()), 3), "group_cv5_macro_f1_std": round(float(cv.std()), 3),
        "accuracy": round(float(accuracy_score(y.iloc[te], pred)), 3),
        "majority_baseline_accuracy": round(float(y.iloc[te].value_counts(normalize=True).max()), 3),
        "confusion_matrix_rows_true_Safe_Medium_High": confusion_matrix(y.iloc[te], pred).tolist(),
        "report": classification_report(y.iloc[te], pred, target_names=RISK_CLASSES, output_dict=True),
        "importance": dict(sorted(zip(RISK_FEATURES, (round(float(v), 3) for v in model.feature_importances_)),
                                  key=lambda kv: -kv[1])),
        "note": "Labels come from a hidden rule plus noise (sd 0.35), so there is an irreducible error ceiling.",
    }


# ---------------------------------------------------------------- 2. 7-day stock forecast (Ridge per SKU)
def _lag_frame(units: np.ndarray, dates: pd.DatetimeIndex) -> tuple[np.ndarray, np.ndarray]:
    X, y = [], []
    for t in range(LAGS, len(units)):
        X.append(np.concatenate([units[t - LAGS:t], np.eye(7)[dates[t].dayofweek]]))
        y.append(units[t])
    return np.array(X), np.array(y)


def forecast_next(model: Ridge, history: np.ndarray, last_date: pd.Timestamp, horizon: int = 7) -> list[float]:
    hist = list(history[-LAGS:])
    out = []
    for h in range(1, horizon + 1):
        d = last_date + pd.Timedelta(days=h)
        x = np.concatenate([hist[-LAGS:], np.eye(7)[d.dayofweek]]).reshape(1, -1)
        p = max(0.0, float(model.predict(x)[0]))
        out.append(p)
        hist.append(p)
    return out


def _pick_alpha(units: np.ndarray, dates: pd.DatetimeIndex) -> float:
    """Chronological validation inside the training part only (last 25% of it), never the final test part."""
    X, y = _lag_frame(units, dates)
    cut = int(len(y) * 0.75)
    best, best_err = 1.0, 1e18
    for a in (0.1, 1.0, 5.0, 20.0, 60.0):
        err = mean_absolute_error(y[cut:], Ridge(alpha=a).fit(X[:cut], y[:cut]).predict(X[cut:]))
        if err < best_err:
            best, best_err = a, err
    return best


def train_forecast() -> dict:
    """Temporal 80/20 split per SKU. For every day of the held-out 20% we forecast the next 7 days and compare the
    7-day TOTAL with what really sold (MAPE). Baseline = moving average of the previous 7 days."""
    sales = make_daily_sales()
    results, ape_model, ape_base, ape_daily = {}, [], [], []
    for sku, g in sales.groupby("sku"):
        g = g.sort_values("date")
        units, dates = g["units"].to_numpy(float), pd.DatetimeIndex(g["date"])
        cut = int(len(units) * 0.8)
        alpha = _pick_alpha(units[:cut], dates[:cut])
        model = Ridge(alpha=alpha).fit(*_lag_frame(units[:cut], dates[:cut]))
        e_m, e_b, e_d = [], [], []
        for t in range(cut, len(units) - 7 + 1):
            fc = np.array(forecast_next(model, units[:t], dates[t - 1]))
            actual = units[t:t + 7]
            if actual.sum() > 0:
                e_m.append(abs(fc.sum() - actual.sum()) / actual.sum())
                e_b.append(abs(units[t - 7:t].mean() * 7 - actual.sum()) / actual.sum())
            nz = actual > 0
            e_d.extend((np.abs(fc - actual)[nz] / actual[nz]).tolist())
        ape_model += e_m; ape_base += e_b; ape_daily += e_d
        full = Ridge(alpha=alpha).fit(*_lag_frame(units, dates))
        joblib.dump({"model": full, "lags": LAGS}, OUT / f"forecast_{sku.replace(' ', '_')}.joblib")
        results[sku] = {"alpha": alpha, "mape_7day_total": round(float(np.mean(e_m)) * 100, 1),
                        "mape_baseline": round(float(np.mean(e_b)) * 100, 1)}
    summary = {"target_mape_pct": 18, "split": "temporal 80/20, rolling origin, alpha chosen on a chronological "
               "validation slice of the training part",
               "mape_7day_total_pct": round(float(np.mean(ape_model)) * 100, 1),
               "mape_baseline_moving_avg_pct": round(float(np.mean(ape_base)) * 100, 1),
               "mape_daily_pct": round(float(np.mean(ape_daily)) * 100, 1),
               "skus_where_ridge_beats_baseline": sum(r["mape_7day_total"] < r["mape_baseline"] for r in results.values()),
               "n_skus": len(results)}
    summary["target_met"] = summary["mape_7day_total_pct"] <= 18
    return {"summary": summary, "per_sku": results}


# ---------------------------------------------------------------- 2b. total shop revenue forecast (scale free Ridge)
def train_sales_total() -> dict:
    rev = make_shop_revenue().to_numpy(float)
    dates = pd.date_range("2025-10-01", periods=len(rev), freq="D")

    def frame(lo, hi):
        X, y = [], []
        for t in range(max(lo, LAGS), hi):
            x, scale = norm_lag_row(rev[t - LAGS:t], dates[t].dayofweek)
            X.append(x); y.append(rev[t] / scale)
        return np.array(X), np.array(y)

    cut = int(len(rev) * 0.8)
    m = Ridge(alpha=1.0).fit(*frame(0, cut))

    def roll(model, t):                         # 7 day forecast starting at day t
        h, out = list(rev[t - LAGS:t]), []
        for k in range(7):
            x, scale = norm_lag_row(h, dates[t + k].dayofweek)
            p = max(0.0, float(model.predict(x.reshape(1, -1))[0]) * scale)
            out.append(p); h.append(p)
        return np.array(out)

    e7, eb, ed, resid = [], [], [], []
    for t in range(cut, len(rev) - 7 + 1):
        fc, actual = roll(m, t), rev[t:t + 7]
        e7.append(abs(fc.sum() - actual.sum()) / actual.sum())
        eb.append(abs(rev[t - 7:t].mean() * 7 - actual.sum()) / actual.sum())
        ed.extend((np.abs(fc - actual) / np.maximum(actual, 1)).tolist())
        resid.append((fc - actual) / np.maximum(actual, 1))
    rel_std = float(np.std(np.concatenate(resid)))
    full = Ridge(alpha=1.0).fit(*frame(0, len(rev)))
    joblib.dump({"model": full, "lags": LAGS, "rel_std": rel_std}, OUT / "sales_total.joblib")
    return {"n_days": len(rev), "split": "temporal 80/20", "mape_7day_total_pct": round(float(np.mean(e7)) * 100, 1),
            "mape_baseline_moving_avg_pct": round(float(np.mean(eb)) * 100, 1),
            "mape_daily_pct": round(float(np.mean(ed)) * 100, 1), "daily_rel_std": round(rel_std, 3),
            "target_met": float(np.mean(e7)) * 100 <= 18}


# ---------------------------------------------------------------- 3. anomaly detection (Isolation Forest)
def train_anomaly() -> dict:
    train = make_shop_days(seed=101)
    test = make_shop_days(days=800, seed=202)
    model = IsolationForest(n_estimators=300, contamination=0.04, random_state=42).fit(train[ANOMALY_FEATURES])
    pred = (model.predict(test[ANOMALY_FEATURES]) == -1).astype(int)
    y = test["is_anomaly"]
    per_kind = {k: round(float(pred[test["kind"] == k].mean()), 2) for k in test["kind"].unique() if k != "normal"}
    joblib.dump({"model": model, "features": ANOMALY_FEATURES}, OUT / "anomaly_model.joblib")
    return {"train_days": len(train), "test_days": len(test), "contamination": 0.04,
            "precision": round(float(precision_score(y, pred)), 3), "recall": round(float(recall_score(y, pred)), 3),
            "f1": round(float(f1_score(y, pred)), 3), "recall_by_kind": per_kind,
            "false_alarm_rate_on_normal_days": round(float(pred[y == 0].mean()), 3)}


# ---------------------------------------------------------------- 4. customer segmentation (KMeans on RFM)
def _label_clusters(centers: np.ndarray) -> dict[int, str]:
    """centers are in log space: columns recency, frequency, monetary. Name clusters by what they look like."""
    rec, freq, mon = centers[:, 0], centers[:, 1], centers[:, 2]
    names: dict[int, str] = {}
    names[int(np.argmax(rec))] = "at_risk"                        # not seen for a long time
    left = [i for i in range(len(centers)) if i not in names]
    names[max(left, key=lambda i: freq[i] + mon[i])] = "loyal"    # buys often and spends most
    left = [i for i in left if i not in names]
    names[min(left, key=lambda i: freq[i])] = "new"               # few purchases, recent
    names[[i for i in left if i not in names][0]] = "regular"
    return names


def train_segments() -> dict:
    df = make_rfm_customers()
    scaler = StandardScaler().fit(rfm_matrix(df["recency"], df["frequency"], df["monetary"]))
    Z = scaler.transform(rfm_matrix(df["recency"], df["frequency"], df["monetary"]))
    km = KMeans(n_clusters=4, n_init=20, random_state=42).fit(Z)
    names = _label_clusters(scaler.inverse_transform(km.cluster_centers_))
    pred = np.array([names[c] for c in km.labels_])
    joblib.dump({"model": km, "scaler": scaler, "labels": names, "features": RFM_FEATURES}, OUT / "segment_model.joblib")
    return {"n_customers": len(df), "k": 4, "silhouette": round(float(silhouette_score(Z, km.labels_)), 3),
            "adjusted_rand_vs_true_archetype": round(float(adjusted_rand_score(df["archetype"], pred)), 3),
            "label_agreement": round(float((pred == df["archetype"].to_numpy()).mean()), 3),
            "cluster_names": {str(k): v for k, v in names.items()}}


# ---------------------------------------------------------------- 6. price suggestion (Ridge log-log demand model)
def train_price() -> dict:
    df = make_price_demand()
    X = pd.DataFrame([price_row(r.lr, r.log_base, r.log_price) for r in df.itertuples()], columns=PRICE_FEATURES)
    n = int(len(df) * 0.8)
    m = Ridge(alpha=0.01, fit_intercept=False).fit(X.iloc[:n], df["y"].iloc[:n])
    pred = m.predict(X.iloc[n:])
    # estimated elasticity = -d(log demand)/d(log price) at the reference price
    c = m.coef_
    est = -(c[0] + c[1] * df["log_base"].iloc[n:] + c[2] * df["log_price"].iloc[n:])
    full = Ridge(alpha=0.01, fit_intercept=False).fit(X, df["y"])
    joblib.dump({"model": full, "features": PRICE_FEATURES}, OUT / "price_model.joblib")
    return {"n_rows": len(df), "split": "80/20 random", "r2_log_demand": round(float(r2_score(df["y"].iloc[n:], pred)), 3),
            "elasticity_mae": round(float(mean_absolute_error(df["true_elasticity"].iloc[n:], est)), 3),
            "elasticity_corr": round(float(np.corrcoef(df["true_elasticity"].iloc[n:], est)[0, 1]), 3)}


# ---------------------------------------------------------------- 7. market basket rules (Apriori, pairs)
def train_rules() -> list[dict]:
    rules = apriori_pairs(make_baskets())
    (OUT / "rules.json").write_text(json.dumps(rules, indent=2))
    return rules


def main() -> dict:
    OUT.mkdir(exist_ok=True)
    rules = train_rules()
    metrics = {"data": DATA_NOTE, "risk_random_forest": train_risk(), "forecast_ridge": train_forecast(),
               "sales_total_ridge": train_sales_total(), "anomaly_isolation_forest": train_anomaly(),
               "segments_kmeans": train_segments(), "price_ridge": train_price(), "apriori_top_rules": rules[:8], "apriori_n_rules": len(rules)}
    (OUT / "metrics.json").write_text(json.dumps(metrics, indent=2))
    return metrics


if __name__ == "__main__":
    print(json.dumps(main(), indent=2))
