# Nexus blindaje local — smoke antes de cambios / deploy.
# Uso: .\scripts\run-blindaje.ps1
#      .\scripts\run-blindaje.ps1 -SkipFrontend

param(
    [switch]$SkipFrontend
)

$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent (Split-Path -Parent $MyInvocation.MyCommand.Path)
$Backend = Join-Path $Root "backend"
$FullManifest = Join-Path $Root "scripts\blindaje-tests.full.txt"
$Manifest = if (Test-Path $FullManifest) { $FullManifest } else { Join-Path $Root "scripts\blindaje-tests.txt" }

$env:NEXUS_SKIP_DEMO_SEED = "1"
$env:NEXUS_JWT_SECRET = "ci-test-jwt-secret"
$env:NEXUS_REAL_MODE = "1"

$testPaths = @()
Get-Content $Manifest | ForEach-Object {
    $line = $_.Trim()
    if ($line -eq "" -or $line.StartsWith("#")) { return }
    $testPaths += $line
}

if ($testPaths.Count -eq 0) {
    Write-Error "blindaje-tests.txt no tiene rutas."
}

Write-Host "== Nexus blindaje ==" -ForegroundColor Cyan
Write-Host "Repo: $Root"

Push-Location $Backend
try {
    Write-Host "`n[1/3] Import app.main..." -ForegroundColor Yellow
    python -c "from app.main import app; print('OK:', app.title)"

    Write-Host "`n[2/3] Pytest blindaje ($($testPaths.Count) archivos)..." -ForegroundColor Yellow
    python -m pytest @testPaths -q
    if ($LASTEXITCODE -ne 0) {
        throw "pytest blindaje falló (exit $LASTEXITCODE)"
    }
}
finally {
    Pop-Location
}

if (-not $SkipFrontend) {
    Write-Host "`n[3/3] Frontend production build..." -ForegroundColor Yellow
    Push-Location (Join-Path $Root "frontend")
    try {
        $env:VITE_API_URL = "http://127.0.0.1:8002"
        npm run build --silent
        if ($LASTEXITCODE -ne 0) {
            throw "npm run build falló (exit $LASTEXITCODE)"
        }
    }
    finally {
        Pop-Location
    }
} else {
    Write-Host "`n[3/3] Frontend omitido (-SkipFrontend)" -ForegroundColor DarkGray
}

Write-Host "`nBlindaje OK." -ForegroundColor Green