# TempMail — Docker Deployment & Setup Guide

Complete guide to run this project on **Docker** using either:
- **Option 1 — 3-Stack Modular Production Compose** (`docker-compose.db.yml` → `docker-compose.backend.yml` → `docker-compose.frontend.yml`) for independent control of each tier
- **Option 2 — All-in-One Production Stack** (`docker-compose.prod.yml`) for single-command Ubuntu VPS deployment (`https://techrockers.space`)

> **Domain Architecture (`techrockers.space` + Admin-Managed Mail Domains)**:
> - **`techrockers.space`** (`www.techrockers.space`) is reserved strictly for your **main public website & API**. Users can **never** create `@techrockers.space` disposable emails.
> - User disposable email domains are **not hardcoded during deployment** (`INBOX_DOMAIN`, `ACCEPTED_DOMAINS`, and `CLEAN_POOL_DOMAINS` stay blank in `.env`). After booting the stack, you sign into **Admin Control Center → Domain Management** and add separate mail domain(s) (e.g., `dropinbox.net`) and assign them to specific plans (`Free`, `Personal`, `Plus Family`, `Pro Developer`).

---

## Method 1: 3-Stack Modular Production Compose (`db` → `backend` → `frontend`)

These 3 modular Compose files run production builds over the shared `tempmail_net` Docker network so you can start, stop, or rebuild any tier independently:
1. `docker-compose.db.yml` — **Tier 3 Data** (`db` Postgres 16, `redis` 7, `minio` S3 bound to `127.0.0.1` only; optional `adminer` under `--profile debug`)
2. `docker-compose.backend.yml` — **Tier 2 Application** (`api` prod Uvicorn on internal `:8000`, `worker` `-c 4`, `beat`, `postfix` on public `25:25`)
3. `docker-compose.frontend.yml` — **Tier 1 Edge / UI** (`frontend` built static SPA + `nginx` on `80:80` / `443:443` blocking `/internal/`)

### Step 1: Prepare `.env`
```bash
cp .env.prod.example .env
# Edit .env: set strong hex passwords (no '@'), PUBLIC_SITE_DOMAINS=techrockers.space,www.techrockers.space,
# APP_ALLOWED_ORIGINS=https://techrockers.space,https://www.techrockers.space, and blank INBOX_DOMAIN=
```

### Step 2: Start Tier 3 — Data & Storage (`docker-compose.db.yml`)
Creates the shared `tempmail_net` network and starts Postgres, Redis, and MinIO bound to `127.0.0.1` only (never exposed to the public internet):
```bash
docker compose -f docker-compose.db.yml up -d
docker compose -f docker-compose.db.yml ps
```
*(Optional Adminer DB UI on `http://127.0.0.1:8080` via SSH tunnel: `docker compose -f docker-compose.db.yml --profile debug up -d adminer`.)*

### Step 3: Start Tier 2 — Backend API, Workers & Postfix (`docker-compose.backend.yml`)
```bash
docker compose -f docker-compose.backend.yml up -d --build
docker compose -f docker-compose.backend.yml ps
```

### Step 4: Start Tier 1 — Production Frontend & Nginx (`docker-compose.frontend.yml`)
```bash
docker compose -f docker-compose.frontend.yml up -d --build
curl -fsS http://127.0.0.1/api/v1/health
```
Expected: `{"status":"ok","region":"in-1"}`. Open **`http://127.0.0.1`** (local) or **`https://techrockers.space`** (production).

### Controlling Individual Tiers
```bash
# Rebuild/restart only Backend without touching DB or Frontend:
docker compose -f docker-compose.backend.yml up -d --build api worker beat

# Rebuild/restart only Frontend/Nginx:
docker compose -f docker-compose.frontend.yml up -d --build

# Stop all 3 stacks in reverse order:
docker compose -f docker-compose.frontend.yml down
docker compose -f docker-compose.backend.yml down
docker compose -f docker-compose.db.yml down
```
*(Add `-v` only if you want to wipe database/Redis/MinIO volumes.)*

---

## Method 2: Production 3-Tier Deployment on Ubuntu (`techrockers.com`)

`docker-compose.prod.yml` isolates all 11 services across 3 Docker networks (`frontend_net`, `smtp_net`, and `backend_net` with `internal: true` so DB/Redis/MinIO/workers have no external internet route):

```text
Internet
  ├── HTTP/HTTPS (:80, :443) ─▶ [ Tier 1: nginx ] ─(frontend_net)─▶ [ frontend (:80 SPA) ]
  │                                   │
  │                                   └── /api/* & /api/v1/ws/* ───────────────┐
  │                                                                             ▼
  └── Inbound SMTP (:25) ─────▶ [ Tier 1: postfix ] ─(backend_net)─▶ [ Tier 2: api (:8000) ]
                                                                                │
                                         ┌──────────────────────────────────────┤
                                         ▼                                      ▼
                               [ Tier 2: worker & beat ]            [ Tier 2: rspamd / clamav ]
                                         │
                        (backend_net — internal: true, NO internet route)
                                         ▼
                     [ Tier 3: db (Postgres 16) | redis 7 | minio (S3) ]
```

