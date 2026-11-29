# JANASEVA AI - Web UI QA & Visual Verification Checklist

This document provides a comprehensive Quality Assurance (QA) manual and automated checklist for every Citizen and Officer interface in **JANASEVA AI**. All pages support English (`en`), Hindi (`hi`), and Kannada (`kn`), and must be verified across four distinct interface lifecycle states: **Loading**, **Empty**, **Error**, and **Normal**.

---

## 1. Global UI & Responsive Architecture Standards

- **Resolution & Breakpoints**: Mobile-first design verified from **360px** (small smartphones) up to **1920px+** (desktop displays).
- **Accessibility (WCAG 2.1 AA)**:
  - Visible keyboard focus rings (`:focus-visible`) on all interactive buttons, pills, inputs, and links.
  - High-contrast text labels against subtle and light card backgrounds.
  - Respects `@media (prefers-reduced-motion: reduce)` by disabling non-essential transitions and pulsing animations.
- **Strict Content Security Policy (CSP)**:
  - Zero inline `<script>` tags, zero inline event attributes (`onclick`, `onload`, etc.).
  - Zero external fonts or CDNs; all styles served from local `/assets/css/` and icons rendered with native Unicode/SVG.
- **Deterministic Locale Switching**:
  - Selecting language pills (`EN`, `HI`, `KN`) instantly updates document `lang` attribute, static elements with `data-i18n`, and triggers a `languagechange` event for active dynamic components.

---

## 2. Citizen Portal Pages Checklist

### 1. Home Portal (`/`)
*Entry hub, service domain tiles, and featured welfare scheme highlights.*

- **Languages Tested**: `en`, `hi`, `kn`.
- **State Specifications**:
  - [ ] **Loading**: Renders 6 skeleton cards (`.skeleton-card`) inside `#featuredSchemesList` with pulsing shimmer animation lines for category badge, title, two description rows, and action button.
  - [ ] **Empty**: If the backend returns 0 schemes, displays an empty message indicating no active schemes are currently published.
  - [ ] **Error**: If `GET /api/v1/schemes` fails (e.g. 500 or network disconnect), displays `.error-panel.alert.alert-danger` with localized error copy and a functional `.retry-btn`.
  - [ ] **Normal**: Displays the digital governance banner, 6 service domain tiles (Welfare, Healthcare, Scholarship, Shop, Vault, Officer), and exactly 6 featured schemes (`.slice(0, 6)`). Each card features a category badge (`.cat-badge`), localized title and description from `scheme_meta.json`, and a `"View details and apply →"` link to `/schemes/{code}`.
- **Mobile View (360px)**: Domain grid reflows to single column; hero statistics stack vertically.

---

### 2. Citizen Sign In (`/login`)
*Passwordless authentication desk using OTP and demo persona shortcuts.*

- **Languages Tested**: `en`, `hi`, `kn`.
- **State Specifications**:
  - [ ] **Loading**: Form controls disabled while awaiting OTP dispatch (`POST /api/v1/auth/otp/send`) or token exchange (`POST /api/v1/auth/login`).
  - [ ] **Empty / Initial**: Step 1 displays mobile phone number input (`#loginPhone`) and quick demo persona selection buttons (Aarav, Sunita, Kavitha, David, Rajesh).
  - [ ] **Error**:
    - Invalid phone format displays inline `.field-error` and highlights `.form-control.is-invalid`.
    - Incorrect OTP displays red error toast/banner without clearing the phone number.
    - Too many failed attempts returns 429 lockout countdown.
  - [ ] **Normal**: Entering mobile number progresses to Step 2 OTP panel (`#loginOtpStep`). Entering valid OTP issues JWT session token, updates topbar greeting, and redirects to target destination.

---

### 3. Citizen Registration (`/register`)
*Self-service profile onboarding for new citizens.*

