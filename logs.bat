@echo off
cd /d "%~dp0"
docker compose -f docker-compose.dev.yml logs -f --tail=80 backend frontend
