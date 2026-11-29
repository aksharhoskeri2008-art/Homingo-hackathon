# JANASEVA AI - Officer Verification Desk & Governance UI Test Guide

This document describes the automated test suite and manual verification checklist for the departmental officer verification portal in JANASEVA AI (`/officer`, `/officer/queue`, `/officer/applications/{ref_no}`, `/officer/documents`, `/officer/calls`, `/officer/login`).

---

## 1. Automated Test Execution

### 1.1 Python Route & Template Tests
```bash
python -m pytest tests/test_officer_pages.py -v
```
**Scope verified:**
- All HTML routes render status 200 with complete DOM markup.
- `data-page` attributes correctly set (`officer_dashboard`, `officer_queue`, `officer_review_detail`, `officer_documents`, `officer_calls`, `officer_login`).
- Dedicated ES module page scripts linked via `<script type="module" src="/assets/js/pages/<page>.js">`.
- Strict Content Security Policy (CSP): Zero inline `<script>` tags without `src` and zero inline `on*` event handlers across all officer templates.
- Strict security against static key exposure: Zero occurrences of `X-Officer-Key`, `OFFICER_API_KEY`, or `officer_key` in templates or client JavaScript.

---

## 2. Officer Dashboard (`/officer`) Checklist

### 2.1 Live Scrutiny KPI Metrics
- [ ] Log in as an officer at `/officer/login` (or click "One-Click Fast Officer Sign In (K. Raman)" in demo mode).
- [ ] Navigate to `/officer`.
- [ ] The dashboard queries `GET /api/v1/officer/stats` via `apiFetch(..., { role: 'officer' })` passing `X-Officer-Token`.
- [ ] KPI cards render real-time counts from `status_counts`:
  - **Total Applications** (`#statTotalApps`): Total across all domains.
  - **Pending Officer Scrutiny** (`#statOfficerReview`): Count in `OFFICER_REVIEW`.
  - **Missing Documents** (`#statMissingDocs`): Count in `MISSING_DOCS`.
  - **Decided Applications** (`#statApproved`): Combined approved and auto-approved applications.

### 2.2 Processing Times & SLA Metrics
- [ ] **Auto-Approval Rate** (`#statAutoRate`): Renders formatted percentage (e.g., `42.5%`) from `percent_auto_approved`.
- [ ] **Auto Processing Time (avg)** (`#statAutoProcTime`): Formatted average duration for automated processing (e.g., `3.2s`) from `auto_approved_avg_seconds`.
- [ ] **Manual Processing Time (avg)** (`#statManualProcTime`): Formatted average duration for officer scrutiny (e.g., `2m 15s`) from `avg_processing_time_seconds`.
- [ ] **Healthcare Appointments** (`#statHealthApts`): Live count of confirmed/completed health appointments.
- [ ] Verify that no placeholder or invented numbers are displayed; if data is zero or missing, displays appropriate fallback (`-` or `0`).

### 2.3 Priority Dossiers Queue Preview
- [ ] The dashboard queries `GET /api/v1/officer/queue?limit=5&status=OFFICER_REVIEW` and renders recent pending dossiers in `#officerRecentQueue`.
- [ ] Clicking **Review Dossier &rarr;** navigates directly to `/officer/applications/{ref_no}`.

---

## 3. Assigned Applications Queue (`/officer/queue`) Checklist

### 3.1 Filtering & Sorting
- [ ] **Status Filter Dropdown** (`#queueStatusFilter`):
  - Options: `All Statuses`, `Officer Review (default)`, `Missing Documents`, `Approved`, `Rejected`, `Auto Approved`.
  - Changing filter triggers `GET /api/v1/officer/queue?status=...&offset=0`.
- [ ] **Domain Filter Dropdown** (`#queueDomainFilter`):
  - Options: `All Domains`, `Welfare`, `Scholarship`, `Commercial / Shop`.
  - Filters queue by selected domain.
- [ ] **Sort Order Dropdown** (`#queueSortFilter`):
  - Options: `Oldest First (default)`, `Newest First`, `By Status`.
- [ ] **Refresh Button** (`#queueRefreshBtn`): Re-queries queue with current filter criteria.

