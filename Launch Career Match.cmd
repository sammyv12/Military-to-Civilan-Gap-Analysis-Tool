@echo off
cd /d "%~dp0"
where python >nul 2>nul
if errorlevel 1 goto try_py
python -m src.app --open
goto finished
:try_py
where py >nul 2>nul
if errorlevel 1 goto missing
py -3 -m src.app --open
goto finished
:missing
echo Python 3.10 or newer is required. Install Python and try again.
:finished
if errorlevel 1 pause
