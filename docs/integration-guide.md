# Image Similarity — Third-Party Marketplace Integration Guide

**Project:** Image Similarity — AI-Powered Image Similarity and Cross-Platform Fraud Detection System for E-Commerce Security  
**Author:** Emmanuel Kibet (P01/0339/2023)  
**Institution:** Mama Ngina University College | Department of Computer Science  
**Document Version:** 1.0  
**Audience:** External marketplace engineering teams integrating with Image Similarity  
**Status:** Specification — Not yet implemented.

---

## 1. Overview

This guide explains how an independent third-party online marketplace integrates with Image Similarity. It covers the complete integration lifecycle from platform registration through listing submission, result consumption, evidence retrieval, moderator reporting, and cross-platform intelligence handling.

**What Image Similarity does for your marketplace:**

Image Similarity is an external fraud detection service. You submit product listings to it. It analyses the listings using six AI-powered capabilities and returns a structured assessment with evidence. Your marketplace displays the findings to your moderation team and decides what action to take. Image Similarity never automatically bans sellers or removes listings — that responsibility remains with your marketplace.

**What you need to build:**

1. A registration step (one time, with the Image Similarity administrator).
2. An API client that submits listings on creation and update events.
3. A webhook receiver that accepts assessment results.
4. A moderator interface that displays Image Similarity findings.
5. An outcome submission that sends your moderation decision back to Image Similarity.

---

## 2. Integration Architecture

```mermaid
sequenceDiagram
    participant MP as Your Marketplace
    participant IS as Image Similarity API
    participant Worker as IS Background Worker
    participant Mod as Your Moderator

    MP->>IS: POST /api/v1/listings/ (listing + images)
    IS-->>MP: 202 Accepted { job_id, listing_id }
    IS->>Worker: Enqueue analysis job
    Worker->>Worker: Analyse (CAP 1–6)
    Worker->>IS: Write RiskAssessment + Evidence
    IS->>MP: POST webhook: assessment.completed
    MP->>IS: GET /api/v1/assessments/{id}/ (full report)
    MP->>Mod: Display findings to moderator
    Mod->>MP: Record decision
    MP->>IS: POST /api/v1/moderation/decisions/ (outcome)
    IS->>IS: Update intelligence records
```

---

## 3. Platform Onboarding

### 3.1 Registration Process

Marketplace registration is performed by the Image Similarity administrator. This is a one-time setup step.

**Step 1 — Contact the Image Similarity administrator.**

Provide the following information:

| Field | Description | Example |
|---|---|---|
| `name` | Your marketplace's display name | "Nairobi Electronics Market" |
| `slug` | URL-safe machine identifier (lowercase, hyphens) | "nairobi-electronics" |
| `webhook_url` | Your HTTPS endpoint for receiving results | `https://your-domain.com/webhooks/imgsim` |
| `contact_email` | Technical contact for integration support | `dev-team@your-domain.com` |

**Requirements for `webhook_url`:**
- Must use HTTPS (not HTTP).
- Must be publicly accessible (not `localhost` or a private IP).
- Must respond to POST requests within 5 seconds.
- Must return an HTTP 2xx status code on successful receipt.

**Step 2 — Receive your credentials.**

The administrator calls `POST /api/v1/platforms/` and returns:

