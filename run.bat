@echo off
setlocal

if not exist "venv\Scripts\python.exe" (
  echo venv no encontrado. Crealo con: python -m venv venv ^&^& venv\Scripts\pip install -r requirements.txt
  exit /b 1
)

"venv\Scripts\python.exe" main.py %*
