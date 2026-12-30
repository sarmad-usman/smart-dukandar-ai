@echo off
setlocal
cd /d "%~dp0backend"
title Smart Dukandar AI - train models

if not exist ".venv\Scripts\python.exe" (
  echo  Run start.bat once first, it installs the packages.
  pause
  exit /b 1
)

echo.
echo  Training the six ML models, about a minute ...
".venv\Scripts\python.exe" -m ml.train
if errorlevel 1 (
  echo.
  echo  Training failed. Read the message above.
  pause
  exit /b 1
)

echo.
echo  Done. Models are in backend\ml\models and the graphs are in backend\ml\plots.
echo  Restart the backend window so that it loads the new models.
pause
