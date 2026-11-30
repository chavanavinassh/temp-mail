# TempMail — Global Receive-Only Disposable Email Platform

A privacy-first, **100% receive-only** disposable email SaaS & developer platform built on a hardened **3-tier Docker architecture** (Presentation/Edge → Application/Workers → Data/Storage).

> ⚠️ **Strict Receive-Only Architecture**: This platform **never** sends, replies, forwards, or relays outbound SMTP email under any circumstance. Outbound TCP ports `25`, `465`, `587`, and `2525` are disabled in Postfix config and blocked at the host firewall level.

---

## Complete Tech Stack & Where Each Tool Is Used

### 1. Frontend (Presentation & UI)
| Technology | Version | Purpose / Where It Is Used |
|---|---|---|
| **React** | `^19.3.1` | Single-page application (`frontend/src/`) including Home, Live Inbox Reader, User Dashboard, Admin Control Center, Developer Hub, and Pricing |
| **TypeScript** | `~7.0.2` | Strict static typing across API clients, feature modules, plan entitlements, and UI components |
| **Vite** | `^8.3.6` | Fast dev server (`:5173`) and optimized production bundle (`dist/`) |
| **Tailwind CSS** | `^4.3.5` (`@tailwindcss/vite`) | Responsive utility styling, dark/light theme support, and tier matrix layouts |
| **TanStack React Query** | `^5.108.2` | Server-state caching, polling, and mutations for inboxes, messages, admin controls, and billing |
| **Axios** | `^1.21.1` | Typed HTTP client (`frontend/src/api/client.ts`) attaching user JWTs or scoped guest inbox Bearer tokens |
| **qrcode** | `^1.5.4` | Instant QR code generation for temporary mobile inbox pairing links |
| **WebSockets (Native)** | Browser API | Real-time inbound email arrival stream (`/api/v1/ws/inboxes/{id}`) |
| **oxlint** | `^1.90.0` | Ultra-fast frontend linting (`npm run lint`) |
| **Vitest + Testing Library + jsdom** | `^5.1.1` / `^16.3.3` / `^31.0.1` | Component and integration tests (`frontend/src/__tests__/`) |

### 2. Backend API & Application Logic
| Technology | Version | Purpose / Where It Is Used |
|---|---|---|
| **Python** | `3.12` | Core backend, Celery worker, MCP server, and SMTP policy runtime |
| **FastAPI** | `0.115.5` | Async REST API, WebSocket endpoints, OpenAPI/Swagger (`/docs`), and internal Postfix endpoints (`/internal/*`) |
| **Uvicorn (`[standard]`)** | `0.32.1` | ASGI server powering `api` (`--workers 2` in production) |
| **Pydantic v2 + pydantic-settings** | `2.10.3` / `2.6.1` | Request/response schemas (`backend/schemas/`) and `.env` validation (`backend/config.py`) |
| **SlowAPI** | `0.1.9` | Per-route API rate limiting (`rate_limiter.py`) backed by Redis/memory |
| **structlog** | `24.4.0` | Structured JSON request/pipeline logging (never logs message bodies or raw tokens) |
| **httpx** | `0.28.0` | Async HTTP client (Cloudflare Turnstile verification, webhooks, tests) |
| **nh3** | `0.2.18` | Rust-backed HTML sanitization before storing/rendering inbound emails |
| **dnspython** | `>=2.6.0` | Live `TXT` ownership challenge & `MX` record verification for custom domains (`domain_service.py`, `domain_health_worker.py`) |
| **passlib[argon2] + argon2-cffi** | `1.7.4` / `>=23.1.0` | Password hashing for user and admin accounts |
| **python-jose + PyJWT + cryptography** | `3.3.0` / `>=2.9.0` / `>=42.0.0` | JWT access tokens, API key signing, and encryption helpers (`backend/auth/`, `backend/security/`) |
| **Stripe SDK** | `>=10.0.0` | Subscription checkout sessions and webhook handling (`backend/billing/`) |
| **In-memory metrics (`metrics.py`)** | Custom | Zero-dependency internal counters (inboxes created, outbound SMTP block counters) |

