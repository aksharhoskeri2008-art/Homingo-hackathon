# GovAI API Contract Review & v2 Recommendations

This audit details discrepancies, inconsistencies, and design trade-offs identified across the existing `v1` routes during the API contract freeze and documentation process.

---

## 1. Route Audit and Resolutions

### 1.1 Plural vs Singular Route Paths
- **Observation**:
  - Welfare and scholarships use plural paths: `/welfare/check`, `/scholarships/check`.
  - Shops originally had `/shop/check` (singular), while the canonical standard across the API is plural (`/shops/check`, `/applications`, `/documents`).
- **Resolution**:
  - `POST /api/v1/shops/check` was introduced as the canonical endpoint.
  - `POST /api/v1/shop/check` was retained as a deprecated alias (`include_in_schema=False`) to avoid breaking existing clients and tests.
- **v2 Recommendation**:
  - Sunset `/shop/check`. Unify all resource evaluation endpoints under `/api/v2/schemes/{scheme_code}/check`.

---

### 1.2 Identifier Naming (`ref_no` vs `reference_number` vs `id`)
- **Observation**:
  - Applications use `ref_no` (e.g., `APP-20261126-RATION_BPL-1A2B`).
  - Healthcare appointments use `ref_no` (e.g., `HA-20261126-1-1A2B`).
  - Some database tables and audit logs historically used `reference_number` or generic integer `id`.
  - Call sessions use UUID string `id` (or `call_id` in path parameters).
- **Resolution**:
  - Kept as-is to avoid breaking contract expectations.
  - Standardized parameter documentation in OpenAPI so path variables are clearly named (`ref_no`, `call_id`, `citizen_id`, `doc_id`).
- **v2 Recommendation**:
  - Use `id` uniformly across all URL paths and response schemas (e.g. `GET /api/v2/applications/{id}` where `id` can accept the prefixed reference code).

---

### 1.3 Pagination Envelopes
- **Observation**:
  - Most paginated lists return `{ items: [...], total: int, limit: int, offset: int }` (`CitizenApplicationListPage`, `OfficerApplicationListPage`, `OfficerDocumentListPage`, `OfficerQueueResponse`, `AppointmentListPage`, `CallSessionListPage`).
  - `NotificationListPage` additionally returns `unread_count`.
  - Some routes (`/schemes`, `/healthcare/facilities`, `/healthcare/facilities/{id}/slots`) return unpaginated flat lists `[...]`.
- **Resolution**:
  - Retained flat lists where collection size is bounded (< 20 records) to preserve backwards compatibility.
  - Standardized all large collection responses to the paginated envelope model.
- **v2 Recommendation**:
  - Adopt a uniform pagination envelope for all collection endpoints:
    ```json
    {
      "data": [ ... ],
      "meta": {
        "page": 1,
        "limit": 20,
        "total_records": 100,
        "total_pages": 5
      },
      "links": {
        "self": "/api/v2/...",
        "next": "/api/v2/...",
        "prev": null
      }
    }
    ```

---

### 1.4 Creation Status Codes & Idempotent Responses
- **Observation**:
  - Newly created applications return HTTP `201 Created`.
  - When submitted with an existing `Idempotency-Key`, identical repeat requests return HTTP `200 OK` with the existing application.
  - Healthcare appointments also return `201 Created` on new booking and `200 OK` on repeated idempotent booking.
  - `POST /api/v1/auth/login` returns `200 OK` (token session creation).
- **Resolution**:
  - Documented explicitly in `docs/API_CONTRACT.md`. Both `200` and `201` are registered in the OpenAPI response models.
- **v2 Recommendation**:
  - Standardize headers on idempotent replays (e.g., include `Idempotent-Replay: true` header when returning HTTP 200).

---

### 1.5 Null vs Absent vs Empty Fields
- **Observation**:
  - In `RuleCheckResult`, `missing_docs`, `missing_inputs`, `passed_rules`, and `failed_rules` default to empty lists `[]`.
  - In `CallSessionDetail`, `summary` defaults to `null` while active, and string when finished.
  - `latency_stats` is `null` for legacy calls or calls without detailed timing logs.
- **Resolution**:
  - Clarified schema field descriptions and nullability in Pydantic models.
- **v2 Recommendation**:
  - Strict non-nullable defaults (empty arrays and dicts) across all response schemas, reserving `null` strictly for optional foreign associations.

---

### 1.6 Document Endpoints: `/documents` vs `/citizens/{id}/documents` vs `/officer/documents`
- **Observation**:
  - Citizen uploads go to `/api/v1/documents/verify`.
  - Citizen vault is fetched via `/api/v1/citizens/{citizen_id}/vault`.
  - Officer views citizen documents via `/api/v1/officer/citizens/{citizen_id}/documents`.
  - Officer queue of pending reviews is `/api/v1/officer/documents`.
- **Resolution**:
  - Maintained route structure while tagging them strictly by role/domain (`citizens`, `documents`, `officer`).
- **v2 Recommendation**:
  - Reorganize REST hierarchy:
    - `/api/v2/citizens/me/vault/documents` (citizen self-service)
    - `/api/v2/officer/documents` (officer queue)

---

### 1.7 Error Envelope Unification
- **Observation**:
  - Legacy code returned `{"detail": "..."}` or `{"detail": {"field": "...", "message": "..."}}`.
  - Frontend required structured machine-readable error codes and request tracing IDs.
- **Resolution**:
  - Additively preserved legacy `detail` field while appending `error: {code, message, request_id, details}` to all error responses.
  - Handled in FastAPI exception handlers without breaking single existing test assertion.
- **v2 Recommendation**:
  - Deprecate `detail` in v2 and standardize strictly on the `error` envelope.

---

## 2. Summary Table of Audit Actions

| Issue | Existing Route(s) | Status | Action Taken |
| :--- | :--- | :--- | :--- |
| Singular `/shop/check` | `/shop/check`, `/shops/check` | Fixed Additively | Added `/shops/check`, kept `/shop/check` deprecated |
| Plain dict call endpoints | `/api/v1/calls`, `/api/v1/calls/{id}` | Fixed Additively | Added `CallSessionListPage`, `CallSessionDetail` models |
| Plain dict officer calls | `/api/v1/officer/calls` | Fixed Additively | Added `CallSessionListPage`, `CallSessionDetail` models |
| Mid-call upload plain dict | `/sessions/{id}/documents` | Fixed Additively | Added `MidCallDocUploadResponse` schema |
| Schemes plain dict | `/schemes` | Fixed Additively | Added `SchemeDefinitionOut` schema |
| Demo reset plain dict | `/demo/reset` | Fixed Additively | Added `DemoResetResponse` schema |
| Disparate Error Formats | All 4xx/5xx responses | Fixed Additively | Unified error envelope while preserving legacy `detail` |
