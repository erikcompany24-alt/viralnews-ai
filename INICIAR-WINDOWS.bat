@echo off
cd /d "%~dp0"
echo Arrancando ViralNews AI... la primera vez tarda unos 15-20 minutos.
docker compose -f docker-compose.local.yml up -d --build
if errorlevel 1 (
  echo.
  echo ERROR: comprueba que Docker Desktop esta abierto y vuelve a intentarlo.
  pause
  exit /b 1
)
echo Listo. Abriendo http://localhost:10000
start http://localhost:10000
pause
