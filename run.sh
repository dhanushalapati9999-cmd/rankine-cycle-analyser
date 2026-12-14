#!/usr/bin/env bash
# macOS / Linux: create the virtual environment on first use, then start the app.
set -e
cd "$(dirname "$0")"
if [ ! -x .venv/bin/python ]; then
    python3 -m venv .venv
    .venv/bin/python -m pip install --upgrade pip
    .venv/bin/python -m pip install -r requirements.txt
fi
.venv/bin/python -m streamlit run app.py