- **Languages Tested**: `en`, `hi`, `kn`.
- **State Specifications**:
  - [ ] **Loading**: Primary submit button displays spinner and disables repeated clicks during profile creation.
  - [ ] **Empty / Initial**: Blank registration fields for Full Name, Date of Birth, Gender, Annual Income, and Caste Category.
  - [ ] **Error**: Validation errors (e.g., negative income, invalid date, blank required fields) display inline `.field-error` text below each affected input.
  - [ ] **Normal**: Successful submission calls `POST /api/v1/citizens`, registers the record, and automatically routes to `/login` with prefilled credentials.

---

### 4. Citizen Dashboard (`/dashboard`)
*Personalized service cockpit, quick stats, active applications & document vault health.*

- **Languages Tested**: `en`, `hi`, `kn`.
- **State Specifications**:
  - [ ] **Loading**: Displays `.loading-state` with spinner in the recent applications list and summary counters.
  - [ ] **Empty**: If the citizen has zero filed applications, displays an empty state card (`.empty-state`) with a link to discover schemes (`/schemes`).
  - [ ] **Error**: If vault or applications API fails, shows a dismissible alert banner with a retry link.
  - [ ] **Normal**: Features the green gradient welcome banner (`.dashboard-banner`) addressing citizen by name, summary KPI cards (Vault Verified Documents, Submitted Applications, Active Bookings), and the list of recent applications with real-time status badges (`.status-badge.badge-approved`, `badge-pending`, `badge-review`, etc.).

---

### 5. Welfare Schemes Catalog (`/schemes`)
*Searchable scheme catalog with domain filter tabs and document pre-verification badges.*

- **Languages Tested**: `en`, `hi`, `kn`.
- **State Specifications**:
  - [ ] **Loading**: Displays loading indicator while fetching `GET /api/v1/schemes` and citizen vault status.
  - [ ] **Empty**: When search query or domain filter matches zero results, renders `.empty-state-card` with search icon (`🔍`) and clear-filter advice.
  - [ ] **Error**: Displays `.error-panel` with server error details and a retry action button.
  - [ ] **Normal**: Domain tabs (All, Welfare, Scholarships, Healthcare, Commercial Shop) filter cards smoothly. Each scheme card displays category badge, scheme code, localized title, short description, statutory benefits box, and required documents. Documents already verified in the citizen's vault display a green badge (`.badge.bg-success-subtle`) with a checkmark (`✓`).

---

### 6. Scheme Detail & Interactive Eligibility (`/schemes/{code}`)
*Comprehensive scheme benefits, required credentials, and instant deterministic eligibility evaluation.*

- **Languages Tested**: `en`, `hi`, `kn`.
- **State Specifications**:
  - [ ] **Loading**: Displays loading state while retrieving scheme criteria and citizen vault documents.
  - [ ] **Empty**: If an unknown scheme code is passed in URL, renders an error banner stating scheme not found.
  - [ ] **Error**: Evaluation failure displays an error alert with network retry options.
  - [ ] **Normal**:
    - **Header**: Scheme category pill, scheme code, localized title, full description, and key statutory benefits.
    - **Consent Dialog**: Clicking "Check my eligibility" displays accessible modal (`.modal-dialog`) detailing exact documents to be inspected, with Cancel and Confirm buttons.
    - **Report Card**: Evaluates criteria breakdown with pass/fail badges (`.badge-approved` / `.badge-danger`).
    - **Missing Documents**: Unmet document criteria render missing documents panel with direct "Upload Document" shortcuts.
    - **User Inputs**: If scheme has user inputs, dynamically generates form controls with field validation.

---

### 7. Document Vault Desk (`/documents`)
*CitizenVault credential center with OCR extraction, masked Aadhaar, and secure document verification.*

