@echo off
setlocal
cd /d "%~dp0"
title Smart Dukandar AI - start

echo.
echo  Smart Dukandar AI
echo  -----------------

where python >nul 2>nul
if errorlevel 1 (
  echo  Python is not installed. Get Python 3.11 or newer from python.org and tick "Add to PATH".
  pause
  exit /b 1
)
where npm >nul 2>nul
if errorlevel 1 (
  echo  Node.js is not installed. Get the LTS version from nodejs.org.
  pause
  exit /b 1
)

rem ---- first run: backend packages
if not exist "backend\.venv\Scripts\python.exe" (
  echo  [1/4] Creating the Python environment ...
  python -m venv "backend\.venv"
  if errorlevel 1 goto :fail
  echo        Installing backend packages, this takes a few minutes ...
  "backend\.venv\Scripts\python.exe" -m pip install --upgrade pip >nul
  "backend\.venv\Scripts\python.exe" -m pip install -r "backend\requirements.txt"
  if errorlevel 1 goto :fail
)

rem ---- first run: settings file
if not exist "backend\.env" (
  copy "backend\.env.example" "backend\.env" >nul
  echo.
  echo  [2/4] A settings file was created: backend\.env
  echo        Notepad opens now. Put your GROQ_API_KEY and a long random DUKANDAR_SECRET, save, close it.
  notepad "backend\.env"
)

rem ---- first run: database with demo data
if not exist "backend\dukandar.db" (
  echo  [3/4] Creating the database with demo data ...
  pushd backend
  ".venv\Scripts\python.exe" -m scripts.seed
  popd
)

rem ---- first run: frontend packages
if not exist "frontend\node_modules" (
  echo  [4/4] Installing frontend packages ...
  pushd frontend
  call npm install
  if errorlevel 1 (
    popd
    goto :fail
  )
  popd
)

dir /b "backend\ml\models\*.joblib" >nul 2>nul
if errorlevel 1 (
  echo.
  echo  NOTE: the ML models are not trained yet. Run train-models.bat once (or run backend\train_models.ipynb in VS Code).
  echo        The app works without them, but forecast and risk pages stay empty.
)

echo.
echo  Starting the backend and the frontend in two windows ...
start "Dukandar backend (port 8000)" /d "%~dp0backend" cmd /k ".venv\Scripts\python.exe -m uvicorn app.main:app --port 8000 --reload"
start "Dukandar frontend (port 5173)" /d "%~dp0frontend" cmd /k "npm run dev"

echo  Waiting for the servers ...
timeout /t 8 /nobreak >nul
start "" "http://localhost:5173"

echo.
echo  The app is open in your browser: http://localhost:5173
echo  Demo shop: madina01 / demo12345      Admin: admin / admin12345
echo  To stop, close the two black windows.
echo.
pause
exit /b 0

:fail
echo.
echo  Something went wrong. Read the message above, fix it, and run start.bat again.
pause
exit /b 1
