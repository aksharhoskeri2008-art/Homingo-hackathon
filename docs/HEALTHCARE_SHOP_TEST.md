# JANASEVA AI - Healthcare & Shop Registration UI Test Guide

This document describes the automated tests and manual verification checklist for the **/healthcare** (Primary Health Centers, Facility Search & Appointments) and **/shop** (Commercial Trade Licensing & Form A Registration) citizen portal pages in JANASEVA AI.

---

## 1. Automated Test Execution

### 1.1 Python Route & Template Tests
```bash
python -m pytest tests/test_healthcare_shop_pages.py -v
```
**Scope verified:**
- HTML routes `/healthcare` and `/shop` render status 200 with complete markup.
- `data-page="healthcare"` and `data-page="shop"` attributes are set.
- Dedicated page modules `/assets/js/pages/healthcare.js` and `/assets/js/pages/shop.js` are referenced via `<script type="module">`.
- Specialty dropdown options (`general_medicine`, `pediatrics`, `gynecology`, `dental`, `eye`) and 6-digit pincode inputs are present.
- Facilities view, My Appointments tab, and booking modal overlay exist.
- Statutory officer review warning notice is prominently present in `/shop`.
- Content Security Policy: Zero inline `<script>` tags and zero inline `on*` event handlers.

---

## 2. Healthcare Workflow & Test Checklist (`/healthcare`)

### 2.1 Pincode Prefilling & Facility Search
- [ ] If logged in as an authenticated citizen, opening `/healthcare` queries `GET /api/v1/citizens/{id}/vault` and automatically prefills the postal pincode input with the citizen's registered pincode (e.g. `560001` or `560002`).
- [ ] If guest/unauthenticated, the pincode field defaults empty and accepts any valid 6-digit postal code.
- [ ] Changing medical specialty (`General Medicine`, `Pediatrics`, `Gynecology`, `Dental Care`, `Eye Care`) or pincode and clicking **Search Facilities** calls:
  ```http
  GET /api/v1/healthcare/facilities?specialty=general_medicine&pincode=560001&limit=10
  ```
- [ ] Each facility card renders:
  - Facility name and classification tag (`HOSPITAL`, `CLINIC`, `CHC`, `PHC`).
  - Full address and postal pincode.
  - Calculated proximity distance in km (`fac.distance_km`).
  - Specialty tags.
  - Next available consultation slots with times formatted in `Asia/Kolkata` (e.g., `📅 27 Nov, 10:00 AM • 2 open`).

### 2.2 Appointment Booking & Concurrency Handling
- [ ] Clicking any available slot button opens the **Confirm Healthcare Appointment** modal dialog.
- [ ] Modal displays facility name, specialty, and scheduled slot time in IST.
- [ ] Clicking **Confirm Appointment**:
  - Automatically records healthcare data-sharing consent if not previously granted (`POST /api/v1/citizens/{id}/consent` with `purpose: "healthcare"`).
  - Generates a unique 64-character UUID idempotency key.
  - Sends booking request:
    ```http
    POST /api/v1/healthcare/appointments
    Idempotency-Key: <unique-uuid>
    Content-Type: application/json

    {
      "citizen_id": 1,
      "slot_id": 101,
      "specialty": "general_medicine"
    }
    ```
- [ ] **Success (`201 Created` / `200 OK`)**:
  - Displays green success alert banner: *"Appointment booked successfully! Reference: APT-20261127-XXXX"*.
  - Closes booking modal and navigates to the **My Appointments** tab.
- [ ] **Slot Full (`409 Conflict` with `code: "SLOT_FULL"`)**:
  - Catches `409` conflict error and parses `details.alternatives`.
  - Displays amber warning box inside modal: *"The requested appointment slot is full. Please choose an alternative below:"*.
  - Renders clickable buttons for up to 3 nearby alternative slots (e.g. `👉 Book Alternative: Bowring Medical Centre • 27 Nov 11:30 AM`).
  - Clicking an alternative slot immediately opens the booking confirmation for that slot.
- [ ] **Duplicate Appointment (`409 Conflict` with `code: "DUPLICATE_APPOINTMENT"`)**:
  - Catches `409` duplicate booking error.
  - Displays amber warning box: *"You already have a booked appointment for this specialty on this date. Existing Reference: APT-20261127-XXXX"*.
  - Provides a **View My Appointments** button that switches directly to the appointments tab.

