# JANASEVA AI (GovAI Voice & Welfare Platform)

> **"Verify Once, Speak to Apply"**  
> An agentic, deterministic government service portal enabling citizens to verify credentials once into **CitizenVault** and discover, check eligibility, book healthcare appointments, and apply across welfare, scholarship, and commercial shop schemes via natural voice, chat, and modern web UI.

---

## One-Command Quickstart

```bash
# 1. Install dependencies
# For running the platform:
pip install -r requirements.txt

# For running tests, linters, and development scripts:
pip install -r requirements-dev.txt

# 2. Configure environment (defaults to demo mode)
cp .env.example .env

# 3. Initialize & seed SQLite database
python -m app.db.seed

# 4. Launch unified application server (One App, One Port: 8000)
python -m uvicorn app.main:app --port 8000
```

Open **`http://localhost:8000/`** in your browser.

---

## Web Portal Page Map

The web application runs on a unified FastAPI + Jinja2 modern frontend architecture mounted under a single port. All dynamic pages consume same-origin `/api/v1` endpoints with zero inline scripts, enforcing strict Content Security Policy (CSP).

### Citizen Portal
| Route | Description | Associated Module |
| :--- | :--- | :--- |
| **`/`** | Public home portal, service overview, helpline banner, and language selector | `pages/home.js` |
| **`/login`** | Citizen OTP sign-in with fast demo persona shortcuts | `pages/login.js` |
| **`/register`** | New citizen profile registration | `pages/register.js` |
| **`/dashboard`** | Citizen dashboard, quick stats, active applications & vault status | `pages/dashboard.js` |
| **`/schemes`** | Welfare schemes catalog with domain filter tabs (Welfare, Scholarships, Shop) | `pages/schemes.js` |
| **`/schemes/{code}`** | Scheme detail, benefits, required documents, and interactive eligibility evaluation | `pages/scheme_detail.js` |
| **`/documents`** | **CitizenVault** credential desk: OCR inspection, masked Aadhaar, document upload | `pages/documents.js` |
| **`/apply/{code}`** | Guided application review step with idempotency protection & submission | `pages/apply.js` |
| **`/applications`** | Application tracking list with real-time status badges and filter controls | `pages/applications.js` |
| **`/applications/{ref}`**| Complete application dossier: audit trail, criteria breakdown & certificate status | `pages/application_detail.js` |
| **`/notifications`** | Citizen notification inbox and unread status updates | `pages/notifications.js` |
| **`/healthcare`** | Primary health centers proximity search, hourly slots & appointment booking | `pages/healthcare.js` |
| **`/shop`** | Karnataka Shops & Commercial Establishments Act trade registration | `pages/shop.js` |

### Officer Verification & Governance Portal
| Route | Description | Associated Module |
| :--- | :--- | :--- |
| **`/officer/login`** | Government officer credentials authentication (issues `X-Officer-Token`) | `pages/officer_login.js` |
| **`/officer`** | Officer control desk: real-time application counters and SLA throughput | `pages/officer_dashboard.js` |
| **`/officer/queue`** | Prioritized departmental review queue with status, domain, and sort filters | `pages/officer_queue.js` |
| **`/officer/applications/{ref}`**| Dossier scrutiny: source OCR inspection, manual mark, Approve/Reject/Request Docs | `pages/officer_review_detail.js`|
| **`/officer/documents`** | Vault document review desk for certificates needing manual officer resolution | `pages/officer_documents.js` |
| **`/officer/calls`** | Voice call audit sessions, masked transcripts, and automated LLM case summaries | `pages/officer_calls.js` |

---

## Demo Personas

All personas are seeded into the local database by running `python -m app.db.seed`. In demo mode, OTP is fixed to **`123456`**.

| Persona | Phone / Username | Credentials | Profile & Scenario |
| :--- | :--- | :--- | :--- |
| **Aarav Gowda** | `9876543210` | OTP `123456` | **Welfare Beneficiary**: BPL household (`₹1,20,000`/yr income, 18-yr Karnataka resident). Instant `AUTO_APPROVED` for food security and housing subsidy. |
| **Sunita Sharma** | `9876543211` | OTP `123456` | **Scholarship Applicant**: PUC Science graduate (88.5% marksheet). Missing income certificate; guided upload flow routing to `MISSING_DOCS`. |
| **Rajesh Kumar** | `9876543214` | OTP `123456` | **Senior Citizen / Borderline**: Income `₹2,50,000` > `₹1,50,000` BPL ceiling. Routes to `OFFICER_REVIEW` for departmental manual scrutiny. |
| **Kavitha Murugan**| `9876543212` | OTP `123456` | **Small Business Owner**: Commercial shop lease in JP Nagar. Guided input flow for Shops Act license with statutory officer audit warning. |
| **David Fernandes**| `9876543213` | OTP `123456` | **Healthcare Patient**: Resident in Bangalore (560001). Proximity search for Primary Health Centers and consultation booking. |
| **Officer K. Raman**| `Officer K. Raman` | `dev-officer-password` | **Departmental Verification Officer**: Issues statutory approvals, mandatory rejection remarks, document requests, and reviews voice transcripts. |

