# REST API Specification (v1)

**Project:** Image Similarity — AI-Powered Image Similarity and Cross-Platform Fraud Detection System for E-Commerce Security  
**Author:** Emmanuel Kibet (P01/0339/2023)  
**Document Version:** 2.0  

---

## 1. Overview

**Base URL (development):** `http://localhost:8000/api/v1/`  
**Base URL (production):** `https://<host>/api/v1/`

All request and response bodies use `application/json` unless the endpoint accepts file uploads, which use `multipart/form-data`. All timestamps are ISO 8601 UTC strings (e.g. `"2026-11-19T10:00:00Z"`). UUIDs follow RFC 4122 format.

---

## 2. Authentication

The API enforces two independent authentication mechanisms. Every endpoint requires exactly one of them.

### 2.1 JWT Authentication (dashboard users)

Used by human moderators and administrators accessing the React dashboard.

```http
Authorization: Bearer <access_token>
```

Tokens are obtained from `POST /api/v1/auth/token/`. The access token expires after **15 minutes**. The refresh token expires after **7 days**. In production, the refresh token is stored in an `httpOnly` cookie; it is never stored in `localStorage`.

### 2.2 Platform API-Key Authentication (machine-to-machine)

Used by integrated marketplaces (WooCommerce plugin, demo store) submitting listings.

```http
X-API-Key: nxk_live_<base64url-encoded-random-bytes>
```

The raw key is returned exactly once at credential creation and never stored in the database. Only an HMAC-SHA256 digest is stored. Keys are prefixed with `nxk_live_` for readability in logs. Each platform may hold multiple active credentials to support zero-downtime rotation.

**Key format:** `nxk_live_` + 43-character base64url string (256 bits of entropy).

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

List endpoints use cursor-based pagination by default.

```json
{
  "count": 142,
  "next": "/api/v1/moderation/queue/?cursor=cD0yMDI2",
  "previous": null,
  "results": [ ... ]
}
```

The `limit` query parameter controls page size (default: 20, max: 100).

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
| `422` | `UNPROCESSABLE_IMAGE` | Image file is structurally invalid |
| `429` | `RATE_LIMITED` | Rate limit exceeded |
| `500` | `INTERNAL_ERROR` | Unexpected server error |

---

## 6. Endpoints

---

### 6.1 Authentication Endpoints

#### `POST /api/v1/auth/token/`

Obtains a JWT access and refresh token pair.

**Authentication:** None  
**Rate limit:** Standard anonymous

**Request:**
```json
{
  "username": "moderator_alice",
  "password": "s3cur3P@ss!"
}
```

**Response `200 OK`:**
```json
{
  "access": "<jwt_access_token>",
  "refresh": "<jwt_refresh_token>"
}
```

**Errors:** `401` if credentials are invalid.

---

#### `POST /api/v1/auth/token/refresh/`

Exchanges a valid refresh token for a new access token.

**Authentication:** None (refresh token in body or `httpOnly` cookie)

**Request:**
```json
{
  "refresh": "<jwt_refresh_token>"
}
```

**Response `200 OK`:**
```json
{
  "access": "<new_jwt_access_token>"
}
```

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
  "webhook_url": "https://nairobielectronics.co.ke/wp-json/nexora/v1/webhook"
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
    "key_prefix": "nxk_live_",
    "raw_key": "nxk_live_A1b2C3d4E5f6G7h8I9j0K1l2M3n4O5p6Q7r8S9",
    "note": "Store this key securely. It will not be shown again."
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
  "webhook_url": "https://nairobielectronics.co.ke/wp-json/nexora/v1/webhook",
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
  "key_prefix": "nxk_live_",
  "raw_key": "nxk_live_B2c3D4e5F6g7H8i9J0k1L2m3N4o5P6q7R8s9T0",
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
      "key_prefix": "nxk_live_A1b2",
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

