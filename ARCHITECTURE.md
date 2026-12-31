# Telegram Drive — Architecture

## 1. Overview

Telegram Drive is a single-owner personal cloud storage platform structured with explicit `owner_id` ownership boundaries so multi-user support can be introduced later without schema rewrites.

All file hashing, splitting, reconstruction, and Telegram MTProto communication execute asynchronously on the backend via Celery workers.

## 2. Core Defaults (Approved After Phase 0)

| Decision | Choice |
| :--- | :--- |
| Staging backend (MVP default) | Shared local Docker volume (`STAGING_BACKEND=local`), abstracted behind `StorageBackend` with optional MinIO profile (`--profile s3`) |
| Default split chunk size | `512 MiB` (`536,870,912` bytes), configurable up to the account's detected Telegram limit |
| Backend runtime image | `python:3.12-slim` for mature wheels across crypto, DB, Celery, and Telethon |
| Version control | Git repository initialized in project root |

## 3. Component Separation

1. **Frontend (`frontend/`)** — React + TypeScript + Vite + Tailwind CSS SPA communicating over REST + WebSocket.
2. **FastAPI Backend (`backend/app/api/`)** — Request validation, auth/CSRF middleware, streaming HTTP responses, WebSocket bridge.
3. **Authentication Service (`backend/app/services/auth.py`)** — Argon2id hashing, opaque hashed sessions, CSRF tokens (Phase 2).
4. **Telegram Connection Manager (`backend/app/services/telegram/`)** — Telethon lifecycle, phone/OTP/2FA flow, AES-256-GCM session encryption, dynamic limit detection (Phase 3–4).
5. **File Processing Service (`backend/app/services/file_processing.py`)** — Streaming SHA-256, chunk splitting, binary reconstruction, manifest v1 (Phase 6).
6. **Staging Storage (`backend/app/services/staging.py`)** — Abstract `StorageBackend` interface with `LocalStagingBackend` (active) and S3 placeholder for Phase 5+/scaling.
7. **Background Workers (`backend/app/workers/`)** — Celery workers for `uploads`, `downloads`, and `maintenance` queues plus Beat scheduler.
8. **PostgreSQL (`backend/app/models/`, `backend/alembic/`)** — Persistent metadata, ownership boundaries, manifests, job states, audit logs.
9. **Redis** — Celery broker/result backend, distributed Telethon session locks, ephemeral Telegram login state, Pub/Sub progress events.

## 4. Security Baseline

- Explicit CORS origin allowlist (never `*` with credentials).
- Security headers middleware (`X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`, `Referrer-Policy: no-referrer`).
- Structured JSON logging with secret-redaction filter covering both message templates, `%`-formatted arguments, and tracebacks.
- Least-privilege container mount permissions (`700` on `/data/sessions` and `/data/secrets`, `750` on `/data/staging`).
- `TELEGRAM_API_ID`, `TELEGRAM_API_HASH`, `SECRET_KEY`, and `SESSION_ENCRYPTION_KEY` remain server-side only.
- Health endpoint reports service readiness only, never environment secrets or stack traces.

## 5. Large-File Upload Size Separation (Phase 5–6 Design)

Three distinct size limits are intentionally kept separate so multi-GB files never hit reverse-proxy caps or blow up RAM:

| Layer | Limit / Default | Purpose |
| :--- | :--- | :--- |
| **Caddy HTTP request body cap** | `16MB` (standard API), `128MB` (`PUT /api/v1/uploads/{id}/parts/{n}`) | Edge DoS protection per single HTTP request. |
| **Browser resumable upload part size** | `16 MiB` default (`64 MiB` max) | Browser slices files into retryable parts streamed directly to staging on disk (never buffered in RAM). Files of any size up to `MAX_UPLOAD_SIZE_BYTES` work seamlessly under Caddy's `128MB` per-part ceiling. |
| **Telegram MTProto chunk size** | `512 MiB` default (`DEFAULT_CHUNK_SIZE_BYTES`), up to account's detected `2 GiB` / `4 GiB` limit | Backend-to-Telegram chunking of the assembled file, tracked with per-chunk SHA-256 and JSON manifest v1. |

Required implementation work in Phase 5:
- `POST /api/v1/uploads/init` returns `part_size_bytes` (validated `< 128 MB`) and verifies staging free space.
- `PUT /api/v1/uploads/{upload_id}/parts/{part_index}` streams `request.stream()` in fixed 1 MiB buffers directly to a temp file and atomically renames into place (no `await request.body()` loading whole parts into RAM).
- `POST /api/v1/uploads/{upload_id}/complete` verifies every part exists and matches expected total size before enqueueing the Celery upload worker.

## 6. Security Headers & Isolation (Phase 9)

- `X-Content-Type-Options: nosniff`
- `X-Frame-Options: DENY`
- `Referrer-Policy: no-referrer`
- `Permissions-Policy: camera=(), microphone=(), geolocation=()`
- `Cross-Origin-Opener-Policy: same-origin`
- Strict `owner_id` filtering on every database query and WebSocket channel (`jobs:{owner_id}`).
- `Content-Disposition` filename sanitization strips `"`, `\r`, `\n`, `;`, `/`, and `\`.

## 7. Completed Phases (0–10)

- Phase 0: Discovery and architecture (Completed)
- Phase 1: Project foundation and infrastructure (Completed)
- Phase 2: Platform authentication and database (Completed)
- Phase 3: Telegram authentication and session management (Completed)
- Phase 4: Private channel management (Completed)
- Phase 5: Browser uploads and background queue (Completed)
- Phase 6: Large-file splitting and manifest system (Completed)
- Phase 7: File manager and downloads (Completed)
- Phase 8: Live progress and reliability (Completed)
- Phase 9: Security hardening and comprehensive testing (Completed)
- Phase 10: Production deployment and documentation (Completed)
