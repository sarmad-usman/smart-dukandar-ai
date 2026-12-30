"""Feature definitions shared by training (ml/train.py) and inference (app/insights.py), so they cannot drift apart."""
import numpy as np

RISK_FEATURES = ["balance", "credit_limit", "limit_use", "days_since_payment", "repay_ratio", "purchases_30d", "late_events"]
RISK_CLASSES = ["Safe", "Medium", "High"]
LAGS = 7
ANOMALY_FEATURES = ["sales_ratio", "n_ratio", "basket_ratio", "expense_ratio", "custom_share", "returns_share"]
RFM_FEATURES = ["recency", "frequency", "monetary"]
PRICE_FEATURES = ["lr", "lr_x_base", "lr_x_price", "lr_sq"]


def rfm_matrix(recency, frequency, monetary):
    """log scale so one big spender does not dominate the clustering."""
    return np.column_stack([np.log1p(recency), np.log1p(frequency), np.log1p(monetary)])


def price_row(lr, log_base, log_price):
    return [lr, lr * log_base, lr * log_price, lr * lr]


def norm_lag_row(history, dow, lags=LAGS):
    """Scale-free lag features for the total-revenue model: lags divided by their own mean, plus day of week."""
    h = np.asarray(history[-lags:], float)
    scale = h.mean() if h.mean() > 0 else 1.0
    return np.concatenate([h / scale, np.eye(7)[dow]]), scale
