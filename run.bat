@echo off
start "Backend" cmd /k "cd /d D:\smart-dukandar\backend && .venv\Scripts\activate && uvicorn app.main:app --port 8000 --reload"
start "Frontend" cmd /k "cd /d D:\smart-dukandar\frontend && npm run dev"
timeout /t 3 >nul
start http://localhost:5173
