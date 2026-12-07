#!/usr/bin/env bash
# Nexus blindaje — mismo gate que run-blindaje.ps1 (Linux / CI).
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
if [[ -f "$ROOT/scripts/blindaje-tests.full.txt" ]]; then
  MANIFEST="$ROOT/scripts/blindaje-tests.full.txt"
else
  MANIFEST="$ROOT/scripts/blindaje-tests.txt"
fi
SKIP_FRONTEND=0
for arg in "$@"; do
  if [[ "$arg" == "--skip-frontend" ]]; then
    SKIP_FRONTEND=1
  fi
done

export NEXUS_SKIP_DEMO_SEED=1
export NEXUS_JWT_SECRET=ci-test-jwt-secret
export NEXUS_REAL_MODE=1

mapfile -t TESTS < <(grep -v '^\s*#' "$MANIFEST" | grep -v '^\s*$' || true)
if [[ ${#TESTS[@]} -eq 0 ]]; then
  echo "blindaje-tests.txt vacío" >&2
  exit 1
fi

echo "== Nexus blindaje =="
echo "Repo: $ROOT"

cd "$ROOT/backend"
echo ""
echo "[1/3] Import app.main..."
python -c "from app.main import app; print('OK:', app.title)"

echo ""
echo "[2/3] Pytest blindaje (${#TESTS[@]} archivos)..."
python -m pytest "${TESTS[@]}" -q

if [[ "$SKIP_FRONTEND" -eq 0 ]]; then
  echo ""
  echo "[3/3] Frontend production build..."
  cd "$ROOT/frontend"
  export VITE_API_URL=http://127.0.0.1:8002
  npm run build
else
  echo ""
  echo "[3/3] Frontend omitido (--skip-frontend)"
fi

echo ""
echo "Blindaje OK."