```json
{
  "id": "9b1deb4d-3b7d-4bad-9bdd-2b0d7b3dcb6d",
  "name": "Nairobi Electronics Market",
  "slug": "nairobi-electronics",
  "status": "ACTIVE",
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

**You receive two secrets:**
1. `raw_api_key` — used in the `X-API-Key` header to authenticate your API requests to Image Similarity.
2. `raw_webhook_secret` — used to verify that incoming webhook POST requests from Image Similarity are genuine.

**Store both secrets immediately and securely.** They are shown exactly once and cannot be retrieved later. If lost, you must rotate credentials (see §3.3).

### 3.2 Credential Storage Requirements

- Store secrets in your environment's secret management system (e.g. AWS Secrets Manager, HashiCorp Vault, environment variables).
- Never commit secrets to source control.
- Never log secrets.
- Never include secrets in client-side code or browser-accessible files.
- The `raw_api_key` is used server-to-server only. Your end users must never see it.

### 3.3 Credential Rotation

If you believe your API key has been compromised:

1. Call `POST /api/v1/platforms/{platform_id}/credentials/` to generate a new credential. You receive a new `raw_api_key` and `raw_webhook_secret`.
2. Update your environment with the new secrets.
3. Call `POST /api/v1/platforms/{platform_id}/credentials/{old_id}/revoke/` to revoke the old credential.
4. For webhook secret rotation only, call `POST /api/v1/platforms/{platform_id}/credentials/{credential_id}/rotate-webhook-secret/`. The old secret remains valid for verification for 24 hours (grace period) while you update your systems.

---

## 4. Authentication

### 4.1 API Key Authentication

All API requests from your marketplace to Image Similarity use your `raw_api_key` in the `X-API-Key` header.

```http
POST /api/v1/listings/ HTTP/1.1
Host: api.imgsim.local
Content-Type: multipart/form-data; boundary=---boundary
X-API-Key: ims_live_A1b2C3d4E5f6G7h8I9j0K1l2M3n4O5p6Q7r8S9T
```

The key format is `ims_live_` followed by 43 base64url characters (256 bits of entropy).

**What your API key grants:**
- Submit listings and images for your platform.
- Retrieve assessments and evidence for your platform's listings.
- Poll job status for your submissions.
- Query the shared intelligence repository.
- Receive webhook deliveries.

**What your API key does not grant:**
- Access to any other platform's listings, assessments, or seller data.
- Access to the moderator decision queue (this requires a JWT moderator account).
- Moderation decision submission (requires a JWT moderator account or explicit platform permission).

### 4.2 Rate Limits

| Limit | Value |
|---|---|
| Requests per minute (per API key) | 60 |
| Listing submissions per minute | 20 |
| Image uploads per listing | 1–10 |
| Maximum image size | 10 MB |

Exceeded limits return `429 Too Many Requests` with a `Retry-After` header.

### 4.3 Request Idempotency

Listing submissions are idempotent per `external_id` per seller. Submitting the same `external_id` while a job is active returns the existing `job_id`. Use `PUT /api/v1/listings/{id}/resubmit/` to re-analyse an existing listing after updates.

---

## 5. Submitting a Listing

### 5.1 When to Submit

Submit a listing to Image Similarity when:
- A new listing is created on your marketplace.
- A listing's images, description, price, or key attributes are updated.
- You have reason to request re-analysis of an existing listing.

### 5.2 Listing Submission Endpoint

**`POST /api/v1/listings/`**

Content-Type: `multipart/form-data`

**Required fields:**

| Field | Type | Description |
|---|---|---|
| `external_id` | string | Your marketplace's listing identifier (e.g. `"wc_prod_5021"`). Unique per seller on your platform. |
| `seller_account_ref` | string | Your platform-local seller identifier (e.g. `"merchant_49"`). |
| `title` | string | Product listing title |
| `price` | decimal string | Offered price (e.g. `"12500.00"`) |
| `currency` | string | ISO 4217 currency code (e.g. `"KES"`) |
| `category` | string | Product category (e.g. `"Audio & Electronics"`) |
| `images` | file[] | 1–10 images. JPEG, PNG, or WebP. Max 10 MB each. Min 100×100 px. |

**Optional fields:**

| Field | Type | Description |
|---|---|---|
| `description` | string | Full product description (max 10,000 characters) |
| `attributes` | JSON string | Structured product attributes (see §5.3) |
| `listing_created_at` | ISO 8601 | When the listing was created on your marketplace |
| `listing_updated_at` | ISO 8601 | When the listing was last updated |
| `seller_display_name` | string | Seller display name (for moderator display only, max 255 chars) |

**Image validation:** Images are validated by magic bytes (file header bytes), not file extension. Accepted MIME types: `image/jpeg`, `image/png`, `image/webp`. Files that fail magic byte validation are rejected with `422 Unprocessable Image`.

### 5.3 Product Attributes

For best CAP 1 (description verification) performance, submit structured attributes separately from the description prose:

```json
{
  "brand": "Samsung",
  "model": "Galaxy S23 Ultra",
  "colour": "Phantom Black",
  "condition": "Brand New",
  "storage_capacity": "256GB",
  "accessories_included": ["charger", "earphones", "case"]
}
```

Pass this as a JSON string in the `attributes` form field. Attributes are stored in `Listing.attributes` JSONB and used by CAP 1 for structured claim verification.

### 5.4 Example Submission (curl)

```bash
curl -X POST https://api.imgsim.local/api/v1/listings/ \
  -H "X-API-Key: ims_live_A1b2C3d4E5f6G7h8I9j0K1l2M3n4O5p6Q7r8S9T" \
  -F "external_id=wc_prod_5021" \
  -F "seller_account_ref=merchant_49" \
  -F "title=Samsung Galaxy S23 Ultra - Phantom Black 256GB" \
  -F "description=Brand new sealed box. Includes charger, earphones and case. No scratches." \
  -F "attributes={\"brand\":\"Samsung\",\"model\":\"Galaxy S23 Ultra\",\"colour\":\"Phantom Black\",\"condition\":\"Brand New\",\"accessories_included\":[\"charger\",\"earphones\",\"case\"]}" \
  -F "price=85000.00" \
  -F "currency=KES" \
  -F "category=Smartphones" \
  -F "images=@product_front.jpg" \
  -F "images=@product_back.jpg"
