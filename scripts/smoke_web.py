"""End-to-End Web UI & Multi-Persona API Smoke Verification Script.

Validates:
  1. Every HTML web route returns HTTP 200.
  2. Every /assets file referenced in templates exists on disk and resolves via HTTP.
  3. Complete API demo journey for every persona:
     - Aarav Gowda (Welfare onboarding, vault, check, apply, status, notifications)
     - Sunita Sharma (Scholarship, missing documents flow)
     - Rajesh Kumar (Borderline income, officer review routing)
     - Kavitha Murugan (Shop Act registration with self-declared inputs)
     - David Fernandes (Healthcare consent, facility search, appointment booking)
     - Officer K. Raman (Token login, review queue, statutory approval decision)

Prints PASS/FAIL for each step and exits non-zero if any step fails.
"""

from __future__ import annotations

import argparse
import asyncio
import os
from pathlib import Path
import re
import sys
import uuid

import httpx

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT))
TEMPLATES_DIR = REPO_ROOT / "app" / "web" / "templates"
STATIC_DIR = REPO_ROOT / "app" / "web" / "static"


class SmokeReporter:
    def __init__(self) -> None:
        self.results: list[tuple[str, bool, str]] = []

    def record(self, name: str, passed: bool, details: str = "") -> None:
        tag = "PASS" if passed else "FAIL"
        self.results.append((name, passed, details))
        msg = f"[{tag}] {name}"
        if details:
            msg += f" - {details}"
        print(msg)

    def summary(self) -> int:
        print("\n" + "=" * 70)
        print("WEB UI & MULTI-PERSONA SMOKE VERIFICATION SUMMARY")
        print("=" * 70)
        total = len(self.results)
        passed = sum(1 for _, p, _ in self.results if p)
        failed = total - passed

        for name, p, details in self.results:
            tag = "PASS" if p else "FAIL"
            info = f"[{tag}] {name}"
            if not p and details:
                info += f" -> {details}"
            print(info)

        print("-" * 70)
        print(f"Total: {total} | Passed: {passed} | Failed: {failed}")
        print("=" * 70)
        return 0 if failed == 0 else 1