### 2.3 "My Appointments" Tab & 2-Hour Cancellation Rule
- [ ] Clicking the **My Appointments** tab loads `GET /api/v1/healthcare/appointments?limit=20`.
- [ ] Displays count badge next to tab button.
- [ ] Renders appointment cards with reference number, facility name, specialty, slot time in IST, and status badge (`BOOKED` or `CANCELLED`).
- [ ] If status is `BOOKED`, a **Cancel Appointment** button is displayed.
- [ ] Clicking **Cancel Appointment**:
  - Confirms action with citizen.
  - Sends cancellation request:
    ```http
    POST /api/v1/healthcare/appointments/{ref_no}/cancel
    ```
  - **Success (`200 OK`)**:
    - Status badge updates immediately to `CANCELLED`.
    - Cancel button is removed.
    - Info banner displays: *"Appointment {ref_no} cancelled successfully."*.
  - **2-Hour Cancellation Rule Violation (`409 Conflict`)**:
    - If cancellation is attempted within 2 hours of the scheduled slot time, the backend returns HTTP 409.
    - The UI catches the 409 status and displays the exact localized 2-hour rule notice:
      *"Appointments can only be cancelled at least 2 hours before the scheduled slot time."*

---

## 3. Shop & Commercial Establishments Workflow (`/shop`)

### 3.1 Statutory Officer Review Notice
- [ ] Prominent amber disclaimer banner is displayed at the top:
  > **Mandatory Statutory Verification Notice:**
  > *Notice: Self-declared fields (employee headcount and commercial zoning) will be independently audited and verified on-site by a municipal labour officer. Submitting false declarations may lead to licence revocation.*

### 3.2 Scheme Selection & Vault Document Verification
- [ ] Commercial schemes (`MSME_RETAIL_SHOP` and `FOOD_STALL_PERMIT`) are retrieved dynamically from `GET /api/v1/schemes`.
- [ ] Each scheme card displays localized title and description.
- [ ] Selecting a scheme automatically cross-references required documents (`aadhaar`, `shop_lease`) with the citizen's vault (`GET /api/v1/citizens/{id}/vault`):
  - Verified documents render a green badge: `✓ AADHAAR (Verified in Vault)`.
  - Missing documents render an amber warning badge: `⚠️ SHOP LEASE (Missing / Required)` with an **Upload Now** shortcut button linking to `/documents`.

### 3.3 Dynamic User Inputs Form
- [ ] Form fields are generated dynamically from `scheme.user_inputs`:
  - `shop_name`: string input (min 2, max 80 characters).
  - `employee_count`: integer number input with badge *"Self-declared • Officer will verify"*.
  - `commercial_zone`: checkbox with badge *"Self-declared • Officer will verify"*.

### 3.4 Eligibility Check & Officer Review Flow
- [ ] Clicking **Check Trade Licence Eligibility**:
  - Ensures consent for purpose `"shop"` (`POST /api/v1/citizens/{id}/consent`).
  - Calls `POST /api/v1/shops/check` with citizen ID, scheme code, and self-declared fields.
- [ ] **If `MISSING_DOCS`**:
  - Renders missing documents notice with direct link to `/documents`.
  - Disables/hides application submission button.
- [ ] **If `NEEDS_INPUT`**:
  - Prompts citizen to provide complete commercial information.
- [ ] **If `OFFICER_REVIEW`**:
  - Prominently states:
    > **Eligible for Officer Review & Statutory Inspection**
    > *Your property documents satisfy area criteria. Since employee headcount and commercial zoning are self-declared, your application will undergo mandatory field verification by a municipal labour officer with these fields before licence issuance.*
  - Displays evaluation criteria breakdown (carpet area `area_sqft` passed from lease; employee headcount passed; commercial zone passed).
  - Displays the **Submit Shop Registration →** button.

### 3.5 Application Submission
- [ ] Clicking **Submit Shop Registration**:
  - Sends `POST /api/v1/applications` with `Idempotency-Key` and user input form data.
  - On `201 Created`:
    - Renders confirmation card with reference number (e.g. `APP-20261128-MSME-XXXX`).
    - Displays status badge (`OFFICER_REVIEW`).
    - Provides a direct link to track progress (`/applications/{ref_no}`).
  - On `409 Conflict`:
    - Displays existing application notice with a button to view `/applications/{ref_no}`.

---

## 4. Multilingual Verification (EN, HI, KN)

- [ ] Click **EN**, **ಕನ್ನಡ**, or **हिन्दी** in the top announcement bar.
- [ ] Verify Healthcare headings, search buttons, specialty dropdown options, 2-hour rule notice, slot full notice, and cancellation buttons switch cleanly.
- [ ] Verify Shop headings, statutory officer review notice, field labels, eligibility check buttons, and submission CTAs switch cleanly to the active language.
