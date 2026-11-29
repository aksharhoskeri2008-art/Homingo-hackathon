# JANASEVA AI - Web UI & Status Mapping Test Guide

This document describes the automated test suites and manual verification procedures for the JANASEVA AI web frontend, covering status badge mappings, localized translations (EN, HI, KN), date/currency formatting, error handling, and security constraints.

---

## 1. Automated Test Execution

### 1.1 JavaScript Status Mapping Unit Tests (Node.js)
The frontend status mapping and formatting functions are verified via a native ESM unit test suite running on Node.js:

```bash
node tests/test_status_format.mjs
```

**Scope verified:**
- All 19 backend statuses in `STATUS_MAP` (`format.js`).
- `getStatusConfig()` and `renderStatusBadge()` for every status.
- Multilingual translations across English (`en`), Hindi (`hi`), and Kannada (`kn`).
- Case-insensitivity and fallback for unknown/custom statuses.
- Asia/Kolkata timezone formatting (`formatDateIST`, `formatDateTimeIST`).
- Indian Rupee currency formatting (`formatCurrencyINR`).

### 1.2 Python Web UI & Citizen Routes Integration Tests (pytest)
Every HTML route, Jinja layout, module script tag reference, and CSP header is tested via pytest:

```bash
python -m pytest tests/test_citizen_pages.py tests/test_web_ui.py -v
```

---

## 2. Comprehensive Status Mapping Matrix

The table below outlines how every backend status maps to CSS classes, badge variants, icons, and multilingual labels in the UI:

| Domain | Backend Status | CSS Class | Badge Variant | Icon | English Label | Hindi Label | Kannada Label |
|---|---|---|---|---|---|---|---|
| **Application** | `AUTO_APPROVED` | `status-auto-approved` | `success` | ⚡ | Auto Approved | स्वचालित स्वीकृत | ಸ್ವಯಂ ಅನುಮೋದಿತ |
| **Application** | `APPROVED` | `status-approved` | `success` | ✓ | Approved | स्वीकृत | ಅನುಮೋದಿತ |
| **Application** | `OFFICER_REVIEW` | `status-review` | `warning` | ⏳ | Officer Review | अधिकारी समीक्षा | ಅಧಿಕಾರಿ ಪರಿಶೀಲನೆ |
| **Application** | `MISSING_DOCS` | `status-missing` | `danger` | ⚠️ | Missing Documents | दस्तावेज़ अनुपलब्ध | ದಾಖಲೆಗಳು ಬಾಕಿ |
| **Application** | `REJECTED` | `status-rejected` | `danger` | ✕ | Rejected | अस्वीकृत | ತಿರಸ್ಕೃತ |
| **Application** | `SUBMITTED` | `status-submitted` | `info` | 📄 | Submitted | प्रस्तुत | ಸಲ್ಲಿಸಲಾಗಿದೆ |
| **Application** | `DRAFT` | `status-draft` | `secondary` | ✏️ | Draft | ड्राफ्ट | ಕರಡು |
| **Document** | `VERIFIED` | `status-verified` | `success` | ✓ | Verified | सत्यापित | ಪರಿಶೀಲಿಸಲಾಗಿದೆ |
| **Document** | `NEEDS_REVIEW` | `status-needs-review` | `warning` | 🔍 | Needs Review | समीक्षा आवश्यक | ಪರಿಶೀಲನೆ ಅಗತ್ಯವಿದೆ |
| **Document** | `PENDING` | `status-pending` | `info` | ⏳ | Pending Verification | प्रक्रियाधीन | ಪ್ರಗತಿಯಲ್ಲಿದೆ |
| **Document** | `SUPERSEDED` | `status-superseded` | `secondary` | 🔄 | Superseded | प्रतिस्थापित | ಬದಲಾಯಿಸಲಾಗಿದೆ |
| **Appointment** | `BOOKED` | `status-booked` | `success` | 📅 | Booked | बुक किया गया | ಬುಕ್ ಮಾಡಲಾಗಿದೆ |
| **Appointment** | `CANCELLED` | `status-cancelled` | `danger` | 🚫 | Cancelled | रद्द किया गया | ರದ್ದುಗೊಳಿಸಲಾಗಿದೆ |
| **Call / Task** | `COMPLETED` | `status-completed` | `success` | ✓ | Completed | पूर्ण हुआ | ಪೂರ್ಣಗೊಂಡಿದೆ |
| **Call / Task** | `FAILED` | `status-failed` | `danger` | ⚠️ | Failed | विफल | ವಿಫಲವಾಗಿದೆ |
| **Call / Task** | `ACTIVE` | `status-active` | `info` | 🟢 | Active | सक्रिय | ಸಕ್ರಿಯ |
| **Call / Task** | `ENDED` | `status-ended` | `secondary` | ⏹️ | Ended | समाप्त | ಮುಕ್ತಾಯಗೊಂಡಿದೆ |
| **Call / Task** | `DONE` | `status-done` | `success` | ✓ | Done | सम्पन्न | ಪೂರ್ಣಗೊಂಡಿದೆ |
| **Call / Task** | `DELIVERED` | `status-delivered` | `success` | ✓ | Delivered | वितरित | ತಲುಪಿಸಲಾಗಿದೆ |

