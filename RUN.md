# Smart Dukandar AI: run locally

Windows, easiest way
  1. Double click start.bat. The first time it installs everything (a few minutes), opens backend\.env in Notepad so you
     can paste your keys, creates the demo database, then opens the backend, the frontend and the browser.
  2. Train the ML models: double click train-models.bat, or open backend\train_models.ipynb in VS Code (Jupyter extension,
     kernel = backend\.venv) and run it cell by cell. Then restart the backend window.
  The next time, start.bat only starts the app: the setup steps are skipped because their files already exist.
  (After an update that changes packages, delete backend\.venv or frontend\node_modules once so that they install again.)
  Close the two black windows to stop the app.

Other systems, by hand
Backend (terminal 1)
  cd backend && pip install -r requirements.txt
  cp .env.example .env   # add GROQ_API_KEY and GEMINI_API_KEY
  python -m scripts.seed     # demo data: madina01 / demo12345, admin / admin12345
  uvicorn app.main:app --port 8000

Frontend (terminal 2)
  cd frontend && npm install && npm run dev   # http://localhost:5173 (proxies /api to :8000)
  npm run build               # production build in dist/ (set VITE_API_URL to the API origin)

Models: python -m ml.train (about 30 s) writes backend/ml/models/*.joblib
