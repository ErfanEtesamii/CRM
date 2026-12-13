@echo off
chcp 65001 >nul
cd /d "%~dp0"
title Faraz CRM
if not exist .env copy .env.example .env >nul
docker info >nul 2>&1
if errorlevel 1 (
  echo Docker Desktop is not running. Open it, wait until it says "running", then run this again.
  pause
  exit /b 1
)
if /i "%1"=="rebuild" docker compose -f docker-compose.dev.yml build backend
echo Starting Faraz CRM ...
docker compose -f docker-compose.dev.yml up -d
if errorlevel 1 ( echo Something went wrong. & pause & exit /b 1 )
echo Waiting for the site. The first run takes a few minutes (installing packages), later runs take about 20 seconds.
powershell -NoProfile -Command "$t=0; while($t -lt 900){ try { if((Invoke-WebRequest http://localhost:3000/login -UseBasicParsing -TimeoutSec 5).StatusCode -eq 200){ exit 0 } } catch {}; Start-Sleep 3; $t+=3 }; exit 1"
if errorlevel 1 (
  echo The site did not come up. Run logs.bat to see why.
  pause
  exit /b 1
)
start http://localhost:3000
echo Ready: http://localhost:3000   (stop it with stop.bat)
timeout /t 5 >nul
