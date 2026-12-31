#!/usr/bin/env bash
set -euo pipefail

# Telegram Drive — Production health & staging disk check.

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_DIR="$(cd "${SCRIPT_DIR}/.." && pwd)"
cd "${PROJECT_DIR}"

if [[ -f ".env" ]]; then
  set -a
  # shellcheck disable=SC1091
  source ".env"
  set +a
fi

COMPOSE="docker compose -f docker-compose.yml -f docker-compose.prod.yml"

echo "[health] Container status:"
${COMPOSE} ps

echo "[health] Internal API readiness:"
${COMPOSE} exec -T api python -c "import urllib.request; print(urllib.request.urlopen('http://127.0.0.1:8000/api/v1/health').read().decode())"

echo "[health] Staging disk usage:"
${COMPOSE} exec -T api df -h /data/staging

if [[ -n "${DOMAIN:-}" ]]; then
  echo "[health] Public HTTPS endpoint (${DOMAIN}):"
  curl -fsS --max-time 10 "https://${DOMAIN}/api/v1/health" && echo
fi
