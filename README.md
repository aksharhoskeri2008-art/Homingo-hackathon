# GovAI Voice Platform

> **"Verify Once, Speak to Apply"**  
> An agentic, deterministic government service platform enabling Indian citizens to verify credentials once into **CitizenVault** and discover, check eligibility, book healthcare appointments, and apply across welfare, scholarship, and commercial shop schemes via natural voice and chat.

---

## Key Features

- **CitizenVault & Fraud Prevention**: Verifies identity and civil credentials (Aadhaar, Income, Domicile, Caste, Marksheets, Shop Leases) once, with SHA-256 duplicate fraud detection, cross-document name consistency validation, and anti-tampering version histories.
- **Deterministic Zero-Hallucination Rule Engine**: Strict canonical JSON rule evaluation (`welfare_rules.json`, `scholarship_rules.json`, `shop_rules.json`, `health_rules.json`) with structured per-criterion auditing, age calculation, expiration verification, and auto-approval policies.
- **Welfare, Scholarships & Shop Trade Licences**: Full application lifecycle across state pension, BPL ration cards, housing subsidies, post-matric merit scholarships, first-generation technical education, and municipal commercial shop licensing with self-declared claim verification.
- **Healthcare Proximity Search & Appointment Booking**: Hourly slot generation in `Asia/Kolkata` timezone across primary dispensaries, CHCs, and clinics; atomic concurrency-safe slot reservations; 2-hour cancellation rules; and automatic `AYUSHMAN_LITE` health coverage evaluation.
- **Conversational Assist & Real-Time Voice Gateway**: Multi-turn chatbot with Gemini function calling and explicit confirmation gates; low-latency bidirectional streaming WebSocket voice pipeline with barge-in cancellation, VAD turn-taking, and mid-call document upload with push notifications.
- **Officer Review Dashboard**: Queue filtering, one-line AI summaries, full audit trail inspection, approval/rejection workflows with mandatory remarks, appointment listings, and operational SLA statistics.
- **Call Auditing, Summaries & Signed Webhooks**: Automatic audit turn logging, PII masking, asynchronous background post-call summary generation, idle session sweeper, and HMAC-SHA256 signed webhook delivery with exponential backoff and SSRF protection.
- **Production-Grade Guardrails**: In-memory sliding window rate limiting, phone OTP brute-force lockout (5 failed attempts within 10m -> 5m lock), multilingual prompt injection detection (English, Hindi, Kannada), 1 MB JSON payload caps, security headers (`nosniff`, `no-referrer`, `DENY`), and Kubernetes liveness/readiness probes.

---

## Quickstart Guide

### 1. Create and Activate Virtual Environment

```bash
# Windows
python -m venv .venv
.venv\Scripts\activate

# Linux / macOS
python3 -m venv .venv
source .venv/bin/activate
```

### 2. Install Dependencies

```bash
# Install core runtime dependencies:
pip install -r requirements.txt

# For testing, linting, and development tools (pytest, pytest-asyncio, ruff, httpx, Pillow):
pip install -r requirements-dev.txt
```

### 3. Configure Environment

```bash
# Copy example configuration (defaults to offline DEMO_MODE=true and MOCK_VOICE=true)
cp .env.example .env
```

### 4. Seed Database & Start Server

```bash
# Initialize SQLite database schema and seed mock citizen profiles
python -m app.db.seed

# Launch the FastAPI application server
uvicorn app.main:app --reload --port 8000
```

The platform is accessible at:
- **Demo Single-Page UI**: `http://localhost:8000/`
- **Interactive OpenAPI Documentation**: `http://localhost:8000/docs` (active when `ENABLE_DOCS=true` or in demo mode)
- **API Base URL**: `http://localhost:8000/api/v1`
- **Voice WebSocket Gateway**: `ws://localhost:8000/api/v1/voice/ws`

### 5. Run Isolated Test Suite

```bash
# Run 200+ unit and integration tests (zero warnings)
pytest -q
```

---

## What is Mocked in Demo Mode?

When running with `DEMO_MODE=true` and `MOCK_VOICE=true` (the default configuration):

1. **Authentication**: Fixed OTP `123456` authenticates any seeded demo phone number (`9876543210` - Aarav Gowda, `9876543214` - Rajesh Kumar, `9876543211` - Sunita Sharma, `9876543212` - Kavitha Murugan).
2. **Document OCR & Extraction**: Document uploads return deterministic canonical fields from `app/db/demo_documents.json` matching the authenticated citizen. Filename hints (e.g. `income_95000.png`, `marksheet_72.png`) dynamically override values for testing.
3. **Voice STT & TTS**: Generates deterministic 16-bit PCM WAV audio offline without making outbound external API calls. Mock STT recognizes citizen intent or rotates through scripted multi-turn utterances.
4. **Conversational Assist**: When `GEMINI_API_KEY` is unset or `DEMO_MODE=true`, the assistant uses deterministic rule-engine routing and localized scripted fallback templates.

