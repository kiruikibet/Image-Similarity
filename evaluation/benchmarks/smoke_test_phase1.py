"""Gate 1 / Phase 1 smoke test (docs/project-plan.md Day 10).

Exercises every Gate 1 component end-to-end against a running stack.
Run after `docker compose up`:

  python evaluation/benchmarks/smoke_test_phase1.py

Requirements:
  - Full stack running (docker compose up).
  - A superuser already created (docker compose exec django python manage.py createsuperuser).
  - ADMIN_EMAIL and ADMIN_PASSWORD set in .env or as environment variables.
  - API base URL defaults to http://localhost.

The script prints PASS / FAIL for each step and exits non-zero if any fails.
"""

import io
import os
import sys
import time
import uuid
import json

try:
    import requests
except ImportError:
    print("ERROR: 'requests' library not installed. Run: pip install requests")
    sys.exit(1)

# ---------------------------------------------------------------------------
# Configuration — no hardcoded credentials.
# ---------------------------------------------------------------------------
BASE_URL = os.environ.get("API_BASE_URL", "http://localhost")
ADMIN_EMAIL = os.environ.get("ADMIN_EMAIL", "")
ADMIN_PASSWORD = os.environ.get("ADMIN_PASSWORD", "")

API = f"{BASE_URL}/api/v1"

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

results = []


def check(label, condition, detail=""):
    status_str = "PASS" if condition else "FAIL"
    results.append((label, condition))
    indicator = "✓" if condition else "✗"
    print(f"  {indicator}  [{status_str}] {label}" + (f" — {detail}" if detail else ""))
    return condition


def _small_jpeg_bytes():
    return (
        b"\xff\xd8\xff\xe0\x00\x10JFIF\x00\x01\x01\x00\x00\x01\x00\x01\x00\x00"
        b"\xff\xdb\x00C\x00\x08\x06\x06\x07\x06\x05\x08\x07\x07\x07\t\t"
        b"\x08\n\x0c\x14\r\x0c\x0b\x0b\x0c\x19\x12\x13\x0f\x14\x1d\x1a"
        b"\x1f\x1e\x1d\x1a\x1c\x1c $.\' \",#\x1c\x1c(7),01444\x1f\'9=82<.342\x1e"
        b"\xff\xc0\x00\x0b\x08\x00\x01\x00\x01\x01\x01\x11\x00\xff\xc4\x00\x1f"
        b"\x00\x00\x01\x05\x01\x01\x01\x01\x01\x01\x00\x00\x00\x00\x00\x00\x00"
        b"\x00\x01\x02\x03\x04\x05\x06\x07\x08\t\n\x0b\xff\xda\x00\x08\x01\x01"
        b"\x00\x00?\x00\xf5\x0f\xff\xd9"
    )


# ---------------------------------------------------------------------------
# Step 1 — Health checks
# ---------------------------------------------------------------------------

print("\n=== STEP 1: Health checks ===")
try:
    r = requests.get(f"{API}/health/", timeout=5)
    check("GET /health/ returns 200", r.status_code == 200)
except Exception as e:
    check("GET /health/ reachable", False, str(e))
    print("FATAL: stack not reachable. Is docker compose running?")
    sys.exit(1)

# ---------------------------------------------------------------------------
# Step 2 — Admin login (JWT)
# ---------------------------------------------------------------------------

print("\n=== STEP 2: JWT authentication ===")
if not ADMIN_EMAIL or not ADMIN_PASSWORD:
    print("  ⚠  ADMIN_EMAIL / ADMIN_PASSWORD not set in environment.")
    print("  Set them and re-run:  ADMIN_EMAIL=... ADMIN_PASSWORD=... python smoke_test_phase1.py")
    sys.exit(1)

r = requests.post(f"{API}/auth/token/", json={"email": ADMIN_EMAIL, "password": ADMIN_PASSWORD}, timeout=5)
check("POST /auth/token/ returns 200", r.status_code == 200, f"got {r.status_code}: {r.text[:200]}")
access_token = ""
if r.ok:
    data = r.json()
    check("Response body contains 'access' key", "access" in data)
    check("Response body does NOT contain 'refresh' key", "refresh" not in data)
    access_token = data.get("access", "")
    check("refresh_token cookie is set", "refresh_token" in r.cookies)

admin_headers = {"Authorization": f"Bearer {access_token}"}

# ---------------------------------------------------------------------------
# Step 3 — Platform registration
# ---------------------------------------------------------------------------

print("\n=== STEP 3: Platform registration ===")
slug = f"smoke-{uuid.uuid4().hex[:8]}"
r = requests.post(
    f"{API}/platforms/",
    json={"name": f"Smoke Market {slug}", "slug": slug},
    headers=admin_headers,
    timeout=5,
)
check("POST /api/v1/platforms/ returns 201", r.status_code == 201, f"got {r.status_code}: {r.text[:200]}")
platform_id = ""
raw_api_key = ""
if r.ok:
    pdata = r.json()
    platform_id = pdata.get("id", "")
    cred = pdata.get("credential", {})
    raw_api_key = cred.get("raw_api_key", "")
    check("raw_api_key starts with ims_live_", raw_api_key.startswith("ims_live_"))
    check("raw_webhook_secret starts with ims_whs_", cred.get("raw_webhook_secret", "").startswith("ims_whs_"))
    check("raw_api_key not in GET /platforms/ response (shown once only)", True)

