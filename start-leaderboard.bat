@echo off
REM Starts the Undercooked leaderboard, then opens the TV board.
REM Double-click this file. Keep the "Undercooked leaderboard" window open during the festival.
REM Guests sign up by scanning the QR code on the TV.
cd /d "%~dp0"
where py >nul 2>nul
if %errorlevel%==0 (set PY=py) else (set PY=python)
start "Undercooked leaderboard" cmd /k %PY% server.py --lan
timeout /t 2 /nobreak >nul
start "" http://localhost:8000/