---

## Five-Scene Demonstration Script

A step-by-step walkthrough for evaluating the platform is available in [docs/DEMO_SCRIPT.md](file:///d:/UVCE/Hackathon/Homingo%20hackathon/docs/DEMO_SCRIPT.md):

1. **Scene 1: Onboarding & Document Vault** (`/documents`): Login as Aarav Gowda, inspect verified credentials, tamper-evident SHA-256 hashes, and upload test documents.
2. **Scene 2: Apply & Track Application** (`/schemes`, `/apply/{code}`, `/applications`): Deterministic eligibility check, auto-approval, idempotency protection, and audit tracking.
3. **Scene 3: Voice Assistance with Barge-In** (`/api/v1/voice/ws`): Bilingual voice conversation, server-side VAD, function calling, and immediate audio silence upon user interruption.
4. **Scene 4: Healthcare Facility Search & Booking** (`/healthcare`): Proximity facility ordering, appointment slots in `Asia/Kolkata`, and 2-hour cancellation rules.
5. **Scene 5: Departmental Officer Review** (`/officer`): Administrative queue, OCR source document badges, self-declared scrutiny separation, mandatory remarks on rejection, and 409 conflict handling.

---

## Verification & Automated Testing

> [!NOTE]
> Install testing dependencies with `pip install -r requirements-dev.txt` before executing the test suites.

### 1. Web Smoke Test (`scripts/smoke_web.py`)
Validates every HTML route, template asset existence, and executes full API demo flows across all 5 citizen personas and the officer desk:
```bash
# Against running server:
python scripts/smoke_web.py

# Or directly in-process via ASGI:
python scripts/smoke_web.py --app
```

### 2. Assets & i18n Verification (`tests/test_web_assets_i18n.py`)
Ensures every translation key exists across `en`, `hi`, and `kn` without omissions, and that all `/assets` paths resolve without 404s:
```bash
python -m pytest tests/test_web_assets_i18n.py -v
```

### 3. Officer Pages Test Suite (`tests/test_officer_pages.py`)
Asserts that all officer routes return 200, contain zero inline `<script>` tags, zero `on*` handlers, and zero exposure of static officer keys:
```bash
python -m pytest tests/test_officer_pages.py -v
```

### 4. Full Pytest Test Suite
```bash
# Run all unit, integration, and security tests (280+ tests with zero warnings)
python -m pytest -q
```

### 5. OpenAPI Specification Export
```bash
python -m scripts.export_openapi
```

### 6. Production Packaging (`scripts/package.ps1`)
Packages the backend into a clean distribution archive:
- Writes `Homingo_backend.zip` to the **parent directory** (`../Homingo_backend.zip`), ensuring no nested archives inside the workspace.
- Enforces strict exclusions: `.venv`, `.git`, `.env*`, `*.db`, `*.wav`, `*.mp3`, `*.m4a`, `*.zip`, and bytecode/pytest caches.
- Verifies that no `.env` files are leaked and asserts that the archive is well below 20 MB (typically ~0.5 MB).

```powershell
powershell -ExecutionPolicy Bypass -File scripts/package.ps1
```

---

## Security & Access Control

1. **Officer Login & Brute-Force Lockout (`/api/v1/officer/login`)**:
   - Strict username validation: 2–40 chars, pattern `^[A-Za-z0-9 .'-]{2,40}$`, colons strictly forbidden (to prevent token claim injection), whitespace collapsed. Invalid names return `422`.
   - Side-channel timing protection: `hmac.compare_digest` is always evaluated against `OFFICER_PASSWORD` even for unknown officer names.
   - Dual-tier lockout keyed by client IP (honoring `TRUST_PROXY`):
     - **5 failed attempts** from an IP within 10 minutes locks that IP for 5 minutes (`429 Too Many Requests` + `Retry-After`).
     - **20 failed attempts** globally within 10 minutes triggers a 2-minute system-wide cool-down.
     - Successful login clears only the per-IP failure counter. Submitted passwords are never logged.

2. **WebSocket Gateway Origin Protection (`/api/v1/voice/ws`)**:
   - In production (`DEMO_MODE=false`), the WebSocket server permits connections matching the request `Host` header (same-origin, e.g. the Web UI on whatever host/port it is served on) or explicit entries in `WS_ALLOWED_ORIGINS`. Behind a reverse proxy (e.g. Render), `TRUST_PROXY=true` honours `X-Forwarded-Host` and `X-Forwarded-Proto`.
   - Foreign or unauthorized origins are rejected immediately with WebSocket closure code `4403` prior to handshake acceptance or authentication.
   - Since the Web UI is served same-origin, zero custom CORS or WebSocket configuration is required for standard deployment.

---

## Deployment on Free Web Hosts (Render)

The application is fully prepared for one-click deployment on [Render](https://render.com) (or any container/PaaS provider):
- **Blueprint**: Included [`render.yaml`](file:///d:/UVCE/Hackathon/Homingo%20hackathon/render.yaml) automatically provisions a free Web Service.
- **Port Independence**: Binds dynamically via `uvicorn app.main:app --host 0.0.0.0 --port $PORT`.
- **Health Checks**: Platform health check probe `GET /api/v1/health/live` returns 200 `{"status": "live"}` without auth or database queries.
- **Ephemeral Storage**: `SEED_ON_START=true` ensures a fresh or restarted container automatically seeds demo citizens and healthcare slots.
- **Access Gate**: Setting `SITE_ACCESS_CODE` protects public live demo instances with a secure 12-hour session cookie.
- **Cost Guard**: `LLM_DAILY_CALL_LIMIT` and `VOICE_DAILY_TURN_LIMIT` safeguard API budgets with graceful fallbacks.

For comprehensive step-by-step instructions, see [`DEPLOY.md`](file:///d:/UVCE/Hackathon/Homingo%20hackathon/DEPLOY.md).

---

## Environment Configuration

| Variable | Default Value | Description |
| :--- | :--- | :--- |
| `DEMO_MODE` | `true` | When `true`, uses offline mock document extraction and assist fallbacks. |
| `MOCK_VOICE` | `true` | When `true`, synthesizes offline PCM WAV audio and uses mock STT transcription. |
| `SERVE_WEB_UI` | `true` | Enables the Jinja2 Web UI HTML routes and `/assets` static mount. |
| `DATABASE_URL` | `sqlite+aiosqlite:///./gov_ai.db` | Async SQLAlchemy connection string (WAL mode and foreign keys enforced). |
| `OFFICER_PASSWORD` | `dev-officer-password` | Secret for officer login via `POST /api/v1/officer/login` (minimum 12 chars in prod). |
| `OFFICER_TOKEN_TTL_SECONDS` | `3600` | TTL in seconds for HMAC-signed `X-Officer-Token` credentials issued at login. |
| `CITIZEN_TOKEN_SECRET` | `gov-ai-citizen-jwt-secret-key-321` | HMAC secret for issuing and verifying `X-Citizen-Token` session tokens. |
| `RATE_LIMIT_ENABLED` | `true` | Enables sliding window rate limiting and brute-force lockout. |
| `ALLOWED_ORIGINS` | `["http://localhost:8000", ...]` | CORS origins permitted to access API endpoints. |
| `WS_ALLOWED_ORIGINS` | `["http://localhost:8000", ...]` | WebSocket origins permitted in non-demo mode (same-origin Host is also accepted). |
| `TRUST_PROXY` | `true` | When `true`, parses `X-Forwarded-For` and `X-Forwarded-Host`/`Proto` behind reverse proxies. |
| `SEED_ON_START` | `true` (if demo) | When `true`, automatically runs idempotent seed if database is empty on start. |
| `SITE_ACCESS_CODE` | `""` | Passphrase gating web UI and API behind challenge page (empty disables gate). |
| `LLM_DAILY_CALL_LIMIT` | `0` | Daily limit on Gemini calls before falling back to deterministic mode (0 = unlimited). |
| `VOICE_DAILY_TURN_LIMIT` | `0` | Daily limit on Sarvam voice turns before returning busy text (0 = unlimited). |
| `GEMINI_API_KEY` | `""` | Google Gemini API key for live document vision extraction and agent loop. |
| `SARVAM_API_KEY` | `""` | Sarvam AI API subscription key for Indian speech-to-text and text-to-speech. |
