@echo off
REM Stop all Stream Clip Machine services
echo Stopping all Stream Clip Machine services...

taskkill /FI "WINDOWTITLE eq Gateway*" /F 2>nul
taskkill /FI "WINDOWTITLE eq AI Detector*" /F 2>nul
taskkill /FI "WINDOWTITLE eq Stream Watcher*" /F 2>nul
taskkill /FI "WINDOWTITLE eq Distributor*" /F 2>nul

REM Also kill by process name in case window titles don't match
taskkill /IM "go.exe" /F 2>nul
taskkill /IM "uvicorn.exe" /F 2>nul

echo.
echo All services stopped.
pause
