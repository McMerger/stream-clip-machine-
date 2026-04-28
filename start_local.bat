@echo off
REM ============================================
REM Stream Clip Machine - Start All Services Locally
REM ============================================
REM Run this after setup_local.bat

echo ============================================
echo Starting Stream Clip Machine Services
echo ============================================
echo.

cd /d %~dp0

REM Load environment variables from .env
if exist .env (
    for /f "tokens=*" %%a in (.env) do (
        set "%%a"
    )
    echo [✓] Loaded .env
) else (
    echo [!] Warning: .env file not found. Copy .env.example to .env
)

REM Start Gateway (Go)
echo.
echo Starting Gateway (Go) on port 8080...
start "Gateway" cmd /k "cd /d %~dp0services\gateway && go run ./cmd/main.go"

REM Wait a bit for gateway to start
timeout /t 3 /nobreak >nul

REM Start AI Detector (Python)
echo Starting AI Detector (Python) on port 8001...
start "AI Detector" cmd /k "cd /d %~dp0services\ai-detector && venv\Scripts\activate && uvicorn src.main:app --host 0.0.0.0 --port 8001 --reload"

REM Start Stream Watcher (Python)
echo Starting Stream Watcher (Python)...
start "Stream Watcher" cmd /k "cd /d %~dp0services\stream-watcher && venv\Scripts\activate && python -m src.service"

REM Start Distributor (Java)
echo Starting Distributor (Java) on port 8002...
start "Distributor" cmd /k "cd /d %~dp0services\distributor && mvn spring-boot:run"

echo.
echo ============================================
echo All services starting in separate windows!
echo ============================================
echo.
echo Services:
echo   - Gateway:       http://localhost:8080
echo   - AI Detector:   http://localhost:8001
echo   - Stream Watcher: Running in background
echo   - Distributor:   http://localhost:8002
echo.
echo Press any key to open service URLs in browser...
pause >nul

start http://localhost:8080/health
start http://localhost:8001/docs

echo.
echo To stop all services, close the individual command windows.
echo.
pause
