# Global Receive-Only Disposable Email Platform

> **Blueprint**: v3.0 | 16 November 2026  
> **Status**: Phase 0 + Phase 1 — Foundation & Core Email Engine

A global, secure, privacy-first, **receive-only** disposable email SaaS platform.

> ⚠️ This platform **never** sends, relays, forwards, or composes email under any circumstance.

---

## Tech Stack

| Layer | Technology |
|-------|-----------|
| Backend API | Python 3.12 + FastAPI |
| Frontend | React 18 + Vite + TypeScript |
| Database | PostgreSQL 16 |
| Cache/Broker | Redis 7 |
| Workers | Celery 5 + Celery Beat |
| SMTP Gateway | Postfix (receive-only) |
| Spam Filter | Rspamd *(Phase 3)* |
| Malware Scan | ClamAV *(Phase 3)* |
| Object Storage | MinIO (dev) / AWS S3 (prod) |
| Reverse Proxy | Nginx |
| Deployment | Docker Compose |
| OS | Ubuntu 24.04 |
| Monitoring | Prometheus + Grafana *(Phase 4)* |

---

## Quick Start (Local Development)

### Prerequisites
- Docker + Docker Compose v2
- Node 20+ (for frontend dev outside Docker)
- Python 3.12+ (for backend dev outside Docker)

### 1. Clone & configure

```bash
git clone <repo-url>
cd temp-mail
cp .env.example .env
# Edit .env — set POSTGRES_PASSWORD, REDIS_PASSWORD, MINIO_ROOT_PASSWORD,
# S3_SECRET_ACCESS_KEY, APP_SECRET_KEY
```

### 2. Run Services with Docker

You can run the full unified stack or run frontend and backend completely separately:

#### Option A: Full Stack (Nginx + Backend + Frontend)
```bash
docker compose up --build
```
- **Web App** → http://localhost:80
- **API Backend** → http://localhost:8000/api/v1 (or via Nginx at http://localhost:80/api/v1)
- **Interactive Swagger UI** → http://localhost:8000/docs (or http://localhost:80/docs)
- **MinIO Console** → http://localhost:9001
- **Prometheus / Grafana** → http://localhost:9090 / http://localhost:3000

#### Workflow: Strict 3-Tier Decoupled Mode
In this mode, each tier runs completely independently on Docker, communicating over the shared `tempmail_net` bridge:

1. **Step 1: Start Database & Storage Tier (Postgres, Redis, MinIO, Adminer)**
   ```bash
   docker compose -f docker-compose.db.yml up -d
   ```
   - **PostgreSQL 16** → localhost:5432
   - **Redis 7** → localhost:6379
   - **MinIO Console** → http://localhost:9001
   - **Adminer Database GUI** → http://localhost:8080

2. **Step 2: Start Backend App Tier (FastAPI, Swagger, Postfix, Celery)**
   ```bash
   docker compose -f docker-compose.backend.yml up --build
   ```
   - Connects to database tier over `tempmail_net`.
   - Auto-runs database migrations on startup.
   - **API & Interactive Swagger UI** → http://localhost:8000/docs
   - **ReDoc Documentation** → http://localhost:8000/redoc
   - **Direct API Base** → http://localhost:8000/api/v1
   - **Postfix SMTP Gateway** → localhost:25 (receive-only)

3. **Step 3: Start Frontend Tier (React 18 + Vite)**
   ```bash
   docker compose -f docker-compose.frontend.yml up --build
   ```
   - **Frontend App** → http://localhost:5173 (proxies `/api` directly to backend container on port 8000)

### 3. Database Web Management (Adminer)

Open **http://localhost:8080** in your browser to inspect tables and data visually:
- **System**: PostgreSQL
- **Server**: `db` (or `localhost` if connecting from host)
- **Username**: `tempmail_user`
- **Password**: `tempmail_password` (from `.env`)
- **Database**: `tempmail`

### 4. Database Migrations

