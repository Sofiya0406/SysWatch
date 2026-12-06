@echo off
REM Double-click to start SysWatch (after the one-time setup in README.md)
cd /d "%~dp0"
if not exist venv\Scripts\activate.bat (
  echo Virtual environment not found. Follow the setup steps in README.md first.
  pause
  exit /b 1
)
call venv\Scripts\activate.bat
python app.py
pause
