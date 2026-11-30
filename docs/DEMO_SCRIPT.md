# JANASEVA AI - Five-Scene Demonstration Script

> **"Verify Once, Speak to Apply"**  
> Unified citizen welfare, social security, healthcare, and municipal trade licensing platform for Karnataka.

---

## Overview & Demo Setup

Start the unified server with a single command:
```bash
python -m uvicorn app.main:app --port 8000
```
Open **`http://localhost:8000/`** in any modern web browser.

### Key Personas

| Persona | Phone / Username | Credentials | Role & Scenario |
| :--- | :--- | :--- | :--- |
| **Aarav Gowda** | `9876543210` | OTP `123456` | Low-income citizen (Aadhaar, Income ₹1.2L, Domicile). Instant auto-approval flow for welfare schemes. |
| **Sunita Sharma** | `9876543211` | OTP `123456` | Meritorious student (Aadhaar, Marksheet 88.5%). Missing income certificate; guided upload flow. |
| **Rajesh Kumar** | `9876543214` | OTP `123456` | Senior citizen (Aadhaar, Income ₹2.5L > ₹1.5L BPL limit). Routes to manual departmental officer review. |
| **Kavitha Murugan** | `9876543212` | OTP `123456` | Small business owner (Aadhaar, Commercial Lease). Shops Act registration with self-declared assertions. |
| **David Fernandes** | `9876543213` | OTP `123456` | Citizen booking a consultation at a nearby primary health center in Bangalore. |
| **Priya Reddy** | `9876543215` | OTP `123456` | College student (Telugu preferred, Marksheet 92%, Income ₹80k). Auto-approved post-matric scholarship & Telugu voice flow. |
| **Mohammed Irfan** | `9876543216` | OTP `123456` | Senior citizen (Age 66, Kannada, Income ₹90k, 25yr resident). Auto-approved for Senior Pension & BPL Ration. |
| **Anita Desai** | `9876543217` | OTP `123456` | Brand new citizen (Hindi preferred, 0 verified documents). Clean onboarding walkthrough & live document upload. |
| **Suresh Babu** | `9876543218` | OTP `123456` | Borderline applicant (Kannada, Income ₹1,50,001 - exactly ₹1 above ceiling). Triggers explainable officer review. |
| **Fatima Begum** | `9876543219` | OTP `123456` | Document name mismatch applicant. Income certificate sent to officer review desk; auto-approves once vetted. |
| **Officer K. Raman** | `Officer K. Raman` | `dev-officer-password` | Departmental verification desk officer performing statutory scrutiny and approvals. |

---

## Scene 1: Onboarding & Document Vault (`/documents`)

### Objective
Demonstrate **CitizenVault** where credentials are verified once and reused across all welfare schemes, eliminating repeated paperwork.

### Walkthrough Steps
1. Navigate to `http://localhost:8000/login` (or click **Sign In** in the navbar).
2. Enter Aarav Gowda's mobile number: `9876543210` (or for a completely empty vault onboarding experience, select **Anita Desai** `9876543217`) and click **Send OTP** (or click the one-click demo pill).
3. Enter OTP `123456` and click **Verify & Sign In**.
4. You are routed to the **Dashboard** (`/dashboard`). Observe the verified identity badge and profile summary (for Anita, vault shows 0 documents and scheme checks return `MISSING_DOCS`).
5. Click **Document Vault** (`/documents`):
   - For Aarav, notice the three verified credentials:
     - **Aadhaar Card**: Masked display (`XXXX-XXXX-4321`), gender, DOB, 99% OCR confidence.
     - **Income Certificate**: `₹1,20,000 / year`, valid through 2027, issued by Tahsildar Bengaluru North.
     - **Domicile Certificate**: 18 years residency in Karnataka.
6. **Upload Demo**: Drag and drop or upload a new certificate (e.g. `caste.png` or `income.png`).
   - The UI validates 5 MB size limit and accepted MIME types (`image/png`, `image/jpeg`, `application/pdf`).
   - In demo mode, mock OCR extracts canonical fields instantly and updates the vault.