To activate live external providers, set `DEMO_MODE=false`, `MOCK_VOICE=false`, provide valid `GEMINI_API_KEY` and `SARVAM_API_KEY`, and supply custom production secrets.

---

## Environment Variables

| Variable | Default Value | Description |
| :--- | :--- | :--- |
| `DEMO_MODE` | `true` | When `true`, uses deterministic mock document extraction and assist fallback. |
| `MOCK_VOICE` | `true` | When `true`, synthesizes offline PCM WAV audio and uses mock STT transcription. |
| `SERVE_DEMO_UI` | `true` | Controls whether `/` and `/static` serve the built-in demo single-page UI. |
| `ENABLE_DOCS` | `null` | Controls `/docs`, `/redoc`, and `/openapi.json` availability (defaults to `DEMO_MODE`). |
| `DATABASE_URL` | `sqlite+aiosqlite:///./gov_ai.db` | Async SQLAlchemy connection string (WAL mode and foreign keys enforced). |
| `OFFICER_API_KEY` | `dev-officer-key` | Secret key required in the `X-Officer-Key` header for officer routes. |
| `CITIZEN_TOKEN_SECRET` | `gov-ai-citizen-jwt-secret-key-321` | HMAC secret for issuing and verifying `X-Citizen-Token` session tokens. |
| `RATE_LIMIT_ENABLED` | `true` | Enables thread-safe sliding window rate limiting and brute-force lockout. |
| `TRUST_PROXY` | `false` | When `true`, honors first `X-Forwarded-For` address for IP rate limiting. |
| `ALLOWED_ORIGINS` | `["http://localhost:3000", ...]` | Explicit CORS origins permitted to access the API. |
| `WS_ALLOWED_ORIGINS` | `""` | Comma-separated WebSocket origins (defaults to `ALLOWED_ORIGINS`). |
| `GEMINI_API_KEY` | `""` | Google Gemini API key for live document extraction and function-calling assist agent. |
| `GEMINI_MODEL` | `gemini-3.8-flash` | Gemini model name used for vision extraction and assist agent. |
| `GEMINI_FALLBACK_MODEL` | `""` | Optional secondary Gemini model tried once if primary exhausts transient retries. |
| `SARVAM_API_KEY` | `""` | Sarvam AI API subscription key for Indian speech-to-text and text-to-speech. |
| `SARVAM_STT_MODEL` | `saaras:v3` | Sarvam speech-to-text model identifier. |
| `SARVAM_TTS_MODEL` | `bulbul:v4-flash` | Sarvam text-to-speech model identifier. |
| `SARVAM_TTS_SPEAKER_EN` | `aditi_en_stories` | Sarvam TTS speaker voice for English (`en-IN`). |
| `SARVAM_TTS_SPEAKER_HI` | `roopa_hi_conversational` | Sarvam TTS speaker voice for Hindi (`hi-IN`). |
| `SARVAM_TTS_SPEAKER_KN` | `chaitra_kn_conversation` | Sarvam TTS speaker voice for Kannada (`kn-IN`). |
| `SARVAM_TTS_SPEAKER_TA` | `gokul_ta_narration` | Sarvam TTS speaker voice for Tamil (`ta-IN`). |
| `SARVAM_TTS_SPEAKER_TE` | `kavitha_te_conversation` | Sarvam TTS speaker voice for Telugu (`te-IN`). |
| `CALL_IDLE_MINUTES` | `30` | Minutes of inactivity before a call session is transitioned to ENDED. |
| `SWEEPER_INTERVAL_SECONDS` | `60` | Background interval for idle call session sweeping. |
| `WEBHOOK_URL` | `""` | Destination URL for post-call summary delivery webhooks. |
| `WEBHOOK_SECRET` | `""` | Secret key used to sign webhook payloads via HMAC-SHA256. |

---

## Verification & Testing Tooling

### 1. End-to-End Demo Flow Verifier (`scripts/demo_flow.py`)

Executes the complete demo journey against a running backend server and reports PASS/FAIL per step:

```bash
# Run against local server (default: http://localhost:8000)
python scripts/demo_flow.py

# Run against custom host or in live mode (skips mock-only assertions)
python scripts/demo_flow.py --base-url http://localhost:8000 --live
```

Validates:
- Aarav login and fresh scheme application submission via assist.
- Aarav duplicate scheme request returning conversational duplicate handling.
- Rajesh officer review, queue inspection, officer approval, duplicate decision 409 rejection, and citizen notification.
- Sunita missing documents, mid-call document upload over active voice session, recheck, and single submission.
- Kavitha shop license intake with self-declared field tracking.
- Healthcare facility proximity search, appointment booking, cancellation, and slot capacity restoration.
- Bidirectional WebSocket streaming with barge-in interruption and post-call summary completion.
- Negative checks: spoofed inputs, foreign document IDs, session hijacking prevention, brute-force lockout, and prompt injection interception.
- Officer statistics consistency.

