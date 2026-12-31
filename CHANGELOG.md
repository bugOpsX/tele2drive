# Changelog

All notable changes to Telegram Drive are documented in this file.

## [Unreleased]

### Phase 0 — Discovery and Architecture
- Inspected empty workspace and host environment.
- Designed full architecture proposal, component map, database schema, API surface, security model, infrastructure plan, and risk matrix.

### Phase 1 — Project Foundation and Infrastructure
- Initialized Git repository, `.gitignore`, and `.env.example`.
- Added core documentation (`README.md`, `ARCHITECTURE.md`, `IMPLEMENTATION_STATUS.md`, `CHANGELOG.md`).
- Scaffolded FastAPI backend (`python:3.12-slim`), structured logging, config management, DB/Redis helpers, staging storage abstraction, Celery worker/beat skeleton, Alembic skeleton, and pytest suite.
- Scaffolded React + TypeScript + Vite + Tailwind CSS frontend shell with light/dark mode toggle, React Router, TanStack Query, live health check, and Vitest suite.
- Added Docker Compose stack (`postgres`, `redis`, `api`, `worker`, `beat`, `frontend`, `caddy` in prod, and optional `minio` profile).
- Added production deployment architecture (`docker-compose.prod.yml`, `Caddyfile`, `.dockerignore` files, `deployment/README.md`, `deployment/AZURE_DEPLOYMENT.md`, `deployment/backup.sh`, `deployment/restore.sh`, `deployment/health-check.sh`).
- Focused Phase 1 review fixes: bumped `redis` dependency to `>=6.1.0,<8.0.0` (required by Kombu/Celery), fixed `%`-formatted secret redaction in `JsonLogFormatter`, tightened `/data/sessions` and `/data/secrets` to `700`, scoped Caddy `128MB` body limit strictly to upload part routes (`16MB` elsewhere), removed redundant `X-Forwarded-Proto` header overrides, hardened `backup.sh`/`restore.sh` (atomic `pg_dump`, dynamic project volume name, resolved paths, dotfile cleanup), and documented 3-tier upload size separation in `ARCHITECTURE.md`.

### Phase 2 — Platform Authentication and Database
- Added `argon2-cffi` and `email-validator` dependencies.
- Added SQLAlchemy 2 models (`users`, `user_sessions`, `owner_settings`, `audit_logs`) and initial Alembic migration `0001_initial_auth_and_core`.
- Implemented Argon2id password hashing, opaque SHA-256-hashed session/CSRF tokens with constant-time verification, Redis-backed rate limiting, and secret-sanitized audit logging.
- Added `/api/v1/auth/*` (status, one-time setup, login, logout, me, change-password), `/api/v1/settings`, and `/api/v1/audit-logs`.
- Built frontend API client (automatic `X-CSRF-Token`), owner Setup/Login page, auth-gated app shell with logout, and functional Settings page with audit log view.
- Added backend integration & security tests (18/18 passing) and frontend auth-gating tests (3/3 passing).

### Phase 3 — Telegram Authentication and Session Management
- Added `telethon` (`1.46.0`) and `cryptography` (`45.0.7`).
- Added AES-256-GCM encryption helper (`core/crypto.py`) with unique 96-bit nonces, key-version AAD, tamper detection, and phone masking.
- Added `telegram_accounts` SQLAlchemy model and Alembic migration `0002_telegram_accounts`.
- Implemented Telegram client abstraction (`TelethonClientAdapter`, `MockTelegramClientAdapter`), dynamic upload limit calculation (standard ~2 GiB / Premium ~4 GiB via `appConfig`), encrypted Redis login state store (10-minute TTL), and `TelegramConnectionManager`.
- Added `/api/v1/telegram/*` endpoints (`status`, `auth/start`, `auth/verify-code`, `auth/verify-2fa`, `refresh-limits`, `disconnect`) with CSRF enforcement, rate limiting, and audit logging.
- Built frontend 3-step **Telegram Connection** page (`TelegramPage.tsx`) with masked phone, Premium badge, detected limit display, refresh, and disconnect controls.
- Added crypto unit tests and mock Telegram OTP/2FA integration tests (25/25 backend tests passing).
