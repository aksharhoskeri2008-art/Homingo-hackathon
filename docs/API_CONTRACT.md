# GovAI API Contract & Frontend Integration Guide

## 1. Overview & Architecture

GovAI is a voice-first, deterministic platform for public governance, welfare benefit administration, student scholarships, commercial shop licensing, and primary healthcare appointment scheduling.

- **Base URL**: `http://localhost:8000` (or configured deployment host)
- **API Version Prefix**: `/api/v1`
- **Specification**: Complete OpenAPI 3.1 specification available at [`docs/openapi.json`](file:///d:/UVCE/Hackathon/Homingo%20hackathon/docs/openapi.json)
- **WebSocket Gateway**: `ws://localhost:8000/api/v1/voice/ws`

All endpoints follow REST architectural standards with consistent JSON payloads, explicit HTTP status codes, structured error envelopes, and idempotency guarantees.

---

## 2. Authentication & Authorization

GovAI enforces role-based access control partitioned into two principal security zones: **Citizen Zone** and **Officer Zone**.

```
+-------------------------------------------------------------------------+
|                               AUTH MATRIX                               |
+----------------------+--------------------+-----------------------------+
| Role                 | Header             | Value / Mechanism           |
+----------------------+--------------------+-----------------------------+
| Citizen (Self)       | X-Citizen-Token    | Bearer token from login     |
| Officer (Dashboard)  | X-Officer-Key      | Fixed admin secret string   |
| Public / Unprotected | None               | Free access                 |
+----------------------+--------------------+-----------------------------+
```

### Citizen Authentication Flow

1. Citizen enters their 10-digit registered phone number (e.g., `9876543210`).
2. Frontend requests an OTP via `POST /api/v1/auth/otp/request`. The backend dispatches an OTP (fixed to `123456` in demo mode) and always returns `200 {"status": "sent"}` regardless of whether the phone is registered (preventing phone enumeration attacks).
3. Citizen submits the OTP via `POST /api/v1/auth/otp/verify` (or legacy alias `POST /api/v1/auth/login`) with `{ "phone": "...", "otp": "..." }`.
4. The server validates the OTP, queries the citizen record, and issues a cryptographically signed token with citizen metadata (`token`, `citizen_id`, `token_type`, `name`, `phone`, `preferred_lang`, `expires_at`):
   - **Token TTL**: 30 minutes default.
   - **Sliding Renewal**: Every authenticated citizen request automatically updates the token's `last_used_at` timestamp.
5. Subsequent citizen requests must send `X-Citizen-Token: <token>`.
6. **Horizontal Privilege Enforcement**: Citizen token validates that the authenticated `citizen_id` matches all target resource parameters (`citizen_id`, vault records, applications, appointments). Any cross-citizen access attempt returns `403 Forbidden` or `404 Not Found`.

### Officer Authentication

Administrative and officer verification endpoints under `/api/v1/officer/*` and `/api/v1/demo/reset` accept either a session bearer token or a static key header:

1. **Officer Session Token** (preferred for Web UI / interactive login):
```http
X-Officer-Token: <signed_officer_hmac_token>
```
Issued by `POST /api/v1/officer/login` with `{ "name": "...", "password": "..." }`. Tokens are signed HMAC credentials containing role claim `"officer"`, officer identity, and timestamp with configurable TTL (`OFFICER_TOKEN_TTL_SECONDS`).

2. **Static Officer Key** (for programmatic integrations and backend services):
```http
X-Officer-Key: dev-officer-key
```

If missing, invalid, expired, or if a citizen token is presented, the API returns `401 Unauthorized` or `403 Forbidden`. Rate limiting and lockout protection apply uniformly.

#### `POST /api/v1/officer/login`
- **Request Body**:
```json
{
  "name": "Officer K. Raman",
  "password": "dev-officer-password"
}
```
- **Validation Rules**:
  - `name`: Must be 2 to 40 characters matching `^[A-Za-z0-9 .'-]{2,40}$`. Colons (`:`) and illegal punctuation are forbidden. Leading/trailing whitespace is stripped and internal whitespace is collapsed to single spaces. Invalid names return `422 Unprocessable Entity`.
  - `password`: Must be non-empty string (minimum 12 characters enforced in non-demo mode). Constant-time `hmac.compare_digest` is always evaluated to prevent side-channel timing leaks.
- **Brute-Force & Lockout Policy**:
  - Lockout tracks client IP (honoring `TRUST_PROXY` via `X-Forwarded-For`) to prevent attackers from bypassing lockouts by rotating usernames.
  - **Per-IP Lockout**: 5 failed login attempts from an IP within 10 minutes locks that IP for 5 minutes (300s). Returns `429 Too Many Requests` with `Retry-After`.
  - **Global Cooldown**: 20 failed login attempts across all IPs within 10 minutes triggers a 2-minute (120s) system-wide cool-down. Returns `429 Too Many Requests` with `Retry-After`.
  - **Success Reset**: A successful login clears the failed attempt count for that client IP only.
  - **Audit Logging**: Failed attempts log the client IP, request ID, and sanitized name; submitted passwords are never logged under any circumstances.
- **Response** (`200 OK`):
```json
{
  "token": "b2ZmaWNlcjpPZmZpY2VyIEsuIFJhbWFuOjE3NjQzOTAwMDA6c2lnbmF0dXJl",
  "expires_at": "2026-11-28T13:00:00Z",
  "officer": "Officer K. Raman"
}
```
- **Errors**: `400` / `422` (validation), `401` (invalid credentials), `429` (per-IP lockout or global cooldown).

---

## 3. Global Request & Response Conventions

### Pagination

All collection-listing endpoints accept standardized query parameters:
- `limit` (integer, default `20`, maximum `100`, ge `1`): Number of items per page.
- `offset` (integer, default `0`, ge `0`): Number of records to skip.

Paginated responses follow the unified envelope:
```json
{
  "items": [ ... ],
  "total": 142,
  "limit": 20,
  "offset": 0
}
```

### Timestamps & Localization

- **Storage & Transmission**: All timestamps returned by the API (`created_at`, `updated_at`, `slot_time`, `decided_at`, `ts`) are strictly formatted as UTC ISO 8601 strings ending in `Z` (e.g., `2026-11-26T04:00:00Z`).
- **UI Display**: The frontend client MUST convert and display timestamps in the citizen's local timezone (`Asia/Kolkata`, UTC+05:30).
- **Date Inputs**: Filter queries for dates (e.g., `?date=YYYY-MM-DD` in healthcare) use `Asia/Kolkata` calendar days.

### Idempotency

Mutating endpoints that accept financial, benefit, or appointment commitments support the `Idempotency-Key` HTTP header (max 64 characters, alphanumeric/dash/underscore):
- `POST /api/v1/applications`: Submitting with the same `Idempotency-Key` and identical citizen profile returns the previously created application with HTTP `200 OK` instead of creating a duplicate. Reusing the key with differing form data returns HTTP `422 Unprocessable Content`.
- `POST /api/v1/healthcare/appointments`: Submitting with the same `Idempotency-Key` returns the existing appointment with HTTP `200 OK`. Reusing the key with a different slot or specialty returns HTTP `422 Unprocessable Content`. Rebooking the same specialty on the same calendar day returns HTTP `409 Conflict` with code `DUPLICATE_APPOINTMENT`.

### Unified Error Envelope

All HTTP 4xx and 5xx error responses retain backward-compatible `detail` fields while including the structured `error` envelope:

```json
{
  "detail": "Slot is fully booked. Please choose another time slot.",
  "error": {
    "code": "SLOT_FULL",
    "message": "Slot is fully booked. Please choose another time slot.",
    "request_id": "req-9c8a7b6d-5e4f-3a2b-1c0d",
    "details": {
      "slot_id": 42,
      "facility_id": 1
    }
  }
}
```

Validation failures (HTTP 422) return structured field mappings:
```json
{
  "detail": [
    {
      "loc": ["body", "phone"],
      "msg": "Phone must be exactly 10 digits",
      "type": "value_error"
    }
  ],
  "error": {
    "code": "UNPROCESSABLE",
    "message": "Input validation failed",
    "request_id": "req-12345678",
    "details": [
      {
        "field": "phone",
        "message": "Phone must be exactly 10 digits"
      }
    ]
  }
}
```

Standard error codes:
- `BAD_REQUEST` (400)
- `UNAUTHORIZED` (401)
- `FORBIDDEN` (403)
- `NOT_FOUND` (404)
- `CONFLICT` / `SLOT_FULL` / `DUPLICATE_APPOINTMENT` (409)
- `CONTENT_TOO_LARGE` (413)
- `UNSUPPORTED_MEDIA_TYPE` (415)
- `UNPROCESSABLE` (422)
- `RATE_LIMITED` (429)
- `INTERNAL` (500)
- `SERVICE_UNAVAILABLE` (503)

### Tracing with X-Request-ID

Clients may supply an `X-Request-ID` header (max 64 chars matching `^[A-Za-z0-9._-]+$`). If omitted or malformed, the API generates a unique `req-...` UUID. The active ID is echoed back in the response header and logged across all server transactions.

---

## 4. Domain Enums and Schema Reference

### `ApplicationStatus`
Represents the lifecycle phase of a welfare, scholarship, or commercial shop application:
- `DRAFT`: Saved partially, not yet formally submitted.
- `SUBMITTED`: Received and awaiting evaluation.
- `AUTO_APPROVED`: All deterministic criteria, document thresholds, and state checks passed automatically.
- `OFFICER_REVIEW`: Self-declared fields, borderline scores, or high income require human verification.
- `APPROVED`: An authorized officer verified and approved the application.
- `REJECTED`: Criteria failed or officer formally rejected the claim.
- `MISSING_DOCS`: Verification blocked until mandatory vault documents are uploaded.

### `DocType`
Canonical document types recognized by the verification vault:
- `aadhaar`: Unique Identification Identity Card.
- `income`: State Revenue Department Income Certificate.
- `caste`: Community/Caste verification certificate.
- `domicile`: Proof of state residency.
- `marksheet`: Academic degree, SSLC, or 12th board transcript.
- `shop_lease`: Commercial retail property lease agreement.

### `DocStatus`
Status of a document stored within the citizen's vault:
- `PENDING`: Uploaded, OCR processing in progress.
- `VERIFIED`: Authenticated, valid signature, fields extracted into vault.
- `NEEDS_REVIEW`: OCR confidence below threshold or name mismatch requiring officer inspection.
- `REJECTED`: Tampered, unreadable, or invalid document.
- `SUPERSEDED`: Replaced by a more recently verified upload of the same document type.

### `FacilityType`
Categorization of public healthcare institutions:
- `hospital`: Multi-specialty district government hospital.
- `clinic`: Urban primary health dispensary.
- `chc`: Community Health Centre (secondary referral).
- `phc`: Primary Health Centre (neighborhood clinic).

### `AppointmentStatus`
- `BOOKED`: Active, confirmed appointment.
- `CANCELLED`: Cancelled by citizen or administrator.

---

## 5. File Upload Guidelines

```
+-------------------------------------------------------------------------+
|                          UPLOAD CONSTRAINTS                             |
+--------------------+-------------+--------------------+----------------+
| Type               | Size Limit  | Supported Types    | Magic Bytes    |
+--------------------+-------------+--------------------+----------------+
| Citizen Documents  | 5 MB        | PNG, JPEG, PDF     | Standard OCR   |
| Audio Voice Input  | 10 MB       | WAV, MP3, OGG,     | Validated per  |
|                    |             | WEBM, M4A          | audio format   |
+--------------------+-------------+--------------------+----------------+
```

### Document Verification (`POST /api/v1/documents/verify`)
- `file`: Multipart file binary (max 5 MB).
- `doc_type`: Form field string (`aadhaar`, `income`, `caste`, `domicile`, `marksheet`, `shop_lease`).
- `citizen_id`: Form field integer.

### Voice Turn Upload (`POST /api/v1/voice/turn`)
- `file`: Multipart audio file binary (max 10 MB).
- `citizen_id`: Form field integer.
- `lang`: Optional form string (`en`, `hi`, `kn`, `ta`, `te`).
- `session_id`: Optional UUID string identifying the call session.
- `mock_transcript`: Optional test override (active only when mock mode enabled).

---

## 6. Per-Feature Endpoint Reference

### 6.1 Authentication

#### `POST /api/v1/auth/otp/request`
- **Summary**: Request OTP dispatch for citizen mobile authentication
- **Headers**: `Content-Type: application/json`
- **Request Body**:
```json
{
  "phone": "9876543210"
}
```
- **Validation Rules**:
  - `phone`: Required. Indian mobile format `^(?:\+91)?[6-9]\d{9}$`.
- **Anti-Enumeration Guarantee**: Always returns `200 {"status": "sent"}` regardless of whether the phone number is registered in the database.
- **Rate Limits**: 5 requests / 60 seconds per client IP (`login_ip`); 5 requests / 600 seconds per phone (`otp_request_phone`). Returns `429 Too Many Requests` with `Retry-After`.
- **Response** (`200 OK`):
```json
{
  "status": "sent"
}
```

#### `POST /api/v1/auth/otp/verify`
- **Summary**: Verify citizen OTP and return authenticated session token
- **Headers**: `Content-Type: application/json`
- **Request Body**:
```json
{
  "phone": "9876543210",
  "otp": "123456"
}
```
- **Validation Rules**:
  - `phone`: Required. Indian mobile format `^(?:\+91)?[6-9]\d{9}$`.
  - `otp`: Required string (4-10 characters; in demo mode fixed to `123456`).
- **Brute-Force & Lockout Policy**:
  - 5 failed OTP attempts lock that phone number for 5 minutes (300s).
  - Returns `429 Too Many Requests` with `Retry-After` header when locked.
  - Successful verification resets the failed attempts counter.
  - Returns generic `401 Unauthorized` (`Invalid phone number or OTP`) on incorrect OTP or unknown phone number without distinguishing between them.
- **Response** (`200 OK`):
```json
{
  "token": "cit:1:1764390000:signature",
  "citizen_id": 1,
  "token_type": "bearer",
  "name": "Aarav Gowda",
  "phone": "9876543210",
  "preferred_lang": "kn",
  "expires_at": "2026-11-30T10:00:00+00:00"
}
```

#### `POST /api/v1/auth/login`
- **Summary**: Backward-compatible alias for `POST /api/v1/auth/otp/verify`.
- Identical request schema, response schema, validation, rate limits, and lockout behaviors.

---

### 6.2 Citizens & Document Vault

#### `POST /api/v1/citizens`
- **Summary**: Register a new citizen profile
- **Request Body**:
```json
{
  "full_name": "Deepa Rao",
  "phone": "9876543299",
  "pincode": "560001",
  "preferred_lang": "kn"
}
```
- **Response** (`201 Created`):
```json
{
  "id": 7,
  "full_name": "Deepa Rao",
  "phone": "9876543299",
  "pincode": "560001",
  "preferred_lang": "kn",
  "created_at": "2026-11-26T10:00:00Z"
}
```

#### `POST /api/v1/citizens/{citizen_id}/consent`
- **Summary**: Record citizen consent for profile and document verification
- **Headers**: `X-Citizen-Token: <token>`
- **Request Body**:
```json
{
  "purpose": "scheme_application"
}
```
- **Response** (`201 Created`):
```json
{
  "id": 12,
  "citizen_id": 1,
  "purpose": "scheme_application",
  "granted_at": "2026-11-26T10:01:00Z"
}
```

#### `POST /api/v1/documents/verify`
- **Summary**: Upload and verify a citizen document
- **Headers**: `X-Citizen-Token: <token>`
- **Form Data**: `file=@income_cert.png`, `doc_type=income`, `citizen_id=1`
- **Response** (`200 OK`):
```json
{
  "id": 105,
  "citizen_id": 1,
  "doc_type": "income",
  "status": "VERIFIED",
  "extracted_fields": {
    "annual_income": 120000,
    "income_band": "low",
    "state": "Karnataka",
    "full_name": "Aarav Gowda"
  },
  "confidence": 0.95,
  "verified_at": "2026-11-26T10:05:00Z",
  "warnings": []
}
```

#### `GET /api/v1/citizens/{citizen_id}/vault`
- **Summary**: Retrieve verified documents in citizen vault
- **Headers**: `X-Citizen-Token: <token>`
- **Response** (`200 OK`):
```json
{
  "citizen": {
    "id": 1,
    "full_name": "Aarav Gowda",
    "phone": "9876543210",
    "pincode": "560001",
    "preferred_lang": "kn",
    "created_at": "2026-11-20T09:00:00Z"
  },
  "documents": [
    {
      "id": 101,
      "citizen_id": 1,
      "doc_type": "aadhaar",
      "status": "VERIFIED",
      "extracted_fields": {
        "full_name": "Aarav Gowda",
        "state": "Karnataka"
      },
      "confidence": 0.99,
      "verified_at": "2026-11-20T09:05:00Z",
      "warnings": []
    }
  ]
}
```

#### `GET /api/v1/citizens/{citizen_id}/applications`
- **Summary**: List paginated benefit applications for citizen
- **Headers**: `X-Citizen-Token: <token>`
- **Query Params**: `?limit=20&offset=0`
- **Response** (`200 OK`):
```json
{
  "items": [
    {
      "id": 4,
      "ref_no": "APP-20261126-RATION_BPL-8F2A",
      "citizen_id": 1,
      "scheme_code": "RATION_BPL",
      "domain": "welfare",
      "status": "AUTO_APPROVED",
      "created_at": "2026-11-26T10:10:00Z"
    }
  ],
  "total": 1,
  "limit": 20,
  "offset": 0
}
```

#### `GET /api/v1/citizens/{citizen_id}/notifications`
- **Summary**: List paginated notifications for citizen
- **Headers**: `X-Citizen-Token: <token>`
- **Response** (`200 OK`):
```json
{
  "items": [
    {
      "id": 1,
      "citizen_id": 1,
      "type": "APPLICATION_DECIDED",
      "message": "Your application APP-20261126-RATION_BPL-8F2A has been approved.",
      "created_at": "2026-11-26T10:10:00Z",
      "read_at": null
    }
  ],
  "total": 1,
  "unread_count": 1,
  "limit": 20,
  "offset": 0
}
```

#### `POST /api/v1/citizens/{citizen_id}/notifications/{id}/read`
- **Summary**: Mark citizen notification as read
- **Headers**: `X-Citizen-Token: <token>`
- **Response** (`200 OK`):
```json
{
  "id": 1,
  "citizen_id": 1,
  "type": "APPLICATION_DECIDED",
  "message": "Your application APP-20261126-RATION_BPL-8F2A has been approved.",
  "created_at": "2026-11-26T10:10:00Z",
  "read_at": "2026-11-26T10:15:00Z"
}
```

---

### 6.3 Schemes & Eligibility Checks

#### `GET /api/v1/schemes`
- **Summary**: List configured benefit schemes and eligibility rules
- **Query Params**: `?domain=welfare`
- **Response** (`200 OK`): List of schemes with required documents and criteria.

#### `POST /api/v1/welfare/check`
- **Summary**: Evaluate citizen eligibility for a welfare scheme
- **Headers**: `X-Citizen-Token: <token>`
- **Request Body**:
```json
{
  "citizen_id": 1,
  "scheme_code": "RATION_BPL"
}
```
- **Response** (`200 OK`):
```json
{
  "rule_name": "RATION_BPL",
  "passed": true,
  "recommendation": "AUTO_APPROVED",
  "status": "AUTO_APPROVED",
  "missing_docs": [],
  "missing_inputs": [],
  "passed_rules": ["income_ceiling_bpl", "state_residency"],
  "failed_rules": [],
  "ignored_inputs": [],
  "self_declared_fields": [],
  "details": {
    "explanation": "Citizen satisfies all criteria for Ration BPL Card Scheme."
  }
}
```

#### `POST /api/v1/scholarships/check`
- **Summary**: Evaluate citizen eligibility for a scholarship scheme
- **Headers**: `X-Citizen-Token: <token>`
- **Request Body**: `{"citizen_id": 2, "scheme_code": "POST_MATRIC_MERIT"}`

#### `POST /api/v1/shops/check`
- **Summary**: Evaluate citizen eligibility for a commercial shop license
- **Headers**: `X-Citizen-Token: <token>`
- **Request Body**:
```json
{
  "citizen_id": 3,
  "scheme_code": "MSME_RETAIL_SHOP",
  "extra_inputs": {
    "employee_count": 4,
    "commercial_zone_declared": true
  }
}
```
- **Response** (`200 OK`): Returns `status: "OFFICER_REVIEW"` because self-declared criteria require officer inspection.

---

### 6.4 Applications

#### `POST /api/v1/applications`
- **Summary**: Submit a scheme benefit or license application
- **Headers**: `X-Citizen-Token: <token>`, `Idempotency-Key: idemp-app-001`
- **Request Body**:
```json
{
  "citizen_id": 1,
  "scheme_code": "RATION_BPL",
  "domain": "welfare",
  "form_data": {}
}
```
- **Response** (`201 Created` or `200 OK` if duplicate idempotency key):
```json
{
  "id": 10,
  "ref_no": "APP-20261126-RATION_BPL-8F2A",
  "citizen_id": 1,
  "scheme_code": "RATION_BPL",
  "domain": "welfare",
  "form_data": {},
  "status": "AUTO_APPROVED",
  "rule_report": {
    "recommendation": "AUTO_APPROVED",
    "passed_rules": ["income_ceiling_bpl", "state_residency"]
  },
  "created_at": "2026-11-26T10:20:00Z",
  "updated_at": "2026-11-26T10:20:00Z"
}
```

#### `GET /api/v1/applications/{ref_no}`
- **Summary**: Retrieve application status and history by reference number
- **Headers**: `X-Citizen-Token: <token>`
- **Response** (`200 OK`): Complete `ApplicationOut` object.

#### `POST /api/v1/applications/{ref_no}/documents-added`
- **Summary**: Re-evaluate application after new documents are uploaded
- **Headers**: `X-Citizen-Token: <token>`
- **Response** (`200 OK`): Re-evaluates rules against current vault and returns updated application.

---

### 6.5 Assist & Voice Turn

#### `POST /api/v1/assist`
- **Summary**: Multilingual AI assistant chat turn
- **Headers**: `X-Citizen-Token: <token>`
- **Request Body**:
```json
{
  "citizen_id": 1,
  "message": "ನನಗೆ ರೇಷನ್ ಕಾರ್ಡ್ ಬೇಕು",
  "lang": "kn",
  "session_id": "sess-chat-01"
}
```
- **Response** (`200 OK`):
```json
{
  "reply": "ನಿಮ್ಮ ಆದಾಯ ಮತ್ತು ಆಧಾರ್ ಪರಿಶೀಲಿಸಲಾಗಿದೆ. ನೀವು ಬಿಪಿಎಲ್ ರೇಷನ್ ಕಾರ್ಡ್‌ಗೆ ಅರ್ಹರಾಗಿದ್ದೀರಿ. ನಾವು ಅರ್ಜಿಯನ್ನು ಸಲ್ಲಿಸಬೇಕೇ?",
  "suggested_actions": ["ಹೌದು, ಸಲ್ಲಿಸಿ", "ಬೇಡ"],
  "application_ref": null,
  "session_id": "sess-chat-01",
  "mode": "gemini"
}
```

#### `POST /api/v1/voice/turn`
- **Summary**: Submit an audio turn for speech-to-text, LLM assistant, and text-to-speech
- **Headers**: `X-Citizen-Token: <token>`
- **Form Data**: `file=@audio.wav`, `citizen_id=1`, `lang=kn`
- **Response** (`200 OK`):
```json
{
  "transcript": "ರೇಷನ್ ಕಾರ್ಡ್ ಅರ್ಜಿ ಸಲ್ಲಿಸಿ",
  "reply_text": "ಖಂಡಿತ, ನಿಮ್ಮ ಬಿಪಿಎಲ್ ರೇಷನ್ ಕಾರ್ಡ್ ಅರ್ಜಿಯನ್ನು ಯಶಸ್ವಿಯಾಗಿ ಸಲ್ಲಿಸಲಾಗಿದೆ.",
  "audio_base64": "UklGRiQAAABXQVZFZm10IBAAAA...",
  "audio_chunks": ["UklGRiQAAABXQVZFZm10IBAAAA..."],
  "audio_format": "wav",
  "suggested_actions": [],
  "application_ref": "APP-20261126-RATION_BPL-8F2A",
  "session_id": "sess-voice-01",
  "tts_error": null
}
```

#### `POST /api/v1/voice/sessions/{session_id}/documents`
- **Summary**: Upload and verify a document during an active voice session
- **Headers**: `X-Citizen-Token: <token>`
- **Form Data**: `file=@income.png`, `doc_type=income`
- **Response** (`200 OK`):
```json
{
  "verification_result": {
    "id": 105,
    "doc_type": "income",
    "status": "VERIFIED",
    "confidence": 0.95,
    "warnings": []
  },
  "eligibility_snapshot": {
    "scheme_code": "RATION_BPL",
    "scheme_name": "Ration BPL Card Scheme",
    "status": "AUTO_APPROVED",
    "is_eligible": true,
    "missing_docs": []
  },
  "message": "Your Income Certificate has been verified. You are now eligible for Ration BPL.",
  "pushed_to_voice": true
}
```

#### `POST /api/v1/voice/converse`
- **Summary**: Process voice or text transcript with database-grounded intent and UI actions
- **Request Body**: `{ "transcript": "Register my retail shop with 4 employees", "language": "en-IN", "current_page": "/", "session_id": "sess-01" }`
- **Response** (`200 OK`):
```json
{
  "reply_text": "For MSME Retail Enterprise Trade Licence with 4 employees, required vault documents are aadhaar, shop_lease. Opening Shop Registration and filling your enterprise details now.",
  "spoken_text": "Opening MSME Retail Enterprise Trade Licence with 4 employees.",
  "language": "en-IN",
  "intent": "shop_registration",
  "action": {
    "type": "navigate",
    "route": "/shop",
    "fields": {
      "scheme_code": "MSME_RETAIL_SHOP",
      "employee_count": 4,
      "commercial_zone": true
    }
  },
  "suggested_prompts": [
    "Check trade licence eligibility",
    "Register a food stall with 3 employees",
    "What documents are required for shop registration?"
  ],
  "transcript": "Register my retail shop with 4 employees",
  "session_id": "sess-01"
}
```

#### `POST /api/v1/voice/audio`
- **Summary**: Process uploaded microphone audio clip directly with multimodal Gemini or offline fallback
- **Form Data**: `file=@voice_query.webm`, `language=en-IN`, `current_page=/`, `session_id=sess-01`
- **Response** (`200 OK`): Same structured `VoiceConverseResponse` schema as `POST /api/v1/voice/converse`.

---

### 6.6 Calls & Call History

#### `GET /api/v1/calls`
- **Summary**: List authenticated citizen's call history
- **Headers**: `X-Citizen-Token: <token>`
- **Response** (`200 OK`): `CallSessionListPage` containing caller turns and summary status.

#### `GET /api/v1/calls/{call_id}`
- **Summary**: Get call session details with conversation turns
- **Headers**: `X-Citizen-Token: <token>`
- **Response** (`200 OK`): `CallSessionDetail` with masked conversation turns and latency statistics.

#### `POST /api/v1/calls/{call_id}/end`
- **Summary**: End an active call session
- **Headers**: `X-Citizen-Token: <token>`
- **Response** (`200 OK`):
```json
{
  "id": "7f8b8941-729f-4318-8742-5f65f12e8790",
  "status": "ENDED",
  "ended_at": "2026-11-26T10:30:00Z",
  "end_reason": "client",
  "summary_status": "PENDING"
}
```

---

### 6.7 Healthcare Facilities & Appointments

#### `GET /api/v1/healthcare/facilities`
- **Summary**: Search nearby healthcare facilities and slot availability
- **Headers**: `X-Citizen-Token: <token>`
- **Query Params**: `?pincode=560001&specialty=general_medicine&limit=10`
- **Response** (`200 OK`):
```json
[
  {
    "id": 1,
    "name": "Victoria Hospital & Bowring Medical Centre",
    "facility_type": "hospital",
    "pincode": "560002",
    "address": "Fort Road, KR Market, Bengaluru",
    "phone": "+91-80-26701150",
    "distance_km": 1.4,
    "available_slots_count": 6
  }
]
```

#### `GET /api/v1/healthcare/facilities/{id}/slots`
- **Summary**: List available appointment slots for a facility
- **Headers**: `X-Citizen-Token: <token>`
- **Query Params**: `?specialty=general_medicine&date=2026-11-27`
- **Response** (`200 OK`):
```json
[
  {
    "id": 101,
    "facility_id": 1,
    "specialty": "general_medicine",
    "slot_time": "2026-11-27T04:30:00Z",
    "slot_time_ist": "2026-11-27 10:00 AM IST",
    "capacity": 2,
    "booked": 0,
    "available": 2
  }
]
```

#### `POST /api/v1/healthcare/appointments`
- **Summary**: Book a healthcare appointment
- **Headers**: `X-Citizen-Token: <token>`, `Idempotency-Key: idemp-med-001`
- **Request Body**:
```json
{
  "citizen_id": 1,
  "slot_id": 101,
  "specialty": "general_medicine"
}
```
- **Response** (`201 Created`):
```json
{
  "ref_no": "HA-20261127-101-9B3C",
  "citizen_id": 1,
  "facility_id": 1,
  "facility_name": "Victoria Hospital & Bowring Medical Centre",
  "specialty": "general_medicine",
  "slot_time": "2026-11-27T04:30:00Z",
  "slot_time_ist": "2026-11-27 10:00 AM IST",
  "status": "BOOKED",
  "scheme_status": "AUTO_APPROVED",
  "created_at": "2026-11-26T10:35:00Z"
}
```

#### `GET /api/v1/healthcare/appointments`
- **Summary**: List authenticated citizen's booked appointments
- **Headers**: `X-Citizen-Token: <token>`
- **Response** (`200 OK`): `AppointmentListPage` containing citizen appointments.

#### `GET /api/v1/healthcare/appointments/{ref_no}`
- **Summary**: Get healthcare appointment details by reference number
- **Headers**: `X-Citizen-Token: <token>`
- **Response** (`200 OK`): `AppointmentOut`

#### `POST /api/v1/healthcare/appointments/{ref_no}/cancel`
- **Summary**: Cancel a booked healthcare appointment
- **Headers**: `X-Citizen-Token: <token>`
- **Response** (`200 OK`):
```json
{
  "ref_no": "HA-20261127-101-9B3C",
  "status": "CANCELLED",
  "cancelled_at": "2026-11-26T10:40:00Z",
  "message": "Appointment HA-20261127-101-9B3C has been cancelled successfully."
}
```

---

### 6.8 Officer Dashboard

All routes below accept either `X-Officer-Token: <token>` (issued by `POST /api/v1/officer/login`) or `X-Officer-Key: <secret>`:

- `POST /api/v1/officer/login`: Authenticate officer with name and password, issuing HMAC `X-Officer-Token`.
- `GET /api/v1/officer/applications`: List all applications across citizens with pagination.
- `GET /api/v1/officer/queue`: Get filtered and prioritized officer review queue.
- `GET /api/v1/officer/applications/{ref_no}`: Get detailed application record and verification audit trail.
- `GET /api/v1/officer/documents`: List submitted documents across citizens for officer review.
- `GET /api/v1/officer/documents/{doc_id}`: Get single document verification details.
- `POST /api/v1/officer/documents/{doc_id}/decision`: Record officer verification decision (`approve` or `reject`).
- `GET /api/v1/officer/citizens/{citizen_id}/documents`: List all documents associated with a citizen profile.
- `POST /api/v1/officer/applications/{ref_no}/request-documents`: Request additional missing documents from citizen.
- `POST /api/v1/officer/applications/{ref_no}/decision`: Record officer approval or rejection decision on an application.
- `GET /api/v1/officer/stats`: Retrieve application processing counts and SLA statistics.
- `GET /api/v1/officer/appointments`: List and filter all citizen healthcare appointments.
- `GET /api/v1/officer/calls`: List and filter all citizen call and assist sessions.
- `GET /api/v1/officer/calls/{call_id}`: Get officer view of call session, transcript, and summary.

---

### 6.9 Health & Diagnostics Endpoints

- `GET /health` and `GET /api/v1/health`: Health and database connectivity check executing `SELECT 1` and returning `{"status": "ok", "db": "connected"}` (`503 Service Unavailable` with structured error envelope if the database is unreachable).
- `GET /api/v1/health/live`: Unauthenticated platform liveness probe (used by Render, Kubernetes, Docker health checks) returning `{"status": "live"}` without evaluating database connectivity. Bypasses site access gating unconditionally.
- `GET /health/ready` and `GET /api/v1/health/ready`: Kubernetes readiness probe verifying active database connection (`SELECT 1`), background task registry, and call sweeper status. Returns `503 Service Unavailable` with structured error envelope if the database is unreachable.
- `GET /api/v1/health/deps`: Platform dependencies, model configurations, non-sensitive key status, and daily cost guard usage statistics (requires `X-Officer-Key`).
- `POST /api/v1/demo/reset`: Reset and reseed demo database with fresh profiles and documents (requires `X-Officer-Key`, only allowed when `DEMO_MODE=true`).
- `GET /api/v1/demo/personas`: List seeded demo personas corresponding to each target outcome.

---

### 6.10 Production Guardrails & Security Policies

GovAI enforces multi-layered defense-in-depth security guardrails designed for high-availability public infrastructure:

#### 1. Rate Limiting & Abuse Prevention
- **Algorithm**: Thread-safe in-memory sliding window rate limiter with automated stale-key eviction.
- **Configurable**: Toggled via `RATE_LIMIT_ENABLED` (default `true`). Supports reverse-proxy IP resolution via `TRUST_PROXY` (default `false`).
- **Enforced Tiers**:
  - `POST /api/v1/auth/otp/request`: 5 requests per IP (60s) **and** 5 requests per phone number (600s).
  - `POST /api/v1/auth/otp/verify` & `POST /api/v1/auth/login`: 5 requests per IP (60s) **and** 5 requests per phone number (60s).
  - `POST /api/v1/assist`: 30 requests per citizen.
  - `POST /api/v1/voice/turn` & mid-call document upload: 20 requests per citizen (WebSocket connection: 20 turns per minute per citizen).
  - `POST /api/v1/documents/verify`: 10 requests per citizen.
  - `POST /api/v1/applications` & `POST /api/v1/healthcare/appointments`: 10 requests per citizen.
  - Officer endpoints (`/api/v1/officer/*`): 120 requests per officer key.
  - All other authenticated citizen endpoints: 120 requests per citizen (prevents frontend polling stalls).
  - Unauthenticated public endpoints: 60 requests per IP.
- **Rate Limit Response**: Exceeded quotas return HTTP `429 Too Many Requests` with the standard error envelope (`code: "RATE_LIMITED"`), accompanied by the `Retry-After: <seconds>` header. Successful responses include the `X-RateLimit-Remaining: <count>` header.
- **Brute Force Account Lockout**: If 5 incorrect OTP attempts occur for a phone number within 10 minutes, that phone is automatically locked for 5 minutes (`429 Too Many Requests`), regardless of originating IP addresses, without leaking whether the phone number exists in the database.

#### 2. Input Validation & Sanitization
- **String Length Constraints**: Names limited to 100 characters; officer remarks and document messages limited to 500 characters; assist messages limited to 1,000 characters.
- **Regex Enforcement**: Phone numbers validated against Indian mobile standards (`^(?:\+91)?[6-9]\d{9}$`); postal pincodes strictly 6 digits (`^\d{6}$`).
- **Text Sanitization**: Null bytes (`\x00`) and ASCII control characters (< 32, except `\t`, `\n`, `\r`) are automatically stripped, and incoming text is Unicode NFC-normalized before downstream processing.
- **Payload Size Caps**: Middleware rejects incoming JSON payloads exceeding 1 MB with HTTP `413 Content Too Large` (`code: "CONTENT_TOO_LARGE"`). Multipart uploads retain dedicated streaming limits (e.g., 5 MB for identity documents).

#### 3. Prompt-Injection & Data Leakage Defenses
- **System Instruction Isolation**: Citizen messages are strictly demarcated within `<citizen_message>` blocks. Tool calling functions are cryptographically bound to the authenticated citizen context and never accept user-provided `citizen_id` or `officer` arguments.
- **Injection Classifier (`detect_injection`)**: Scans user input across English, Hindi, and Kannada for adversarial instruction overrides (e.g., "ignore previous instructions", "developer mode", "approve my application", "mark me eligible"). Matches trigger immediate safe refusal (`guard.refusal`), aborting LLM/tool execution and clearing pending transaction states.
- **Model Output Filter**: Inspects model responses for potential credential or API key leakage and raw tool invocation JSON, replacing compromised responses with deterministic localized fallback text.

#### 4. Security Headers & Documentation Gating
- **HTTP Headers**: All API responses enforce `X-Content-Type-Options: nosniff`, `Referrer-Policy: no-referrer`, `X-Frame-Options: DENY`, and `Cache-Control: no-store`. The demo UI enforces a strict `Content-Security-Policy`.
- **API Documentation Gating (`ENABLE_DOCS`)**: Controls public availability of `/docs`, `/redoc`, and `/openapi.json` (defaults to `DEMO_MODE`). When disabled, documentation routes return HTTP `404 Not Found`.

---

## 7. Interactive Flows (Mermaid Sequence Diagrams)

### Flow 1: Phone Login -> OTP -> Token -> Profile
```mermaid
sequenceDiagram
    autonumber
    actor Citizen
    participant UI as Frontend App
    participant API as GovAI Auth API
    participant DB as SQLite DB

    Citizen->>UI: Enter Phone Number (e.g. 9876543210)
    UI->>API: POST /api/v1/auth/otp/request { phone: "9876543210" }
    API-->>UI: 200 OK { status: "sent" }
    Citizen->>UI: Enter OTP (123456)
    UI->>API: POST /api/v1/auth/otp/verify { phone: "9876543210", otp: "123456" }
    API->>DB: Query Citizen by Phone
    DB-->>API: Citizen Record (id=1, name="Aarav Gowda")
    API->>API: Generate Citizen Session Token (TTL 30m)
    API-->>UI: 200 OK { token, citizen_id, name, phone, preferred_lang, expires_at }
    UI->>UI: Store X-Citizen-Token & session in Storage
    UI->>API: GET /api/v1/citizens/1/vault (with X-Citizen-Token)
    API-->>UI: 200 OK { citizen, documents }
```

### Flow 2: Document Upload -> OCR Verification -> Vault Save
```mermaid
sequenceDiagram
    autonumber
    actor Citizen
    participant UI as Frontend App
    participant API as GovAI Documents API
    participant OCR as Mock/Sarvam OCR
    participant Vault as Citizen Vault DB

    Citizen->>UI: Select Document File (Income Certificate PNG)
    UI->>API: POST /api/v1/documents/verify (Multipart: file, doc_type="income", citizen_id=1)
    API->>API: Validate Size (<5MB) & Format
    API->>OCR: Extract Canonical Fields (annual_income, state, name)
    OCR-->>API: { annual_income: 120000, state: "Karnataka", confidence: 0.95 }
    API->>API: Check Name Match & Cross-field Rules
    API->>Vault: Store Verified Document Record (status="VERIFIED", is_current=true)
    Vault-->>API: Document Record Saved (id=105)
    API-->>UI: 200 OK (VerifiedDocOut)
```

### Flow 3: Scheme Eligibility Check -> Application Submission
```mermaid
sequenceDiagram
    autonumber
    actor Citizen
    participant UI as Frontend App
    participant RuleEng as Rule Engine
    participant AppSvc as Application Service
    participant DB as Database

    Citizen->>UI: Click "Check Eligibility for Ration BPL"
    UI->>RuleEng: POST /api/v1/welfare/check { citizen_id: 1, scheme_code: "RATION_BPL" }
    RuleEng->>DB: Read Citizen Vault Documents
    RuleEng->>RuleEng: Evaluate income_ceiling_bpl (<1.5L) & state_residency
    RuleEng-->>UI: 200 OK { recommendation: "AUTO_APPROVED", missing_docs: [] }
    Citizen->>UI: Click "Submit Application"
    UI->>AppSvc: POST /api/v1/applications { scheme_code: "RATION_BPL", domain: "welfare" } [Idempotency-Key: idemp-01]
    AppSvc->>DB: Create Application (status="AUTO_APPROVED", ref_no="APP-20261126-RATION_BPL-8F2A")
    AppSvc-->>UI: 201 Created (ApplicationOut)
```

### Flow 4: Voice Turn HTTP
```mermaid
sequenceDiagram
    autonumber
    actor Citizen
    participant UI as Audio Client
    participant VoiceAPI as Voice API (/api/v1/voice/turn)
    participant STT as Sarvam / Mock STT
    participant LLM as Assist Agent (Gemini/Fallback)
    participant TTS as Sarvam / Mock TTS

    Citizen->>UI: Speak into microphone ("ನನಗೆ ರೇಷನ್ ಕಾರ್ಡ್ ಬೇಕು")
    UI->>VoiceAPI: POST /api/v1/voice/turn (file=audio.wav, lang="kn", citizen_id=1)
    VoiceAPI->>VoiceAPI: Enforce Rate Limit (20/min) & Validate Magic Bytes
    VoiceAPI->>STT: Transcribe Audio Bytes
    STT-->>VoiceAPI: "ನನಗೆ ರೇಷನ್ ಕಾರ್ಡ್ ಬೇಕು"
    VoiceAPI->>LLM: AssistService.process_turn(...)
    LLM-->>VoiceAPI: "ನಿಮ್ಮ ಬಿಪಿಎಲ್ ರೇಷನ್ ಕಾರ್ಡ್ ಅರ್ಜಿಯನ್ನು ಸಲ್ಲಿಸಬೇಕೇ?"
    VoiceAPI->>TTS: Synthesize Speech
    TTS-->>VoiceAPI: Audio WAV bytes (base64)
    VoiceAPI-->>UI: 200 OK { transcript, reply_text, audio_base64 }
    UI->>Citizen: Play synthesized audio response
```

### Flow 5: Voice WebSocket Real-Time Session & Mid-Call Push
```mermaid
sequenceDiagram
    autonumber
    actor Citizen
    participant UI as Browser / WebSocket
    participant WS as WebSocket Gateway (/api/v1/voice/ws)
    participant PushReg as Push Registry
    participant DocAPI as Mid-Call Doc API (/api/v1/voice/sessions/.../documents)

    UI->>WS: Connect WebSocket (ws://.../api/v1/voice/ws)
    WS->>WS: Verify Origin & Accept Connection
    UI->>WS: Send JSON { type: "auth", token: "tok_...", session_id: "uuid-123" }
    WS->>PushReg: Register Session Handler (session_id="uuid-123")
    WS-->>UI: Send JSON { type: "ready", session_id: "uuid-123" }
    Citizen->>UI: User speaks audio chunks
    UI->>WS: Binary audio frames (PCM/WAV)
    WS-->>UI: JSON { type: "transcript_partial", text: "..." }
    Note over Citizen,DocAPI: Mid-call document upload occurs in parallel
    Citizen->>UI: Upload missing income certificate
    UI->>DocAPI: POST /api/v1/voice/sessions/uuid-123/documents
    DocAPI->>PushReg: Lookup active handler for uuid-123
    PushReg->>WS: Push document_verified event & spoken voice audio
    WS-->>UI: JSON { type: "document_verified", doc_type: "income" }
    WS-->>UI: Binary TTS audio frame (pushed speech)
    UI->>Citizen: Play voice notification: "Your Income Certificate has been verified."
```

### Flow 6: Healthcare Facility Search -> Slot Selection -> Booking -> Cancellation
```mermaid
sequenceDiagram
    autonumber
    actor Citizen
    participant UI as Frontend App
    participant HealthAPI as Healthcare Service
    participant DB as Database

    Citizen->>UI: Search facilities for Pincode 560001
    UI->>HealthAPI: GET /api/v1/healthcare/facilities?pincode=560001&specialty=pediatrics
    HealthAPI-->>UI: 200 OK [ { id: 1, name: "Victoria Hospital", available_slots_count: 4 } ]
    Citizen->>UI: Select Facility & View Available Slots
    UI->>HealthAPI: GET /api/v1/healthcare/facilities/1/slots?specialty=pediatrics&date=2026-11-27
    HealthAPI-->>UI: 200 OK [ { id: 101, slot_time_ist: "2026-11-27 10:00 AM IST", available: 2 } ]
    Citizen->>UI: Confirm Booking
    UI->>HealthAPI: POST /api/v1/healthcare/appointments { slot_id: 101, specialty: "pediatrics" } [Idempotency-Key: idemp-02]
    HealthAPI->>DB: Atomic capacity increment (booked=booked+1) & insert appointment
    HealthAPI-->>UI: 201 Created (AppointmentOut: ref_no="HA-20261127-101-9B3C")
    Note over Citizen,HealthAPI: Later cancellation (>2h before slot)
    Citizen->>UI: Click "Cancel Appointment"
    UI->>HealthAPI: POST /api/v1/healthcare/appointments/HA-20261127-101-9B3C/cancel
    HealthAPI->>DB: Atomic capacity decrement & update status="CANCELLED"
    HealthAPI-->>UI: 200 OK { status: "CANCELLED", message: "Cancelled successfully." }
```

---

## 8. Real-time Communication: Polling vs Push

```
+-------------------------------------------------------------------------+
|                        POLLING VS PUSH MATRIX                           |
+----------------------+--------------------+-----------------------------+
| Feature              | Delivery Method    | Frequency / Trigger         |
+----------------------+--------------------+-----------------------------+
| Voice Conversations  | WebSocket Push     | Immediate binary streaming  |
| Mid-Call Document    | WebSocket Push     | Pushed upon POST completion |
| Application Status   | Frontend Polling   | Exponential backoff         |
| (Officer Review)     |                    | (3s -> 10s -> 30s)          |
| Post-Call Summary    | Frontend Polling   | Poll GET /calls/{id} until  |
|                      |                    | summary_status != PENDING   |
| Notifications        | Polling or Event   | Interval (e.g. 15s)         |
+----------------------+--------------------+-----------------------------+
```

---

## 9. Seeded Demo Personas

The system comes pre-seeded with 5 realistic citizen profiles representing distinct real-world governance pathways:

| Key | Citizen Name | Phone | Pincode | Primary Scheme | Key Documents | Target Outcome |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| `auto_approved` | **Aarav Gowda** | `9876543210` | 560001 | `RATION_BPL` | Aadhaar, Income (Rs 1.2L) | **AUTO_APPROVED** (Meets < Rs 1.5L threshold) |
| `officer_review` | **Rajesh Kumar** | `9876543214` | 560002 | `RATION_BPL` | Aadhaar, Income (Rs 2.5L) | **OFFICER_REVIEW** (Exceeds automatic ceiling) |
| `missing_docs` | **Sunita Sharma** | `9876543211` | 560037 | `POST_MATRIC_MERIT` | Marksheet (88.5%) | **MISSING_DOCS** (Income certificate missing) |
| `shop_officer_review`| **Kavitha Murugan**| `9876543212` | 560025 | `MSME_RETAIL_SHOP` | Aadhaar, Shop Lease | **OFFICER_REVIEW** (Self-declared staff & zone) |
| `shop_missing_docs` | **David Fernandes** | `9876543213` | 560047 | `MSME_RETAIL_SHOP` | Aadhaar | **MISSING_DOCS** (Shop lease missing) |

---

## 10. Known Limitations & Architecture Notes

1. **Mock Voice Provider**: By default, in local/development mode, `MOCK_VOICE=true` generates deterministic WAV sine-wave audio and uses simulated transcription for ultra-fast, zero-cost test execution. When deployed to staging with Sarvam API keys set, Sarvam `saaras:v2` STT and `bulbul:v1` TTS are automatically used.
2. **Demo Auth vs Real OTP**: In demo mode, any 6-digit OTP succeeds for seeded telephone numbers, or entering an existing phone logs in directly. In production, this can be swapped with SMS gateway OTP verification without altering token contracts.
3. **Storage Engine**: The database currently utilizes asynchronous SQLite (`aiosqlite`) with WAL mode enabled. Concurrency locks and connection pools are managed cleanly, supporting graceful async task draining on server shutdown.
