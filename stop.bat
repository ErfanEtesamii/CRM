@echo off
cd /d "%~dp0"
docker compose -f docker-compose.dev.yml stop
echo Stopped. Your data is kept.
timeout /t 3 >nul
