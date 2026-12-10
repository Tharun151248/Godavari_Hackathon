@echo off
title Sahaya - Godavari Pushkaralu 2027
cd /d "%~dp0"
where python >nul 2>nul
if %errorlevel%==0 (
  start "" http://localhost:5000/
  python app.py
) else (
  start "" http://localhost:5000/
  py app.py
)
pause