---

## 3. Manual Verification Checklist

If running manual user-acceptance tests in a browser:

### 3.1 Authentication & Session
- [ ] Navigating to `/dashboard`, `/documents`, `/applications` without a valid citizen session redirects to `/login`.
- [ ] Logging in via OTP stores session `{ role: 'citizen', citizen_id, token, name, exp }` in `sessionStorage` under `govai.session`.
- [ ] Logout clears `sessionStorage` and redirects to `/login`.
- [ ] Access token is sent as `X-Citizen-Token` header for citizen requests and never logged to console.

### 3.2 Schemes & Eligibility (`/schemes`, `/schemes/{code}`)
- [ ] Schemes list displays all available schemes loaded dynamically from `GET /api/v1/schemes`.
- [ ] Domain filter tabs (Welfare, Scholarships, MSME & Commercial, All) filter cards properly.
- [ ] Required documents show green badge if already `VERIFIED` in the citizen's vault, amber/warning badge otherwise.
- [ ] "Check my eligibility" modal informs the citizen of data usage, records consent via `POST /api/v1/citizens/{id}/consent` if needed, and shows criteria pass/fail breakdown.
- [ ] Dynamic user inputs form is rendered according to scheme's `user_inputs` schema.

### 3.3 Document Vault (`/documents`)
- [ ] All 6 canonical document types are listed (`aadhaar`, `income`, `caste`, `domicile`, `marksheet`, `shop_lease`).
- [ ] Aadhaar numbers are masked (`XXXX-XXXX-1234`).
- [ ] Statuses (`VERIFIED`, `NEEDS_REVIEW`, `PENDING`) show corresponding badge and explanation.
- [ ] Client checks file type (`image/jpeg`, `image/png`, `application/pdf`) and enforces `< 5MB` before sending.
- [ ] Uploading a document sends `POST /api/v1/documents/verify` and updates the vault card.

### 3.4 Applications & Real-Time Tracking (`/applications`, `/applications/{ref_no}`)
- [ ] Paginated listing (`limit=10`) with Next/Prev controls.
- [ ] Detail page renders reference number, scheme name, submission date, and audit trail timeline.
- [ ] Plain-language status explanations update dynamically according to active language (EN, HI, KN).
- [ ] Status polling runs automatically every 15 seconds.
- [ ] When status is `MISSING_DOCS`, an upload action panel is shown; uploading verifies the file and notifies the system via `POST /api/v1/applications/{ref}/documents-added`.

### 3.5 Citizen Dashboard (`/dashboard`)
- [ ] Metrics show real numbers from API (available schemes count, verified documents count, total applications, unread notifications) with no placeholder numbers.
- [ ] If any application has `MISSING_DOCS`, an urgent Action Required banner appears with a direct link.
- [ ] Recent applications list renders the top 5 applications with status badges and track links.

### 3.6 Notifications & Navigation Bell (`/notifications`)
- [ ] Layout bell badge polls unread notifications every 15 seconds and shows unread badge count.
- [ ] `/notifications` lists recent notifications; unread items have a "Mark as read" button.
- [ ] Clicking "Mark as read" calls `POST /api/v1/citizens/{id}/notifications/{id}/read` and updates layout bell badge immediately.

### 3.7 Security & Content Security Policy (CSP)
- [ ] CSP header `script-src 'self'` prevents inline scripts (`<script>...<script>` without `src` will be blocked).
- [ ] No `on*` inline event handlers (e.g., `onclick`, `onload`) exist anywhere in Jinja2 templates.
- [ ] API responses containing citizen names or freeform text are inserted using `textContent` or `createElement` to prevent XSS.
- [ ] Outages and server errors render friendly retry panels, never raw unescaped JSON.