---

## Scene 2: Apply & Track Application (`/schemes` & `/applications`)

### Objective
Demonstrate deterministic eligibility evaluation, idempotent application submission, and real-time lifecycle tracking.

### Walkthrough Steps
1. In the navigation bar, click **Welfare Schemes** (`/schemes`).
2. Filter by domain tabs: **All**, **Welfare**, **Scholarships**, **Commercial & Trade**.
3. Select **RATION_BPL** (Karnataka Antyodaya / BPL Food Security Scheme) or **HOUSING_SUBSIDY** (or select **POST_MATRIC_MERIT** under **Priya Reddy** `9876543215` / **PENSION_SENIOR** under **Mohammed Irfan** `9876543216`).
4. Click **Check My Eligibility**:
   - The system checks required documents in the citizen's vault.
   - Shows rule breakdown:
     - `Income <= ₹1,50,000` &rarr; **Passed** (Vault: ₹1,20,000)
     - `Karnataka Resident >= 5 years` &rarr; **Passed** (Vault: 18 years)
   - Status tag displays: **`AUTO_APPROVED`**.
5. Click **Apply Now** &rarr; routes to review step (`/apply/HOUSING_SUBSIDY`).
6. Confirm the self-declared assertions and click **Submit Application**:
   - The UI generates a unique 64-character UUID `Idempotency-Key`.
   - Returns application reference (e.g. `APP-20261129-XXXXXX`).
7. Open **Track Applications** (`/applications`):
   - View the created dossier in the list.
   - Click to open application detail (`/applications/{ref_no}`):
     - Displays full audit timeline, source document links, and approval certificate notice.
8. Click the bell icon in the top navigation bar &rarr; view **Notifications** (`/notifications`) confirming the submission.

---

## Scene 3: Voice Assistance with Barge-In (`/api/v1/voice/ws`)

### Objective
Demonstrate low-latency, bilingual voice conversation with Gemini function-calling, server-side VAD, and instant barge-in playback cancellation.

### Walkthrough Steps
1. Click the floating microphone / assistant icon in the bottom-right corner of any citizen page to open the **AI Assistant Drawer**.
2. **Chat Mode**:
   - Type in English, Hindi, Kannada, or Telugu (e.g. login as **Priya Reddy** `9876543215` for Telugu): *"Apply for post matric scholarship"* or *"స్కాలర్‌షిప్ కోసం దరఖాస్తు చేయండి"*.
   - The assistant asks for confirmation: *"Are you sure you want to apply for Post-Matric Merit Scholarship?"*
   - Click the **Yes** button or type *"yes"*.
   - An application card is generated with direct link to the new application dossier.
3. **Voice Mode (WebSocket)**:
   - Click the **Voice Mode** button. The browser connects via `ws://localhost:8000/api/v1/voice/ws`.
   - The client authenticates via WebSocket JSON handshake using `X-Citizen-Token`.
   - Speak into the microphone. Voice audio is streamed as 16 kHz 16-bit mono PCM in 20 ms chunks (640 bytes).
   - Watch the animated microphone ring pulse as server-side VAD detects speech.
   - Assistant streams synthetic speech audio back in real-time.
4. **Barge-In Demonstration**:
   - While the assistant is speaking its audio response, begin speaking into the microphone or click the **Barge-in / Interrupt** button.
   - The server immediately transmits an `interrupted` frame.
   - The client immediately clears its audio playback queue and silences the speaker, smoothly pivoting to listen to the citizen's new instruction.

---

## Scene 4: Healthcare Proximity Search & Booking (`/healthcare`)

### Objective
Demonstrate primary healthcare center discovery, slot booking in `Asia/Kolkata` timezone, and atomic concurrency handling.

### Walkthrough Steps
1. Switch to citizen **David Fernandes** (`9876543213`):
   - Click **Logout** &rarr; login with phone `9876543213`, OTP `123456`.
