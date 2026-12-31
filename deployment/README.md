# Telegram Drive — Single-VPS Production Deployment Guide

This guide covers deploying Telegram Drive on a single Linux VPS (Ubuntu Server 24.04 LTS, `amd64` or `arm64`) using Docker Compose V2 and Caddy for automatic HTTPS.

## Architecture & Network Isolation

- **Public entry point:** `caddy` ONLY (ports `80/tcp`, `443/tcp`, `443/udp`).
- **Internal services:** `postgres`, `redis`, `api`, `worker`, `beat`, and `frontend` have **no published host ports** in production.
- **Persistent volumes:** `pgdata`, `redisdata`, `sessions_data`, `secrets_data`, `staging_data`, `caddy_data`, `caddy_config`.

## Multi-Architecture Support (`linux/amd64` & `linux/arm64`)

All base images are official multi-arch images:
- `postgres:16-alpine`
- `redis:7-alpine`
- `python:3.12-slim`
- `node:20-alpine`
- `nginx:1.27-alpine`
- `caddy:2-alpine`
- `alpine:3.20` (used by backup/restore helpers)

## Step-by-Step Deployment

### 1. Prepare Linux Server
```bash
sudo apt update && sudo apt upgrade -y
sudo ufw allow OpenSSH
sudo ufw allow 80/tcp
sudo ufw allow 443/tcp
sudo ufw allow 443/udp
sudo ufw enable
```
Restrict SSH further to key-based authentication and your trusted IP/VPN where possible.

### 2. Install Docker Engine & Compose V2
Follow the official Docker Ubuntu installation guide: https://docs.docker.com/engine/install/ubuntu/
Verify:
```bash
docker --version
docker compose version
```

### 3. Configure DNS
Create an `A` record (and optional `AAAA` record) pointing your `DOMAIN` (e.g., `drive.example.com`) to the VPS public IPv4 address. Wait for propagation before starting Caddy.

### 4. Configure Environment Variables
```bash
git clone <your-repo-url> tele2drive
cd tele2drive
cp .env.example .env
chmod 600 .env
```
Fill in strong values for:
- `DOMAIN` and `CADDY_EMAIL`
- `POSTGRES_PASSWORD` (and matching `DATABASE_URL`)
- `SECRET_KEY`
- `SESSION_ENCRYPTION_KEY`
- `TELEGRAM_API_ID` and `TELEGRAM_API_HASH` (required starting Phase 3)
- `CORS_ALLOWED_ORIGINS=https://<your-domain>`

### 5. Pull Application Code (Updates)
```bash
git fetch origin
git checkout <release-tag-or-branch>
```

### 6. Build Containers
```bash
docker compose -f docker-compose.yml -f docker-compose.prod.yml build
```

### 7. Start Services
```bash
docker compose -f docker-compose.yml -f docker-compose.prod.yml up -d
```

### 8. Run Database Migrations
```bash
docker compose -f docker-compose.yml -f docker-compose.prod.yml exec api alembic upgrade head
```

### 9. Verify Health
```bash
./deployment/health-check.sh
```

### 10. Connect Telegram
Log in to `https://<your-domain>`, navigate to **Telegram Connection**, authenticate with your phone number, OTP, and optional 2FA password (available starting Phase 3).

### 11. Test Real Uploads & Downloads
Upload a small test file, confirm it appears in your private Telegram channel, download it back, and verify checksum integrity (available starting Phases 5–7).

## Update & Rollback Strategy

- **Never run `docker compose down -v` during normal updates** (that deletes persistent volumes).
- **Safe update:**
  1. Run `./deployment/backup.sh`
  2. Pull new code/tag
  3. Rebuild: `docker compose -f docker-compose.yml -f docker-compose.prod.yml build`
  4. Apply migrations: `docker compose -f docker-compose.yml -f docker-compose.prod.yml exec api alembic upgrade head`
  5. Recreate changed services: `docker compose -f docker-compose.yml -f docker-compose.prod.yml up -d`
  6. Run `./deployment/health-check.sh`
- **Restart a single service:** `docker compose -f docker-compose.yml -f docker-compose.prod.yml restart worker`
- **Rollback:** Check out the previous Git tag, rebuild, and run `up -d`. If a migration must be reversed, restore the pre-update backup with `./deployment/restore.sh`.

## Backups & Encrypted Session Recovery

- **Automated backups (cron example — daily at 03:15 UTC):**
  ```cron
  15 3 * * * cd /opt/tele2drive && ./deployment/backup.sh >> /var/log/tdrive-backup.log 2>&1
  ```
- **Restore:**
  ```bash
  ./deployment/restore.sh /var/backups/telegram-drive/<timestamp> --yes
  ```
- **Encrypted session recovery:** Telegram sessions stored in PostgreSQL are encrypted with `SESSION_ENCRYPTION_KEY`. Back up `SESSION_ENCRYPTION_KEY` separately in a secure password manager or KMS — without it, encrypted session rows cannot be decrypted and you must re-authenticate Telegram.

## CI/CD Readiness

The repository separates development (`docker-compose.yml`) and production (`docker-compose.prod.yml`) configs cleanly for future GitHub Actions workflows (build, test, lint, optional image push). Automatic production deployments are intentionally disabled until explicitly authorized.