- **Languages Tested**: `en`, `hi`, `kn`.
- **State Specifications**:
  - [ ] **Loading**: Vault grid displays spinner while reading `GET /api/v1/citizens/{id}/vault`.
  - [ ] **Empty**: If zero documents have been uploaded, displays a welcoming empty state guiding the citizen to upload their Aadhaar card first.
  - [ ] **Error**: File upload failures (e.g. file > 5 MB, invalid file type, OCR parse failure) display alert banners explaining the exact failure reason without crashing the page.
  - [ ] **Normal**: Displays upload drag-and-drop zone (`.upload-card`), document cards (`.vault-doc-card`) for Aadhaar, Income, Marks Card, Caste Certificate, and Shop Lease. Aadhaar numbers are masked (`XXXX-XXXX-1234`). Displays status badges (`VERIFIED`, `NEEDS_REVIEW`, `PENDING`), confidence score bar, OCR warnings, and extracted key-value fields.

---

### 8. Guided Application Review & Submission (`/apply/{code}`)
*Deterministic pre-submission audit, idempotency lock, and final submission.*

- **Languages Tested**: `en`, `hi`, `kn`.
- **State Specifications**:
  - [ ] **Loading**: Loading skeleton while checking prerequisite vault documents and existing applications.
  - [ ] **Empty**: Not applicable (routes to `/schemes` if code is invalid).
  - [ ] **Error**:
    - Submission conflict (409) displays a warning banner stating an application has already been submitted for this scheme.
    - Missing required declaration triggers inline `.field-error`.
  - [ ] **Normal**: Pre-fills verified citizen name, income, and category. Lists required vault documents attached with verified checkmarks. Displays statutory declaration checkbox, generates an `Idempotency-Key`, and on submit redirects to `/applications/{ref_no}`.

---

### 9. Application Tracker List (`/applications`)
*Paginated tracking log of all submitted citizen applications with real-time status.*

- **Languages Tested**: `en`, `hi`, `kn`.
- **State Specifications**:
  - [ ] **Loading**: Renders loading spinner while fetching paginated applications.
  - [ ] **Empty**: If citizen has no applications, shows `.empty-state-card` with an "Explore Schemes" button.
  - [ ] **Error**: Displays an error box with retry button on network timeout.
  - [ ] **Normal**: Displays application cards (`.application-card`) with reference badge (e.g. `APP-WEL-2026-0001`), localized scheme title, domain tag, submission timestamp in IST, status badge, and "View Dossier →" button. Bottom pagination bar (`.pagination-controls`) toggles pages smoothly.

---

### 10. Application Dossier Detail (`/applications/{ref}`)
*Comprehensive audit log, criteria evaluation breakdown, and certificate issuance status.*

- **Languages Tested**: `en`, `hi`, `kn`.
- **State Specifications**:
  - [ ] **Loading**: Loading placeholder while retrieving application audit record.
  - [ ] **Empty**: Displays 404 alert if reference number does not exist.
  - [ ] **Error**: Network or authorization failure displays error panel.
  - [ ] **Normal**: Displays reference badge, status badge, scheme title, audit timeline (`.audit-timeline`) tracking state changes (SUBMITTED -> AUTO_APPROVED / OFFICER_REVIEW -> APPROVED), per-criterion verification results with source documents, and officer remarks if reviewed.

---

### 11. Citizen Notification Inbox (`/notifications`)
*Transactional notification feed with unread badges and filter tabs.*

- **Languages Tested**: `en`, `hi`, `kn`.
- **State Specifications**:
  - [ ] **Loading**: Feed shows spinner while loading notification records.
  - [ ] **Empty**: Displays `.empty-state` ("No notifications yet") when feed is clear.
  - [ ] **Error**: Displays error alert banner with retry control.
  - [ ] **Normal**: Filter tabs (`All`, `Unread`, `System Updates`). Notification cards (`.notif-card`) display category badge, timestamp, message body, and "Mark as Read" action. Unread counter badge in top navigation updates reactively.

---

### 12. Local Healthcare Booking (`/healthcare`)
*Primary Health Centers (PHCs) proximity locator, hourly slot booking, and appointment manager.*