### 3. Data, Caching & Object Storage (Tier 3)
| Technology | Version | Purpose / Where It Is Used |
|---|---|---|
| **PostgreSQL** | `16` (`postgres:16-alpine`) | Primary relational store for users, plans, feature/limit overrides, domains, inboxes, messages metadata, API keys, webhooks, and audit logs |
| **SQLAlchemy (Async)** | `2.0.36` | Async ORM (`backend/models/`) with `asyncpg` (`0.30.0`) at runtime and `psycopg2-binary` (`>=2.9.9`) for Alembic |
| **Alembic** | `1.14.0` | Versioned schema migrations (`backend/migrations/`) |
| **Redis** | `7` (`redis:7-alpine`) | Celery broker/result backend (`redis==5.2.0`), pub/sub for WebSocket push, caching, and rate-limit storage |
| **MinIO / AWS S3 (`boto3`)** | `minio:latest` / `boto3 1.35.80` | S3-compatible storage (`backend/storage/s3_client.py`) for raw MIME email bodies and quarantined/clean attachments with AES256 SSE on AWS S3 |
| **Adminer** | `latest` | Optional web database management UI (`--profile debug` on `127.0.0.1:8080`) |

### 4. Background Processing & Mail Gateway
| Technology | Version | Purpose / Where It Is Used |
|---|---|---|
| **Celery + Celery Beat** | `5.4.0` | Async MIME parsing, OTP/link extraction, attachment quarantine, retention expiry, grace-vault cleanup, and domain health checks (`backend/workers/`) |
| **Postfix (on Ubuntu 24.04)** | `3.8.x` + `postfix-pcre` | Receive-only port `25` SMTP gateway (`infra/docker/postfix/`) with stdlib Python policy daemon (`recipient_validator.py`) and HTTP pipe (`deliver_to_worker.py`) |
| **Rspamd** | `latest` | Optional inbound spam scoring (`backend/security/spam_scanner.py`) |
| **ClamAV** | `latest` | Optional malware attachment scanning (`backend/security/antivirus.py`) |

### 5. Developer Ecosystem & Integrations
| Component | Path | Purpose |
|---|---|---|
| **Model Context Protocol (MCP) Server** | `backend/mcp_server.py` | JSON-RPC 2.0 `stdio` tool server so AI agents (Claude, Cursor, Antigravity) can spin up inboxes and poll OTPs |
| **TempMail CLI** | `cli/tempmail.py` | Command-line client for creating inboxes, polling emails, and extracting OTP codes in scripts/CI |
| **Browser Extension (MV3)** | `extension/` | Chrome & Firefox Manifest V3 extension for instant one-click temp inbox generation |
| **Official SDKs** | `sdks/js/`, `sdks/python/` | Client libraries for JS/TS and Python integrations |

### 6. Edge Proxy, Security Hardening & CI/CD
| Technology | Purpose / Where It Is Used |
|---|---|
| **Nginx (`1.27-alpine`)** | Public reverse proxy (`infra/nginx/nginx.prod.conf`), WebSocket upgrade routing, rate limiting, ACME HTTP-01 challenge webroot, and `403` lockdown on `/internal/*` |
| **Docker & Docker Compose v2** | Both **3-stack modular compose** (`docker-compose.db.yml`, `docker-compose.backend.yml`, `docker-compose.frontend.yml`) and **all-in-one production stack** (`docker-compose.prod.yml`) |
| **UFW + iptables / nftables** | Host firewall & `infra/scripts/egress_lockdown.sh` hard-blocking outbound SMTP (`25`, `465`, `587`, `2525`) |
| **Cloudflare Turnstile** | Optional CAPTCHA bot protection on guest inbox creation |
| **GitHub Actions CI/CD** | Automated backend (`ruff`, `bandit`, `pytest` + `aiosqlite`/`fakeredis`/`moto`), frontend (`oxlint`, `vitest`), and Docker image build checks (`.github/workflows/ci.yml`) |

---

## Quick Start (Docker)

