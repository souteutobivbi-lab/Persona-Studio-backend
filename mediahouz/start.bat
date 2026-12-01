@echo off
echo =============================================
echo  MediaHouz — local dev startup
echo =============================================

REM Start FastAPI backend in a new window
start "MediaHouz API" cmd /k "cd /d %~dp0 && uvicorn api.main:app --reload --port 8000"

REM Start Vite frontend in another new window
start "MediaHouz UI" cmd /k "cd /d %~dp0frontend && npm install && npm run dev"

echo.
echo  API:      http://localhost:8000
echo  Docs:     http://localhost:8000/docs
echo  Frontend: http://localhost:5173
echo.
echo  Press any key to close this window.
pause > nul
