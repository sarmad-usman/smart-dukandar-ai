---
title: Smart Dukandar AI
emoji: 🛒
colorFrom: green
colorTo: yellow
sdk: docker
app_port: 7860
pinned: false
---

# Smart Dukandar AI

Shop management system for Pakistani kiryana shops. Features: voice sales, udhaar (credit) ledger, stock and prices, galla (cash), expenses and recurring bills, daily profit, and an ML dashboard.
Stack: React (Vite) PWA, FastAPI, SQLite or PostgreSQL, scikit-learn.

## Run locally
    cd backend
    pip install -r requirements.txt
    cp .env.example .env          # set GROQ_API_KEY, GEMINI_API_KEY, DUKANDAR_SECRET
    python -m scripts.seed
    uvicorn app.main:app --port 8000

    cd frontend
    npm install
    npm run dev                   # http://localhost:5173

## Accounts and plans
Sign-up needs a mobile number (any format: 0300..., +92 300..., 0092...) and an e-mail. A confirmation link is sent to the e-mail and the account stays locked until it is opened. "Forgot password" sends a reset link (valid 1 hour, one use). Mail setup is in `docs/HUGGINGFACE.md`. One number or e-mail can have only one account (Gmail dots and +tags are ignored). After the first login every shop picks a plan: Free works today (50 voice entries a month, all features), Standard (Rs. 2,500), Pro (Rs. 3,500) and Business (Rs. 6,000) show a "coming soon" screen. Login works with the mobile number in any format, the e-mail or the login ID.

## Super admin
The admin account (`admin`) has its own pages: sign-ups, shops, plans, insights and reports, feedback, system status and an activity log. It never shows a shop's sales, customers, stock or expenses.
- A new sign-up waits for approval. It cannot sign in, by the website or by the API, until the admin approves it. Set `DUKANDAR_REQUIRE_APPROVAL=0` to turn this off.
- Per shop the admin can edit details, reset the password, change the plan, suspend, activate, block or delete. A blocked phone number or e-mail can never sign up again (only the admin can lift it).
- Delete gives the owner a few days. The owner downloads the data (zip or PDF) from their own account, then the admin removes everything. A deleted or rejected person can sign up again.

## Account safety and data
Settings, Security and data shows recent sign-ins, signs every other device out, changes the e-mail (with a link to the new address), downloads all data as a zip of CSV files and deletes the account. Sign-up needs the terms box ticked and is limited per connection. Sales are saved once even if the confirm button is pressed twice. Times follow Pakistan time (`DUKANDAR_TZ`). Backups: `python scripts/backup.py`, see `docs/BACKUP.md`. Uptime check: `/api/health/ready`.

## Voice
Speak in Urdu, Punjabi, Saraiki, Pashto, Sindhi, English or a mix. Pick the speaking language on the Counter page (Urdu is the default and also suits Punjabi and Saraiki speakers). The app shows what it heard and lets you correct the text before anything is saved. The app language and the speaking language are independent.

## Optional records
The Dashboard shows a "Start your day" card (cash in the galla; "Not now" hides it for the day). On Inventory you can write down your stock value whenever you like; nothing asks for it.

## ML models
Run `backend/train_models.ipynb` (or `python -m ml.train` in `backend`). Models: credit risk (Random Forest), item and revenue forecast (Ridge), anomalies (Isolation Forest), customer segments (KMeans), price suggestion (Ridge), basket rules (Apriori). Training data is synthetic (`backend/ml/synth.py`). See `backend/ml/MODEL_CARD.md`.

## Tests
    cd backend
    python -m pytest -q

## Deploy
Hugging Face Space (Docker): see `docs/HUGGINGFACE.md`. Other options: `docs/DEPLOY.md`. Load test results: `docs/PERFORMANCE.md`.

## Folders
    backend/app        API
    backend/ml         training code, models, model card
    backend/tests      tests
    frontend/src       React app
    docs               deployment notes

© 2026 Smart Dukandar AI. By M. Sarmad Usman.