See **[SETUP.md](file:///d:/Project/Temp-mail/SETUP.md)** for the full production Ubuntu guide (including `techrockers.space` main-domain isolation, Admin Domain-to-Plan management, AWS S3 vs MinIO, HTTPS/Certbot, and GitHub Actions CD).

### Modular 3-Tier Production Compose (`db` → `backend` → `frontend`)
```bash
cp .env.prod.example .env
# Edit .env (set strong APP_SECRET_KEY, POSTGRES_PASSWORD, REDIS_PASSWORD, and S3/MinIO keys)

# 1. Tier 3 — Data & Storage (creates tempmail_net)
docker compose -f docker-compose.db.yml up -d

# 2. Tier 2 — Backend API, Celery Worker/Beat & Postfix (:25)
docker compose -f docker-compose.backend.yml up -d --build

# 3. Tier 1 — Built React SPA & Nginx (:80 / :443)
docker compose -f docker-compose.frontend.yml up -d --build

# Verify health
curl -fsS http://127.0.0.1/api/v1/health
```

### All-in-One Production Compose
```bash
docker compose -f docker-compose.prod.yml up -d --build
```

### Local Development Compose
```bash
cp .env.example .env
docker compose up -d --build
```
- Web App (Vite): `http://localhost:5173` (or Nginx on `http://localhost:80`)
- Swagger UI: `http://localhost:8000/docs`
- MinIO Console: `http://127.0.0.1:9001`
- Adminer: `http://127.0.0.1:8080`

---

## Running Tests & Linters Locally

### Backend (Python)
```bash
cd backend
pip install -r requirements.txt -r requirements-dev.txt
python -m pytest -q
ruff check .
bandit -r . -ll --exclude ./tests,./migrations
```

### Frontend (React + TypeScript)
```bash
cd frontend
npm ci
npm run lint     # oxlint
npm run build    # tsc -b && vite build
npm test         # vitest run
```

---

## Security Notes

- Submission ports `465` and `587` are **disabled** in `infra/docker/postfix/master.cf`.
- Outbound TCP `25`, `465`, `587`, and `2525` are blocked at the host firewall by `infra/scripts/egress_lockdown.sh`.
- `/internal/*` routes (`validate-recipient`, `deliver-email`) are blocked with `403 Forbidden` by Nginx (`infra/nginx/nginx.prod.conf`).
- Main public website domains configured via `PUBLIC_SITE_DOMAINS` (e.g. `techrockers.space`) cannot be registered or used for disposable inbox generation.
- Email HTML bodies are sanitized with `nh3`; inbox access tokens are stored only as SHA-256 hashes.

---

## Project Structure

```text
Temp-mail/
├── backend/                  # FastAPI API, models, routers, workers, S3 & security modules
│   ├── auth/                 # JWT, API keys & Argon2 security
│   ├── billing/              # Plan catalog, inheritance & Stripe client
│   ├── migrations/           # Alembic migrations (001–008)
│   ├── models/               # SQLAlchemy 2.0 async ORM models
│   ├── routers/              # Public, User, Admin, Billing, WebSocket & Internal API routes
│   ├── security/             # nh3, Rspamd, ClamAV, Turnstile, tracking pixel stripper, OTP extractor
│   ├── services/             # Privacy Shield, domain resolution & audit trail services
│   ├── storage/              # MinIO / AWS S3 client wrapper
│   ├── workers/              # Celery email processor, retention expiry & domain health workers
│   ├── mcp_server.py         # Model Context Protocol stdio server
│   └── tests/                # Pytest test suite (214 tests)
├── frontend/                 # React 19 + TypeScript + Vite 8 + Tailwind CSS v4 SPA
├── cli/                      # TempMail CLI tool
├── extension/                # Chrome & Firefox MV3 extension
├── sdks/                     # JavaScript & Python client SDKs
├── infra/
│   ├── docker/               # Dockerfiles for API, Worker & Postfix
│   ├── nginx/                # Dev & Prod Nginx configs
│   └── scripts/              # Egress lockdown scripts (Linux & Windows)
├── docker-compose.db.yml     # Tier 3 modular Compose (Postgres, Redis, MinIO, optional Adminer)
├── docker-compose.backend.yml# Tier 2 modular Compose (API, Worker, Beat, Postfix)
├── docker-compose.frontend.yml# Tier 1 modular Compose (Prod SPA + Nginx)
├── docker-compose.prod.yml   # All-in-one 3-tier production Compose
├── docker-compose.yml        # All-in-one local development Compose
├── SETUP.md                  # Full Ubuntu + Docker + DNS + CI/CD deployment guide
└── .github/workflows/        # GitHub Actions CI pipeline
```

---

## Legal Notice

This software is not legal advice, legal clearance, or a compliance certification.  
Obtain jurisdiction-specific legal review before commercial launch.
