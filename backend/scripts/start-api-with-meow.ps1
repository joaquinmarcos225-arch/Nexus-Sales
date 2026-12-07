# Reinicia uvicorn con variables Meow SOLO en este proceso (no escribe backend/.env).
# Usar el mismo NEXUS_WHATSAPP_INTERNAL_TOKEN que el servicio Go.
param(
    [string]$MeowUrl = "http://127.0.0.1:8091",
    [int]$Port = 8002
)

$ErrorActionPreference = "Stop"
if (-not $env:NEXUS_WHATSAPP_INTERNAL_TOKEN) {
    Write-Error "Definí NEXUS_WHATSAPP_INTERNAL_TOKEN antes de ejecutar este script."
}

$conn = Get-NetTCPConnection -LocalPort $Port -State Listen -ErrorAction SilentlyContinue | Select-Object -First 1
if ($conn) {
    Stop-Process -Id $conn.OwningProcess -Force -ErrorAction SilentlyContinue
    Start-Sleep -Seconds 2
}

$env:NEXUS_WHATSAPP_MEOW_URL = $MeowUrl
Remove-Item Env:\NEXUS_WHATSAPP_SIMULATE -ErrorAction SilentlyContinue

Set-Location (Join-Path $PSScriptRoot "..")
Write-Host "API $Port (carga backend/.env.meow si existe; sin --reload para no perder env en Windows)"
python -m uvicorn app.main:app --host 127.0.0.1 --port $Port
