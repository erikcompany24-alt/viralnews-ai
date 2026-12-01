@echo off
cd /d "%~dp0"
echo Actualizando ViralNews AI (puede tardar unos minutos)...
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0auto-update.ps1" -Force
echo Listo. Tu cuenta, claves y videos se conservan. Detalles en actualizacion.log
start http://localhost:10000
pause
