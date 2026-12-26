@echo off
setlocal
cd /d "%~dp0\.."

echo [1/5] Checking Ollama...
set "OLLAMA_BIN=ollama"
where ollama >nul 2>&1
if errorlevel 1 (
    if exist "D:\Ollama\ollama.exe" (
        set "OLLAMA_BIN=D:\Ollama\ollama.exe"
    ) else (
        echo [ERROR] Ollama not found. Install from https://ollama.com/download
        exit /b 1
    )
)

echo [2/5] Pulling base model ministral-3:8b...
"%OLLAMA_BIN%" pull ministral-3:8b

echo [3/5] Creating custom parser profile...
if exist backend\modelfiles\parser.Modelfile (
    "%OLLAMA_BIN%" create parser -f backend\modelfiles\parser.Modelfile
)

echo [4/5] Setting up Python venv...
if not exist .venv (
    py -m venv .venv || python -m venv .venv
)
call .venv\Scripts\activate.bat
pip install -r backend\requirements.txt

echo [5/5] Installing frontend dependencies...
cd frontend
call npm install
cd ..

echo.
echo Setup complete!
echo 1. Copy .env.example to .env and set TINKOFF_TOKEN
echo 2. Backend: scripts\run_backend.bat
echo 3. Frontend: cd frontend ^&^& npm run dev
endlocal