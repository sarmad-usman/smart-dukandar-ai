# Smart Dukandar AI

A shop management system for small Pakistani grocery (kiryana) shops. A shopkeeper can record a sale by speaking, keep the credit (udhaar) of every customer, watch stock and suppliers, count the day's cash and see the real profit, all from a phone or a computer. Machine learning models add forecasts and warnings on top of the daily records.

The ML models are trained on synthetic data, and this is stated openly in the model card.

**Stack:** React (Vite) installable web app, FastAPI, SQLite or PostgreSQL, scikit-learn.

## What is inside

**For the shop owner**
- **Smart Counter:** record a sale by voice (Urdu, Punjabi, Saraiki, Pashto, Sindhi, English or a mix) or by hand. The app shows what it understood, keeps the items it recognised, and lets you correct everything before saving. A receipt is created for each sale.
<<<<<<< HEAD
- **Credit ledger:** balance and limit per customer, payments (also while making a new sale), statements, credit risk score.
=======
- **Credit ledger:** balance and limit per customer, a dated list of every udhaar and payment, statements, credit risk score. A name or mobile number can belong to only one customer.
>>>>>>> 99c131e (Fix risk scoring grace period, add credit history, block duplicate customers)
- **Inventory:** stock, prices and margins, low stock alerts, re-order with cash or credit payment, stock history.
- **Supplier ledger:** bills with the goods bought, payments, balance owed to each supplier.
- **Daily cash:** opening and closing cash, today at a glance (sales, items sold, expenses, profit), cash taken for personal use or added, and a day by day history with the items of every day.
- **Expenses:** daily costs and monthly bills. Monthly bills are kept out of the daily figures.
- **Profit reports:** sales, cost, expenses and net profit for a day or a range, with PDF and CSV export.
- **AI insights:** credit risk, item and revenue forecast, unusual days, customer groups, price suggestions and frequently bought together items.
- English, Urdu (right to left) and Roman Urdu screens, installable as a phone app.

**For the platform administrator (super admin)**
- Reviews new sign-ups and approves or rejects them. Nobody can sign in before approval.
- Edits a shop's details, resets its password, changes its plan, suspends, blocks or deletes it. A blocked phone number or e-mail can never register again.
- Before a shop is deleted the owner downloads the data (zip or PDF) from their own account.
- Insights and a PDF report about the service itself, and an activity log of every admin action.
- The admin never sees a shop's sales, customers, stock or expenses.

## Run locally
Backend:

    cd backend
    pip install -r requirements.txt
    cp .env.example .env          # set GROQ_API_KEY, GEMINI_API_KEY and DUKANDAR_SECRET
    python -m scripts.seed        # demo data, local use only
    uvicorn app.main:app --port 8000

Frontend:

    cd frontend
    npm install
    npm run dev                   # http://localhost:5173

On Windows, `start.bat` does the same steps. `train-models.bat` trains the ML models.

## Accounts and plans
Sign-up needs a mobile number (any format: 0300..., +92 300..., 0092...) and an e-mail. A confirmation link is sent to the e-mail and the account stays locked until it is opened. One number or e-mail can have only one account (Gmail dots and +tags are ignored). After the first sign-in every shop picks a plan. Free works today (50 voice entries a month, all features). Standard, Pro and Business show a "coming soon" screen. "Forgot password" sends a reset link that is valid for one hour and works once.

New shops wait for the admin's approval. Set `DUKANDAR_REQUIRE_APPROVAL=0` to turn this off. Mail setup (Mailjet or Brevo over HTTPS, or SMTP) is in `docs/HUGGINGFACE.md`.

## Account safety and data
- Passwords are stored as scrypt hashes, never as plain text.
- Settings, Security and data shows recent sign-ins, signs out every other device, changes the e-mail, downloads all data and deletes the account.
- Sign-up needs the terms box ticked and is limited per connection.
<<<<<<< HEAD
=======
- Every request is checked against the signed in shop, so one shop can never read another shop's data.
>>>>>>> 99c131e (Fix risk scoring grace period, add credit history, block duplicate customers)
- A sale is saved once even if the confirm button is pressed twice.
- Times follow Pakistan time (`DUKANDAR_TZ`). Backups: `python scripts/backup.py`, see `docs/BACKUP.md`. Uptime check: `/api/health/ready`.
- Change the seeded admin password before any online use, and never commit `.env`.

## Voice
Pick the speaking language on the Counter page. Urdu is the default and also suits Punjabi and Saraiki speakers. The app language and the speaking language are independent. If only a part of a long sentence is understood, the understood items are filled in and the rest is listed so you can add it by hand. A customer that is not found becomes a walk-in sale.

## ML models
Run `backend/train_models.ipynb` or `python -m ml.train` inside `backend`.

<<<<<<< HEAD
| Model | Use |
|---|---|
| Random Forest | credit risk of a customer |
| Ridge regression | item demand and revenue forecast |
| Isolation Forest | unusual days |
| KMeans | customer groups |
| Ridge regression | price suggestion |
| Apriori | items bought together |
=======
| Model | Use | Score on held-out synthetic data |
|---|---|---|
| Random Forest | credit risk of a customer (Safe, Medium, High) | accuracy 0.83 (always guessing the majority class: 0.63), macro F1 0.76 |
| Ridge regression | item demand forecast | MAPE 18.3% (14 day moving average: 23.7%) |
| Ridge regression | total daily sales forecast | MAPE 7.7% |
| Isolation Forest | unusual days | F1 0.94 |
| KMeans | customer groups | silhouette 0.55 |
| Ridge regression | price suggestion | R² 0.76 |
| Apriori | items bought together | rules by support and lift |

Credit risk looks only at udhaar that is older than 30 days, so a fresh udhaar never makes a customer look risky. Items without a trained forecast file fall back to a 14 day moving average.
>>>>>>> 99c131e (Fix risk scoring grace period, add credit history, block duplicate customers)

The training data is synthetic (`backend/ml/synth.py`), so the scores describe the method and not a real shop. Details, scores and limits are in `backend/ml/MODEL_CARD.md`.

## Tests
    cd backend
    python -m pytest -q tests

More than 330 automated tests cover the API, sales and credit rules, stock, accounts, PDFs, security checks, the ML code and concurrent sales. The browser tests in `e2e/` need Playwright (`pip install playwright` and `playwright install chromium`).

Load test (p95 response time, SQLite): 51 ms with 10 users, 383 ms with 50, 1.1 s with 150 and 3.0 s with 300, with no errors. The test found a stock race between two sales at the same moment, which is fixed with a guarded update and covered by `tests/test_concurrency.py`. Details: `docs/PERFORMANCE.md` and `docs/TESTING.md`.

The browser tests are in `e2e/`. Notes on how everything was checked are in `docs/TESTING.md`.

## Deploy
Hugging Face Space with Docker: `docs/HUGGINGFACE.md`. Other options: `docs/DEPLOY.md`. Load test results: `docs/PERFORMANCE.md`.

## Folders
    backend/app        API
    backend/ml         training code, models, model card
    backend/tests      backend tests
    frontend/src       React app
    e2e                browser tests
    docs               deployment and testing notes

© 2026 Smart Dukandar AI. By M. Sarmad Usman.