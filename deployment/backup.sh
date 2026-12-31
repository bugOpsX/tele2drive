#!/usr/bin/env bash
set -euo pipefail

# Telegram Drive — PostgreSQL & encrypted session backup script.
# Does NOT print or dump plaintext secrets into stdout.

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
BACKUP_DIR="${BACKUP_DIR:-/var/backups/telegram-drive}"
TIMESTAMP="$(date -u +%Y%m%dT%H%M%SZ)"
OUT_DIR="${BACKUP_DIR}/${TIMESTAMP}"
COMPOSE="docker compose -f docker-compose.yml -f docker-compose.prod.yml"

mkdir -p "${OUT_DIR}"
OUT_DIR="$(cd "${OUT_DIR}" && pwd)"
chmod 700 "${BACKUP_DIR}" "${OUT_DIR}"

echo "[backup] Dumping PostgreSQL database..."
TMP_DUMP="${OUT_DIR}/postgres.dump.tmp"
${COMPOSE} exec -T postgres pg_dump \
  -U "${POSTGRES_USER:-tdrive}" \
  -d "${POSTGRES_DB:-telegram_drive}" \
  --format=custom \
  --no-owner \
  --no-privileges \
  > "${TMP_DUMP}"
test -s "${TMP_DUMP}"
mv "${TMP_DUMP}" "${OUT_DIR}/postgres.dump"

echo "[backup] Archiving sessions volume (if present)..."
SESSIONS_VOL="${PROJECT_NAME}_sessions_data"
if docker volume inspect "${SESSIONS_VOL}" >/dev/null 2>&1; then
  docker run --rm \
    -v "${SESSIONS_VOL}:/data/sessions:ro" \
    -v "${OUT_DIR}:/backup" \
    alpine:3.20 \
    sh -c "tar -czf /backup/sessions_data.tar.gz -C /data/sessions . && chown $(id -u):$(id -g) /backup/sessions_data.tar.gz && chmod 600 /backup/sessions_data.tar.gz"
  (cd "${OUT_DIR}" && sha256sum postgres.dump sessions_data.tar.gz > SHA256SUMS)
else
  echo "[backup] Volume ${SESSIONS_VOL} not found; skipping session archive."
  (cd "${OUT_DIR}" && sha256sum postgres.dump > SHA256SUMS)
fi

chmod 600 "${OUT_DIR}"/*

echo "[backup] Backup complete: ${OUT_DIR}"
echo "[backup] Reminder: Store your SESSION_ENCRYPTION_KEY and .env separately in a secure password manager/KMS."