When running the backend container (`docker-compose.backend.yml`), database migrations run automatically on startup.
You can also run migrations manually anytime:
```bash
# When running full stack:
docker compose exec api alembic upgrade head

# When running backend separately:
docker compose -f docker-compose.backend.yml exec api alembic upgrade head
```

### 5. Interactive API Testing with Swagger UI

1. Open **http://localhost:8000/docs** in your browser.
2. Click the green **Authorize** button at the top right.
3. Test public inboxes:
   - Call `POST /api/v1/inboxes` to generate a temporary email address and access token.
   - Enter `Bearer <access_token>` in Swagger Authorize modal.
4. Test user private inboxes & billing:
   - Call `POST /api/v1/auth/register` or `POST /api/v1/auth/login`.
   - Copy `access_token` and enter in **BearerAuth** field.
5. Test developer platform:
   - Enter your developer API key `tm_live_...` in **ApiKeyAuth** (`X-API-Key`).
   - All subsequent requests executed via **"Try it out"** will automatically carry the credentials.

---

## Development

### Backend (Python)

```bash
cd backend
pip install -r requirements.txt -r requirements-dev.txt

# Run tests
pytest tests/ -v

# Lint
ruff check .

# Security scan
bandit -r . -ll --exclude ./tests,./migrations
```

### Frontend (React)

```bash
cd frontend
npm install
npm run dev      # Vite dev server on :5173
npm run test     # Vitest
npm run lint     # ESLint
```

---

## Security Notes

- Port 465/587 (SMTP submission) are **disabled** in Postfix `master.cf`
- Outbound TCP 25/465/587/2525 must be **blocked at host/cloud firewall** before production
- `/internal/*` endpoints are blocked by Nginx — never publicly accessible
- All secrets are loaded from environment variables — never hardcoded
- Email body content is **never logged**
- HTML bodies are sanitized with `nh3` before storage
- Access tokens are stored as SHA-256 hashes only

---

## Project Structure

```
temp-mail/
├── backend/              # FastAPI application
│   ├── main.py           # App factory
│   ├── config.py         # Settings from env vars
│   ├── database.py       # Async SQLAlchemy
│   ├── models/           # ORM models (16 tables)
│   ├── schemas/          # Pydantic schemas
│   ├── routers/          # API route handlers
│   ├── workers/          # Celery tasks (email processor, expiry)
│   ├── storage/          # S3 client wrapper
│   ├── smtp/             # Postfix recipient validator
│   ├── migrations/       # Alembic migrations
│   └── tests/            # pytest tests
├── frontend/             # React + Vite + TypeScript
├── infra/
│   ├── docker/           # Dockerfiles
│   │   ├── api/          # FastAPI Dockerfile
│   │   ├── worker/       # Celery Dockerfile
│   │   └── postfix/      # Receive-only Postfix
│   └── nginx/            # Nginx config
├── docker-compose.yml    # Dev environment
├── .env.example          # Environment variable template
└── .github/workflows/    # CI pipeline
```

---

## Deployment Roadmap

| Phase | Description | Status |
|-------|-------------|--------|
| **0** | Foundation — Docker, API skeleton, React skeleton | ✅ Done |
| **1** | Core email engine — Postfix, Celery, DB, S3 | ✅ Done |
| 2 | MVP UX — Inbox viewer, OTP UI, WebSocket, mobile | ⏳ Pending approval |
| 3 | Security hardening — Rspamd, ClamAV, CAPTCHA | ⏳ Pending |
| 4 | India beta — DNS/MX, public SMTP, monitoring | ⏳ Pending |
| 5 | Monetization — Subscriptions, payment gateway | ⏳ Pending |
| 6 | US/UK regional infra | ⏳ Pending |
| 7 | EU — GDPR, EEA infra | ⏳ Pending |
| 8 | Enterprise trust — SOC 2, ISO 27001 readiness | ⏳ Pending |

---

## Legal Notice

This software is not legal advice, legal clearance, or a compliance certification.  
Obtain jurisdiction-specific legal review before commercial launch.
