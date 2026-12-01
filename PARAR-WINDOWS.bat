@echo off
cd /d "%~dp0"
docker compose -f docker-compose.local.yml stop
echo ViralNews AI detenida.
pause