- **Languages Tested**: `en`, `hi`, `kn`.
- **State Specifications**:
  - [ ] **Loading**: PHC grid and appointments list display loading spinners during search.
  - [ ] **Empty**: Search returning no nearby clinics shows advice to expand pincode search. "My Appointments" tab shows empty state when no bookings exist.
  - [ ] **Error**:
    - Booking full slot handles `SLOT_FULL` gracefully by suggesting nearest available alternative time.
    - Duplicate booking handles `DUPLICATE_APPOINTMENT` without double charge.
    - Cancelling within 2 hours displays the statutory 2-hour restriction notice (`.cancel-alert-box`).
  - [ ] **Normal**: Emergency helpline banner (`108`), Specialty and Pincode search filters, PHC facility cards with address and doctor availability, interactive time slots (`.slots-grid`) formatted in `Asia/Kolkata`, confirmation booking dialog, and appointment management tab with cancel buttons.

---

### 13. Commercial Shop Act Registration (`/shop`)
*Statutory registration desk under the Karnataka Shops & Commercial Establishments Act.*

- **Languages Tested**: `en`, `hi`, `kn`.
- **State Specifications**:
  - [ ] **Loading**: Form loads initial trade categories and citizen vault documents with spinner.
  - [ ] **Empty**: If no shop categories match, displays empty warning.
  - [ ] **Error**: Missing mandatory shop address or commercial lease upload flags field with `.field-error`.
  - [ ] **Normal**: Displays statutory compliance notice highlighting that self-declared answers are verified on-site by a municipal labour officer. Form collects establishment name, trade category, employee headcount, and commercial lease document from vault.

---

### 14. Real-Time Voice & Chat Assistant (Drawer)
*Bilingual voice assistant with streaming WebSocket audio, server-side VAD, and barge-in interruption.*

- **Languages Tested**: `en`, `hi`, `kn`.
- **State Specifications**:
  - [ ] **Connecting / Loading**: Voice launcher shows pulsing indicator (`.launcher-pulse`) while WebSocket performs first-frame authentication.
  - [ ] **Idle / Empty**: Chat drawer displays initial conversational suggestions ("Check my scholarship eligibility", "Find a healthcare clinic").
  - [ ] **Error**: Disconnection or microphone permission denial shows friendly error toast with reconnect button.
  - [ ] **Normal / Live Audio**:
    - Animated microphone indicator responding to `vad_speech_start` and `vad_speech_end`.
    - Live streaming text transcript display.
    - Audio playback of synthesized speech chunks in sequential order.
    - **Barge-In**: Speaking while assistant is talking immediately silences audio playback and clears playback queue.
    - Action cards rendered inside chat drawer for submitted application references.

---

## 3. Departmental Officer Verification Portal Pages Checklist

### 15. Officer Sign In (`/officer/login`)
*Administrative credential portal issuing HMAC-signed `X-Officer-Token`.*

- **Languages Tested**: `en`, `hi`, `kn`.
- **State Specifications**:
  - [ ] **Loading**: Button disables and shows spinner while verifying credentials.
  - [ ] **Empty / Initial**: Clean officer sign-in card with Username and Password fields, plus demo fast login button.
  - [ ] **Error**:
    - Invalid username format (symbols or colons) triggers 422 with clear validation message.
    - Incorrect password triggers 401 and logs attempt without leaking password.
    - 5 failed attempts locks client IP for 5 minutes (429 with `Retry-After`).
    - 20 failures globally puts login into 2-minute cool-down for all users.
  - [ ] **Normal**: Valid login issues `X-Officer-Token` (with role claim `"officer"`) and redirects to `/officer`.

---

### 16. Officer Control Desk (`/officer`)
*High-level departmental throughput metrics, SLA tracking, and prioritized review items.*

- **Languages Tested**: `en`, `hi`, `kn`.
- **State Specifications**:
  - [ ] **Loading**: Metric cards and queue preview show loading skeletons.
  - [ ] **Empty**: When all department queues are cleared, displays "Queue is clear - No pending reviews" card.
  - [ ] **Error**: Network failure shows refresh button.
  - [ ] **Normal**: Real-time throughput KPI counters (Total Processed, Auto-Approved, Officer Reviewed, Rejection Rate, Average Processing Times separated into Automated vs Manual), quick action buttons, and top 5 urgent review queue items.

