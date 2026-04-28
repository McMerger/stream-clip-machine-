@echo off
REM ============================================
REM Stream Clip Machine - Windows Local Setup
REM ============================================
REM This script helps set up local development on Windows 11

echo ============================================
echo Stream Clip Machine - Local Development Setup
echo ============================================
echo.

REM Check for required tools
echo Checking prerequisites...

where go >nul 2>&1
if %errorlevel% neq 0 (
    echo [X] Go not found - Install from https://go.dev/dl/
    set MISSING=1
) else (
    echo [✓] Go found
)

where python >nul 2>&1
if %errorlevel% neq 0 (
    echo [X] Python not found - Install from https://python.org/downloads/
    set MISSING=1
) else (
    echo [✓] Python found
)

where java >nul 2>&1
if %errorlevel% neq 0 (
    echo [X] Java not found - Install JDK 21 from https://adoptium.net/
    set MISSING=1
) else (
    echo [✓] Java found
)

where mvn >nul 2>&1
if %errorlevel% neq 0 (
    echo [X] Maven not found - Install from https://maven.apache.org/download.cgi
    set MISSING=1
) else (
    echo [✓] Maven found
)

where ffmpeg >nul 2>&1
if %errorlevel% neq 0 (
    echo [X] FFmpeg not found - Install from https://ffmpeg.org/download.html
    set MISSING=1
) else (
    echo [✓] FFmpeg found
)

if defined MISSING (
    echo.
    echo Please install missing prerequisites and run this script again.
    pause
    exit /b 1
)

echo.
echo All prerequisites found!
echo.

REM Create virtual environments for Python services
echo Setting up Python virtual environments...

cd /d %~dp0

if not exist "services\ai-detector\venv" (
    echo Creating AI Detector venv...
    python -m venv services\ai-detector\venv
)

if not exist "services\stream-watcher\venv" (
    echo Creating Stream Watcher venv...
    python -m venv services\stream-watcher\venv
)

echo.
echo ============================================
echo Setup complete! Next steps:
echo ============================================
echo.
echo 1. Install Python dependencies:
echo    cd services\ai-detector
echo    venv\Scripts\activate
echo    pip install -r requirements.txt
echo.
echo 2. Install Go dependencies:
echo    cd services\gateway
echo    go mod download
echo.
echo 3. Install Java dependencies:
echo    cd services\distributor
echo    mvn dependency:resolve
echo.
echo 4. Set up infrastructure (PostgreSQL, Redis, RabbitMQ)
echo    - Use installers or cloud services
echo.
echo 5. Copy .env.example to .env and fill in API keys
echo.
echo 6. Run start_local.bat to start all services
echo.

pause
