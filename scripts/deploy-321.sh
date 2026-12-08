#!/usr/bin/env bash
# Deploy 3-2-1 — ver scripts/deploy-321.ps1
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
DEPLOY=0
SKIP_FRONT=0
VERCEL_ONLY=0
RAILWAY_ONLY=0
for arg in "$@"; do
  case "$arg" in
    -Deploy|--deploy) DEPLOY=1 ;;
    -SkipFrontend|--skip-frontend) SKIP_FRONT=1 ;;
    -VercelOnly|--vercel-only) VERCEL_ONLY=1 ;;
    -RailwayOnly|--railway-only) RAILWAY_ONLY=1 ;;
  esac
done

API_HEALTH="${NEXUS_PROD_API_HEALTH:-https://api-production-21aa.up.railway.app/health}"
PROD_APP="${NEXUS_PROD_APP_URL:-https://nexus.costguard.com.ar}"

echo "== Nexus deploy 3-2-1 =="
cd "$ROOT"
echo "[Paso 3 · Git] $(git rev-parse --abbrev-ref HEAD 2>/dev/null || echo '?')"
git status -sb || true
echo ""
echo "[Paso 2 · Blindaje]"
if [[ "$SKIP_FRONT" -eq 1 ]]; then
  ./scripts/run-blindaje.sh --skip-frontend
else
  ./scripts/run-blindaje.sh
fi

if [[ "$DEPLOY" -ne 1 ]]; then
  echo "Paso 1 omitido. Push a main + CI, o: ./scripts/deploy-321.sh --deploy"
  exit 0
fi

echo "[Paso 1 · Deploy prod]"
if [[ "$RAILWAY_ONLY" -ne 1 ]]; then
  (cd frontend && npx --yes vercel@latest deploy --prod --yes)
fi
if [[ "$VERCEL_ONLY" -ne 1 ]]; then
  (cd backend && npx --yes @railway/cli@latest up --service api)
  sleep 20
  curl -fsS "$API_HEALTH" >/dev/null && echo "API health OK"
fi
echo "Listo. Verificá $PROD_APP"