### 3.2 Table Rendering & Pagination
- [ ] Each application row renders:
  - Reference number (e.g. `APP-20261127-0042`).
  - Domain and scheme code badges.
  - Submitted date/time formatted in `Asia/Kolkata` (IST).
  - Colored status badge (`badge-warning` for OFFICER_REVIEW, `badge-info` for MISSING_DOCS, `badge-success` for APPROVED).
  - Scrutiny summary snippet.
  - Action link: **Review Dossier &rarr;** (`/officer/applications/{ref_no}`).
- [ ] Pagination controls (`#queuePrevBtn`, `#queueNextBtn`, `#queuePaginationInfo`):
  - Displays `"Showing 1 - 15 of 45"`.
  - Prev button disabled on first page; Next button disabled on final page.
  - Navigating pages smoothly updates offset and reloads table items without full page reload.

---

## 4. Application Scrutiny Dossier (`/officer/applications/{ref_no}`) Checklist

### 4.1 Dossier Header & Metadata
- [ ] Open `/officer/applications/{ref_no}`.
- [ ] Dossier queries `GET /api/v1/officer/applications/{ref_no}` with `{ role: 'officer' }`.
- [ ] Header renders Application Reference, Domain, Scheme Code, Status badge, Citizen ID, and IST Submission Timestamp.
- [ ] Channel and Transcript metadata box displays:
  - Submission Channel badge (`online`, `voice`, `csc`).
  - Conversation transcript snippet (with masked citizen PII).

### 4.2 Document-Verified Criteria
- [ ] Renders each automated eligibility check:
  - Criterion description (e.g., *Annual household income <= ₹2,50,000*).
  - Pass/Fail badge (`✓ Passed` or `✗ Failed`).
  - Source document metadata box:
    - Document Type (e.g., `income`, `aadhaar`).
    - OCR Confidence percentage with color coding (&ge; 80% green, &lt; 80% yellow).
    - Warnings highlighted in yellow warning badges (e.g., `low_resolution`, `glare_detected`).
    - Internal security flags highlighted in red danger badges (e.g., `tampering_detected`, `format_mismatch`).

### 4.3 Self-Declared Fields & Manual Scrutiny
- [ ] Self-declared citizen inputs (e.g. shop area in sqft, category, declaration answers) are explicitly separated from document-verified criteria.
- [ ] Marked with prominent scrutiny banner: `⚠️ Verify Manually (Officer Scrutiny Required)`.

### 4.4 Audit Trail
- [ ] Renders chronological event timeline:
  - Status transition (e.g., `SUBMITTED → OFFICER_REVIEW`).
  - Actor role (`system`, `citizen`, `officer: K. Raman`).
  - IST Timestamp.
  - Decision remarks or system notes.

### 4.5 Statutory Officer Actions (Modal Dialogs)
- [ ] **Approve Application**:
  - Clicking **✓ Approve Application** opens confirmation modal dialog with green confirm button.
  - Remarks are optional.
  - Submitting sends `POST /api/v1/officer/applications/{ref_no}/decision` with `{ decision: "approve", remarks, officer_id }`.
  - Shows success notification and refreshes dossier with updated `APPROVED` status.
- [ ] **Reject Application**:
  - Clicking **✗ Reject Application** opens confirmation modal dialog.
  - **Mandatory Remarks Validation**: Attempting to confirm without entering remarks highlights textarea and displays error: *"Remarks are mandatory when rejecting an application."*
  - Submitting sends `POST /api/v1/officer/applications/{ref_no}/decision` with `{ decision: "reject", remarks, officer_id }`.
- [ ] **Request Missing Documents**:
  - Clicking **📄 Request Documents** opens modal with canonical document checkboxes:
    - `Aadhaar Identity Card (aadhaar)`
    - `Income Certificate (income)`
    - `Caste / Community Certificate (caste)`
    - `Domicile / Residence Certificate (domicile)`
    - `Educational Marksheet / Transcript (marksheet)`
    - `Commercial / Shop Lease Agreement (shop_lease)`
  - Validation: Requires selecting at least one document checkbox.
  - Optional notification message textarea for explaining requirement to citizen.
  - Submitting sends `POST /api/v1/officer/applications/{ref_no}/request-documents` with `{ doc_types: [...], message, officer_id }`.
  - Updates application status to `MISSING_DOCS` and records action in audit trail.