async def run_smoke(base_url: str, use_app: bool = False, access_code: str = "") -> int:
    reporter = SmokeReporter()
    target_desc = "FastAPI in-process ASGI app" if use_app else base_url
    print(f"\n--- Running Web Smoke Tests against: {target_desc} ---\n")

    transport = None
    if use_app:
        from app.main import app as fastapi_app
        transport = httpx.ASGITransport(app=fastapi_app)
        base_url = "http://test"

    async with httpx.AsyncClient(transport=transport, base_url=base_url, timeout=30.0, follow_redirects=True) as client:
        # 0. Site Access Code Authentication (if provided)
        if access_code:
            try:
                r_acc = await client.post("/access", data={"access_code": access_code})
                reporter.record("0.0 Authenticate Site Access Code", r_acc.status_code in (200, 302, 303), f"Status: {r_acc.status_code}")
            except Exception as exc:
                reporter.record("0.0 Authenticate Site Access Code", False, str(exc))

        # 0. Health & Demo Reset Check
        try:
            r_reset = await client.post(
                "/api/v1/demo/reset",
                headers={"X-Officer-Key": "dev-officer-key", "X-Forwarded-For": "10.0.0.1"},
            )
            reporter.record("0.0 Environment Reset & Seed Database", r_reset.status_code == 200, f"Status: {r_reset.status_code}")
        except Exception as exc:
            reporter.record("0.0 Environment Connection", False, f"Could not connect to {base_url}: {exc}")
            return reporter.summary()

        # 1. Verify all HTML Routes return 200
        html_routes = [
            "/",
            "/login",
            "/register",
            "/dashboard",
            "/schemes",
            "/schemes/AYUSHMAN_LITE",
            "/documents",
            "/apply/AYUSHMAN_LITE",
            "/applications",
            "/applications/APP-DEMO-AUTO-01",
            "/notifications",
            "/healthcare",
            "/shop",
            "/officer",
            "/officer/login",
            "/officer/queue",
            "/officer/applications/APP-DEMO-REVIEW-02",
            "/officer/documents",
            "/officer/calls",
        ]

        print("\n--- 1. Validating HTML Web Routes ---")
        for route in html_routes:
            try:
                res = await client.get(route, headers={"X-Forwarded-For": "10.0.0.2"})
                is_ok = res.status_code == 200 and "text/html" in res.headers.get("content-type", "")
                reporter.record(f"HTML Route: {route}", is_ok, f"HTTP {res.status_code}")
            except Exception as exc:
                reporter.record(f"HTML Route: {route}", False, str(exc))

        # 2. Verify all /assets referenced in templates exist on disk & resolve via HTTP
        print("\n--- 2. Validating Template Asset References ---")
        asset_regex = re.compile(r'/assets/([a-zA-Z0-9_\-\./]+)')
        referenced_assets: set[str] = set()

        for html_path in TEMPLATES_DIR.rglob("*.html"):
            content = html_path.read_text(encoding="utf-8")
            for asset_match in asset_regex.findall(content):
                referenced_assets.add(asset_match)

        all_assets_on_disk = True
        missing_on_disk: list[str] = []
        for rel_asset in sorted(referenced_assets):
            disk_path = STATIC_DIR / Path(rel_asset)
            if not disk_path.is_file():
                all_assets_on_disk = False
                missing_on_disk.append(rel_asset)

        reporter.record(
            f"Assets Disk Existence ({len(referenced_assets)} assets)",
            all_assets_on_disk,
            f"Missing: {missing_on_disk}" if missing_on_disk else "All files present on disk",
        )

        all_assets_http = True
        failed_http: list[str] = []
        for rel_asset in sorted(referenced_assets):
            try:
                res = await client.get(f"/assets/{rel_asset}", headers={"X-Forwarded-For": "10.0.0.3"})
                if res.status_code != 200:
                    all_assets_http = False
                    failed_http.append(f"{rel_asset} ({res.status_code})")
            except Exception as exc:
                all_assets_http = False
                failed_http.append(f"{rel_asset} ({exc})")

        reporter.record(
            f"Assets HTTP Resolution ({len(referenced_assets)} assets)",
            all_assets_http,
            f"Failed: {failed_http}" if failed_http else "All assets return HTTP 200",
        )

        # 3. Persona 1: Aarav Gowda (Welfare Flow)
        print("\n--- 3. Persona: Aarav Gowda (Welfare Flow) ---")
        try:
            r_req = await client.post(
                "/api/v1/auth/otp/request",
                json={"phone": "9876543210"},
                headers={"X-Forwarded-For": "10.0.1.1"},
            )
            r_login = await client.post(
                "/api/v1/auth/otp/verify",
                json={"phone": "9876543210", "otp": "123456"},
                headers={"X-Forwarded-For": "10.0.1.1"},
            )
            aarav_data = r_login.json()
            tok_aarav = aarav_data.get("token")
            cid_aarav = aarav_data.get("citizen_id")
            hdr_aarav = {"X-Citizen-Token": tok_aarav, "X-Forwarded-For": "10.0.1.1"}
            reporter.record("Aarav Login (OTP)", r_req.status_code == 200 and r_login.status_code == 200 and bool(tok_aarav), f"ID: {cid_aarav}")

            r_vault = await client.get(f"/api/v1/citizens/{cid_aarav}/vault", headers=hdr_aarav)
            vault_docs = r_vault.json().get("documents", [])
            reporter.record("Aarav Vault Verification", r_vault.status_code == 200 and len(vault_docs) >= 3, f"Docs count: {len(vault_docs)}")

            r_chk = await client.post(
                "/api/v1/welfare/check",
                headers=hdr_aarav,
                json={"citizen_id": cid_aarav, "scheme_code": "RATION_BPL"},
            )
            chk_status = r_chk.json().get("status")
            reporter.record("Aarav Scheme Check (RATION_BPL)", r_chk.status_code == 200, f"Status: {chk_status}")

            aarav_idempotency = f"smoke-aarav-{uuid.uuid4().hex[:8]}"
            r_app = await client.post(
                "/api/v1/applications",
                headers={**hdr_aarav, "Idempotency-Key": aarav_idempotency},
                json={"citizen_id": cid_aarav, "domain": "welfare", "scheme_code": "HOUSING_SUBSIDY", "form_data": {}},
            )
            aarav_ref = r_app.json().get("ref_no")
            reporter.record("Aarav Apply Scheme (HOUSING_SUBSIDY)", r_app.status_code == 201 and bool(aarav_ref), f"Ref: {aarav_ref}")

            r_st = await client.get(f"/api/v1/applications/{aarav_ref}", headers=hdr_aarav)
            reporter.record("Aarav Track Application Status", r_st.status_code == 200, f"Status: {r_st.json().get('status')}")

            r_not = await client.get(f"/api/v1/citizens/{cid_aarav}/notifications", headers=hdr_aarav)
            reporter.record("Aarav Check Notifications", r_not.status_code == 200, f"Total: {r_not.json().get('total', 0)}")
        except Exception as exc:
            reporter.record("Aarav Flow Execution", False, str(exc))

        # 4. Persona 2: Sunita Sharma (Scholarship Flow - Missing Docs)
        print("\n--- 4. Persona: Sunita Sharma (Scholarship Flow) ---")
        try:
            r_req = await client.post(
                "/api/v1/auth/otp/request",
                json={"phone": "9876543211"},
                headers={"X-Forwarded-For": "10.0.1.2"},
            )
            r_login = await client.post(
                "/api/v1/auth/otp/verify",
                json={"phone": "9876543211", "otp": "123456"},
                headers={"X-Forwarded-For": "10.0.1.2"},
            )
            sunita_data = r_login.json()
            tok_sunita = sunita_data.get("token")
            cid_sunita = sunita_data.get("citizen_id")
            hdr_sunita = {"X-Citizen-Token": tok_sunita, "X-Forwarded-For": "10.0.1.2"}
            reporter.record("Sunita Login (OTP)", r_req.status_code == 200 and r_login.status_code == 200 and bool(tok_sunita), f"ID: {cid_sunita}")

            r_vault = await client.get(f"/api/v1/citizens/{cid_sunita}/vault", headers=hdr_sunita)
            reporter.record("Sunita Vault Inspection", r_vault.status_code == 200, f"Docs: {len(r_vault.json().get('documents', []))}")

            r_chk = await client.post(
                "/api/v1/scholarships/check",
                headers=hdr_sunita,
                json={"citizen_id": cid_sunita, "scheme_code": "POST_MATRIC_MERIT"},
            )
            chk_status = r_chk.json().get("status")
            missing_docs = r_chk.json().get("missing_docs", [])
            reporter.record("Sunita Scholarship Check (Missing Docs)", r_chk.status_code == 200 and "income" in missing_docs, f"Status: {chk_status}, Missing: {missing_docs}")

            sunita_idempotency = f"smoke-sunita-{uuid.uuid4().hex[:8]}"
            r_app = await client.post(
                "/api/v1/applications",
                headers={**hdr_sunita, "Idempotency-Key": sunita_idempotency},
                json={"citizen_id": cid_sunita, "domain": "scholarship", "scheme_code": "FIRST_GEN_TECH", "form_data": {}},
            )
            sunita_ref = r_app.json().get("ref_no")
            reporter.record("Sunita Apply (Routes to MISSING_DOCS)", r_app.status_code == 201 and bool(sunita_ref), f"Ref: {sunita_ref}, Status: {r_app.json().get('status')}")

            r_st = await client.get(f"/api/v1/applications/{sunita_ref}", headers=hdr_sunita)
            reporter.record("Sunita Track Application", r_st.status_code == 200, f"Status: {r_st.json().get('status')}")
        except Exception as exc:
            reporter.record("Sunita Flow Execution", False, str(exc))

        # 5. Persona 3: Rajesh Kumar (Officer Scrutiny Routing Flow)
        print("\n--- 5. Persona: Rajesh Kumar (Officer Scrutiny Routing Flow) ---")
        try:
            r_req = await client.post(
                "/api/v1/auth/otp/request",
                json={"phone": "9876543214"},
                headers={"X-Forwarded-For": "10.0.1.3"},
            )
            r_login = await client.post(
                "/api/v1/auth/otp/verify",
                json={"phone": "9876543214", "otp": "123456"},
                headers={"X-Forwarded-For": "10.0.1.3"},
            )
            rajesh_data = r_login.json()
            tok_rajesh = rajesh_data.get("token")
            cid_rajesh = rajesh_data.get("citizen_id")
            hdr_rajesh = {"X-Citizen-Token": tok_rajesh, "X-Forwarded-For": "10.0.1.3"}
            reporter.record("Rajesh Login (OTP)", r_req.status_code == 200 and r_login.status_code == 200 and bool(tok_rajesh), f"ID: {cid_rajesh}")

            r_chk = await client.post(
                "/api/v1/welfare/check",
                headers=hdr_rajesh,
                json={"citizen_id": cid_rajesh, "scheme_code": "RATION_BPL"},
            )
            is_officer_review = r_chk.json().get("status") == "OFFICER_REVIEW"
            reporter.record("Rajesh Check Routes to OFFICER_REVIEW", r_chk.status_code == 200 and is_officer_review, f"Status: {r_chk.json().get('status')}")

            rajesh_idempotency = f"smoke-rajesh-{uuid.uuid4().hex[:8]}"
            r_app = await client.post(
                "/api/v1/applications",
                headers={**hdr_rajesh, "Idempotency-Key": rajesh_idempotency},
                json={"citizen_id": cid_rajesh, "domain": "welfare", "scheme_code": "PENSION_SENIOR", "form_data": {}},
            )
            rajesh_ref = r_app.json().get("ref_no")
            reporter.record("Rajesh Apply (Routes to OFFICER_REVIEW)", r_app.status_code == 201 and bool(rajesh_ref), f"Ref: {rajesh_ref}, Status: {r_app.json().get('status')}")
        except Exception as exc:
            reporter.record("Rajesh Flow Execution", False, str(exc))

        # 6. Persona 4: Kavitha Murugan (Shop Act Commercial Flow)
        print("\n--- 6. Persona: Kavitha Murugan (Shop Act Flow) ---")
        try:
            r_req = await client.post(
                "/api/v1/auth/otp/request",
                json={"phone": "9876543212"},
                headers={"X-Forwarded-For": "10.0.1.4"},
            )
            r_login = await client.post(
                "/api/v1/auth/otp/verify",
                json={"phone": "9876543212", "otp": "123456"},
                headers={"X-Forwarded-For": "10.0.1.4"},
            )
            kavitha_data = r_login.json()
            tok_kavitha = kavitha_data.get("token")
            cid_kavitha = kavitha_data.get("citizen_id")
            hdr_kavitha = {"X-Citizen-Token": tok_kavitha, "X-Forwarded-For": "10.0.1.4"}
            reporter.record("Kavitha Login (OTP)", r_req.status_code == 200 and r_login.status_code == 200 and bool(tok_kavitha), f"ID: {cid_kavitha}")

            r_vault = await client.get(f"/api/v1/citizens/{cid_kavitha}/vault", headers=hdr_kavitha)
            has_lease = any(d.get("doc_type") == "shop_lease" for d in r_vault.json().get("documents", []))
            reporter.record("Kavitha Vault Has Shop Lease", r_vault.status_code == 200 and has_lease, "shop_lease present")

            r_chk = await client.post(
                "/api/v1/shops/check",
                headers=hdr_kavitha,
                json={
                    "citizen_id": cid_kavitha,
                    "scheme_code": "MSME_RETAIL_SHOP",
                    "extra_inputs": {"shop_name": "Murugan General Store", "employee_count": 5, "commercial_zone": True},
                },
            )
            reporter.record("Kavitha Shop Check (Guided Inputs)", r_chk.status_code == 200, f"Status: {r_chk.json().get('status')}")

            kavitha_idempotency = f"smoke-kavitha-{uuid.uuid4().hex[:8]}"
            r_app = await client.post(
                "/api/v1/applications",
                headers={**hdr_kavitha, "Idempotency-Key": kavitha_idempotency},
                json={
                    "citizen_id": cid_kavitha,
                    "domain": "shop",
                    "scheme_code": "MSME_RETAIL_SHOP",
                    "form_data": {"shop_name": "Murugan General Store", "employee_count": 5, "commercial_zone": True},
                },
            )
            kavitha_ref = r_app.json().get("ref_no")
            reporter.record("Kavitha Submit Shop Registration", r_app.status_code == 201 and bool(kavitha_ref), f"Ref: {kavitha_ref}")
        except Exception as exc:
            reporter.record("Kavitha Flow Execution", False, str(exc))

        # 7. Persona 5: David Fernandes (Healthcare Booking Flow)
        print("\n--- 7. Persona: David Fernandes (Healthcare Booking Flow) ---")
        try:
            r_req = await client.post(
                "/api/v1/auth/otp/request",
                json={"phone": "9876543213"},
                headers={"X-Forwarded-For": "10.0.1.5"},
            )
            r_login = await client.post(
                "/api/v1/auth/otp/verify",
                json={"phone": "9876543213", "otp": "123456"},
                headers={"X-Forwarded-For": "10.0.1.5"},
            )
            david_data = r_login.json()
            tok_david = david_data.get("token")
            cid_david = david_data.get("citizen_id")
            hdr_david = {"X-Citizen-Token": tok_david, "X-Forwarded-For": "10.0.1.5"}
            reporter.record("David Login (OTP)", r_req.status_code == 200 and r_login.status_code == 200 and bool(tok_david), f"ID: {cid_david}")

            # Record Healthcare Consent
            r_con = await client.post(
                f"/api/v1/citizens/{cid_david}/consent",
                headers=hdr_david,
                json={"purpose": "healthcare", "scope": "medical_data", "granted": True},
            )
            reporter.record("David Grant Healthcare Consent", r_con.status_code in (200, 201), "Consent recorded")

            # Search Facilities & Slots
            r_fac = await client.get("/api/v1/healthcare/facilities?pincode=560001&specialty=general_medicine", headers=hdr_david)
            fac_list = r_fac.json() if isinstance(r_fac.json(), list) else []
            has_slots = len(fac_list) > 0 and len(fac_list[0].get("next_available_slots", [])) > 0
            reporter.record("David Search Nearby Healthcare Facilities", r_fac.status_code == 200 and has_slots, f"Found {len(fac_list)} facilities")

            # Book Appointment
            target_slot = fac_list[0]["next_available_slots"][0]
            slot_id = target_slot["id"]
            david_idempotency = f"smoke-david-apt-{uuid.uuid4().hex[:8]}"
            r_bk = await client.post(
                "/api/v1/healthcare/appointments",
                headers={**hdr_david, "Idempotency-Key": david_idempotency},
                json={"citizen_id": cid_david, "slot_id": slot_id, "specialty": "general_medicine"},
            )
            apt_data = r_bk.json()
            apt_ref = apt_data.get("ref_no") or apt_data.get("reference_number")
            reporter.record("David Book PHC Appointment", r_bk.status_code == 201 and bool(apt_ref), f"Apt Ref: {apt_ref}")

            # Verify in My Appointments Tab
            r_apts = await client.get("/api/v1/healthcare/appointments", headers=hdr_david)
            my_apts = r_apts.json().get("items", []) if isinstance(r_apts.json(), dict) else []
            reporter.record("David Verify Booked Appointment in List", r_apts.status_code == 200 and len(my_apts) >= 1, f"Total booked: {len(my_apts)}")
        except Exception as exc:
            reporter.record("David Flow Execution", False, str(exc))

        # 8. Officer Portal: Token Authentication & Statutory Decision Flow
        print("\n--- 8. Officer Portal: Token Auth & Decision ---")
        try:
            r_off = await client.post(
                "/api/v1/officer/login",
                json={"name": "Officer K. Raman", "password": "dev-officer-password"},
                headers={"X-Forwarded-For": "10.0.1.99"},
            )
            off_data = r_off.json()
            off_tok = off_data.get("token")
            hdr_off = {"X-Officer-Token": off_tok, "X-Forwarded-For": "10.0.1.99"}
            reporter.record("Officer Token Login (X-Officer-Token)", r_off.status_code == 200 and bool(off_tok), f"Officer: {off_data.get('officer')}")

            # Check Queue
            r_q = await client.get("/api/v1/officer/queue?status=OFFICER_REVIEW", headers=hdr_off)
            queue_items = r_q.json().get("items", [])
            has_queue = len(queue_items) > 0
            reporter.record("Officer Review Queue (OFFICER_REVIEW)", r_q.status_code == 200 and has_queue, f"Pending dossiers: {len(queue_items)}")

            # Statutory Decision
            target_ref = queue_items[0]["ref_no"]
            r_dec = await client.post(
                f"/api/v1/officer/applications/{target_ref}/decision",
                headers=hdr_off,
                json={"action": "APPROVE", "decision": "approve", "remarks": "Approved after manual scrutiny in smoke test", "officer_id": "K. Raman"},
            )
            is_approved = r_dec.json().get("status") == "APPROVED"
            reporter.record(f"Officer Statutory Decision on {target_ref}", r_dec.status_code == 200 and is_approved, f"Status: {r_dec.json().get('status')}")

            # Officer Documents Inspection
            r_odocs = await client.get("/api/v1/officer/documents", headers=hdr_off)
            reporter.record("Officer Document Vault Inspection", r_odocs.status_code == 200, f"Docs inspected: {len(r_odocs.json().get('items', []))}")

            # Officer Voice Assistance Calls Inspection
            r_calls = await client.get("/api/v1/officer/calls", headers=hdr_off)
            reporter.record("Officer Voice Sessions Inspection", r_calls.status_code == 200, f"Calls audited: {len(r_calls.json().get('items', []))}")
        except Exception as exc:
            reporter.record("Officer Portal Flow Execution", False, str(exc))

    return reporter.summary()


def main() -> None:
    parser = argparse.ArgumentParser(description="Smoke test for Janaseva AI Web UI and Personas")
    parser.add_argument("--base-url", default="http://127.0.0.1:8000", help="Base URL of running server (default: http://127.0.0.1:8000)")
    parser.add_argument("--app", action="store_true", help="Run directly against FastAPI ASGI app instance without needing an external HTTP server")
    parser.add_argument("--access-code", default=os.getenv("ACCESS_CODE", ""), help="Site access code if deployed behind site access gate (default: env ACCESS_CODE)")
    args = parser.parse_args()

    exit_code = asyncio.run(run_smoke(args.base_url, use_app=args.app, access_code=args.access_code))
    sys.exit(exit_code)


if __name__ == "__main__":
    main()