### Step 1: DNS Setup

#### A. Main Website Domain (`techrockers.com`)
| Type | Name / Host | Value | Notes |
|---|---|---|---|
| `A` | `@` | `<SERVER_IP>` | Main web app (`https://techrockers.com`) |
| `A` | `www` | `<SERVER_IP>` | `https://www.techrockers.com` |
| `A` | `mx` | `<SERVER_IP>` | Mail server hostname (**DNS-only / grey cloud** if using Cloudflare; NO `MX` record needed on `techrockers.com`) |

#### B. Separate User Temp-Mail Domain(s) (Added Later in Admin Panel)
For any separate domain you add later inside **Admin Control Center → Domain Management** (e.g., `dropinbox.net`), point its DNS at your server:
| Type | Name / Host | Value | Notes |
|---|---|---|---|
| `MX` | `@` | `10 mx.techrockers.com` | Routes inbound mail for `@dropinbox.net` to your server's Postfix |
| `MX` *(optional)* | `*` | `10 mx.techrockers.com` | Enables wildcard subdomains (`*@handle.dropinbox.net`) |
| `TXT` | `@` | `v=spf1 -all` | Strictly forbids outbound sending from the disposable domain |
| `TXT` | `_dmarc` | `v=DMARC1; p=reject; sp=reject;` | Strict receive-only DMARC |

### Step 2: Ubuntu Server Preparation
```bash
sudo apt-get update
sudo apt-get install -y ca-certificates curl git ufw iptables-persistent
curl -fsSL https://get.docker.com | sudo sh
sudo systemctl enable --now docker

sudo adduser --disabled-password --gecos "" deploy
sudo usermod -aG docker deploy

# Open inbound SSH, HTTP, HTTPS, and inbound SMTP port 25
sudo ufw allow 22/tcp
sudo ufw allow 80/tcp
sudo ufw allow 443/tcp
sudo ufw allow 25/tcp
sudo ufw --force enable

sudo mkdir -p /opt/tempmail
sudo chown -R deploy:deploy /opt/tempmail
sudo -u deploy git clone <YOUR_GIT_REPO_URL> /opt/tempmail
cd /opt/tempmail

# Hard-block outbound SMTP (25, 465, 587, 2525) while keeping inbound port 25 open
sudo bash infra/scripts/egress_lockdown.sh
```

### Step 3: Production `.env` (`techrockers.com` Protected, No Hardcoded Mail Domains)
```bash
cd /opt/tempmail
cp .env.prod.example .env
```

Generate secrets (`openssl rand -hex 32` / `openssl rand -hex 20`) and edit `.env` (`nano .env`):
```dotenv
APP_ENV=production
APP_DEBUG=false
APP_SECRET_KEY=<64_CHAR_HEX>
APP_HOST=0.0.0.0
APP_PORT=8000

# Main public website domain ONLY — automatically blocked from temp-mail usage
PUBLIC_SITE_DOMAINS=techrockers.com,www.techrockers.com
APP_ALLOWED_ORIGINS=https://techrockers.com,https://www.techrockers.com
SWAGGER_ENABLED=false

# Leave blank — manage all user mail domains purely in Admin Panel -> Domain Management
INBOX_DOMAIN=
ACCEPTED_DOMAINS=
CLEAN_POOL_DOMAINS=

# Postfix Inbound SMTP (Port 25)
POSTFIX_MYHOSTNAME=mx.techrockers.com
POSTFIX_MYDOMAIN=techrockers.com
RECIPIENT_VALIDATION_URL=http://api:8000/internal/validate-recipient
INTERNAL_DELIVER_URL=http://api:8000/internal/deliver-email

# PostgreSQL
POSTGRES_DB=tempmail
POSTGRES_USER=tempmail_user
POSTGRES_PASSWORD=<STRONG_DB_PASSWORD>
DATABASE_URL=postgresql+asyncpg://tempmail_user:<STRONG_DB_PASSWORD>@db:5432/tempmail

# Redis
REDIS_PASSWORD=<STRONG_REDIS_PASSWORD>
REDIS_URL=redis://:<STRONG_REDIS_PASSWORD>@redis:6379/0
CELERY_BROKER_URL=redis://:<STRONG_REDIS_PASSWORD>@redis:6379/0
CELERY_RESULT_BACKEND=redis://:<STRONG_REDIS_PASSWORD>@redis:6379/1

# MinIO Object Storage
S3_PROVIDER=minio
S3_ENDPOINT_URL=http://minio:9000
S3_ACCESS_KEY_ID=tempmail-s3-access
S3_SECRET_ACCESS_KEY=<STRONG_MINIO_SECRET>
S3_BUCKET_NAME=tempmail-emails
S3_REGION=us-east-1
MINIO_ROOT_USER=tempmail-s3-access
MINIO_ROOT_PASSWORD=<STRONG_MINIO_SECRET>

RETENTION_FREE_SECONDS=600
REGION=in-1

BILLING_SUCCESS_URL=https://techrockers.com/dashboard?checkout=success
BILLING_CANCEL_URL=https://techrockers.com/pricing?checkout=cancelled
```