---

### 17. Departmental Review Queue (`/officer/queue`)
*Prioritized queue with multi-facet filters (Domain, Status, Sort order) and pagination controls.*

- **Languages Tested**: `en`, `hi`, `kn`.
- **State Specifications**:
  - [ ] **Loading**: Table displays loading overlay while retrieving queue items.
  - [ ] **Empty**: Filtering by criteria with zero matches displays empty queue indicator.
  - [ ] **Error**: Shows error message with refresh button (`.queue-refresh-btn-wrap`).
  - [ ] **Normal**: Filter toolbar with Status dropdown, Domain selector, Sort Order (Urgency, Submission Date), and paginated rows (`.queue-item-row`) with citizen ID, scheme code, submission date, urgency badge, and "Scrutinize Dossier →" action.

---

### 18. Application Dossier Scrutiny (`/officer/applications/{ref_no}`)
*Comprehensive departmental dossier inspection: OCR verification, manual mark separation, and statutory decisions.*

- **Languages Tested**: `en`, `hi`, `kn`.
- **State Specifications**:
  - [ ] **Loading**: Full-page spinner while retrieving application dossier and source vault certificates.
  - [ ] **Empty**: 404 alert if dossier reference does not exist.
  - [ ] **Error**:
    - Concurrent modification (409) displays alert: *"This dossier was updated by another officer. Page will reload."*
    - Rejection without mandatory remarks prevents submission and flags field with `.field-error`.
  - [ ] **Normal**:
    - Complete citizen profile and application metadata.
    - Document criteria list with OCR confidence scores and highlighted warning flags.
    - Clear distinction marking self-declared fields with a *"Verify Manually"* tag.
    - Channel provenance (Web vs Real-time Voice) with voice transcript snippet.
    - Decision Action Bar:
      - **Approve**: Confirmation dialog and green approval badge.
      - **Reject**: Mandatory remarks modal requiring reason before recording rejection.
      - **Request Documents**: Checkbox selector for missing documents with custom officer message.

---

### 19. Document Vault Verification Desk (`/officer/documents`)
*Dedicated officer review desk for credentials with low OCR confidence or edge-case flags.*

- **Languages Tested**: `en`, `hi`, `kn`.
- **State Specifications**:
  - [ ] **Loading**: Loading skeleton for document scrutiny grid.
  - [ ] **Empty**: Displays "All vault documents verified" when `NEEDS_REVIEW` queue is empty.
  - [ ] **Error**: Action failure displays error toast.
  - [ ] **Normal**: Document cards displaying document type, citizen ID, submission date, OCR confidence meter, detected anomaly warning tags, extracted text fields, and one-click Approve / Reject with remarks buttons.

---

### 20. Voice Call Audit Sessions (`/officer/calls`)
*Voice interaction records, masked transcripts, and automated LLM case summaries.*

- **Languages Tested**: `en`, `hi`, `kn`.
- **State Specifications**:
  - [ ] **Loading**: List shows loading spinner during audit log fetch.
  - [ ] **Empty**: Displays empty audit desk state if no voice calls have occurred.
  - [ ] **Error**: Log retrieval error shows retry button.
  - [ ] **Normal**: Session cards (`.call-session-card`) displaying session UUID, citizen identifier, call duration, timestamp in IST, automated case summary, and redacted/masked audio transcript with sensitive credentials protected.

---

## 4. Verification Commands

Run the following commands to ensure complete UI and stylesheet compliance:

```bash
# 1. Automated CSS Audit (must return MISSING: 0)
python scripts/css_audit.py

# 2. Automated CSS Audit Pytest Verification
python -m pytest tests/test_css_audit.py -v

# 3. Web UI Smoke Test across all personas and routes
python scripts/smoke_web.py --app

# 4. Code Quality & Formatting
python -m ruff check app tests scripts

# 5. Complete Pytest Suite
python -m pytest -q
```
