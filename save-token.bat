@echo off
rem Windows: double-click, or run in Command Prompt. Saves the Telegram bot token + chat ID
rem (hidden input, never goes through Claude).
cd /d "%~dp0"
where py >nul 2>nul
if %errorlevel%==0 (
  py -3 -I setup\save_token.py
  goto done
)
where python >nul 2>nul
if %errorlevel%==0 (
  python -I setup\save_token.py
  goto done
)
echo Python 3 is needed. Install it from https://www.python.org/downloads/ (tick "Add python.exe to PATH"), then run this again.
:done
pause
