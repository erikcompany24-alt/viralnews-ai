# Actualización automática de ViralNews AI (Windows + Docker Desktop).
# Comprueba si hay una versión nueva en GitHub y, solo si la hay, la descarga y reconstruye la app.
# Tu cuenta, claves y vídeos se guardan en Docker y no se tocan.
param([switch]$Force)
$ErrorActionPreference = 'Stop'
$repo = 'erikcompany24-alt/viralnews-ai'
$dir = $PSScriptRoot
$log = Join-Path $dir 'actualizacion.log'
function Log($m) { "$(Get-Date -Format 'yyyy-MM-dd HH:mm:ss')  $m" | Add-Content -Path $log -Encoding UTF8 }
Set-Location $dir
try {
    cmd /c "docker info >nul 2>&1"
    if ($LASTEXITCODE -ne 0) { Log 'Docker Desktop no está abierto: lo intento en la próxima comprobación.'; exit 0 }
    $sha = (Invoke-RestMethod "https://api.github.com/repos/$repo/commits/main" -Headers @{ 'User-Agent' = 'viralnews-updater' }).sha
    $verFile = Join-Path $dir '.version'
    $current = if (Test-Path $verFile) { (Get-Content $verFile -Raw).Trim() } else { '' }
    if (-not $Force -and $sha -eq $current) { exit 0 }
    Log "Nueva versión $($sha.Substring(0,7)): descargando..."
    $zip = Join-Path $env:TEMP 'viralnews.zip'
    $tmp = Join-Path $env:TEMP 'viralnews-update'
    Invoke-WebRequest "https://github.com/$repo/archive/$sha.zip" -OutFile $zip -UseBasicParsing
    if (Test-Path $tmp) { Remove-Item $tmp -Recurse -Force }
    Expand-Archive $zip $tmp
    $src = Get-ChildItem $tmp -Directory | Select-Object -First 1
    Copy-Item (Join-Path $src.FullName '*') $dir -Recurse -Force
    Log 'Reconstruyendo la aplicación...'
    cmd /c "docker compose -f docker-compose.local.yml up -d --build >> actualizacion-docker.log 2>&1"
    if ($LASTEXITCODE -ne 0) { throw 'docker compose falló' }
    Set-Content $verFile $sha
    Log "Actualizada a $($sha.Substring(0,7))."
} catch {
    Log "Error: $_"
    exit 1
}
