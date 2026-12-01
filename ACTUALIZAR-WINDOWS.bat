@echo off
cd /d "%~dp0"
echo Descargando la ultima version de ViralNews AI...
powershell -NoProfile -ExecutionPolicy Bypass -Command "$ErrorActionPreference='Stop'; $z=Join-Path $env:TEMP 'viralnews.zip'; $d=Join-Path $env:TEMP 'viralnews-update'; Invoke-WebRequest 'https://github.com/erikcompany24-alt/viralnews-ai/archive/refs/heads/main.zip' -OutFile $z; if (Test-Path $d) { Remove-Item $d -Recurse -Force }; Expand-Archive $z $d; Copy-Item (Join-Path $d 'viralnews-ai-main\*') . -Recurse -Force"
if errorlevel 1 (
  echo ERROR: no se pudo descargar la actualizacion. Comprueba tu conexion.
  pause
  exit /b 1
)
echo Reconstruyendo la aplicacion (tarda unos minutos)...
docker compose -f docker-compose.local.yml up -d --build
if errorlevel 1 (
  echo ERROR: comprueba que Docker Desktop esta abierto y vuelve a intentarlo.
  pause
  exit /b 1
)
echo Listo. Tu cuenta, claves y videos se conservan.
start http://localhost:10000
pause