### 4.6 Concurrency & Conflict Handling (HTTP 409)
- [ ] If another officer or background rule engine updates the application status while review is open:
  - Submitting any action catches HTTP 409 Conflict.
  - Displays amber alert banner `#conflictAlertBanner`: *"Application was changed by someone else. Reloading latest dossier..."*.
  - Automatically fetches and renders the latest dossier after 1.5 seconds, preventing stale state overwrites.

---

## 5. Document Vault Review Desk (`/officer/documents`) Checklist

### 5.1 Document Queue & Inspection
- [ ] Open `/officer/documents`.
- [ ] Queries `GET /api/v1/officer/documents?status=NEEDS_REVIEW`.
- [ ] Status dropdown supports filtering by `NEEDS_REVIEW (default)`, `PENDING`, `VERIFIED`, `REJECTED`, or `All Documents`.
- [ ] Each document card renders:
  - Document ID and Doc Type badge (`income`, `caste`, `aadhaar`, `marksheet`, etc.).
  - Associated Citizen ID.
  - OCR extraction confidence indicator.
  - Current verification status badge.
  - Extracted JSON data preview with PII masked (e.g. Aadhaar displayed as `XXXX-XXXX-1234`).
  - Active OCR warnings and security flags.

### 5.2 Document Scrutiny Actions
- [ ] **Approve Document**:
  - Opens modal; submitting calls `POST /api/v1/officer/documents/{id}/decision` with `{ decision: "approve", remarks, officer_id }`.
- [ ] **Reject Document**:
  - Opens modal; enforces mandatory remarks explaining reason (e.g. illegible scan, expired certificate).
  - Submitting calls `POST /api/v1/officer/documents/{id}/decision` with `{ decision: "reject", remarks, officer_id }`.
- [ ] Refreshes list upon completion.

---

## 6. Citizen Voice Calls & Transcripts (`/officer/calls`) Checklist

### 6.1 Call Session List
- [ ] Open `/officer/calls`.
- [ ] Queries `GET /api/v1/officer/calls?limit=15&offset=0`.
- [ ] Status filter (`ACTIVE`, `ENDED`, `All`) and Citizen ID search input filter the list.
- [ ] Each session card displays:
  - Session ID (UUID).
  - Citizen ID.
  - Channel badge (`voice`) and Language badge (`kn`, `hi`, `en`).
  - Start timestamp in IST.
  - Session status (`ACTIVE` / `ENDED`).
  - Total turn count badge.
  - Automated case summary preview.
  - Action button: **View Transcript & Summary &rarr;**.

### 6.2 Full Masked Transcript & AI Summary View
- [ ] Clicking **View Transcript & Summary &rarr;** loads detail view via `GET /api/v1/officer/calls/{call_id}`.
- [ ] Top session metadata card displays citizen ID, start/end times in IST, duration, channel, and latency statistics.
- [ ] **Automated Case Summary Card**:
  - Stated Citizen Intent (e.g., *Inquiring about Yuva Nidhi scheme eligibility*).
  - Executive case summary text.
  - Bulleted action items (e.g., *Requested citizen to upload graduation marksheet*).
- [ ] **Conversation Transcript Card**:
  - Chronological chat turns with distinct visual styling for Citizen (light blue, left) and AI Assistant (white/green border, right).
  - Timestamps for each turn.
  - Masked PII in citizen speech.
  - Application reference pill links if an application was submitted during the call.
- [ ] **Back to Voice Sessions** button returns seamlessly to the paginated list view.

---

## 7. Security & Compliance Checklist

- [x] **No Static Officer Key**: Neither `X-Officer-Key` nor `OFFICER_API_KEY` is present in any client code or template.
- [x] **Bearer Session Authentication**: All officer API requests use `X-Officer-Token` acquired during `/api/v1/officer/login`.
- [x] **Strict CSP**: Zero inline scripts or inline `on*` event handlers across all pages.
- [x] **XSS Prevention**: All dynamic values inserted strictly using `textContent` and safe DOM manipulation.
- [x] **Idempotency & Concurrency**: 409 conflict detection protects against simultaneous review race conditions.
