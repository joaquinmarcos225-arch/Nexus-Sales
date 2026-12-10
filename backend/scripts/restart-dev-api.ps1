# Reinicio limpio del API local (Windows).
# Si http://127.0.0.1:8002/health no incluye linkedin_queue_rev, el puerto suele estar "fantasma".
$ErrorActionPreference = 'SilentlyContinue'
Get-CimInstance Win32_Process -Filter "Name='python.exe'" |
  Where-Object { $_.CommandLine -match 'uvicorn app\.main:app' } |
  ForEach-Object { Stop-Process -Id $_.ProcessId -Force }
Start-Sleep -Seconds 2
$backend = Split-Path $PSScriptRoot -Parent
Set-Location $backend
$port = if ($env:NEXUS_DEV_API_PORT) { $env:NEXUS_DEV_API_PORT } else { '8012' }
Write-Host "Starting uvicorn on 127.0.0.1:$port (check /health for linkedin_queue_rev)"
python -m uvicorn app.main:app --host 127.0.0.1 --port $port --reload