# Levanta nexus-whatsapp (whatsmeow) en 8091 para local.
# Token alineado con backend/.env.meow
#
# IMPORTANTE: el binario Go lee NEXUS_WHATSAPP_NEXUS_CALLBACK_URL
# (no NEXUS_WHATSAPP_CALLBACK_URL).
$ErrorActionPreference = "Stop"
$Root = $PSScriptRoot
$Exe = Join-Path $Root "nexus-whatsapp.exe"
if (-not (Test-Path $Exe)) {
    Write-Error "Falta nexus-whatsapp.exe en $Root"
}

$env:NEXUS_WHATSAPP_INTERNAL_TOKEN = if ($env:NEXUS_WHATSAPP_INTERNAL_TOKEN) {
    $env:NEXUS_WHATSAPP_INTERNAL_TOKEN
} else {
    "meow-local-shared-secret"
}
$env:NEXUS_WHATSAPP_DATA_DIR = Join-Path $Root "data\whatsapp-sessions-local"
$env:NEXUS_WHATSAPP_SIMULATE = "0"

$callback = "http://127.0.0.1:8002/internal/whatsapp/meow/events"
if ($env:NEXUS_WHATSAPP_NEXUS_CALLBACK_URL) {
    $callback = $env:NEXUS_WHATSAPP_NEXUS_CALLBACK_URL
} elseif ($env:NEXUS_WHATSAPP_CALLBACK_URL) {
    # Alias legacy de scripts viejos
    $callback = $env:NEXUS_WHATSAPP_CALLBACK_URL
}
$env:NEXUS_WHATSAPP_NEXUS_CALLBACK_URL = $callback
# Compat por si algún build viejo lee el nombre corto
$env:NEXUS_WHATSAPP_CALLBACK_URL = $callback

New-Item -ItemType Directory -Force -Path $env:NEXUS_WHATSAPP_DATA_DIR | Out-Null
$logDir = Join-Path $Root "data"
New-Item -ItemType Directory -Force -Path $logDir | Out-Null
@(
    "started=$(Get-Date -Format o)"
    "NEXUS_WHATSAPP_NEXUS_CALLBACK_URL=$callback"
    "DATA=$($env:NEXUS_WHATSAPP_DATA_DIR)"
    "SIMULATE=$($env:NEXUS_WHATSAPP_SIMULATE)"
    "TOKEN_SET=$([bool]$env:NEXUS_WHATSAPP_INTERNAL_TOKEN)"
) | Set-Content -Encoding utf8 (Join-Path $logDir "meow-status.txt")

Write-Host "Meow → http://127.0.0.1:8091"
Write-Host "CALLBACK(NEXUS_WHATSAPP_NEXUS_CALLBACK_URL)=$callback"
& $Exe