```

### 5.5 Submission Response (202 Accepted)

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

Your integration must store `listing_id` and `job_id`. You need `listing_id` to retrieve assessments. You need `job_id` to poll for completion.

---

## 6. Receiving Results

### 6.1 Option A — Webhook (Recommended)

When analysis completes, Image Similarity sends a POST to your registered `webhook_url`.

**Webhook request headers:**

```http
POST /webhooks/imgsim HTTP/1.1
Content-Type: application/json
X-ImageSim-Event: assessment.completed
X-ImageSim-Event-ID: 33b2a9f1-44de-4a92-8012-6b9f1d0a2c34
X-ImageSim-Delivery-ID: 58c30b22-92a1-4ee1-b0f3-8b7c3d2e1a90
X-ImageSim-Timestamp: 1795082438
X-ImageSim-Signature: sha256=<hmac_hex>
```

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

**Verifying the webhook signature:**

```python
import hmac, hashlib, time

def verify_webhook(request_body: bytes, timestamp: str, received_signature: str, webhook_secret: str) -> bool:
    # Reject if timestamp is older than 5 minutes
    if abs(time.time() - int(timestamp)) > 300:
        return False
    signed_payload = f"{timestamp}.{request_body.decode('utf-8')}"
    expected = hmac.new(
        webhook_secret.encode('utf-8'),
        signed_payload.encode('utf-8'),
        hashlib.sha256
    ).hexdigest()
    return hmac.compare_digest(f"sha256={expected}", received_signature)
