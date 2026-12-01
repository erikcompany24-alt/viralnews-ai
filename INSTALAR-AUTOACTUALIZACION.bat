@echo off
cd /d "%~dp0"
echo Activando la actualizacion automatica de ViralNews AI...
schtasks /create /tn "ViralNews AI - Actualizar" /sc hourly /mo 3 /f /tr "powershell.exe -NoProfile -WindowStyle Hidden -ExecutionPolicy Bypass -File \"%~dp0auto-update.ps1\"" >nul
if errorlevel 1 (
  echo ERROR: no se pudo crear la tarea programada.
  pause
  exit /b 1
)
echo Listo: la app buscara actualizaciones cada 3 horas y se actualizara sola.
echo Ahora compruebo si hay una version nueva (puede tardar unos minutos)...
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0auto-update.ps1" -Force
echo.
echo Terminado. Puedes ver el historial en actualizacion.log
start http://localhost:10000
pause