2. Click **Healthcare** (`/healthcare`) in the navigation bar.
   - The postal pincode field is prefilled from David's registered address (`560001`).
3. Select specialty: **General Medicine** or **Pediatrics (Child Health)** and click **Search Facilities**:
   - Displays nearby Primary Health Centers (PHCs) and Community Health Centers (CHCs) ordered by proximity distance.
   - Available consultation slots are displayed in Indian Standard Time (e.g. `📅 Monday 30 November, 10:00 AM • 2 open`).
4. Click an available slot &rarr; opens **Confirm Healthcare Appointment** modal:
   - Explains that consultation and basic diagnostics are subsidized under `AYUSHMAN_LITE`.
   - Click **Confirm Booking**.
5. The UI automatically switches to the **My Appointments** tab:
   - Displays booked appointment reference (e.g. `APT-20261129-XXXX`).
   - Facility address, specialist name, and scheduled time in IST.
6. **2-Hour Cancellation Rule**:
   - Click **Cancel Appointment**.
   - If scheduled more than 2 hours away, appointment cancels smoothly and capacity restores to the pool.
   - If within 2 hours, rejects with explanatory message: *"Appointments can only be cancelled at least 2 hours before scheduled time."*

---

## Scene 5: Departmental Officer Review & Governance (`/officer`)

### Objective
Demonstrate administrative scrutiny, source-document OCR inspection, mandatory rejection remarks, and concurrency conflict (409) handling.

### Walkthrough Steps
1. Navigate to `/officer/login` (or click **Officer Desk &rarr;** from top navigation).
2. Enter officer credentials:
   - Name: `Officer K. Raman`
   - Password: `dev-officer-password` (or click the *Fast Officer Sign In* button in demo mode).
3. **Officer Dashboard** (`/officer`):
   - Real-time KPI cards: Total Applications, Pending Officer Scrutiny, Missing Documents, Decided Applications.
   - Live SLA throughput: Auto-approval processing time (average 3.2s) vs Manual scrutiny SLA (average 2m 15s).
   - Priority review queue preview.
4. Click **Review Queue** (`/officer/queue`):
   - Filter by status (`OFFICER_REVIEW`), domain (`welfare`), or sort by oldest first.
   - Select Rajesh Kumar's application (`APP-DEMO-REVIEW-02`) or Suresh Babu's borderline application (`9876543218`, income ₹1,50,001) &rarr; click **Review Dossier &rarr;**.
5. **Dossier Scrutiny (`/officer/applications/{ref_no}`)**:
   - **Document Criteria**: Inspect income certificate flag (`₹2,50,000` or `₹1,50,001` exceeding BPL limit by ₹1, flagged for officer discretion).
   - **Source Document Inspection**: Inspect OCR confidence score (95%), warnings, and anti-tamper hashes.
   - **Self-Declared Claims**: Separated with `⚠️ Verify Manually (Officer Scrutiny Required)`.
   - **Channel Metadata**: Displays submission channel (`online` or `voice`) with conversation transcript snippet.
6. **Statutory Actions**:
   - Click **Approve Application**: Opens confirmation dialog with green confirm button. Submitting grants final approval.
   - Click **Reject Application**: Notice that the confirmation button is disabled until mandatory justification remarks are entered.
   - Click **Request Documents**: Checkboxes allow requesting missing documents (e.g. `income`, `caste`) with custom notification message to the citizen.
7. **Document Review Desk (`/officer/documents`)**:
   - Inspect pending certificates with OCR preview and Approve/Reject controls (e.g. review **Fatima Begum** `9876543219` income certificate where name similarity scored below 0.85 threshold; once approved by officer, her scheme re-evaluates to `AUTO_APPROVED`).
8. **Voice Calls & Transcripts Desk (`/officer/calls`)**:
   - Review call sessions, citizen speech bubbles, and automated LLM case summaries with structured action items.
