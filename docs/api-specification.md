# REST API Specification (v1)

**Project:** Image Similarity — AI-Powered Image Similarity and Cross-Platform Fraud Detection System for E-Commerce Security  
**Author:** Emmanuel Kibet (P01/0339/2023)  
**Document Version:** 2.3  

---

## 1. Overview

**Base URL (development):** `http://localhost:8000/api/v1/`  
**Base URL (production):** `https://<host>/api/v1/`

All request and response bodies use `application/json` unless the endpoint accepts file uploads, which use `multipart/form-data`. All timestamps are ISO 8601 UTC strings (e.g. `"2026-11-19T10:00:00Z"`). UUIDs follow RFC 4122 format.

**Primary capability:** Image Similarity's main detection function is **CAP 1 — Image-to-Description Verification**: comparing listing text claims against submitted images. Image similarity search (CAP 4) is an additional capability. See `docs/capabilities.md` for the full six-capability specification.

**Third-party integration guide:** See `docs/integration-guide.md` for a complete step-by-step integration guide for external marketplace engineering teams.

---

## 2. Authentication

The API enforces two independent authentication mechanisms. Every endpoint requires exactly one of them.

### 2.1 JWT Authentication (dashboard users)

Used by human moderators and administrators accessing the React dashboard.

```http
Authorization: Bearer <access_token>
```

Tokens are obtained from `POST /api/v1/auth/token/`. The access token expires after **15 minutes**. The refresh token expires after **7 days**.

**Token storage rules (non-negotiable):**

| Token | Storage Location | Rationale |
|---|---|---|
| Access token | JavaScript application memory (React state / Context) | Short-lived; acceptable to lose on page reload; kept out of persistent storage to limit XSS exposure |
| Refresh token | `Secure; HttpOnly; SameSite=Strict` cookie set by the server | Inaccessible to JavaScript; not vulnerable to XSS; `SameSite=Strict` mitigates CSRF on same-origin requests |

**`localStorage` is prohibited for both token types.** `localStorage` is accessible to any JavaScript on the page and is a primary XSS exfiltration target.

**CSRF protection for the refresh endpoint:** Because the refresh token is in a cookie, the `POST /api/v1/auth/token/refresh/` endpoint is CSRF-protected using Django REST Framework's `SessionAuthentication` CSRF mechanism or a custom double-submit cookie pattern:

1. On login, the server sets the refresh token cookie **and** a separate `csrftoken` cookie (non-HttpOnly).
2. The React app reads `csrftoken` from the cookie jar and sends it as the `X-CSRFToken` header on every refresh request.
3. The server validates that `X-CSRFToken` matches the cookie value before issuing a new access token.

This prevents a third-party site from silently refreshing tokens via cross-site form submission.

**Automatic refresh behaviour:** The Axios interceptor in the frontend:
1. Attempts the original request with the in-memory access token.
2. If the response is `401`, calls `POST /api/v1/auth/token/refresh/` (the browser automatically sends the HttpOnly refresh cookie).
3. If the refresh succeeds, stores the new access token in memory and retries the original request once. The server also sets a rotated refresh cookie, which the browser stores automatically — the frontend never touches it.
4. If the refresh fails (e.g. refresh token expired or blacklisted), clears in-memory state and redirects to `/login`.

