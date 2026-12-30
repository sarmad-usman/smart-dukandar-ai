# Model Card: Smart Dukandar AI

**Data statement.** Every model below is trained ONLY on SYNTHETIC data generated in `ml/synth.py`. No real shop
records were used. Numbers are therefore a check that the pipeline works, not proof of accuracy on real shops. At
runtime the models read the shop's own rows (balance, sales, stock) as inputs; nothing is learned from them.
All metrics come from `ml/models/metrics.json` (re-created by `python -m ml.train`, seed fixed).

## Summary against the proposal targets
| Model | Metric | Value | Target | Met? |
|---|---|---|---|---|
| Credit risk (Random Forest) | macro-F1, held-out customers | 0.763 | >= 0.82 | No |
| Credit risk | macro-F1, 5-fold group CV | 0.739 +/- 0.059 | >= 0.82 | No |
| Item forecast (Ridge, 25 SKUs) | MAPE of 7-day total | 18.3% | <= 18% | No (0.3 pt over) |
| Total revenue forecast (Ridge) | MAPE of 7-day total | 7.7% | <= 18% | Yes (equal to moving average) |
| Anomaly (Isolation Forest) | precision / recall / F1 | 0.927 / 0.950 / 0.938 | none set | n/a |
| Segments (KMeans, RFM) | silhouette / adjusted Rand | 0.549 / 0.905 | none set | n/a |
| Price suggestion (Ridge log-log) | R2 / elasticity correlation | 0.758 / 0.686 | none set | n/a |

The risk and forecast targets are **not met**. The risk labels contain deliberate noise (sd 0.35), which caps
accuracy; the forecast is within 0.3 points of target and beats the 23.7% moving-average baseline on 16 of 25 SKUs.
We report these as they are and did not tune on the test data.

## 1. Credit risk (Safe / Medium / High)
- Purpose: warn the owner which customers may not repay udhaar.
- Algorithm: Random Forest, 250 trees, class-balanced; depth 8, min leaf 3 (chosen by group cross validation on the training customers only). Deployed model is refit on all customers.
- Features: balance, credit_limit, limit_use, days_since_payment, repay_ratio, purchases_30d, late_events (computed from the real ledger in `app/insights.py`).
- Data: 80 synthetic customers x 10 monthly snapshots = 800 rows. Split BY CUSTOMER (160 test rows, 16 customers), so no person is in both sets.
- Results: holdout macro-F1 0.763, accuracy 0.831 (majority baseline 0.631). Per class F1: Safe 0.92, Medium 0.68, High 0.68. Importance: repay_ratio 0.35, days_since_payment 0.26, limit_use 0.13.
- Limits: synthetic labels come from a hidden rule, so real behaviour will differ; 16 test customers is a small sample. The app falls back to a plain rule if the file is missing.

## 2. Item demand forecast (7 days)
- Algorithm: Ridge per SKU, features = previous 7 days + day of week; alpha picked on a chronological validation slice of the training part. Files `forecast_<SKU>.joblib`.
- Data: 25 SKUs x 90 days = 2,250 rows; temporal 80/20 split, rolling origin.
- Results: 7-day-total MAPE 18.3% (baseline 23.7%); daily MAPE 46.1% (small counts make daily errors large).
- Limits: only 90 synthetic days; no holiday/Eid effects. Without a model file the app uses a 14-day moving average.

## 3. Total revenue forecast
- Algorithm: Ridge on scale-free lags (lags divided by their own mean) so it works for any shop size; stores relative error for the dashboard band. Blended 50/50 with the per-item forecast.
- Data: one synthetic shop, 420 days. MAPE 7-day total 7.7% (moving average also 7.7%), daily 13.0%.

## 4. Anomaly detection
- Algorithm: Isolation Forest (300 trees, contamination 4%) on six scale-free daily ratios (sales, bill count, average bill, expenses, share of custom prices, returns share) relative to the shop's own median.
- Data: 600 synthetic days for training, 800 fresh days for testing, with six injected anomaly kinds (~4%). False alarms on normal days 0.4%. Recall by kind: sales crash 0.88, expense spike 0.88, all others 1.00.
- Limits: needs 10+ days of history; injected anomalies are easier than real ones.

## 5. Customer segments
- Algorithm: KMeans (k=4) on log recency, frequency and spend (last 90 days); clusters are named loyal / regular / at_risk / new from their centres. Customers with no purchase or a first purchase within 30 days (3 or fewer sales) are "new" by rule.
- Data: 480 synthetic customers of four archetypes; label agreement 0.965.

## 6. Price suggestion
- Algorithm: Ridge log-log demand model (features: log price change, interactions with item volume and price level). The app picks the weekly-profit-maximising price within -10% to +10%, never below cost x 1.03, and only if the gain is at least 2%.
- Data: 8,000 synthetic price experiments (staples inelastic, others elastic). R2 0.758, elasticity correlation 0.686, elasticity MAE 0.33.
- Limits: elasticity is inferred, not measured on this shop; treat as a suggestion. Items with no cost are skipped.

## 7. Combo deals (Apriori)
- Own pure-Python Apriori for item pairs (support, confidence, lift) in `ml/apriori.py`. **Deviation:** the proposal names `mlxtend`; it was not installable in the build environment, so a small own implementation is used. Same measures, pairs only.
- Uses the shop's own sales once there are 30+ sales, otherwise 6 synthetic demo rules (Cheeni + Chai patti lift 2.23).

## Not included
Expiry-risk prediction is deferred by decision. LLM parts (Whisper, Gemini, Llama) are external services, not trained here.