**Idempotency note:** Resubmitting an existing `external_id` for the same seller returns `409`. To re-analyse an existing listing, use the resubmit endpoint.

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
    "risk_score": "84.20",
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
  "risk_score": "84.20",
  "risk_tier": "HIGH",
  "recommendation": "MANUAL_REVIEW",
  "signal_scores": {
    "visual_similarity": 0.92,
    "shared_intelligence": 1.0,
    "seller_behaviour": 0.85,
    "text_consistency": 0.72,
    "forensics": 0.30
  },
  "assessed_at": "2026-11-19T10:00:38Z",
  "model_version": "v1.0.0-resnet50-clip-vit-b32",
  "evidence": [
    {
      "id": "f1a2b3c4-d5e6-7890-abcd-ef1234567891",
      "signal_type": "VECTOR_SIMILARITY",
      "confidence": "0.920",
      "matched_image_id": "22bc9910-33de-4011-88fc-1209bcfa4410",
      "matched_image_url": "/api/v1/images/22bc9910-33de-4011-88fc-1209bcfa4410/presigned/",
      "details": {
        "cosine_similarity": 0.921,
        "model": "ResNet50",
        "source_listing_id": "7a8b9c0d-e1f2-3456-789a-bcdef0123456",
        "source_platform_name": "Kilimani Electronics"
      }
    },
    {
      "id": "a2b3c4d5-e6f7-8901-bcde-f12345678902",
      "signal_type": "SHARED_INTELLIGENCE",
      "confidence": "1.000",
      "matched_image_id": null,
      "details": {
        "intel_record_id": "33b2a9f1-44de-4a92-8012-6b9f1d0a2c34",
        "fraud_category": "STOLEN_PHOTO",
        "confirmed_at": "2026-11-15T08:30:00Z"
      }
    },
    {
      "id": "b3c4d5e6-f7a8-9012-cdef-012345678903",
      "signal_type": "PRICE_ANOMALY",
      "confidence": "0.850",
      "matched_image_id": null,
      "details": {
        "offered_price": 12500.0,
        "category_median": 42000.0,
        "deviation_percentage": -70.2,
        "z_score": -3.4
      }
    },
    {
      "id": "c4d5e6f7-a8b9-0123-def0-123456789004",
      "signal_type": "TEXT_MISMATCH",
      "confidence": "0.720",
      "matched_image_id": null,
      "details": {
        "clip_cosine_similarity": 0.28,
        "threshold": 0.50,
        "note": "Visual content does not align with the listing title and description."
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
  "expires_in_seconds": 300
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
      "risk_score": "84.20",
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
| `add_to_intelligence` | boolean | No | Default `false`; only applicable when `outcome = CONFIRMED_FRAUD` |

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

## 7. Webhook Delivery (Outbound)

When a platform has a `webhook_url` configured and an `AnalysisJob` completes, the system sends a `POST` request to that URL.

**Method:** `POST`  
**Content-Type:** `application/json`  
**Signature header:** `X-Nexora-Signature: sha256=<hmac_hex>` — HMAC-SHA256 of the request body using the platform's raw API key (which the platform retains). The platform should verify this signature before trusting the payload.

**Webhook payload:**
```json
{
  "event": "assessment.completed",
  "job_id": "a1b2c3d4-e5f6-7890-abcd-ef1234567890",
  "listing_id": "8f3b1a20-41be-4d56-b08e-9c24efb14902",
  "external_id": "wc_prod_5021",
  "assessment_id": "e3a479b1-50de-4411-9a7c-bc3e74811a43",
  "risk_score": "84.20",
  "risk_tier": "HIGH",
  "recommendation": "MANUAL_REVIEW",
  "assessed_at": "2026-11-19T10:00:38Z"
}
```

Webhook delivery uses a simple retry policy: up to 3 attempts with exponential backoff (5 s, 25 s, 125 s). Failures are logged in `AnalysisJob.error_detail`.

---

## 8. Input Validation Summary

| Field | Rule |
|---|---|
| Image file types | JPEG, PNG, WebP only (validated by magic bytes, not file extension) |
| Image file size | Maximum 10 MB per image |
| Image dimensions | Minimum 100 × 100 pixels |
| Images per listing | 1 to 10 |
| `price` | Positive decimal; max 14 digits total with 4 decimal places |
| `currency` | 3-letter ISO 4217 code |
| `external_id` | Max 150 characters; unique per seller |
| `title` | 1–255 characters, non-empty |
| `description` | Max 10,000 characters |
| `hamming_threshold` | Integer 1–20 |
| UUID path parameters | Valid RFC 4122 UUID; return `404` if not found |

---

## 9. Permission Matrix

| Endpoint | Platform API Key | Moderator JWT | Admin JWT |
|---|---|---|---|
| `POST /auth/token/` | — | ✓ | ✓ |
| `POST /platforms/` | ✗ | ✗ | ✓ |
| `GET /platforms/` | ✗ | ✗ | ✓ |
| `PATCH /platforms/{id}/` | ✗ | ✗ | ✓ |
| `POST /platforms/{id}/credentials/` | ✗ | ✗ | ✓ |
| `POST /platforms/{id}/credentials/{id}/revoke/` | ✗ | ✗ | ✓ |
| `POST /listings/` | ✓ (own platform) | ✗ | ✓ |
| `GET /listings/{id}/` | ✓ (own platform) | ✓ | ✓ |
| `GET /jobs/{id}/` | ✓ (own platform) | ✓ | ✓ |
| `GET /assessments/{id}/` | ✓ (own platform) | ✓ | ✓ |
| `GET /images/{id}/presigned/` | ✓ (own platform) | ✓ | ✓ |
| `GET /moderation/queue/` | ✗ | ✓ | ✓ |
| `POST /moderation/decisions/` | ✗ | ✓ | ✓ |
| `GET /intelligence/lookup/` | ✓ | ✓ | ✓ |
| `GET /intelligence/` | ✗ | ✗ | ✓ |
| `GET /health/` | ✓ | ✓ | ✓ |
| `GET /health/ready/` | ✓ | ✓ | ✓ |

---

## 10. API Consistency Notes

- All monetary values (`price`, `offered_price`, `category_median`) are returned as decimal strings (e.g. `"12500.0000"`) to avoid JSON floating-point precision loss.
- All `confidence` and signal score values are returned as decimal strings with 3 decimal places.
- `risk_score` is returned as a decimal string with 2 decimal places.
- Timestamps are always UTC ISO 8601 with a `Z` suffix.
- All UUIDs in request bodies are validated before processing; malformed UUIDs return `400`.
- Endpoints returning a single object return `404` if not found — they never return an empty list.
- The `assessment_id` in `POST /moderation/decisions/` must correspond to a listing the authenticated moderator is authorised to review; mismatched scope returns `403`, not `404`, to avoid information leakage.
