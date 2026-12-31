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

### Phase 4 — Private Channel Management
- Added `storage_channels` SQLAlchemy model and Alembic migration `0003_storage_channels`.
- Extended `TelegramClientAdapter` / `TelethonClientAdapter` / `MockTelegramClientAdapter` with `create_private_channel` and `inspect_channel` (validates private channel status and posting permission).
- Added `/api/v1/channels/*` endpoints (`GET`, `/create`, `/connect`, `/{id}/set-default`, `/{id}/verify`, `DELETE`) with CSRF enforcement, owner scoping, and audit logging.
- Built `StorageChannelsPanel` integrated into the **Telegram Connection** page.
- Added channel lifecycle & validation integration tests (26/26 backend tests passing).

### Phase 5 — Browser Uploads and Background Queue
- Added `folders`, `files`, `upload_sessions`, and `jobs` SQLAlchemy models and Alembic migration `0004_files_uploads_jobs`.
- Added `upload_part_size_bytes` (`16 MiB` default, `64 MiB` max — kept strictly under Caddy's `128 MB` part limit) and `max_upload_size_bytes`.
- Extended `LocalStagingBackend` with `write_async_stream`, streaming `assemble_and_hash` (bounded memory), and `delete_prefix`.
- Extended `TelegramClientAdapter` / `TelethonClientAdapter` / `MockTelegramClientAdapter` with `upload_file`.
- Implemented Celery upload worker (`app.workers.upload.process_upload_job`), `/api/v1/uploads/*` (init, status, stream part, complete, abort), and `/api/v1/jobs/*` (list, get, retry, cancel).
- Built frontend **Upload Queue** page (`UploadsPage.tsx`) with multi-file resumable browser uploader and job polling.
- Added upload-to-worker lifecycle integration test (27/27 backend tests passing).

### Phase 6 — Large-File Splitting and Manifest System
- Added `file_chunks` SQLAlchemy model and Alembic migration `0005_file_chunks`.
- Added pure bounded-memory streaming `file_processing.py` (`sha256_file`, `split_file`, `reconstruct_file` with per-chunk and final SHA-256 verification).
- Added Pydantic `ManifestV1` schema, serializer, and validator (`services/manifest.py`).
- Updated `workers/upload.py` to split oversized files automatically, persist `file_chunks` immediately after each chunk succeeds (enabling resume-on-retry), upload `<filename>.tdrive-manifest.json` after all chunks succeed, and clean temporary staging files.
- Added unit tests for streaming split/reconstruct/corruption detection and integration test for oversized chunked upload + retry resume + binary reconstruction (31/31 backend tests passing).

### Phase 7 — File Manager and Downloads
- Extended `TelegramClientAdapter` / `TelethonClientAdapter` / `MockTelegramClientAdapter` with `download_message_media`.
- Implemented Celery download & reconstruction worker (`workers/download.py`) verifying per-chunk and final SHA-256 hashes before marking downloads ready.
- Added `/api/v1/dashboard/summary`, `/api/v1/folders`, and `/api/v1/files` (list, search, detail, rename/move, soft-delete, enqueue download, streaming download with automatic post-delivery staging cleanup).
- Built frontend **Dashboard**, **My Files**, **Folders**, **Download Queue**, and **Storage Overview** pages (strictly indexed metrics; no fabricated Telegram quota numbers).
- Added end-to-end folder/file/dashboard/chunked-download integration test (32/32 backend tests passing, 3/3 frontend tests passing).

### Phase 8 — Live Progress and Reliability
- Added Redis Pub/Sub job event publisher (`services/events.py`) wired into upload and download workers.
- Added authenticated WebSocket gateway `WS /api/v1/ws/jobs` (`api/v1/ws.py`) enforcing session cookie auth (`1008` on unauthenticated).
- Replaced placeholder cleanup task in `workers/maintenance.py` with DB-aware reaping of expired open upload sessions and stale download staging directories.
- Added auto-reconnecting `useJobEvents` WebSocket hook in the frontend shell for instant query invalidation across Dashboard, Files, Upload Queue, and Download Queue.
- Added WebSocket auth, event publishing, and orphan cleanup tests (35/35 backend tests passing, 3/3 frontend tests passing).

### Phase 9 — Security Hardening and Comprehensive Testing
- Added `Permissions-Policy` and `Cross-Origin-Opener-Policy` security headers in `app/main.py`.
- Hardened `Content-Disposition` filename sanitization in `files.py` against CRLF/header/path injection.
- Added cross-owner isolation integration test (`test_owner_isolation.py`) covering files, folders, channels, uploads, jobs, and security headers.
- Expanded `test_security_controls.py` with filename traversal/control-char sanitization tests.
- Full verification passed: 45/45 backend tests, 3/3 frontend tests, frontend prod build, Compose dev/prod configs, `caddy validate`, shell syntax checks, and Git secret audit.

### Phase 10 — Production Deployment and Documentation (`v1.0.0-mvp`)
- Finalized `README.md`, `ARCHITECTURE.md`, `IMPLEMENTATION_STATUS.md`, and `CHANGELOG.md` for the completed MVP.
- Verified production deployment runbooks (`deployment/README.md`, `deployment/AZURE_DEPLOYMENT.md`), Compose overrides, Caddyfile, and backup/restore/health scripts.
- Committed and pushed complete MVP cleanly to `https://github.com/bugOpsX/tele2drive`.
