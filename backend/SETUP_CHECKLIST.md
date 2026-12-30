# Setup checklist

## 1. Keys (`backend/.env`)
Copy `backend/.env.example` to `backend/.env` and fill in:
- `GROQ_API_KEY`: from console.groq.com (free). Used for speech to text.
- `GEMINI_API_KEY`: from aistudio.google.com (free). Turns a sentence into a sale or udhaar command.
- `DUKANDAR_SECRET`: a long random string used to sign login tokens.
Never commit `.env` to GitHub.

## 2. Train the ML models
Run `backend/train_models.ipynb` (or `python -m ml.train` from `backend`, about 30 seconds).
Files written to `backend/ml/models/`:
- `risk_model.joblib`, `sales_total.joblib`, `anomaly_model.joblib`, `segment_model.joblib`, `price_model.joblib`
- `forecast_<ITEM>.joblib` x 25 (for example `forecast_Cheeni_1_kg.joblib`)
- `rules.json`, `metrics.json`
The training data is synthetic. State this in the report and the model card.

## 3. Database (Supabase)
1. Create a free project at supabase.com.
2. Project Settings > Database > Connection string (Session pooler). Copy it.
3. Put it in `backend/.env` as `DATABASE_URL=postgresql://...` (with your password).
4. Run `python -m scripts.seed` (tables are created automatically), then `uvicorn app.main:app --port 8000`.
Without `DATABASE_URL` the app uses SQLite. Details: `docs/DEPLOY.md`.

## 4. Run
- Backend: `cd backend && pip install -r requirements.txt && uvicorn app.main:app --port 8000`
- Frontend: `cd frontend && npm install && npm run dev` (set `VITE_API_URL` to the backend URL for a deployed build)

## 5. Open decisions
- WhatsApp: `wa.me` link (current default) or Baileys.