### 2. Live Model & Speaker Verification (`scripts/check_models.py`)

Verifies live SDK connectivity and speaker voice validity for all supported Indian languages:

```bash
python scripts/check_models.py
```

### 3. Live Smoke Integration Tests (`pytest -m live`)

Runs live Gemini document vision extraction, live assist turns, and live Sarvam TTS-to-STT round-trips:

```bash
pytest -v -m live
```

### 4. Build Clean Distribution Archive (`scripts/package.ps1`)

Packages the repository into a clean distribution zip archive excluding `.venv`, `.git`, `*.db`, `.env`, and cache folders:

```powershell
powershell -ExecutionPolicy Bypass -File scripts/package.ps1
```

---

## API Endpoints Overview

### Authentication & Citizen Vault
- `POST /api/v1/auth/login` — Citizen OTP login (returns `X-Citizen-Token`).
- `POST /api/v1/documents/verify` — Verify and upload documents to CitizenVault.
- `GET /api/v1/citizens/{id}/vault` — Fetch citizen vaulted documents and verified profile.
- `POST /api/v1/citizens/{id}/consent` — Record purpose-specific document sharing consent.

### Schemes & Deterministic Eligibility
- `GET /api/v1/schemes` — List available welfare, scholarship, and shop schemes.
- `POST /api/v1/welfare/check` — Check eligibility for welfare schemes using vault profile.
- `POST /api/v1/scholarships/check` — Check eligibility for scholarship schemes.
- `POST /api/v1/shops/check` — Check eligibility for municipal trade licences (shop domain).

### Healthcare & Appointment Booking
- `GET /api/v1/healthcare/facilities` — Search facilities by pincode and specialty with next available slots.
- `GET /api/v1/healthcare/facilities/{id}/slots` — List available slots for a facility by specialty and date.
- `POST /api/v1/healthcare/appointments` — Book an appointment (concurrency-safe, requires consent, auto-evaluates Ayushman Lite).
- `GET /api/v1/healthcare/appointments` — List citizen's appointments (paginated, newest first).
- `GET /api/v1/healthcare/appointments/{ref_no}` — View appointment details by reference number.
- `POST /api/v1/healthcare/appointments/{ref_no}/cancel` — Cancel appointment (minimum 2h before slot).
- `GET /api/v1/officer/appointments` — Officer dashboard view of appointments with filters.

### Applications & Officer Portal
- `POST /api/v1/applications` — Submit application with rule snapshots and audit log.
- `GET /api/v1/applications/{ref_no}` — Citizen application status tracking.
- `GET /api/v1/applications/notifications` — Citizen notification inbox for application decisions.
- `GET /api/v1/officer/queue` — Officer review queue sorted by age with AI summaries.
- `GET /api/v1/officer/applications/{ref_no}` — Full rule report, documents, and audit logs.
- `POST /api/v1/officer/applications/{ref_no}/decision` — Approve, reject, or request documents.
- `GET /api/v1/officer/stats` — Operational dashboard metrics and % auto-approved.

### Conversational & Voice Agents
- `POST /api/v1/assist` — Multi-turn chatbot with Gemini function calling and confirmation gate.
- `POST /api/v1/voice/turn` — Audio voice turn (Sarvam STT -> Assist Agent -> Sarvam TTS).
- `WS /api/v1/voice/ws` — Real-time bidirectional streaming voice WebSocket with barge-in support.
- `POST /api/v1/voice/sessions/{session_id}/documents` — Mid-call document upload with real-time speech push.

### Call Logs, Summaries & Webhooks
- `GET /api/v1/calls` — Citizen call history with post-call summaries (paginated).
- `GET /api/v1/calls/{id}` — Single call details with PII-masked audit turns.
- `POST /api/v1/calls/{id}/end` — Explicitly end an active call session.
- `GET /api/v1/officer/calls` — Officer dashboard view of all citizen calls with date and status filters.
- `GET /api/v1/officer/calls/{id}` — Officer detailed inspection of citizen call transcript and summary.

### Health, Readiness & Production Guardrails
- `GET /api/v1/health/live` — Liveness probe endpoint returning `{"status": "live"}`.
- `GET /health/ready` & `GET /api/v1/health/ready` — Readiness probe checking database connectivity (`SELECT 1`), background tasks, and call sweeper.
- `GET /health` & `GET /api/v1/health` — Basic health check returning `{"status": "ok"}`.
- `GET /api/v1/health/deps` — Platform dependencies and model configurations (protected by `X-Officer-Key`).