```

**Deduplication:** Use `X-ImageSim-Event-ID` as an idempotency key. If you receive the same `event_id` twice (possible during retries), acknowledge with `200` and ignore the duplicate.

**Your webhook endpoint must return HTTP 2xx within 5 seconds.** Image Similarity retries failed deliveries up to 5 times with exponential backoff (5s, 25s, 125s, 625s after each failure).

### 6.2 Option B — Polling

If you cannot receive webhooks, poll for job status:

```
GET /api/v1/jobs/{job_id}/
X-API-Key: ims_live_...
```

**Poll with increasing intervals:** 2s, 4s, 8s, 10s, 10s... Typical background processing time is 10–60 seconds.

**Terminal states:** `COMPLETED`, `FAILED`, `CANCELLED`. Poll until a terminal state is reached.

---

## 7. Retrieving the Full Assessment

After receiving a webhook (or a `COMPLETED` job status), retrieve the full assessment:

```
GET /api/v1/assessments/{assessment_id}/
X-API-Key: ims_live_...
```

### 7.1 Full Assessment Response

```json
{
  "id": "e3a479b1-50de-4411-9a7c-bc3e74811a43",
  "listing_id": "8f3b1a20-41be-4d56-b08e-9c24efb14902",
  "external_id": "wc_prod_5021",
  "platform_listing_ref": "merchant_49 / wc_prod_5021",
  "risk_score": "78.45",
  "risk_tier": "HIGH",
  "recommendation": "MANUAL_REVIEW",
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
  "findings": [
    {
      "finding_id": "f1a2b3c4-d5e6-7890-abcd-ef1234567890",
      "capability": "DESCRIPTION_VERIFICATION",
      "attribute_name": "condition",
      "claimed_value": "Brand new, no scratches",
      "verdict": "CONTRADICTED",
      "confidence": 0.87,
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
        "description": "Lower-left screen area"
      },
      "limitations": "Assessment is based on visible surface only. Internal condition cannot be assessed."
    },
    {
      "finding_id": "b3c4d5e6-f7a8-9012-cdef-012345678903",
      "capability": "IMAGE_SIMILARITY",
      "similarity_type": "NEAR_DUPLICATE",
      "confidence": 0.920,
      "match_method": "EMBEDDING_RESNET",
      "source": "same_platform",
      "matched_image_id": "img-uuid-previous",
      "matched_listing_id": "7a8b9c0d-e1f2-3456-789a-bcdef0123456",
      "details": {
        "cosine_similarity": 0.921,
        "note": "Near-duplicate of image previously submitted under listing 7a8b9c0d."
      }
    },
    {
      "finding_id": "a2b3c4d5-e6f7-8901-bcde-f12345678902",
      "capability": "CROSS_PLATFORM_INTELLIGENCE",
      "match_type": "PHASH_MATCH",
      "confidence": 1.0,
      "intel_record_id": "33b2a9f1-44de-4a92-8012-6b9f1d0a2c34",
      "fraud_category": "STOLEN_PHOTO",
      "first_confirmed_at": "2026-11-15T08:30:00Z",
      "source_platform_name": "Kilimani Electronics",
      "source_listing_id": null,
      "source_seller_id": null,
      "note": "Source listing and seller identifiers are not shared across platforms."
    },
    {
      "finding_id": "c4d5e6f7-a8b9-0123-def0-123456789004",
      "capability": "SELLER_BEHAVIOUR",
      "confidence": 0.60,
      "details": {
        "listings_last_1h": 12,
        "tau_velocity": 10,
        "velocity_flag": true,
        "price_flag": true,
        "reuse_flag": false,
        "note": "Velocity flag: 12 listings/hr exceeds threshold of 10. Price flag: 70.2% below category median."
      }
    },
    {
      "finding_id": "d5e6f7a8-b9c0-1234-ef01-234567890005",
      "capability": "IMAGE_AUTHENTICITY",
      "confidence": 0.30,
      "indicators": [
        {
          "type": "EXIF_SOFTWARE_TAG",
          "value": "Adobe Photoshop 25.0",
          "severity": "LOW",
          "note": "Image was processed with Photoshop. This is common and is not independently evidence of fraud."
        }
      ],
      "limitations": "These are probabilistic indicators. Confirmed manipulation cannot be established from EXIF data alone."
    }
  ]
}
```

### 7.2 Assessment Status Values

| `status` in job | Meaning |
|---|---|
| `QUEUED` | Waiting to be picked up by a worker |
| `PROCESSING` | Worker is running the analysis |
| `COMPLETED` | Assessment is available |
| `FAILED` | Processing failed; partial assessment may exist |
| `CANCELLED` | Cancelled before processing began |

---

## 8. Retrieving Images for Moderation

### 8.1 Same-Platform Images

For images submitted by your platform, generate a pre-signed URL:

```
GET /api/v1/images/{image_id}/presigned/
X-API-Key: ims_live_...
```

Response:
```json
{
  "image_id": "22bc9910-33de-4011-88fc-1209bcfa4410",
  "url": "https://storage.imgsim.local/images/uuid/original.jpg?X-Amz-Signature=...&X-Amz-Expires=300",
  "expires_in_seconds": 300,
  "image_available": true
}
```

The URL is valid for 300 seconds. After the one-year original-image retention period expires, `image_available` will be `false` and the endpoint returns `410 Gone`.

### 8.2 Cross-Platform Images

You cannot retrieve images submitted by other platforms. `image_reference.source = "cross_platform"` entries in findings do not expose image content. The finding describes what was observed; your moderator cannot view the original source image from another platform.

### 8.3 Displaying Image Regions

If a finding includes `image_region.bounding_box`, your moderator interface should overlay the bounding box on the displayed image:

```json
"bounding_box": {"x": 0.12, "y": 0.68, "width": 0.25, "height": 0.18}
```

Values are normalised (0.0–1.0) relative to image dimensions. Convert to pixels: `pixel_x = x * image_width_px`.

---

## 9. Moderator Display Requirements

Your moderator interface should display the following for each flagged listing:

| Element | Source | Notes |
|---|---|---|
| Listing title and external ID | Your own system | |
| Risk score and tier badge | `assessment.risk_score`, `risk_tier` | Colour code: HIGH=red, MEDIUM=amber, LOW=green |
| Recommendation | `assessment.recommendation` | APPROVE / MANUAL_REVIEW / AUTO_HOLD |
| Per-finding cards | `assessment.findings[]` | One card per finding |
| Finding capability | `finding.capability` | Show which of the six capabilities generated it |
| Verdict (CAP 1) | `finding.verdict` | CONSISTENT / CONTRADICTED / NOT_VISIBLE / UNCERTAIN |
| Exact claim checked | `finding.claimed_value` | Show verbatim |
| Observed description | `finding.observed_description` | Show verbatim |
| Discrepancy explanation | `finding.discrepancy_explanation` | Show verbatim |
| Confidence | `finding.confidence` | Show as percentage or progress bar |
| Image with region overlay | Pre-signed URL + bounding_box | Overlay box on image if available |
| Limitations note | `finding.limitations` | Always show alongside the finding |
| Intelligence matches | Findings with `capability = CROSS_PLATFORM_INTELLIGENCE` | Show source platform name and fraud category |
| Signal score breakdown | `assessment.signal_scores` | Optional; useful for analyst view |

**Important:** Always display the `limitations` field alongside every finding. Never present a finding as a confirmed fact without showing its limitations and confidence.

---

## 10. Submitting a Moderation Outcome

After your moderator reviews the assessment and makes a decision, submit the outcome to Image Similarity:

```
POST /api/v1/moderation/decisions/
Authorization: Bearer <moderator_jwt_token>
```

> **Note:** Moderation decision submission requires a JWT moderator account, not a platform API key. Your integration must have at least one moderator user account provisioned by the Image Similarity administrator.

**Request:**
```json
{
  "assessment_id": "e3a479b1-50de-4411-9a7c-bc3e74811a43",
  "outcome": "CONFIRMED_FRAUD",
  "notes": "Screen crack is clearly visible in image. Price 70% below market. Velocity flag confirmed.",
  "add_to_intelligence": true,
  "fraud_category": "STOLEN_PHOTO",
  "image_ids": ["22bc9910-33de-4011-88fc-1209bcfa4410"]
}
```

**Outcome values:**

| Value | Meaning |
|---|---|
| `CONFIRMED_FRAUD` | Your moderator has confirmed this listing is fraudulent |
| `DISMISSED_LEGITIMATE` | Your moderator has reviewed and determined the listing is legitimate |
| `ESCALATED` | Needs senior review; remains in queue |
| `NEEDS_MORE_EVIDENCE` | Cannot decide yet; returned for further review |

When `outcome = CONFIRMED_FRAUD` and `add_to_intelligence = true`:
- Image Similarity creates `FraudIntelligenceRecord` entries from the specified image fingerprints.
- These records help protect other participating platforms without sharing your seller's identity.
- Other platforms will see the intelligence match but will not see your listing ID, seller ID, or image file.

---

## 11. Error Handling

### 11.1 Standard Error Response

```json
{
  "error": "VALIDATION_ERROR",
  "message": "Human-readable description.",
  "detail": {
    "field_name": ["Specific validation message."]
  }
}
```

### 11.2 Error Codes Your Integration Must Handle

| HTTP Status | Error Code | Your Action |
|---|---|---|
| 400 | VALIDATION_ERROR | Fix the request and retry |
| 401 | AUTHENTICATION_REQUIRED | Check your API key; request is not reaching the authenticated endpoint |
| 403 | PERMISSION_DENIED | Your API key is valid but cannot access this resource |
| 404 | NOT_FOUND | The listing_id or assessment_id does not exist in your platform scope |
| 409 | CONFLICT | Duplicate external_id; retrieve the existing listing_id from the response |
| 410 | GONE | Image has been deleted (past one-year retention); do not retry |
| 413 | REQUEST_TOO_LARGE | Reduce image file size or count |
| 422 | UNPROCESSABLE_IMAGE | Image failed validation; check format, size, dimensions |
| 429 | RATE_LIMITED | Backoff and retry after `Retry-After` seconds |
| 500 | INTERNAL_ERROR | Retry with exponential backoff; alert if persistent |
| 503 | SERVICE_UNAVAILABLE | Image Similarity dependency is down; retry after a delay |

### 11.3 Retry Strategy

For transient errors (429, 500, 503):

```
attempt 1: immediate
attempt 2: +2s
attempt 3: +4s
attempt 4: +8s
attempt 5: +16s
→ if still failing: alert and queue for manual retry
```

For 409 CONFLICT: do not retry — read the `existing_listing_id` from the error body and use that ID.

---

## 12. Cross-Platform Intelligence — What Your Integration Receives

When Image Similarity finds a match against intelligence contributed by another platform, the finding in your assessment looks like this:

```json
{
  "finding_id": "a2b3c4d5-e6f7-8901-bcde-f12345678902",
  "capability": "CROSS_PLATFORM_INTELLIGENCE",
  "match_type": "PHASH_MATCH",
  "confidence": 1.0,
  "intel_record_id": "33b2a9f1-44de-4a92-8012-6b9f1d0a2c34",
  "fraud_category": "STOLEN_PHOTO",
  "first_confirmed_at": "2026-11-15T08:30:00Z",
  "last_observed_at": "2026-11-18T14:22:00Z",
  "source_platform_name": "Kilimani Electronics",
  "source_listing_id": null,
  "source_seller_id": null,
  "note": "Source listing and seller identifiers are not shared across platforms."
}
```

**What you can tell your moderator:**
- An image in this listing matched a confirmed fraudulent image seen on another participating marketplace.
- The fraud was confirmed on 15 November 2026.
- The fraud type is STOLEN_PHOTO.

**What you cannot tell your moderator:**
- The other platform's listing ID (not disclosed).
- The other platform's seller identity (not disclosed).
- The other platform's image URL (not disclosed).

This design protects the privacy of sellers on other platforms while still giving your moderators actionable intelligence.

---

## 13. Data You Store About Your Sellers

Image Similarity stores the minimum necessary information about your sellers:

| Field | Stored By Image Similarity | Shared Across Platforms |
|---|---|---|
| `seller_account_ref` | Yes, platform-scoped | No |
| `seller_display_name` | Yes, platform-scoped | No |
| Seller email address | No | No |
| Seller real name | No | No |
| Seller IP address | No | No |
| Buyer information | No | No |

Seller data is scoped to your platform. No other platform can query your sellers. When a seller's data is requested for deletion, follow the procedure in `docs/architecture.md` §14.6.

---

## 14. Testing Your Integration

### 14.1 Sandbox Environment

The development Docker Compose environment is the sandbox for integration testing. Configure it with your test platform credentials. The sandbox contains no production data.

### 14.2 Test Submission Checklist

- [ ] Submit a valid listing with 1 image → receives `202 Accepted` with `job_id`
- [ ] Submit a listing with an invalid image (wrong MIME) → receives `422`
- [ ] Submit a listing with duplicate `external_id` → receives `409` with `existing_listing_id`
- [ ] Poll `GET /api/v1/jobs/{job_id}/` until `COMPLETED`
- [ ] Receive webhook at your endpoint → verify signature
- [ ] Retrieve full assessment with findings
- [ ] Request pre-signed URL for an image
- [ ] Submit a moderation decision (`CONFIRMED_FRAUD`)
- [ ] Submit a second listing with the same image → verify SHARED_INTELLIGENCE finding appears

### 14.3 Webhook Testing

To test your webhook endpoint locally during development, use a tool such as `ngrok` to expose a local HTTPS endpoint:

```bash
ngrok http 8080
# Copy the https://xxxx.ngrok.io URL and register it as your webhook_url
```

---

## 15. Security Checklist for Your Integration

| Requirement | Why |
|---|---|
| Store API key in a secret manager, not in code | Key theft compromises your platform's data |
| Verify webhook signatures on every request | Prevents replay attacks and forged webhooks |
| Validate `X-ImageSim-Timestamp` within ±5 minutes | Prevents replay attacks with old requests |
| Deduplicate on `X-ImageSim-Event-ID` | Prevents double-processing on retries |
| Return 2xx only after successfully processing the webhook | Ensures failed processing is retried |
| Do not expose `assessment_id` or `listing_id` to end users | These are internal references |
| Rate limit your own webhook endpoint | Prevents resource exhaustion from Image Similarity retries |
| Store `raw_webhook_secret` separately from `raw_api_key` | Separate revocation paths |

---

## 16. Complete API Reference for Integrators

The following endpoints are available to platform API key holders. For the full endpoint reference including authentication flows and moderator endpoints, see `docs/api-specification.md`.

| Method | Path | Purpose |
|---|---|---|
| POST | `/api/v1/listings/` | Submit a new listing for analysis |
| PUT | `/api/v1/listings/{id}/resubmit/` | Re-analyse an existing listing |
| GET | `/api/v1/listings/{id}/` | Retrieve listing metadata and latest assessment |
| GET | `/api/v1/listings/{id}/assessments/` | List all historical assessments for a listing |
| GET | `/api/v1/jobs/{job_id}/` | Poll analysis job status |
| GET | `/api/v1/assessments/{id}/` | Retrieve full assessment with findings |
| GET | `/api/v1/assessments/{id}/evidence/` | List evidence items for an assessment |
| GET | `/api/v1/images/{id}/presigned/` | Retrieve pre-signed URL for an image |
| GET | `/api/v1/intelligence/lookup/` | Query shared fraud intelligence by pHash |
| GET | `/api/v1/health/` | Liveness check |
| GET | `/api/v1/health/ready/` | Readiness check (database + redis) |

---

## 17. Frequently Asked Questions

**Q: Can I submit listings in bulk?**  
A: Submit listings one at a time. Rate limits apply per API key (60 req/min). For bulk migration scenarios, contact the Image Similarity administrator to arrange elevated limits for the migration period.

**Q: How long does analysis take?**  
A: Typical background processing time is 10–60 seconds per listing (1 image on CPU). With multiple images or under load, it may be longer. Use webhooks rather than polling for efficiency.

**Q: What happens if my webhook endpoint is down?**  
A: Image Similarity retries up to 5 times with exponential backoff (5s, 25s, 125s, 625s, 3125s). If all 5 attempts fail, the delivery is marked DEAD. Retrieve the assessment via `GET /api/v1/assessments/{id}/` or use the admin retry endpoint. Deliveries are retained for 30 days.

**Q: Can I retrieve images submitted by other platforms?**  
A: No. Cross-platform image access is never permitted. Your API key can only retrieve pre-signed URLs for images submitted by your platform.

**Q: What if an image fails to process?**  
A: If a signal module fails during processing, the signal is set to `None` and a `SIGNAL_UNAVAILABLE` finding explains the failure. The job still completes with a partial assessment. The recommendation is forced to `MANUAL_REVIEW` when any signal is unavailable.

**Q: How do I handle the one-year image deletion?**  
A: After one year, pre-signed URL requests return `410 Gone`. Evidence reports retain the `image_id` reference with `image_available: false`. Your moderator interface should display a tombstone placeholder. The finding text, verdicts, and fingerprints remain available.

**Q: My seller wants their data deleted. What do I do?**  
A: Contact the Image Similarity administrator with the `seller_account_ref`. The administrator follows the soft-delete procedure described in `docs/database-schema.md §9.3`. Image Similarity deletes seller personal data while retaining anonymised moderation records for audit purposes.
