#!/usr/bin/env bash
set -euo pipefail

# Telegram Drive — Safe restore script for PostgreSQL & sessions volume.
# Usage: ./deployment/restore.sh /path/to/backup/<timestamp> --yes

if [[ $# -lt 1 ]]; then
  echo "Usage: $0 <backup_dir> [--yes]" >&2
  exit 1
fi

BACKUP_PATH="$(cd "$1" && pwd)"
CONFIRM="${2:-}"

if [[ "${CONFIRM}" != "--yes" ]]; then
  echo "Refusing to overwrite live data without --yes flag." >&2
  exit 1
fi

if [[ ! -f "${BACKUP_PATH}/postgres.dump" ]]; then
  echo "Missing ${BACKUP_PATH}/postgres.dump" >&2
  exit 1
fi

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_DIR="$(cd "${SCRIPT_DIR}/.." && pwd)"
cd "${PROJECT_DIR}"

if [[ -f ".env" ]]; then
  set -a
  # shellcheck disable=SC1091
  source ".env"
  set +a
fi

PROJECT_NAME="${COMPOSE_PROJECT_NAME:-$(basename "${PROJECT_DIR}")}"
COMPOSE="docker compose -f docker-compose.yml -f docker-compose.prod.yml"

if [[ -f "${BACKUP_PATH}/SHA256SUMS" ]]; then
  echo "[restore] Verifying checksums..."
  (cd "${BACKUP_PATH}" && sha256sum -c SHA256SUMS)
fi

echo "[restore] Stopping api, worker, and beat containers..."
${COMPOSE} stop api worker beat

echo "[restore] Restoring PostgreSQL database..."
${COMPOSE} exec -T postgres pg_restore \
  -U "${POSTGRES_USER:-tdrive}" \
  -d "${POSTGRES_DB:-telegram_drive}" \
  --clean \
  --if-exists \
  --no-owner \
  --no-privileges \
  < "${BACKUP_PATH}/postgres.dump"

if [[ -f "${BACKUP_PATH}/sessions_data.tar.gz" ]]; then
  echo "[restore] Restoring sessions_data volume..."
  SESSIONS_VOL="${PROJECT_NAME}_sessions_data"
  docker run --rm \
    -v "${SESSIONS_VOL}:/data/sessions" \
    -v "${BACKUP_PATH}:/backup:ro" \
    alpine:3.20 \
    sh -c "find /data/sessions -mindepth 1 -delete && tar -xzf /backup/sessions_data.tar.gz -C /data/sessions"
fi

echo "[restore] Restarting services..."
${COMPOSE} start api worker beat

echo "[restore] Restore complete. Run ./deployment/health-check.sh to verify."
