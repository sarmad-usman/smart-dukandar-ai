# ML files and how to train

Everything is trained on SYNTHETIC data. One command from the `backend` folder:

    python -m ml.train        # writes every file below and metrics.json (about 30 seconds)

## Files in `backend/ml/models/` (exact names)
| File | What | Python format (joblib) |
|---|---|---|
| `risk_model.joblib` | Random Forest credit risk | dict `{"model", "features": [7 names], "classes": ["Safe","Medium","High"]}` |
| `forecast_<SKU>.joblib` x25 | Ridge 7-day demand; SKU spaces become `_` e.g. `forecast_Cheeni_1_kg.joblib` | dict `{"model", "lags": 7}`; input = last 7 days of units + one-hot day of week (14 values) |
| `sales_total.joblib` | Ridge total revenue | dict `{"model", "lags": 7, "rel_std"}`; input from `ml/features.py: norm_lag_row` |
| `anomaly_model.joblib` | Isolation Forest | dict `{"model", "features": [6 names]}` |
| `segment_model.joblib` | KMeans RFM | dict `{"model", "scaler", "labels": {cluster: name}, "features"}` |
| `price_model.joblib` | Ridge log-log demand (no intercept) | dict `{"model", "features": [4 names]}` |
| `rules.json` | Apriori pair rules | list of `{"if","then","support","confidence","lift"}` |
| `metrics.json` | all metrics (send to Claude for the report) | JSON |

If you train in Colab, keep these file names and dict formats, then paste the files into `backend/ml/models/`.
Feature order is defined in `ml/features.py`. A missing file is never fatal: the app falls back to a plain rule
and the `method` field in the response says so. The `/ml/models` endpoint lists which files are present.