### Step 4: Launch & Verify
```bash
cd /opt/tempmail
docker compose -f docker-compose.prod.yml up -d --build
docker compose -f docker-compose.prod.yml ps
curl -fsS http://127.0.0.1/api/v1/health
```
Expected: `{"status":"ok","region":"in-1"}`.

### Step 5: Enable HTTPS
- **Cloudflare**: Set `A @` and `A www` to Proxied (orange cloud), keep `A mx` DNS-only (grey cloud), and enable SSL/TLS.
- **Let's Encrypt Certbot**:
  ```bash
  sudo apt-get install -y certbot
  sudo certbot certonly --webroot \
    -w /var/lib/docker/volumes/tempmail-prod_certbot_www/_data \
    -d techrockers.com -d www.techrockers.com
  ```
  Mount `/etc/letsencrypt:/etc/letsencrypt:ro` in `nginx` inside `docker-compose.prod.yml`, add a `listen 443 ssl;` server block in `infra/nginx/nginx.prod.conf`, and run `docker compose -f docker-compose.prod.yml up -d nginx`.

---

## Post-Deploy: Configure User Mail Domains in Admin Panel

1. Open `https://techrockers.com` and sign in with the seeded superadmin account:
   - **Email**: `admin@tempmail.dev`
   - **Password**: `Password12345!` *(change immediately after first login)*
2. Go to **Admin Control Center → Domain Management**.
3. Click **+ Add System Domain**:
   - Enter your separate mail domain (e.g., `dropinbox.net`). Attempting to add `techrockers.com` is blocked (`400`).
   - Select **System Domain (Shared)** (and optionally **Clean Consumer Pool**).
   - Select which plans can create mail on this domain (**Free Plan**, **Personal Plan**, **Plus Family Plan**, **Pro Developer Plan**).
   - Click **Confirm Register**.
4. **Zero Postfix restart required**: Because Postfix queries `/internal/validate-recipient` live on every incoming `RCPT TO`, any domain you add or toggle in Admin Panel starts accepting mail immediately as soon as its `MX` record points to `10 mx.techrockers.com`.

### Smoke Tests
- Visit `https://techrockers.com` → click **Create Free Inbox** → inbox uses `@dropinbox.net` (your Admin-assigned Free domain), never `@techrockers.com`.
- Send an email from Gmail to that generated `@dropinbox.net` address → arrives via Postfix (`:25`) → Celery `worker` → MinIO/Postgres → live browser WebSocket.
- Check `/internal/` lockdown: `curl -i https://techrockers.com/internal/validate-recipient` → returns `403 Forbidden`.

---

## GitHub Actions CI/CD

Existing CI in `.github/workflows/ci.yml` validates backend (`ruff`, `bandit`, `pytest`), frontend (`oxlint`, `vitest`), and Docker builds.

To auto-deploy on pushes to `main`:
1. Add GitHub Secrets (`SERVER_HOST`, `SERVER_USER=deploy`, `SERVER_SSH_KEY`, `SERVER_PORT=22`).
2. Add `.github/workflows/deploy.yml`:
   ```yaml
   name: Deploy to Ubuntu Production
   on:
     workflow_run:
       workflows: ["CI"]
       types: [completed]
       branches: [main]
   jobs:
     deploy:
       runs-on: ubuntu-latest
       if: ${{ github.event.workflow_run.conclusion == 'success' }}
       steps:
         - uses: appleboy/ssh-action@v1.2.0
           with:
             host: ${{ secrets.SERVER_HOST }}
             username: ${{ secrets.SERVER_USER }}
             key: ${{ secrets.SERVER_SSH_KEY }}
             port: ${{ secrets.SERVER_PORT }}
             script_stop: true
             script: |
               set -e
               cd /opt/tempmail
               git fetch origin main
               git reset --hard origin/main
               docker compose -f docker-compose.prod.yml build --pull api worker beat postfix frontend
               docker compose -f docker-compose.prod.yml up -d --remove-orphans
               for i in $(seq 1 15); do
                 if curl -fsS http://127.0.0.1/api/v1/health; then
                   docker image prune -f
                   exit 0
                 fi
                 sleep 3
               done
               docker compose -f docker-compose.prod.yml logs --tail=50 api nginx
               exit 1
   ```
