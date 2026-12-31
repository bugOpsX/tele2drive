# Telegram Drive

A self-hosted, platform-independent personal cloud storage web application powered by Telegram MTProto.

> **Status:** Under active phased development. See [IMPLEMENTATION_STATUS.md](./IMPLEMENTATION_STATUS.md) for current phase progress.

## Architecture Overview

- **Frontend:** React, TypeScript, Vite, Tailwind CSS, React Router, TanStack Query
- **Backend:** Python 3.12, FastAPI, Pydantic v2, SQLAlchemy 2, Alembic, Telethon
- **Background Processing:** Celery + Redis
- **Metadata Store:** PostgreSQL 16
- **Temporary Staging:** Shared Docker volume (default) or S3-compatible storage (MinIO profile)
- **Permanent File Storage:** Private Telegram channel via MTProto

Detailed design documentation is maintained in [ARCHITECTURE.md](./ARCHITECTURE.md).

## Quick Start (Phase 1 Foundation)

1. Copy environment template and customize secrets:
   ```bash
   cp .env.example .env
   ```
2. Start the development stack:
   ```bash
   docker compose up --build
   ```
3. For single-VPS production deployment with Caddy HTTPS, see [deployment/README.md](./deployment/README.md).
3. Verify endpoints:
   - Frontend: `http://localhost:5173`
   - Backend API health: `http://localhost:8000/api/v1/health`
   - OpenAPI docs (dev only): `http://localhost:8000/docs`

### Optional MinIO Profile
To include an S3-compatible local staging server:
```bash
docker compose --profile s3 up --build
```

## Security Notice

- Never commit `.env`, Telegram `.session` files, or encryption keys.
- `TELEGRAM_API_ID` and `TELEGRAM_API_HASH` remain strictly server-side and are only required starting in Phase 3.

## Documentation

- [ARCHITECTURE.md](./ARCHITECTURE.md) — System design, data model, API surface, and security architecture
- [IMPLEMENTATION_STATUS.md](./IMPLEMENTATION_STATUS.md) — Phase-by-phase progress and verification log
- [CHANGELOG.md](./CHANGELOG.md) — Release and change history
- [.env.example](./.env.example) — Environment variable reference
