@echo off
cd /d D:\projects\local-ai-media-parser
call .venv\Scripts\activate.bat
set PYTHONPATH=D:\projects\local-ai-media-parser\backend
python -m uvicorn app.main:app --host 127.0.0.1 --port 8000
