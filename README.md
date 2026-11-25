# GovAI Voice Platform

> **"Verify Once, Speak to Apply"**  
> An agentic government service platform enabling Indian citizens to verify credentials once into **CitizenVault** and discover, check eligibility, and apply to welfare and scholarship schemes via natural voice and chat.

---

## Key Features

- **CitizenVault**: Verifies identity and civil documents (Aadhaar, Income, Domicile, Caste, Marksheets, Shop Leases) once, with SHA-256 duplicate detection, cross-document name consistency validation, and anti-tampering version history.
- **Deterministic Rule Engine**: Zero-hallucination eligibility evaluation over canonical JSON rules (`welfare_rules.json`, `scholarship_rules.json`) with structured per-criterion results, age calculation, document expiration checks, and auto-approval policies.
- **Conversational Assist Agent (`/api/v1/assist`)**: Multi-turn chatbot powered by Gemini function calling over service tools (`list_schemes`, `check_eligibility`, `get_vault_summary`, `get_missing_docs`, `submit_application`), with explicit confirmation gating, language localization, and deterministic fallback in demo mode.
- **Multilingual Voice Pipeline (`/api/v1/voice/turn`)**: End-to-end voice loop using **Sarvam AI** STT (`saaras:v3`) and TTS (`bulbul:v4-flash`), with offline PCM WAV audio synthesis in mock mode.
- **Officer Review Dashboard (`/api/v1/officer`)**: Application queue filtering, one-line AI summaries, full audit trail inspection, approval/rejection workflows with mandatory remarks, and department performance statistics.
- **Security & Access Control**: Citizen token auth (`X-Citizen-Token`), Officer API key protection (`X-Officer-Key`), consent tracking, PII masking, and logging redaction.

---

## 3-Command Demo Run

To run the complete system and test suite from scratch:

```bash
# 1. Install dependencies
pip install -r requirements.txt

# 2. Seed initial mock records and start the server
python app/db/seed.py && uvicorn app.main:app --reload --port 8000

# 3. Execute the full isolated test suite (28 passing tests)
pytest -v
```

---

## Environment Variables

Copy `.env.example` to `.env` to customize settings. In `DEMO_MODE=true` and `MOCK_VOICE=true`, external API keys are optional and all workflows run deterministically offline.

| Variable | Default Value | Description |
| :--- | :--- | :--- |
| `GEMINI_API_KEY` | `""` | Google Gemini API key for live document extraction and function-calling assist agent. |
| `SARVAM_API_KEY` | `""` | Sarvam AI API subscription key for Indian speech-to-text and text-to-speech. |
| `DATABASE_URL` | `sqlite+aiosqlite:///./gov_ai.db` | Async SQLAlchemy database connection string. |
| `OFFICER_API_KEY` | `dev-officer-key` | Secret key required in the `X-Officer-Key` header for officer portal routes. |
| `CITIZEN_TOKEN_SECRET` | `gov-ai-citizen-jwt-secret-key-321` | HMAC secret for issuing and verifying `X-Citizen-Token` session tokens. |
| `MOCK_VOICE` | `true` | When `true`, uses offline PCM WAV audio synthesis and mock transcription. |
| `DEMO_MODE` | `true` | When `true`, uses deterministic mock extractions and scripted assistant fallback. |
| `ALLOWED_ORIGINS` | `["http://localhost:3000", ...]` | Explicit CORS origins permitted to access the API. |
| `GEMINI_MODEL` | `gemini-3.8-flash` | Gemini model name used for vision extraction and assist agent. |
| `SARVAM_STT_MODEL` | `saaras:v3` | Sarvam speech-to-text model identifier. |
| `SARVAM_TTS_MODEL` | `bulbul:v4-flash` | Sarvam text-to-speech model identifier. |
| `SARVAM_TTS_SPEAKER_EN` | `aditi_en_stories` | Sarvam TTS speaker voice for English (`en-IN`). |
| `SARVAM_TTS_SPEAKER_HI` | `roopa_hi_conversational` | Sarvam TTS speaker voice for Hindi (`hi-IN`). |
| `SARVAM_TTS_SPEAKER_KN` | `chaitra_kn_conversation` | Sarvam TTS speaker voice for Kannada (`kn-IN`). |
| `SARVAM_TTS_SPEAKER_TA` | `gokul_ta_narration` | Sarvam TTS speaker voice for Tamil (`ta-IN`). |
| `SARVAM_TTS_SPEAKER_TE` | `kavitha_te_conversation` | Sarvam TTS speaker voice for Telugu (`te-IN`). |

---

## API Endpoints Overview

### Authentication & Vault
- `POST /api/v1/auth/login` — Citizen OTP login (returns `X-Citizen-Token`).
- `POST /api/v1/documents/verify` — Verify and upload documents to CitizenVault.
- `GET /api/v1/citizens/{id}/vault` — Fetch citizen vaulted documents and verified profile.
- `POST /api/v1/citizens/{id}/consent` — Record purpose-specific document sharing consent.

### Schemes & Eligibility
- `GET /api/v1/schemes` — List available welfare, scholarship, and shop schemes.
- `POST /api/v1/welfare/check` — Check eligibility for welfare schemes using vault profile.
- `POST /api/v1/scholarships/check` — Check eligibility for scholarship schemes.
- `POST /api/v1/shop/check` — Check eligibility for municipal trade licences (shop domain).

> **Note**: Thresholds for `MSME_RETAIL_SHOP` and `FOOD_STALL_PERMIT` municipal trade licence schemes are illustrative demo values and do not represent statutory legal limits.

### Applications & Officer Portal
- `POST /api/v1/applications` — Submit application with rule snapshots and audit log.
- `GET /api/v1/applications/{ref_no}` — Citizen application status tracking.
- `GET /api/v1/officer/queue` — Officer review queue sorted by age with AI summaries.
- `GET /api/v1/officer/applications/{ref_no}` — Full rule report, documents, and audit logs.
- `POST /api/v1/officer/applications/{ref_no}/decision` — Approve, reject, or request docs.
- `GET /api/v1/officer/stats` — Operational dashboard metrics and % auto-approved.

### Conversational & Voice Agents
- `POST /api/v1/assist` — Multi-turn chatbot with Gemini function calling and confirmation gate.
- `POST /api/v1/voice/turn` — Audio voice turn (Sarvam STT -> Assist Agent -> Sarvam TTS).
- `WS /api/v1/voice/ws` — Real-time bidirectional streaming voice WebSocket.
- `POST /api/v1/voice/sessions/{session_id}/documents` — Mid-call document upload with real-time speech push.

### Call Logs, Summaries & Webhooks
- `GET /api/v1/calls` — Citizen call history with post-call summaries (paginated).
- `GET /api/v1/calls/{id}` — Single call details with PII-masked audit turns.
- `POST /api/v1/calls/{id}/end` — Explicitly end an active call session.
- `GET /api/v1/officer/calls` — Officer dashboard view of all citizen calls with date and status filters.
- `GET /api/v1/officer/calls/{id}` — Officer detailed inspection of citizen call transcript and summary.
- Post-Call Summaries & HMAC-SHA256 Signed Webhooks with exponential retry and SSRF protection.

---

## Testing & Test Isolation

All tests run against an isolated temporary SQLite database created per test session via `tests/conftest.py`. The `get_db` FastAPI dependency is overridden, ensuring the production database (`gov_ai.db`) is never modified during tests.

```bash
pytest -v
```
