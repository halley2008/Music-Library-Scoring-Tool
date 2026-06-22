@echo off
setlocal
cd /d %~dp0
if not exist .venv\Scripts\activate (
  echo Missing virtual environment. Run: python -m venv .venv
  exit /b 1
)
call .venv\Scripts\activate
uvicorn app.main:app --host 0.0.0.0 --port 8000
