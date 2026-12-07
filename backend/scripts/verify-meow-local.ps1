# Comprobaciones reales Go ↔ Python (sin mocks). Ejecutar desde backend/ con venv/python en PATH.
param(
    [string]$MeowUrl = "http://127.0.0.1:8091",
    [string]$ApiUrl = "http://127.0.0.1:8002"
)

$ErrorActionPreference = "Stop"
$token = $env:NEXUS_WHATSAPP_INTERNAL_TOKEN
if (-not $token) {
    Write-Error "NEXUS_WHATSAPP_INTERNAL_TOKEN no está definido en esta terminal."
}

$headers = @{ "X-Nexus-Internal-Token" = $token }
Write-Host "1) Go /health ..."
$h = Invoke-RestMethod -Uri "$MeowUrl/health" -Headers $headers -TimeoutSec 5
$h | ConvertTo-Json -Compress
if ($h.simulate -eq $true) { throw "Go está en modo simulate" }

Write-Host "2) Token inválido debe fallar ..."
try {
    Invoke-WebRequest -Uri "$MeowUrl/health" -Headers @{ "X-Nexus-Internal-Token" = "wrong" } -TimeoutSec 3 | Out-Null
    throw "Se esperaba 401 con token incorrecto"
} catch {
    if ($_.Exception.Response.StatusCode.value__ -ne 401) { throw }
    Write-Host "   OK 401"
}

Write-Host "3) Python probe (requiere MEOW_URL en el proceso uvicorn) ..."
Set-Location $PSScriptRoot\..
$probe = python -c @"
import os, json
os.environ.setdefault('NEXUS_WHATSAPP_MEOW_URL', '$MeowUrl')
from app.services.whatsapp_meow_engine_probe import probe_meow_engine_status
print(json.dumps(probe_meow_engine_status()))
"@
Write-Host $probe
if ($probe -notmatch '"can_pair_real_qr": true') {
    Write-Error "Python no detecta can_pair_real_qr (¿backend reiniciado con MEOW_URL y token?)"
}

Write-Host "4) Backend /health ..."
(Invoke-WebRequest -Uri "$ApiUrl/health" -UseBasicParsing -TimeoutSec 5).StatusCode

Write-Host "Todo OK en conectividad básica."
