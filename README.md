# Telegram Drive

A self-hosted, platform-independent personal cloud storage web application powered by **Telegram MTProto**.

> **Status:** MVP Complete (Phases 0–10). See [IMPLEMENTATION_STATUS.md](./IMPLEMENTATION_STATUS.md) and [CHANGELOG.md](./CHANGELOG.md).

## Key Features

- **Secure Owner Authentication:** One-time single-owner bootstrap, Argon2id password hashing, opaque SHA-256-hashed server-side sessions (`HttpOnly` cookies), constant-time CSRF verification, Redis rate limiting, and sanitized audit logs.
- **Telegram Account Management:** Server-side `TELEGRAM_API_ID` / `TELEGRAM_API_HASH`, phone → OTP → optional 2FA login flow, AES-256-GCM encrypted `StringSession` storage at rest, dynamic upload limit detection (~2 GiB standard / ~4 GiB Premium), and remote session revocation.
- **Private Storage Channels:** Create new private storage channels or connect existing ones with automatic privacy (rejects public channels) and posting-permission verification.
- **Resumable Browser Uploads:** Multi-file drag-and-drop uploader streaming 16 MiB parts directly to disk under Caddy's 128 MB edge cap, processed asynchronously by Celery workers.
- **Large-File Engine & Manifest v1:** Bounded-memory streaming SHA-256, automatic splitting below the account's detected Telegram limit, per-chunk resume-on-retry, and versioned JSON manifests uploaded after all chunks succeed.
- **File Manager & Verified Downloads:** Dashboard (honest PostgreSQL-indexed metrics), My Files, Folders, search, rename/move, soft-delete, Download Queue with per-chunk and final SHA-256 verification, binary reconstruction, streaming HTTP delivery, and automatic staging cleanup.
- **Live Progress & Reliability:** Redis Pub/Sub job events, authenticated `WS /api/v1/ws/jobs` WebSocket gateway with auto-reconnect, and scheduled DB-aware orphan staging reaping via Celery Beat.

## Technology Stack

- **Frontend:** React 18, TypeScript, Vite, Tailwind CSS, React Router, TanStack Query, Vitest
- **Backend:** Python 3.12, FastAPI, Pydantic v2, SQLAlchemy 2, Alembic, Telethon 1.46, cryptography 45, Argon2id
- **Infrastructure:** PostgreSQL 16, Redis 7, Celery 5, Caddy 2 (automatic HTTPS), Docker Compose V2

## Quick Start (Local Development)

1. Copy the environment template and set strong secrets:
   ```bash
   cp .env.example .env
   ```
   Generate a 32-byte base64 key for `SESSION_ENCRYPTION_KEY`:
   ```bash
   python3 -c "import base64, os; print(base64.b64encode(os.urandom(32)).decode())"
   ```
2. Start the development stack:
   ```bash
   docker compose up -d --build
   ```
3. Apply database migrations:
   ```bash
   docker compose exec api alembic upgrade head
   ```
4. Open the app:
   - Frontend: `http://localhost:5173`
   - API Health: `http://localhost:8000/api/v1/health`
   - OpenAPI Docs (dev only): `http://localhost:8000/docs`

### Optional S3/MinIO Profile
```bash
docker compose --profile s3 up -d --build
```

## Running Tests

```bash
# Backend (unit + integration + security = 45 tests)
docker compose exec api pytest -v

# Frontend (Vitest + TypeScript + Vite build)
cd frontend && npm test && npm run build
```

## Production Deployment

- **Single-VPS Docker Compose + Caddy HTTPS:** [deployment/README.md](./deployment/README.md)
- **Azure CLI Provisioning Readiness (no resources created):** [deployment/AZURE_DEPLOYMENT.md](./deployment/AZURE_DEPLOYMENT.md)
- **Operational Scripts:** [deployment/backup.sh](./deployment/backup.sh), [deployment/restore.sh](./deployment/restore.sh), [deployment/health-check.sh](./deployment/health-check.sh)

## Security Notice

Never commit `.env`, Telegram `.session` files, private keys, or `SESSION_ENCRYPTION_KEY`. Keep `TELEGRAM_API_ID` and `TELEGRAM_API_HASH` strictly server-side.
