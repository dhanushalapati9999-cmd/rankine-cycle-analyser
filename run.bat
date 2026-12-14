@echo off
rem Windows: create the virtual environment on first use, then start the app.
cd /d "%~dp0"
if not exist .venv\Scripts\python.exe (
    python -m venv .venv || goto :error
    .venv\Scripts\python.exe -m pip install --upgrade pip || goto :error
    .venv\Scripts\python.exe -m pip install -r requirements.txt || goto :error
)
.venv\Scripts\python.exe -m streamlit run app.py
goto :eof

:error
echo.
echo Setup failed. Check that Python 3.10 or newer is installed and on PATH.
pause