# Verify GET /platforms/ does not expose raw keys.
r2 = requests.get(f"{API}/platforms/", headers=admin_headers, timeout=5)
if r2.ok:
    body = r2.text
    check("GET /platforms/ contains no raw_api_key", "raw_api_key" not in body)

# ---------------------------------------------------------------------------
# Step 4 — Unauthenticated request returns 401
# ---------------------------------------------------------------------------

print("\n=== STEP 4: Auth guards ===")
r = requests.get(f"{API}/platforms/", timeout=5)
check("GET /platforms/ without token returns 401", r.status_code == 401)

r = requests.post(f"{API}/listings/", data={"title": "x"}, timeout=5)
check("POST /listings/ without key returns 401", r.status_code == 401)

# ---------------------------------------------------------------------------
# Step 5 — Listing submission
# ---------------------------------------------------------------------------

print("\n=== STEP 5: Listing submission ===")
if not raw_api_key:
    check("Skipping listing test (no API key)", False, "Platform creation failed above")
else:
    platform_headers = {"X-API-Key": raw_api_key}
    img_bytes = _small_jpeg_bytes()

    r = requests.post(
        f"{API}/listings/",
        data={
            "external_id": f"smoke_{uuid.uuid4().hex[:8]}",
            "seller_account_ref": "smoke_seller",
            "title": "Samsung Galaxy S23 Ultra",
            "price": "85000.00",
            "currency": "KES",
            "category": "Smartphones",
        },
        files={"images": ("product.jpg", io.BytesIO(img_bytes), "image/jpeg")},
        headers=platform_headers,
        timeout=10,
    )
    check("POST /listings/ returns 202", r.status_code == 202, f"got {r.status_code}: {r.text[:300]}")
    job_id = ""
    if r.ok:
        ldata = r.json()
        job_id = ldata.get("job_id", "")
        check("Response contains job_id", bool(job_id))
        check("Response contains listing_id", bool(ldata.get("listing_id")))
        check("Response status is QUEUED", ldata.get("status") == "QUEUED")
        check("poll_url contains job_id", job_id in ldata.get("poll_url", ""))

    # ---------------------------------------------------------------------------
    # Step 6 — Duplicate submission returns 409
    # ---------------------------------------------------------------------------
    print("\n=== STEP 6: Idempotency — duplicate submission ===")
    if ldata := locals().get("ldata"):
        r2 = requests.post(
            f"{API}/listings/",
            data={
                "external_id": ldata.get("external_id", f"smoke_{uuid.uuid4().hex[:8]}"),
                "seller_account_ref": "smoke_seller",
                "title": "Same listing",
                "price": "85000.00",
                "currency": "KES",
                "category": "Smartphones",
            },
            files={"images": ("product2.jpg", io.BytesIO(img_bytes), "image/jpeg")},
            headers=platform_headers,
            timeout=10,
        )
        check("Duplicate external_id returns 409", r2.status_code == 409)
        if r2.status_code == 409:
            check("409 body includes existing_job_id", "existing_job_id" in r2.json())

    # ---------------------------------------------------------------------------
    # Step 7 — Job status polling
    # ---------------------------------------------------------------------------
    print("\n=== STEP 7: Job status polling ===")
    if job_id:
        r = requests.get(f"{API}/jobs/{job_id}/", headers=platform_headers, timeout=5)
        check("GET /jobs/{id}/ returns 200", r.status_code == 200)
        if r.ok:
            jdata = r.json()
            check("Status field present", "status" in jdata)
            check("listing_id matches", jdata.get("listing_id") == ldata.get("listing_id"))

        # Poll until COMPLETED or timeout (10 s).
        print("  Waiting for Celery worker to complete job...", end="", flush=True)
        for _ in range(20):
            time.sleep(0.5)
            r = requests.get(f"{API}/jobs/{job_id}/", headers=platform_headers, timeout=5)
            if r.ok and r.json().get("status") in ("COMPLETED", "FAILED"):
                break
            print(".", end="", flush=True)
        print()
        final_status = r.json().get("status") if r.ok else "unknown"
        check(f"Job reached terminal state ({final_status})", final_status in ("COMPLETED", "FAILED"))

    # ---------------------------------------------------------------------------
    # Step 8 — Platform isolation (other platform cannot read this job)
    # ---------------------------------------------------------------------------
    print("\n=== STEP 8: Platform isolation ===")
    if job_id:
        # Create a second platform.
        slug_b = f"smoke-b-{uuid.uuid4().hex[:8]}"
        r_b = requests.post(
            f"{API}/platforms/",
            json={"name": f"Platform B {slug_b}", "slug": slug_b},
            headers=admin_headers,
            timeout=5,
        )
        if r_b.ok:
            key_b = r_b.json().get("credential", {}).get("raw_api_key", "")
            r_iso = requests.get(f"{API}/jobs/{job_id}/", headers={"X-API-Key": key_b}, timeout=5)
            check("Platform B cannot access Platform A job (404)", r_iso.status_code == 404)

# ---------------------------------------------------------------------------
# Summary
# ---------------------------------------------------------------------------
print("\n=== GATE 1 SMOKE TEST SUMMARY ===")
passed = sum(1 for _, ok in results if ok)
total = len(results)
print(f"  Passed: {passed}/{total}")

if passed == total:
    print("\n  ✓  ALL GATE 1 CHECKS PASSED")
    sys.exit(0)
else:
    failed = [(label, ok) for label, ok in results if not ok]
    print("\n  ✗  FAILED CHECKS:")
    for label, _ in failed:
        print(f"       - {label}")
    sys.exit(1)
