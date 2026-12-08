# Deploy 3-2-1 — local gate + (opcional) prod.
#
# Rutina:
#   3 → push a main (lo hacés vos con git; este script avisa si falta)
#   2 → blindaje local (misma lista que CI)
#   1 → un despliegue prod: Vercel (frontend) + Railway API
#
# Uso habitual ANTES de push:
#   .\scripts\deploy-321.ps1
#
# Emergencia (blindaje verde + deploy manual):
#   .\scripts\deploy-321.ps1 -Deploy
#
# Solo un servicio:
#   .\scripts\deploy-321.ps1 -Deploy -VercelOnly
#   .\scripts\deploy-321.ps1 -Deploy -RailwayOnly

param(
    [switch]$SkipFrontend,
    [switch]$Deploy,
    [switch]$VercelOnly,
    [switch]$RailwayOnly
)

$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent (Split-Path -Parent $MyInvocation.MyCommand.Path)
$ApiHealth = "https://api-production-21aa.up.railway.app/health"
$ProdApp = "https://nexus.costguard.com.ar"

Write-Host "== Nexus deploy 3-2-1 ==" -ForegroundColor Cyan
Write-Host "Repo: $Root"
Write-Host ""

# --- Paso 3 (checklist): estado git ---
Push-Location $Root
try {
    $branch = (git rev-parse --abbrev-ref HEAD 2>$null)
    if ($LASTEXITCODE -ne 0) {
        Write-Warning "No es un repo git o git no disponible."
    } else {
        Write-Host "[Paso 3 · Git] Rama: $branch" -ForegroundColor Yellow
        if ($branch -ne "main") {
            Write-Warning "No estás en main. Para prod, el flujo acordado es push a main."
        }
        $porcelain = git status --porcelain
        if ($porcelain) {
            Write-Warning "Hay cambios sin commitear. Commiteá antes de push/deploy prod."
            git status -sb
        } else {
            $ahead = git rev-list --count "@{u}..HEAD" 2>$null
            if ($LASTEXITCODE -eq 0 -and [int]$ahead -gt 0) {
                Write-Host "  Hay $ahead commit(s) local(es) sin push → git push origin main" -ForegroundColor DarkYellow
            } elseif ($LASTEXITCODE -eq 0) {
                Write-Host "  Working tree limpio; al día con upstream (o sin upstream)." -ForegroundColor DarkGreen
            }
        }
    }
}
finally {
    Pop-Location
}

Write-Host ""

# --- Paso 2: blindaje local ---
Write-Host "[Paso 2 · Blindaje]" -ForegroundColor Yellow
$blindajeArgs = @()
if ($SkipFrontend) { $blindajeArgs += "-SkipFrontend" }
& (Join-Path $Root "scripts\run-blindaje.ps1") @blindajeArgs
if ($LASTEXITCODE -ne 0) {
    Write-Error "Blindaje falló. No deployar a prod."
}

Write-Host ""
Write-Host "Paso 2 OK (local = mismo gate que CI en push a main)." -ForegroundColor Green

if (-not $Deploy) {
    Write-Host ""
    Write-Host "[Paso 1 · Prod] Omitido (sin -Deploy)." -ForegroundColor DarkGray
    Write-Host @"

Siguiente (flujo normal):
  1. git push origin main
  2. Esperá CI verde en GitHub (Actions)
  3. Vercel + Railway deben desplegar solos si Git está conectado
  4. Verificá: $ApiHealth  y  $ProdApp/login

Emergencia (GitHub/Vercel/Railway no dispararon):
  .\scripts\deploy-321.ps1 -Deploy

"@ -ForegroundColor White
    exit 0
}

# --- Paso 1: deploy prod (manual controlado) ---
$doVercel = -not $RailwayOnly
$doRailway = -not $VercelOnly
if ($VercelOnly) { $doVercel = $true; $doRailway = $false }
if ($RailwayOnly) { $doRailway = $true; $doVercel = $false }

Write-Host "[Paso 1 · Deploy prod]" -ForegroundColor Yellow

if ($doVercel) {
    Write-Host "  Vercel (frontend)..." -ForegroundColor Cyan
    Push-Location (Join-Path $Root "frontend")
    try {
        npx --yes vercel@latest deploy --prod --yes
        if ($LASTEXITCODE -ne 0) { throw "Vercel deploy falló (exit $LASTEXITCODE)" }
    }
    finally {
        Pop-Location
    }
}

if ($doRailway) {
    Write-Host "  Railway (service api)..." -ForegroundColor Cyan
    Push-Location (Join-Path $Root "backend")
    try {
        npx --yes @railway/cli@latest up --service api
        if ($LASTEXITCODE -ne 0) { throw "Railway up falló (exit $LASTEXITCODE)" }
    }
    finally {
        Pop-Location
    }
    Write-Host "  Esperando health API..." -ForegroundColor DarkGray
    Start-Sleep -Seconds 20
    try {
        $r = Invoke-WebRequest -Uri $ApiHealth -UseBasicParsing -TimeoutSec 60
        if ($r.StatusCode -ne 200) { throw "Health HTTP $($r.StatusCode)" }
        Write-Host "  API health OK" -ForegroundColor Green
    }
    catch {
        Write-Warning "No se pudo confirmar health aún: $_ (revisá Railway dashboard)"
    }
}

Write-Host ""
Write-Host "Deploy 3-2-1 (con -Deploy) terminado. Verificá $ProdApp en el navegador (Ctrl+Shift+R)." -ForegroundColor Green