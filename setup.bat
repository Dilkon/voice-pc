@echo off
rem Первый запуск: окружение Python, библиотеки и голосовые модели (~1.2 ГБ).
cd /d "%~dp0"
if not exist .venv\Scripts\python.exe (
  py -3.12 -m venv .venv 2>nul || python -m venv .venv
)
.venv\Scripts\python -m pip install --upgrade pip
.venv\Scripts\python -m pip install -r requirements.txt
.venv\Scripts\python scripts\download_models.py
pause
