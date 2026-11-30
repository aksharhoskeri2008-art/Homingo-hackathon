# Deployment Guide - Render Free Web Service

This document explains how to deploy the GovAI Platform (Janaseva AI) to [Render](https://render.com) on a free single-instance web service.

---

## 1. Overview of Free-Tier Environment

| Property | Render Free Tier Specification | GovAI Adaptation |
| :--- | :--- | :--- |
| **Instance Type** | Shared CPU, 512 MB RAM | Lightweight ASGI app running single Uvicorn process |
| **Inactivity Spin-Down** | Spins down after 15 min of inactivity (cold start ~50s) | Fast startup lifespan (<1s) ensures quick wake-up |
| **Ephemeral Disk** | Disk restarts wipe local SQLite database files | `SEED_ON_START=true` re-populates personas, schemes & slots automatically on empty DB |
| **Proxy / Ingress** | Terminated behind Cloudflare / Render reverse proxy | `TRUST_PROXY=true` parses real client IP for rate limiting and WebSocket Origin |
| **Port Binding** | Render assigns dynamic port via `$PORT` | Start command binds to dynamic port: `--host 0.0.0.0 --port $PORT` |
| **Public Exposure** | Service is exposed to public internet | `SITE_ACCESS_CODE` gates all web & API routes behind password form |
| **Cost Limits** | Shared Gemini / Sarvam API keys can be exhausted | `LLM_DAILY_CALL_LIMIT` and `VOICE_DAILY_TURN_LIMIT` enforce daily caps (resets 00:00 UTC) |

---

## 2. Deploying via Render Blueprint (Recommended)

Render Blueprints let you configure your infrastructure as code using `render.yaml`.

1. Push this repository to GitHub or GitLab.
2. In the Render Dashboard, click **New +** -> **Blueprint**.
3. Select your repository and branch.
4. Render will parse `render.yaml` and prompt you to supply secret environment variables marked `sync: false`.
5. Click **Apply**.

---

## 3. Deploying Manually via Render Web UI

If you prefer deploying manually:

1. Click **New +** -> **Web Service**.
2. Connect your Git repository.
3. Configure the following service settings:
   - **Name**: `janaseva-ai` (or your preferred name)
   - **Region**: Singapore or Frankfurt (choose nearest to target users)
   - **Branch**: `main` or `master`
   - **Runtime**: `Python`
   - **Build Command**: `pip install -r requirements.txt`
   - **Start Command**: `uvicorn app.main:app --host 0.0.0.0 --port $PORT`
   - **Plan**: `Free`
   - **Health Check Path**: `/api/v1/health/live`

4. Add the **Environment Variables** (see Section 4).
5. Click **Create Web Service**.

---

## 4. Environment Variables Reference

### Mandatory / Key Configuration
| Variable | Value / Description | Sensitive? |
| :--- | :--- | :--- |
| `PYTHON_VERSION` | `3.12.10` (tells Render which Python runtime to install) | No |
| `TRUST_PROXY` | `true` (enables proxy header parsing: `X-Forwarded-For`, `X-Forwarded-Host`, `X-Forwarded-Proto`) | No |
| `SEED_ON_START` | `true` (automatically seeds empty database on instance start) | No |
| `DEMO_MODE` | `true` for demo with mock data / personas, `false` for production | No |
| `MOCK_VOICE` | `true` for synthetic audio, `false` to use live Sarvam AI | No |
| `SERVE_WEB_UI` | `true` to serve the full responsive citizen/officer web portal | No |
| `CITIZEN_TOKEN_SECRET`| At least 32 characters cryptographic random secret for citizen & access tokens | **Yes** |
| `OFFICER_API_KEY` | Secret token for officer API endpoints | **Yes** |
| `OFFICER_PASSWORD` | Password for officer UI login (min 12 chars if non-demo) | **Yes** |

### Optional / Protection Configuration
| Variable | Default | Purpose |
| :--- | :--- | :--- |
| `SITE_ACCESS_CODE` | `""` (disabled) | Access password protecting live demo from public scanners |
| `LLM_DAILY_CALL_LIMIT` | `0` (unlimited) | Max Gemini API calls per day before falling back to deterministic mode |
| `VOICE_DAILY_TURN_LIMIT` | `0` (unlimited) | Max Sarvam AI voice turns per day before returning busy message |
| `RATE_LIMIT_ENABLED` | `true` | In-memory IP and endpoint rate limiters |
| `ENABLE_DOCS` | `false` | Swagger UI `/docs` and ReDoc `/redoc` availability |
| `GEMINI_API_KEY` | `""` | Google Gemini API key (required if live LLM is enabled) |
| `SARVAM_API_KEY` | `""` | Sarvam AI API key (required if `MOCK_VOICE=false`) |
| `DATABASE_URL` | `sqlite+aiosqlite:///./janaseva.db` | Async SQLAlchemy database URL |

---

## 5. Protecting the Live Demo with Site Access Code

To prevent random crawlers or unauthorized visitors while allowing evaluators:
1. Set `SITE_ACCESS_CODE=your-secret-passphrase` in the Render environment variables.
2. When configured:
   - Any browser visiting any HTML route (e.g. `/`, `/dashboard`) is redirected (302) to `/access`.
   - The `/access` page presents a clean, mobile-friendly challenge screen.
   - Entering the correct code issues an HttpOnly, SameSite=Lax, Secure session cookie valid for 12 hours.
   - 5 incorrect attempts from an IP locks that IP out for 10 minutes with HTTP 429.
   - WebSocket `/api/v1/voice/ws` validates this cookie before accepting connections (closes with 4401 if missing).
   - `/api/v1/health/live` and `/assets/*` remain completely accessible so health checks and styles succeed.

---

## 6. Cold Starts & Ephemeral Storage

1. **Spin-down & Cold Starts**:
   - On the Render free tier, web services spin down after 15 minutes without requests.
   - The first request wakes the container, which takes ~50 seconds.
   - Render pings `/api/v1/health/live` to know when the service is healthy and ready to route traffic.

2. **Ephemeral Disk**:
   - Free instances do not include persistent disks; container restarts or new deploys start with a blank disk.
   - Thanks to `SEED_ON_START=true`, when Uvicorn starts and sees 0 citizens in the SQLite database, it automatically executes the idempotent database seed and generates future healthcare appointment slots.

---

## 7. Verifying the Deployment

Once your service status turns **Live** in Render:

### 1. HTTP Liveness Check
```bash
curl -i https://your-service.onrender.com/api/v1/health/live
```
Expected output:
```http
HTTP/2 200
content-type: application/json

{"status":"live"}
```

### 2. Readiness Check
```bash
curl -i https://your-service.onrender.com/health/ready
```
Expected output:
```http
HTTP/2 200
content-type: application/json

{"status":"ready","database":"connected","background_tasks":0,"call_sweeper":true}
```

### 3. Run Remote Smoke Test
Run the full web & multi-persona smoke suite against the live instance:
```bash
python scripts/smoke_web.py --base-url https://your-service.onrender.com --access-code your-secret-passphrase
```

### 4. Run End-to-End Demo Flow
```bash
python scripts/demo_flow.py --base-url https://your-service.onrender.com --access-code your-secret-passphrase
```