**Logout:** `POST /api/v1/auth/logout/` blacklists the refresh token (using SimpleJWT's `TokenBlacklist` app) and instructs the browser to delete the refresh cookie by setting `Max-Age=0`. The access token continues to work until its natural 15-minute expiry; this is an acceptable trade-off at this token lifetime.

**Token refresh endpoint (cookie mode):** When called from the browser with a valid refresh cookie, `POST /api/v1/auth/token/refresh/` does not require a body. The body-based `refresh` field is accepted only in non-cookie contexts (e.g. automated testing).

```http
POST /api/v1/auth/token/refresh/
Cookie: refresh_token=<token>
X-CSRFToken: <csrf_token_value>
```

### 2.2 Platform API-Key Authentication (machine-to-machine)

Used by integrated marketplaces (WooCommerce plugin, demo store) submitting listings.

```http
X-API-Key: ims_live_<base64url-encoded-random-bytes>
```

The raw key is returned exactly once at credential creation and never stored in the database. Only an HMAC-SHA256 digest is stored. Keys are prefixed with `ims_live_` for readability in logs. Each platform may hold multiple active credentials to support zero-downtime rotation.

**Key format:** `ims_live_` + 43-character base64url string (256 bits of entropy).

---

## 3. Rate Limiting

| Client Type | Limit |
|---|---|
| Anonymous (health checks only) | 20 requests / minute |
| Platform API key | 60 requests / minute per key |
| Authenticated dashboard user | 120 requests / minute per user |

Exceeded limits return `429 Too Many Requests` with a `Retry-After` header.

---

## 4. Pagination

List endpoints use cursor-based pagination with a **custom cursor paginator** that orders by `(-risk_score, -assessed_at, id)` to prevent ties from producing inconsistent pages. The paginator provides a `count` field via an extra `count` annotation — standard DRF `CursorPagination` does not include `count`; this implementation overrides `get_paginated_response` to add it.

```json
{
  "count": 142,
  "next": "http://localhost:8000/api/v1/moderation/queue/?cursor=cD0yMDI2",
  "previous": null,
  "results": [ ... ]
}
```

`next`/`previous` are **absolute** URLs (DRF cursor pagination provides absolute URLs, not relative paths). The `limit` query parameter controls page size (default: 20, max: 100).

---

## 5. Standard Error Response

```json
{
  "error": "VALIDATION_ERROR",
  "message": "Human-readable description.",
  "detail": {
    "field_name": ["Specific validation message."]
  }
}
```

| HTTP Status | Error Code | Meaning |
|---|---|---|
| `400` | `VALIDATION_ERROR` | Request body or parameters failed validation |
| `401` | `AUTHENTICATION_REQUIRED` | Missing or invalid credentials |
| `403` | `PERMISSION_DENIED` | Authenticated but not authorised |
| `404` | `NOT_FOUND` | Resource does not exist |
| `409` | `CONFLICT` | Duplicate resource or state conflict |
| `413` | `REQUEST_TOO_LARGE` | Upload exceeds `client_max_body_size` (NGINX) or `DATA_UPLOAD_MAX_MEMORY_SIZE` (Django) |
| `415` | `UNSUPPORTED_MEDIA_TYPE` | Content-Type header is missing or not `multipart/form-data` for upload endpoints |
| `422` | `UNPROCESSABLE_IMAGE` | Image file is structurally invalid |
| `429` | `RATE_LIMITED` | Rate limit exceeded |
| `500` | `INTERNAL_ERROR` | Unexpected server error |
| `503` | `SERVICE_UNAVAILABLE` | Returned by `GET /health/ready/` when a dependency (PostgreSQL, Redis) is unreachable |

---

## 6. Endpoints

---

### 6.1 Authentication Endpoints

#### `POST /api/v1/auth/token/`

Obtains a JWT access token. The refresh token is delivered **only** as a `Set-Cookie` header, never in the response body.

**Authentication:** None  
**Rate limit:** Standard anonymous

**Request:**
```json
{
  "email": "moderator_alice@example.com",
  "password": "s3cur3P@ss!"
}
```

**Response `200 OK`:**
```json
{
  "access": "<jwt_access_token>"
}
```

**Response headers (set by the server):**
```http
Set-Cookie: refresh_token=<jwt_refresh_token>; Secure; HttpOnly; SameSite=Strict; Path=/api/v1/auth/; Max-Age=604800
Set-Cookie: csrftoken=<csrf_token>; Secure; SameSite=Strict; Max-Age=604800
```

The `refresh` field is **never returned in the JSON body**. Returning it in the body would force the client to handle the refresh token in JavaScript, defeating the HttpOnly cookie's XSS protection.

**Errors:** `401` if credentials are invalid.

---

#### `POST /api/v1/auth/token/refresh/`

Exchanges a valid refresh token for a new access token. **Refresh token rotation is enabled**: each successful refresh also issues a *new* refresh token (as a replacement `Set-Cookie`) and blacklists the previous one (`ROTATE_REFRESH_TOKENS = True`, `BLACKLIST_AFTER_ROTATION = True`). A stolen refresh token therefore becomes invalid as soon as the legitimate user refreshes.

**Authentication:** None (refresh token read from the HttpOnly cookie)

**Request:** Empty body. Requires the `X-CSRFToken` header matching the `csrftoken` cookie (double-submit CSRF pattern), because the refresh token travels in a cookie.

```http
POST /api/v1/auth/token/refresh/
Cookie: refresh_token=<token>; csrftoken=<value>
X-CSRFToken: <value>
```

A body-based `refresh` field is accepted **only** in non-cookie contexts (e.g. automated test suites), and is ignored when a valid refresh cookie is present.

**Response `200 OK`:**
```json
{
  "access": "<new_jwt_access_token>"
}
```

**Response headers:** a replacement `Set-Cookie: refresh_token=<new_refresh_token>; ...` is set (rotation).

---

#### `POST /api/v1/auth/token/verify/`

Checks whether an access token is currently valid.

**Authentication:** None

**Request:**
```json
{
  "token": "<jwt_access_token>"
}
```

**Response `200 OK`:** Empty body — a 200 response means the token is valid.  
**Response `401`:** Token is invalid or expired.

---

#### `POST /api/v1/auth/logout/`

Blacklists the current refresh token and clears the refresh cookie.

**Authentication:** None required (refresh token read from cookie)

**Request:** Empty body. Requires `X-CSRFToken` header.

**Response `200 OK`:**
```json
{ "detail": "Successfully logged out." }
```

The server sets `Set-Cookie: refresh_token=; Max-Age=0; HttpOnly; Secure; SameSite=Strict` to delete the cookie. The access token continues to work until its natural 15-minute expiry (acceptable trade-off given the short lifetime).

---

### 6.2 Platform Management

#### `POST /api/v1/platforms/`

Registers a new participating platform and generates its first API credential.

**Authentication:** JWT, `IsAdmin` role required  
**Idempotency:** Repeated calls with the same `name` return `409 CONFLICT`.

**Request:**
```json
{
  "name": "Nairobi Electronics Market",
  "slug": "nairobi-electronics",
  "webhook_url": "https://nairobielectronics.co.ke/wp-json/Image Similarity/v1/webhook"
}
```

**Response `201 Created`:**
```json
{
  "id": "9b1deb4d-3b7d-4bad-9bdd-2b0d7b3dcb6d",
  "name": "Nairobi Electronics Market",
  "slug": "nairobi-electronics",
  "status": "ACTIVE",
  "created_at": "2026-11-19T10:00:00Z",
  "credential": {
    "id": "c3a479b1-50de-4411-9a7c-bc3e74811a43",
    "key_prefix": "ims_live_A1b2",
    "raw_api_key": "ims_live_A1b2C3d4E5f6G7h8I9j0K1l2M3n4O5p6Q7r8S9T",
    "webhook_secret_prefix": "ims_whs_B2c",
    "raw_webhook_secret": "ims_whs_B2c3D4e5F6g7H8i9J0k1L2m3N4o5P6q7R8s9T0U",
    "note": "Store both values securely. Neither will be shown again."
  }
}
```

**Validation:**
- `name`: required, max 150 characters, unique
- `slug`: required, max 80 characters, lowercase alphanumeric and hyphens, unique
- `webhook_url`: optional, valid HTTPS URL, max 500 characters

---

#### `GET /api/v1/platforms/`

Lists all registered platforms.

**Authentication:** JWT, `IsAdmin` role  
**Query parameters:** `status` (filter by `ACTIVE`, `SUSPENDED`, `INACTIVE`), `limit`, `cursor`

**Response `200 OK`:**
```json
{
  "count": 3,
  "next": null,
  "previous": null,
  "results": [
    {
      "id": "9b1deb4d-3b7d-4bad-9bdd-2b0d7b3dcb6d",
      "name": "Nairobi Electronics Market",
      "slug": "nairobi-electronics",
      "status": "ACTIVE",
      "created_at": "2026-11-19T10:00:00Z"
    }
  ]
}
```

---

#### `GET /api/v1/platforms/{platform_id}/`

Retrieves a single platform.

**Authentication:** JWT, `IsAdmin` role

**Response `200 OK`:**
```json
{
  "id": "9b1deb4d-3b7d-4bad-9bdd-2b0d7b3dcb6d",
  "name": "Nairobi Electronics Market",
  "slug": "nairobi-electronics",
  "webhook_url": "https://nairobielectronics.co.ke/wp-json/Image Similarity/v1/webhook",
  "status": "ACTIVE",
  "created_at": "2026-11-19T10:00:00Z",
  "updated_at": "2026-11-19T10:00:00Z"
}
```

---

#### `PATCH /api/v1/platforms/{platform_id}/`

Updates platform metadata (name, webhook URL, or status).

**Authentication:** JWT, `IsAdmin` role

**Request:**
```json
{
  "webhook_url": "https://nairobielectronics.co.ke/new-webhook",
  "status": "SUSPENDED"
}
```

**Response `200 OK`:** Updated platform object (same schema as `GET`).

---

### 6.3 Platform Credential Management

#### `POST /api/v1/platforms/{platform_id}/credentials/`

Generates a new API credential for the platform. Used for initial setup and key rotation.

**Authentication:** JWT, `IsAdmin` role

**Request:** Empty body (no parameters required).

**Response `201 Created`:**
```json
{
  "id": "d4e5f6a7-b8c9-4d0e-8f1a-2b3c4d5e6f7a",
  "key_prefix": "ims_live_A1b2",
  "raw_key": "ims_live_B2c3D4e5F6g7H8i9J0k1L2m3N4o5P6q7R8s9T0U",
  "created_at": "2026-11-20T09:00:00Z",
  "note": "Store this key securely. It will not be shown again."
}
```

---

#### `GET /api/v1/platforms/{platform_id}/credentials/`

Lists all credentials for a platform (key prefix, revocation status, and dates only — never the raw key).

**Authentication:** JWT, `IsAdmin` role

**Response `200 OK`:**
```json
{
  "count": 2,
  "results": [
    {
      "id": "c3a479b1-50de-4411-9a7c-bc3e74811a43",
      "key_prefix": "ims_live_A1b2",
      "is_revoked": false,
      "created_at": "2026-11-19T10:00:00Z",
      "revoked_at": null
    }
  ]
}
```

---

#### `POST /api/v1/platforms/{platform_id}/credentials/{credential_id}/revoke/`

Revokes a specific credential. Revocation is immediate and irreversible.

**Authentication:** JWT, `IsAdmin` role

**Request:** Empty body.

**Response `200 OK`:**
```json
{
  "id": "c3a479b1-50de-4411-9a7c-bc3e74811a43",
  "is_revoked": true,
  "revoked_at": "2026-11-20T09:30:00Z"
}
```

**Errors:** `409` if the credential is already revoked.

---

### 6.4 Listing Submission

#### `POST /api/v1/listings/`

Submits a product listing with images for asynchronous fraud analysis. The API validates and stores the listing, enqueues an `AnalysisJob`, and returns immediately with `202 Accepted`.

**Authentication:** Platform API key (`X-API-Key`)  
**Content-Type:** `multipart/form-data`

**Form fields:**

| Field | Type | Required | Validation |
|---|---|---|---|
| `external_id` | string | Yes | Max 150 chars; unique per seller |
| `seller_account_ref` | string | Yes | Max 150 chars; identifies seller within this platform |
| `title` | string | Yes | Max 255 chars |
| `description` | string | No | Max 10,000 chars |
| `price` | decimal string | Yes | Positive number, max 14 digits + 4 decimal places |
| `currency` | string | Yes | 3-letter ISO 4217 code (e.g. `"KES"`) |
| `category` | string | Yes | Max 100 chars |
| `attributes` | JSON string | No | Structured product attributes for description verification (CAP 1). JSON object with any subset of: `{"brand": "...", "model": "...", "colour": "...", "condition": "...", "accessories_included": [...]}`. The more attributes provided, the more specific the CAP 1 findings. |
| `listing_created_at` | ISO 8601 | No | When the listing was originally created on your marketplace |
| `listing_updated_at` | ISO 8601 | No | When the listing was last updated |
| `seller_display_name` | string | No | Optional seller display name for moderator display only (max 255 chars; not shared across platforms) |
| `images` | file[] | Yes | 1–10 files; JPEG, PNG, or WebP; max 10 MB each; min 100×100 px |

**Response `202 Accepted`:**
```json
{
  "listing_id": "8f3b1a20-41be-4d56-b08e-9c24efb14902",
  "external_id": "wc_prod_5021",
  "job_id": "a1b2c3d4-e5f6-7890-abcd-ef1234567890",
  "status": "QUEUED",
  "poll_url": "/api/v1/jobs/a1b2c3d4-e5f6-7890-abcd-ef1234567890/",
  "submitted_at": "2026-11-19T10:00:00Z"
}
```

**Errors:**
- `400` — missing required fields or invalid field values
- `409` — `external_id` already exists for this seller (use `PUT` to resubmit)
- `422` — image file is corrupt or below minimum dimensions

**Idempotency note:** Posting a duplicate `external_id` for the same seller returns `409 CONFLICT` with the existing `listing_id` and `job_id` in the response body, so the caller can begin polling without resubmitting:
```json
{
  "error": "CONFLICT",
  "message": "This external_id already exists for this seller.",
  "existing_listing_id": "8f3b1a20-41be-4d56-b08e-9c24efb14902",
  "existing_job_id": "a1b2c3d4-e5f6-7890-abcd-ef1234567890"
}
```
To re-analyse an existing listing (e.g. after updating images), use `PUT /api/v1/listings/{listing_id}/resubmit/`. An active (QUEUED/PROCESSING) job on a resubmit returns `202` with the **existing** `job_id` — no duplicate task is created (see `docs/architecture.md` §8.6).

---

#### `PUT /api/v1/listings/{listing_id}/resubmit/`

Re-queues an existing listing for analysis. Use when a listing has been updated with new images or when the initial job failed.

**Authentication:** Platform API key — must be for the platform that owns this listing.  
**Content-Type:** `multipart/form-data` (same schema as submission; all fields optional on resubmit)

**Response `202 Accepted`:** Same schema as `POST /api/v1/listings/` with a new `job_id`.

**Errors:** `403` if the requesting platform does not own the listing.

---

#### `GET /api/v1/listings/{listing_id}/`

Retrieves listing metadata and its latest assessment if completed.

**Authentication:** Platform API key (own platform's listings only) or JWT

**Response `200 OK`:**
```json
{
  "id": "8f3b1a20-41be-4d56-b08e-9c24efb14902",
  "external_id": "wc_prod_5021",
  "title": "Sony WH-1000XM5 Wireless Headphones",
  "price": "12500.0000",
  "currency": "KES",
  "category": "Audio & Electronics",
  "status": "FLAGGED",
  "created_at": "2026-11-19T10:00:00Z",
  "latest_assessment": {
    "id": "e3a479b1-50de-4411-9a7c-bc3e74811a43",
    "risk_score": "78.45",
    "risk_tier": "HIGH",
    "recommendation": "MANUAL_REVIEW",
    "assessed_at": "2026-11-19T10:00:38Z"
  }
}
```

---

### 6.5 Analysis Job Status

#### `GET /api/v1/jobs/{job_id}/`

Polls the status of an asynchronous analysis job.

**Authentication:** Platform API key (must own the associated listing) or JWT

**Response `200 OK` (job in progress):**
```json
{
  "id": "a1b2c3d4-e5f6-7890-abcd-ef1234567890",
  "listing_id": "8f3b1a20-41be-4d56-b08e-9c24efb14902",
  "status": "PROCESSING",
  "queued_at": "2026-11-19T10:00:00Z",
  "started_at": "2026-11-19T10:00:02Z",
  "completed_at": null,
  "assessment_id": null
}
```

**Response `200 OK` (job completed):**
```json
{
  "id": "a1b2c3d4-e5f6-7890-abcd-ef1234567890",
  "listing_id": "8f3b1a20-41be-4d56-b08e-9c24efb14902",
  "status": "COMPLETED",
  "queued_at": "2026-11-19T10:00:00Z",
  "started_at": "2026-11-19T10:00:02Z",
  "completed_at": "2026-11-19T10:00:38Z",
  "assessment_id": "e3a479b1-50de-4411-9a7c-bc3e74811a43",
  "assessment_url": "/api/v1/assessments/e3a479b1-50de-4411-9a7c-bc3e74811a43/"
}
```

**Response `200 OK` (job failed):**
```json
{
  "id": "a1b2c3d4-e5f6-7890-abcd-ef1234567890",
  "status": "FAILED",
  "queued_at": "2026-11-19T10:00:00Z",
  "started_at": "2026-11-19T10:00:02Z",
  "completed_at": "2026-11-19T10:00:05Z",
  "assessment_id": null,
  "error": "Image preprocessing failed: unsupported colour profile."
}
```

**Polling guidance:** Poll at increasing intervals (e.g. 2 s, 4 s, 8 s, then every 10 s). Typical background processing time is 10–60 seconds depending on image count and server load. Platforms may also configure a webhook URL to receive push notification on completion.

---

### 6.6 Risk Assessment Retrieval

#### `GET /api/v1/assessments/{assessment_id}/`

Retrieves a completed risk assessment with full signal breakdown and evidence.

**Authentication:** Platform API key (own platform's listings only) or JWT

**Response `200 OK`:**
```json
{
  "id": "e3a479b1-50de-4411-9a7c-bc3e74811a43",
  "listing_id": "8f3b1a20-41be-4d56-b08e-9c24efb14902",
  "risk_score": "78.45",
  "risk_tier": "HIGH",
  "recommendation": "AUTO_HOLD",
  "signal_scores": {
    "description_verification": 0.85,
    "image_similarity": 0.92,
    "seller_behaviour": 0.60,
    "product_identification": 0.70,
    "forensics": 0.30,
    "shared_intelligence": 1.0
  },
  "assessed_at": "2026-11-19T10:00:38Z",
  "model_version": "v1.0.0-resnet50-clip-vit-b32",
  "evidence": [
    {
      "id": "f1a2b3c4-d5e6-7890-abcd-ef1234567891",
      "capability": "DESCRIPTION_VERIFICATION",
      "signal_type": "ATTRIBUTE_CONTRADICTED",
      "attribute_name": "condition",
      "claimed_value": "Brand new, no scratches",
      "verdict": "CONTRADICTED",
      "confidence": "0.870",
      "observed_description": "Visible crack on the lower-left corner of the screen. Surface scratches visible on rear casing.",
      "discrepancy_explanation": "The seller claims brand new condition with no scratches. The submitted image shows physical damage inconsistent with an unused item.",
      "image_reference": {
        "image_id": "22bc9910-33de-4011-88fc-1209bcfa4410",
        "sort_order": 0,
        "source": "same_platform",
        "presigned_url_path": "/api/v1/images/22bc9910-33de-4011-88fc-1209bcfa4410/presigned/",
        "image_available": true
      },
      "image_region": {
        "available": true,
        "bounding_box": {"x": 0.12, "y": 0.68, "width": 0.25, "height": 0.18},
        "description": "Lower-left screen area showing crack"
      },
      "limitations": "Assessment is based on visible surface only. Internal condition cannot be assessed from photographs."
    },
    {
      "id": "e1f2a3b4-c5d6-7890-abcd-ef1234567892",
      "capability": "DESCRIPTION_VERIFICATION",
      "signal_type": "ATTRIBUTE_NOT_VISIBLE",
      "attribute_name": "accessories_included",
      "claimed_value": "Includes charger, earphones and case",
      "verdict": "NOT_VISIBLE",
      "confidence": "0.950",
      "observed_description": "No accessories are visible in any of the submitted images.",
      "discrepancy_explanation": null,
      "image_reference": null,
      "image_region": {"available": false},
      "limitations": "NOT_VISIBLE does not mean the accessories are absent. They may not have been photographed. This finding is not evidence of fraud."
    },
    {
      "id": "a2b3c4d5-e6f7-8901-bcde-f12345678902",
      "capability": "CROSS_PLATFORM_INTELLIGENCE",
      "signal_type": "SHARED_INTELLIGENCE",
      "confidence": "1.000",
      "details": {
        "intel_record_id": "33b2a9f1-44de-4a92-8012-6b9f1d0a2c34",
        "fraud_category": "STOLEN_PHOTO",
        "first_confirmed_at": "2026-11-15T08:30:00Z",
        "source_platform_name": "Kilimani Electronics",
        "source_listing_id": null,
        "source_seller_id": null,
        "note": "Source listing and seller identifiers are not shared across platforms."
      }
    },
    {
      "id": "d1e2f3a4-b5c6-7890-abcd-ef1234567893",
      "capability": "IMAGE_SIMILARITY",
      "signal_type": "VECTOR_SIMILARITY",
      "confidence": "0.920",
      "matched_image_id": "img-uuid-previous",
      "image_reference": {
        "source": "same_platform",
        "presigned_url_path": "/api/v1/images/img-uuid-previous/presigned/",
        "image_available": true
      },
      "details": {
        "cosine_similarity": 0.921,
        "match_method": "EMBEDDING_RESNET",
        "matched_listing_id": "7a8b9c0d-e1f2-3456-789a-bcdef0123456"
      }
    },
    {
      "id": "b3c4d5e6-f7a8-9012-cdef-012345678903",
      "capability": "SELLER_BEHAVIOUR",
      "signal_type": "LISTING_VELOCITY",
      "confidence": "0.600",
      "details": {
        "listings_last_1h": 12,
        "tau_velocity": 10,
        "velocity_flag": true,
        "price_flag": true,
        "reuse_flag": false,
        "note": "Velocity flag (12 listings/hr > τ=10) and price flag (70.2% below category median) raised."
      }
    },
    {
      "id": "c4d5e6f7-a8b9-0123-def0-123456789004",
      "capability": "IMAGE_AUTHENTICITY",
      "signal_type": "FORENSICS_EXIF",
      "confidence": "0.300",
      "details": {
        "exif_software": "Adobe Photoshop 25.0",
        "ela_score": 0.42,
        "limitations": "EXIF software tags and ELA anomalies are weak indicators. This finding alone is not evidence of fraud."
      }
    }
  ]
}
```

---

#### `GET /api/v1/listings/{listing_id}/assessments/`

Lists all historical assessments for a listing (supports re-analysis history).

**Authentication:** Platform API key (own platform) or JWT  
**Query parameters:** `limit`, `cursor`

**Response `200 OK`:** Paginated list of assessment summaries (id, risk_score, risk_tier, recommendation, assessed_at).

---

### 6.7 Image Pre-Signed URL

#### `GET /api/v1/images/{image_id}/presigned/`

Generates a short-lived pre-signed URL for direct image retrieval from MinIO / S3. The API does not proxy image bytes.

**Authentication:** Platform API key (own listing's images only) or JWT

**Response `200 OK`:**
```json
{
  "image_id": "22bc9910-33de-4011-88fc-1209bcfa4410",
  "url": "https://minio.local/images/uuid/original.jpg?X-Amz-Signature=...&X-Amz-Expires=300",
  "expires_in_seconds": 300,
  "image_available": true,
  "uploaded_at": "2026-11-19T10:00:00Z",
  "expires_at": "2027-11-19T10:00:00Z"
}
```

**Response `410 Gone`** (original image deleted after one-year retention):
```json
{
  "error": "GONE",
  "message": "Original image has been deleted per the one-year retention policy.",
  "image_id": "22bc9910-33de-4011-88fc-1209bcfa4410",
  "image_available": false,
  "storage_deleted_at": "2027-11-19T02:00:00Z",
  "note": "Image fingerprints and embeddings remain available for future comparisons."
}
```

---

### 6.8 Moderation Queue

#### `GET /api/v1/moderation/queue/`

Returns flagged listings awaiting moderator review, sorted by risk score descending.

**Authentication:** JWT, `IsModerator` or `IsAdmin` role  
**Query parameters:**

| Parameter | Type | Description |
|---|---|---|
| `platform_id` | UUID | Filter by platform (admin only; moderators see assigned platforms) |
| `risk_tier` | string | Filter: `HIGH`, `MEDIUM` |
| `status` | string | Filter listing status: `FLAGGED` (default) |
| `date_from` | ISO 8601 date | Filter assessments on or after this date |
| `date_to` | ISO 8601 date | Filter assessments on or before this date |
| `limit` | integer | Page size (default 20, max 100) |
| `cursor` | string | Pagination cursor |

**Response `200 OK`:**
```json
{
  "count": 14,
  "next": null,
  "previous": null,
  "results": [
    {
      "listing_id": "8f3b1a20-41be-4d56-b08e-9c24efb14902",
      "assessment_id": "e3a479b1-50de-4411-9a7c-bc3e74811a43",
      "platform_name": "Nairobi Electronics Market",
      "external_id": "wc_prod_5021",
      "title": "Sony WH-1000XM5 Wireless Headphones",
      "price": "12500.0000",
      "currency": "KES",
      "risk_score": "78.45",
      "risk_tier": "HIGH",
      "recommendation": "MANUAL_REVIEW",
      "primary_image_url": "/api/v1/images/uuid/presigned/",
      "assessed_at": "2026-11-19T10:00:38Z",
      "latest_decision": null
    }
  ]
}
```

---

### 6.9 Moderation Decisions

#### `POST /api/v1/moderation/decisions/`

Records a human moderator's verdict on a risk assessment.

**Authentication:** JWT, `IsModerator` or `IsAdmin` role

**Request:**
```json
{
  "assessment_id": "e3a479b1-50de-4411-9a7c-bc3e74811a43",
  "outcome": "CONFIRMED_FRAUD",
  "notes": "Image confirmed stolen from a verified seller on Kilimani Electronics. Price is an extreme outlier.",
  "add_to_intelligence": true
}
```

**Fields:**

| Field | Type | Required | Values |
|---|---|---|---|
| `assessment_id` | UUID | Yes | Must be a valid assessment ID |
| `outcome` | string | Yes | `CONFIRMED_FRAUD`, `DISMISSED_LEGITIMATE`, `ESCALATED`, `NEEDS_MORE_EVIDENCE` |
| `notes` | string | No | Max 5,000 characters |
| `add_to_intelligence` | boolean | No | Default `false`; only when `outcome = CONFIRMED_FRAUD` |
| `fraud_category` | string | Required when `add_to_intelligence=true` | `STOLEN_PHOTO`, `COUNTERFEIT`, `SCAM_LISTING`, `IDENTITY_FRAUD` |
| `image_ids` | UUID[] | No | Subset of listing image UUIDs to add to intelligence; omit for all images |

**Response `201 Created`:**
```json
{
  "id": "58c30b22-92a1-4ee1-b0f3-8b7c3d2e1a90",
  "assessment_id": "e3a479b1-50de-4411-9a7c-bc3e74811a43",
  "outcome": "CONFIRMED_FRAUD",
  "added_to_intelligence": true,
  "intel_records_created": 2,
  "decided_at": "2026-11-19T10:05:00Z"
}
```

**Behaviour on `add_to_intelligence: true`:** For each `ListingImage` in the assessed listing, a `FraudIntelligenceRecord` is created using the image's `phash` and `dhash`. No seller PII is included.

**Errors:** `404` if `assessment_id` does not exist; `403` if the moderator is not authorised for this platform.

---

#### `GET /api/v1/moderation/decisions/{decision_id}/`

Retrieves a specific moderation decision.

**Authentication:** JWT, `IsModerator` or `IsAdmin` role

**Response `200 OK`:**
```json
{
  "id": "58c30b22-92a1-4ee1-b0f3-8b7c3d2e1a90",
  "assessment_id": "e3a479b1-50de-4411-9a7c-bc3e74811a43",
  "moderator": {
    "id": "d1e2f3a4-b5c6-7890-abcd-ef1234567890",
    "username": "moderator_alice"
  },
  "outcome": "CONFIRMED_FRAUD",
  "notes": "Image confirmed stolen...",
  "added_to_intelligence": true,
  "decided_at": "2026-11-19T10:05:00Z"
}
```

---

#### `GET /api/v1/assessments/{assessment_id}/decisions/`

Lists all moderation decisions recorded against an assessment (supports appeal and re-review history).

**Authentication:** JWT, `IsModerator` or `IsAdmin` role  
**Response `200 OK`:** Paginated list of decision summaries.

---

### 6.10 Evidence Retrieval

#### `GET /api/v1/assessments/{assessment_id}/evidence/`

Lists all evidence items for a specific assessment.

**Authentication:** Platform API key (own platform) or JWT

**Response `200 OK`:** Paginated list of evidence objects (same schema as the `evidence` array in the assessment detail endpoint).

---

#### `GET /api/v1/evidence/{evidence_id}/`

Retrieves a single evidence item.

**Authentication:** Platform API key (own platform) or JWT

---

### 6.11 Shared Fraud Intelligence

#### `GET /api/v1/intelligence/lookup/`

Checks whether a perceptual hash matches any confirmed fraud record in the shared intelligence repository.

**Authentication:** Platform API key (`X-API-Key`)  
**Query parameters:**

| Parameter | Type | Required | Description |
|---|---|---|---|
| `phash` | string | Yes (or `dhash`) | 16-char hex pHash to look up |
| `dhash` | string | No | 16-char hex dHash for secondary check |
| `hamming_threshold` | integer | No | Hamming distance tolerance (default: 10, max: 20) |

**Response `200 OK` (match found):**
```json
{
  "query_phash": "a1f0c3d4e8b91234",
  "match_found": true,
  "hamming_distance": 3,
  "records": [
    {
      "id": "33b2a9f1-44de-4a92-8012-6b9f1d0a2c34",
      "fraud_category": "STOLEN_PHOTO",
      "confirmed_at": "2026-11-15T08:30:00Z",
      "source_platform_name": "Nairobi Electronics Market"
    }
  ]
}
```

**Response `200 OK` (no match):**
```json
{
  "query_phash": "a1f0c3d4e8b91234",
  "match_found": false,
  "records": []
}
```

**Privacy note:** The response never includes seller name, email, IP address, buyer data, or any customer PII. Only fraud category, confirmation date, and source platform name are returned.

---

#### `GET /api/v1/intelligence/`

Lists all fraud intelligence records. For administrative review only.

**Authentication:** JWT, `IsAdmin` role  
**Query parameters:** `fraud_category`, `source_platform_id`, `date_from`, `date_to`, `limit`, `cursor`

**Response `200 OK`:** Paginated list of `FraudIntelligenceRecord` summaries.

---

### 6.12 Health Checks

#### `GET /api/v1/health/`

Basic liveness check. Returns 200 if the Django application is running.

**Authentication:** None

**Response `200 OK`:**
```json
{
  "status": "ok",
  "timestamp": "2026-11-19T10:00:00Z"
}
```

---

#### `GET /api/v1/health/ready/`

Readiness check. Returns 200 only if PostgreSQL and Redis are reachable.

**Authentication:** None

**Response `200 OK`:**
```json
{
  "status": "ready",
  "checks": {
    "database": "ok",
    "redis": "ok"
  },
  "timestamp": "2026-11-19T10:00:00Z"
}
```

**Response `503 Service Unavailable`** if any check fails:
```json
{
  "status": "degraded",
  "checks": {
    "database": "ok",
    "redis": "error: connection refused"
  }
}
```

---

### 6.13 Moderator Platform Assignments (admin only)

#### `POST /api/v1/admin/moderator-assignments/`

Assigns a moderator to a platform. Admin-only.

**Authentication:** JWT, `IsAdmin` role

**Request:**
```json
{
  "moderator_id": "d1e2f3a4-b5c6-7890-abcd-ef1234567890",
  "platform_id": "9b1deb4d-3b7d-4bad-9bdd-2b0d7b3dcb6d",
  "role": "REVIEWER"
}
```

**Response `201 Created`:**
```json
{
  "id": "e2f3a4b5-c6d7-8901-abcd-ef1234567891",
  "moderator_id": "d1e2f3a4-b5c6-7890-abcd-ef1234567890",
  "platform_id": "9b1deb4d-3b7d-4bad-9bdd-2b0d7b3dcb6d",
  "role": "REVIEWER",
  "assigned_at": "2026-11-20T10:00:00Z",
  "revoked_at": null
}
```

**Errors:** `409` if an active assignment (revoked_at IS NULL) already exists for this moderator-platform pair.

---

#### `GET /api/v1/admin/moderator-assignments/`

Lists assignments, optionally filtered by `moderator_id` or `platform_id`.

**Authentication:** JWT, `IsAdmin` role

---

#### `POST /api/v1/admin/moderator-assignments/{assignment_id}/revoke/`

Revokes an assignment. The moderator immediately loses access to that platform's moderation queue.

**Authentication:** JWT, `IsAdmin` role  
**Response `200 OK`:** Updated assignment with `revoked_at` set.

---

#### `GET /api/v1/platforms/{platform_id}/webhook-deliveries/{delivery_id}/attempts/`

Lists the individual delivery attempts (up to 5) for a webhook delivery, including response status codes, failure reasons, and latencies.

**Authentication:** JWT, `IsAdmin` role

**Response `200 OK`:**
```json
{
  "count": 2,
  "results": [
    {
      "attempt_number": 1,
      "attempted_at": "2026-11-19T10:00:45Z",
      "response_status_code": 500,
      "failure_reason": "NON_2XX_RESPONSE",
      "latency_ms": 1240
    },
    {
      "attempt_number": 2,
      "attempted_at": "2026-11-19T10:00:52Z",
      "response_status_code": 200,
      "failure_reason": null,
      "latency_ms": 310
    }
  ]
}
```

---

## 7. Webhook Delivery (Outbound)

### 7.1 Signing Architecture

**The platform inbound API key cannot be used to sign outbound webhooks.** The inbound API key is stored only as an HMAC-SHA256 digest in `platform_credentials.hashed_key`; the original raw value is irrecoverable. Using it for webhook signing would require storing the raw key, which contradicts the security design.

The solution is a **separate webhook signing secret** per credential record:

- Generated at the same time as the inbound API key (or when a webhook URL is first configured).
- Stored **encrypted at rest** in `platform_credentials.encrypted_webhook_secret` using field-level encryption.
- Returned to the platform exactly once at creation or rotation (prefixed `ims_whs_`).
- Never returned in any subsequent API response.
- Revoked when the parent `PlatformCredential` is revoked.

The platform uses this secret to verify inbound webhook signatures. It never sends this secret anywhere.

### 7.2 Credential Endpoints for Webhook Secret

#### `POST /api/v1/platforms/{platform_id}/credentials/`

Response now includes both the API key and the webhook signing secret:

```json
{
  "id": "d4e5f6a7-b8c9-4d0e-8f1a-2b3c4d5e6f7a",
  "key_prefix": "ims_live_A1b2",
  "raw_api_key": "ims_live_A1b2C3d4E5f6G7h8I9j0K1l2M3n4O5p6Q7r8S9T",
  "webhook_secret_prefix": "ims_whs_B2c",
  "raw_webhook_secret": "ims_whs_B2c3D4e5F6g7H8i9J0k1L2m3N4o5P6q7R8s9T0U",
  "created_at": "2026-11-20T09:00:00Z",
  "note": "Store both values securely. Neither will be shown again."
}
```

#### `POST /api/v1/platforms/{platform_id}/credentials/{credential_id}/rotate-webhook-secret/`

Rotates the webhook signing secret without revoking the inbound API key. Used when the secret is suspected to have been compromised.

**Authentication:** JWT, `IsAdmin` role  
**Request:** Empty body.

**Response `200 OK`:**
```json
{
  "credential_id": "d4e5f6a7-b8c9-4d0e-8f1a-2b3c4d5e6f7a",
  "webhook_secret_prefix": "ims_whs_B2c",
  "raw_webhook_secret": "ims_whs_C3d4E5f6G7h8I9j0K1l2M3n4O5p6Q7r8S9T0U1V",
  "rotated_at": "2026-11-21T10:00:00Z",
  "grace_period_ends_at": "2026-11-22T10:00:00Z",
  "note": "The previous secret remains valid for verification for 24 hours. Store the new secret securely."
}
```

**24-hour rotation grace period:** The previous secret is retained (encrypted) in `platform_credentials.previous_encrypted_webhook_secret` and remains valid for platform-side signature verification for 24 hours after `rotated_at`. The system signs all new outbound deliveries with the **new** secret. Platforms should accept signatures from either secret during the grace window, then discard the old secret after `grace_period_ends_at`. The old secret is cleared from the database when the grace period expires.

### 7.3 Webhook Request Format

When a platform has a `webhook_url` configured and an `AnalysisJob` completes, the system sends a `POST` request to that URL.

**Method:** `POST`  
**Content-Type:** `application/json`  
**Timeout:** 5 seconds (connection + read combined). No response within 5 seconds is treated as a failed attempt with `failure_reason = 'TIMEOUT'`.  
**Headers:**

```http
Content-Type: application/json
X-Image Similarity-Event: assessment.completed
X-Image Similarity-Event-ID: 33b2a9f1-44de-4a92-8012-6b9f1d0a2c34
X-Image Similarity-Delivery-ID: 58c30b22-92a1-4ee1-b0f3-8b7c3d2e1a90
X-Image Similarity-Timestamp: 1795082438
X-Image Similarity-Signature: sha256=<hmac_hex>
```

**Signature construction:**

```
signed_payload = X-Image Similarity-Timestamp + "." + raw_request_body
signature = HMAC-SHA256(key=raw_webhook_secret, msg=signed_payload)
X-Image Similarity-Signature: sha256=<hex(signature)>
```

**Signatures are computed fresh on every delivery attempt**, immediately before the HTTP request is dispatched — using the current Unix timestamp at that moment. Signatures are **never stored** in `webhook_deliveries` and **never reused** between retry attempts. This ensures that retries at +125 s, +625 s etc. carry a fresh timestamp and pass the receiver's 5-minute replay window. The DFD Process 8.0 creates the `WebhookDelivery` record with the payload snapshot; it does **not** pre-compute or store the signature.

**Platform-side verification procedure:**

1. Extract `X-Image Similarity-Timestamp` and `X-Image Similarity-Signature` headers.
2. Reject if timestamp is older than 5 minutes.
3. Reconstruct `signed_payload = timestamp + "." + raw_body`.
4. Compute `expected = HMAC-SHA256(webhook_secret, signed_payload)`.
5. Compare `expected` to the received signature using a constant-time comparison function.
6. Reject if they do not match.

**Duplicate event handling:** Use `X-Image Similarity-Event-ID` as an idempotency key. If a platform receives the same `event_id` twice (possible during retry after the platform's server returned a non-2xx but actually processed the event), it should acknowledge with `200` and discard the duplicate.

**Webhook payload:**
```json
{
  "event": "assessment.completed",
  "event_id": "33b2a9f1-44de-4a92-8012-6b9f1d0a2c34",
  "delivery_id": "58c30b22-92a1-4ee1-b0f3-8b7c3d2e1a90",
  "timestamp": "2026-11-19T10:00:38Z",
  "job_id": "a1b2c3d4-e5f6-7890-abcd-ef1234567890",
  "listing_id": "8f3b1a20-41be-4d56-b08e-9c24efb14902",
  "external_id": "wc_prod_5021",
  "assessment_id": "e3a479b1-50de-4411-9a7c-bc3e74811a43",
  "risk_score": "78.45",
  "risk_tier": "HIGH",
  "recommendation": "MANUAL_REVIEW",
  "assessed_at": "2026-11-19T10:00:38Z"
}
```

### 7.4 Delivery Reliability

Delivery tracking is stored in the `webhook_deliveries` table with per-attempt detail in `webhook_delivery_attempts` (see `docs/database-schema.md` Sections 3.13 and 3.16).

**A maximum of 5 total attempts** are made per delivery, with exponential backoff between failures:

| Attempt | Delay after previous failure |
|---|---|
| 1 (initial) | Immediate |
| 2 | 5 seconds |
| 3 | 25 seconds |
| 4 | 125 seconds |
| 5 | 625 seconds |

After the **5th** failed attempt, `webhook_deliveries.status` is set to `'DEAD'`. Dead deliveries are visible to admins and can be manually re-queued. Every attempt — success or failure — is recorded as a `WebhookDeliveryAttempt` row with the response status code, failure reason, and latency.

**Request timeout:** Each attempt uses a **5-second combined connection and read timeout**. No response within 5 seconds counts as a failed attempt with `failure_reason = 'TIMEOUT'`.

**Failure condition:** Any HTTP status code outside 200–299, a connection error, a DNS resolution failure, or a timeout. HTTP 3xx redirects are not followed (see Section 7.5 for redirect restrictions).

**Successful delivery:** Any HTTP 2xx response within the timeout window, regardless of response body.

**Retention:** Delivery payloads and attempt records are retained for **30 days**, then purged by a Celery Beat cleanup task (KDPA data-minimisation — payloads contain listing titles and risk metadata that must not accumulate indefinitely).

**Duplicate-event protection:** `X-Image Similarity-Event-ID` is a unique idempotency key. If a platform receives the same `event_id` twice (possible when a retry is dispatched after the platform processed the event but before its 2xx response arrived), it should acknowledge with `200` and discard the duplicate.

#### `POST /api/v1/platforms/{platform_id}/webhook-deliveries/{delivery_id}/retry/`

Manually re-queues a dead webhook delivery.

**Authentication:** JWT, `IsAdmin` role  
**Response `200 OK`:** `{ "delivery_id": "...", "status": "PENDING", "next_attempt_at": "..." }`

#### `GET /api/v1/platforms/{platform_id}/webhook-deliveries/`

Lists webhook delivery history for a platform, newest first.

**Authentication:** JWT, `IsAdmin` role  
**Query parameters:** `status`, `date_from`, `date_to`, `limit`, `cursor`

### 7.5 Webhook Security Controls

The following checks are performed before every outbound webhook request to prevent SSRF attacks:

1. **DNS resolution + connection pinning:** The `webhook_url` hostname is resolved at delivery time (not at registration time, to handle dynamic DNS). The resolved IP address is checked against the blocklist. **The HTTP connection is then established to that resolved IP directly** — the hostname is pinned for the duration of the request to prevent DNS-rebinding attacks where the name resolves differently at connection time than at validation time.
2. **Private IP blocklist:** Requests to RFC 1918 addresses (10.0.0.0/8, 172.16.0.0/12, 192.168.0.0/16), loopback (127.0.0.0/8), link-local (169.254.0.0/16), and IPv6 equivalents are rejected with `delivery_status=DEAD` and an error note.
3. **No redirects:** HTTP redirects (3xx) are not followed. If the webhook URL returns a redirect, the delivery fails.
4. **HTTPS only:** Webhook URLs must use the `https://` scheme. `http://` URLs are rejected at registration time (see Section 6.2 platform creation validation).
5. **Port restrictions:** Only port 443 (HTTPS) and port 8443 are permitted. Non-standard ports are rejected at registration.
6. **Timeout:** 10-second combined connection and read timeout. This prevents slow-loris-style resource exhaustion.

These controls are enforced in the Celery webhook delivery task, not at the NGINX layer, because the checks depend on runtime DNS resolution.

---

## 8. Input Validation Summary

| Field | Rule |
|---|---|
| Image file types | JPEG, PNG, WebP only (validated by magic bytes, not file extension) |
| Image file size | Maximum 10 MB per image |
| Image dimensions | Minimum 100 × 100 pixels |
| Images per listing | 1 to 10 |
| `price` | Positive decimal; `DECIMAL(14,4)` = 10 digits before decimal point, 4 after (total 14 digits) |
| `currency` | 3-letter ISO 4217 code |
| `external_id` | Max 150 characters; unique per seller (not globally unique) |
| `email` | Valid email, max 254 characters; used as the login identifier |
| `title` | 1–255 characters, non-empty |
| `description` | Max 10,000 characters |
| `hamming_threshold` | Integer 1–20 |
| UUID path parameters | Valid RFC 4122 UUID; return `404` if not found |

---

## 9. Permission Matrix

| Endpoint | Platform API Key | Moderator JWT | Admin JWT |
|---|---|---|---|
| `POST /auth/token/` | ✗ | ✓ | ✓ |
| `POST /auth/token/refresh/` | ✗ | ✓ | ✓ |
| `POST /auth/token/verify/` | ✗ | ✓ | ✓ |
| `POST /auth/logout/` | ✗ | ✓ | ✓ |
| `POST /platforms/` | ✗ | ✗ | ✓ |
| `GET /platforms/` | ✗ | ✗ | ✓ |
| `GET /platforms/{id}/` | ✗ | ✗ | ✓ |
| `PATCH /platforms/{id}/` | ✗ | ✗ | ✓ |
| `POST /platforms/{id}/credentials/` | ✗ | ✗ | ✓ |
| `GET /platforms/{id}/credentials/` | ✗ | ✗ | ✓ |
| `POST /platforms/{id}/credentials/{id}/revoke/` | ✗ | ✗ | ✓ |
| `POST /platforms/{id}/credentials/{id}/rotate-webhook-secret/` | ✗ | ✗ | ✓ |
| `POST /listings/` | ✓ (own platform) | ✗ | ✗ |
| `PUT /listings/{id}/resubmit/` | ✓ (own platform) | ✗ | ✗ |
| `GET /listings/{id}/` | ✓ (own platform) | ✓ | ✓ |
| `GET /listings/{id}/assessments/` | ✓ (own platform) | ✓ | ✓ |
| `GET /jobs/{id}/` | ✓ (own platform) | ✓ | ✓ |
| `GET /assessments/{id}/` | ✓ (own platform, evidence redacted) | ✓ (full) | ✓ (full) |
| `GET /assessments/{id}/evidence/` | ✓ (own platform, redacted) | ✓ | ✓ |
| `GET /evidence/{id}/` | ✓ (own platform, redacted) | ✓ | ✓ |
| `GET /images/{id}/presigned/` | ✓ (own platform's images only) | ✓ | ✓ |
| `GET /moderation/queue/` | ✗ | ✓ (assigned platforms) | ✓ (all) |
| `POST /moderation/decisions/` | ✗ | ✓ (assigned platforms) | ✓ |
| `GET /moderation/decisions/{id}/` | ✗ | ✓ (assigned platforms) | ✓ |
| `GET /assessments/{id}/decisions/` | ✗ | ✓ (assigned platforms) | ✓ |
| `GET /intelligence/lookup/` | ✓ | ✓ | ✓ |
| `GET /intelligence/` | ✗ | ✗ | ✓ |
| `POST /admin/moderator-assignments/` | ✗ | ✗ | ✓ |
| `GET /admin/moderator-assignments/` | ✗ | ✗ | ✓ |
| `POST /admin/moderator-assignments/{id}/revoke/` | ✗ | ✗ | ✓ |
| `GET /platforms/{id}/webhook-deliveries/` | ✗ | ✗ | ✓ |
| `GET /platforms/{id}/webhook-deliveries/{id}/attempts/` | ✗ | ✗ | ✓ |
| `POST /platforms/{id}/webhook-deliveries/{id}/retry/` | ✗ | ✗ | ✓ |
| `DELETE /admin/sellers/{id}/` | ✗ | ✗ | ✓ |
| `GET /health/` | None required | None required | None required |
| `GET /health/ready/` | None required | None required | None required |

**Evidence redaction for platform API keys:** `matched_image_id`, `matched_image_url`, `source_listing_id`, and `source_platform_name` are omitted from `VECTOR_SIMILARITY` and `SHARED_INTELLIGENCE` evidence items when the caller is a platform API key — platforms never see other platforms' data, and cross-platform presigned image URLs would 403 anyway. Moderators and admins receive the full payload.

---

## 10. API Consistency Notes

- All monetary values (`price`, `offered_price`, `category_median`) are returned as decimal strings (e.g. `"12500.0000"`) to avoid JSON floating-point precision loss.
- All `confidence` and signal score values are returned as decimal strings with 3 decimal places.
- `risk_score` is returned as a decimal string with 2 decimal places.
- Timestamps are always UTC ISO 8601 with a `Z` suffix.
- All UUIDs in request bodies are validated before processing; malformed UUIDs return `400`.
- Endpoints returning a single object return `404` if not found — they never return an empty list.
- The `assessment_id` in `POST /moderation/decisions/` must correspond to a listing the authenticated moderator is authorised to review; mismatched scope returns `403`, not `404`, to avoid information leakage.
