# Image Similarity — Six Core Capabilities Specification

**Project:** Image Similarity — AI-Powered Image Similarity and Cross-Platform Fraud Detection System for E-Commerce Security  
**Author:** Emmanuel Kibet (P01/0339/2023)  
**Institution:** Mama Ngina University College | Department of Computer Science  
**Document Version:** 1.0  
**Status:** Specification — Not yet implemented. All capability descriptions define intended behaviour.

---

## 1. What Image Similarity Does

Image Similarity is an independent, AI-powered, cross-platform fraud detection and product listing verification service. It helps online marketplaces identify suspicious listings, misleading product descriptions, suspicious seller behaviour, reused images, possible image manipulation, and related fraudulent activity across all participating platforms.

Image Similarity operates as an **external intelligence and verification service**. It does not replace the marketplace's own listing system, authentication infrastructure, payment processing, or moderation team. A participating marketplace submits listing information to Image Similarity through an authorised integration. Image Similarity analyses the information, generates a structured assessment, and returns its findings to the marketplace. The marketplace retains full responsibility for its own listings, moderation decisions, and enforcement actions.

Image Similarity provides **evidence-based findings** — it does not declare a seller fraudulent. It provides structured, explained, human-readable evidence for a human moderator to evaluate.

---

## 2. The Six Core Capabilities

```mermaid
flowchart TD
    CAP1["CAP 1 — Image-to-Description Verification\n★ PRIMARY CAPABILITY ★"]
    CAP2["CAP 2 — Product Identification and Recognition"]
    CAP3["CAP 3 — Seller and Listing Behaviour Analysis"]
    CAP4["CAP 4 — Image-to-Image Comparison"]
    CAP5["CAP 5 — Image Authenticity and Manipulation Analysis"]
    CAP6["CAP 6 — Cross-Platform Fraud Intelligence"]
    RISK["Central Risk Assessment Engine\nCombines all six signals → Structured Report"]

    CAP1 -->|"primary signal (weight 0.30)"| RISK
    CAP2 -->|"product context (weight 0.15)"| RISK
    CAP3 -->|"behaviour signal (weight 0.15)"| RISK
    CAP4 -->|"similarity signal (weight 0.20)"| RISK
    CAP5 -->|"forensic signal (weight 0.10)"| RISK
    CAP6 -->|"intelligence signal (weight 0.10)"| RISK
    RISK --> REPORT["Moderator Report\nEvidence · Risk Score · Recommendations"]
```

> **Note on signal weights:** The weights above are initial defaults derived from the academic prototype. They are stored in `ModelVersion.risk_weights` and must be calibrated on a representative dataset before use in production. The existing prototype weights (`visual_similarity: 0.35`, `shared_intelligence: 0.25`, `seller_behaviour: 0.15`, `text_consistency: 0.15`, `forensics: 0.10`) describe the original five-signal design. The expanded six-capability design redistributes these weights to reflect the new primary capability structure. Calibration is required.

---

## 3. Capability 1 — Image-to-Description Verification (PRIMARY)

### 3.1 Purpose

This is Image Similarity's **primary detection function**. The system compares what the seller has written in the product description and listing attributes against what can actually be observed in the submitted product images. It identifies descriptions that appear inconsistent with or contradicted by the visual evidence.

### 3.2 What It Examines

For each submitted listing, the system examines visually verifiable claims:

| Attribute Category | Example Claims | Verifiable From Image? |
|---|---|---|
| **Product category** | "iPhone 15 Pro" | Partially — form factor visible |
| **Brand** | "Samsung Galaxy", "Nike" | Partially — logos sometimes visible |
| **Product model** | "MacBook Pro M3 16-inch" | Partially — chassis design, keyboard layout |
| **Colour** | "Space Grey", "Midnight Blue" | Yes — dominant colour visible |
| **Visible condition** | "Brand new", "Excellent condition" | Yes — scratches, cracks, wear visible |
| **Visible damage** | "No scratches", "Screen intact" | Yes — physical damage visible |
| **Visible accessories** | "Includes charger and earphones" | Partially — if shown in photo |
| **Quantity** | "Includes 2 units" | Partially — count visible if shown |
| **Size/dimensions** | "Large", "12-inch" | Partially — relative scale |
| **Material** | "Leather case" | Partially — texture sometimes visible |

### 3.3 Verdict System

For every attribute claim examined, the system produces one of four verdicts:

| Verdict | Meaning | Example |
|---|---|---|
| `CONSISTENT` | Available visual evidence supports the claim | Seller says "black phone"; image shows a black phone |
| `CONTRADICTED` | Available visual evidence appears to conflict with the claim | Seller says "no scratches"; image shows a visible crack across the screen |
| `NOT_VISIBLE` | Submitted images do not provide enough evidence to verify the claim | Seller says "includes charger"; charger not visible in any submitted image |
| `UNCERTAIN` | Model cannot reach a sufficiently reliable conclusion | Colour is ambiguous under unusual lighting |

**Critical constraints:**
- `NOT_VISIBLE` **does not mean** the claim is false. Not seeing an accessory in a photo does not prove it is absent.
- A photograph cannot establish hidden attributes: storage capacity, ownership history, software status, internal hardware condition, or authenticity certificates.
- The system must never invent findings or present uncertain model outputs as established facts.
- Every `CONTRADICTED` verdict requires a minimum confidence threshold before it is reported to the moderator (calibrated on the evaluation dataset).

### 3.4 Evidence Structure

Every attribute finding must include:

```json
{
  "finding_id": "f1a2b3c4-d5e6-7890-abcd-ef1234567890",
  "capability": "DESCRIPTION_VERIFICATION",
  "attribute_name": "condition",
  "claimed_value": "Brand new, no scratches",
  "verdict": "CONTRADICTED",
  "confidence": 0.87,
  "observed_description": "A visible crack is present on the lower-left corner of the screen. Surface scratches are visible on the rear casing.",
  "discrepancy_explanation": "The seller claims the item is brand new with no scratches. The submitted image shows a cracked screen and surface scratches inconsistent with an unused condition.",
  "image_reference": {
    "image_id": "img-uuid-001",
    "sort_order": 0,
    "source": "same_platform"
  },
  "image_region": {
    "available": true,
    "bounding_box": {"x": 0.12, "y": 0.68, "width": 0.25, "height": 0.18},
    "description": "Lower-left screen area showing crack"
  },
  "limitations": "Assessment is based on visible surface only. Internal condition cannot be assessed from photographs.",
  "first_observed_at": "2026-11-19T10:00:38Z"
}
```

### 3.5 AI/ML Approach (Intended Design)

**Intended implementation (not yet built):**

The primary verification capability requires a vision-language model that can:
1. Parse structured attribute claims from the listing text.
2. Extract visual features relevant to each claimed attribute from each submitted image.
3. Compare extracted visual evidence against the textual claim.
4. Produce a verdict and confidence score.
5. Identify the image region supporting the finding, where possible.

**Candidate approaches:**
- **CLIP-based zero-shot classification:** Use CLIP to encode both the textual claim and the image, compute cosine similarity, and threshold to produce verdicts. This is the approach used in the existing `consistency_service.py`. It provides a coarse text-image alignment score but does not produce attribute-specific findings or identify contradicted claims with explanations.
- **Vision-Language Model (VLM) with structured prompting:** A model such as LLaVA, GPT-4V, or a fine-tuned CLIP variant can be prompted with the specific attribute claim and asked to assess the image. This produces more specific findings but requires careful prompt engineering and confidence calibration.
- **Attribute-specific classifiers:** For high-value attributes (condition assessment, colour verification), dedicated classifiers trained on e-commerce images can provide higher precision than general-purpose models.

**Current implementation status:** The existing `consistency_service.py` computes a single CLIP cosine similarity score between the full listing text and the primary image. This produces the `text_consistency` signal (weight 0.15 in the current risk formula). It does **not** produce per-attribute verdicts, contradicted findings with explanations, or bounding-box evidence regions. Full CAP 1 implementation requires the additional work described in §3.5 above.

### 3.6 Limitations

- The system examines only what is visible in submitted photographs. Product condition beyond the visible surface is not assessable.
- Image quality, angle, and lighting affect reliability. Claims must be calibrated against expected CLIP score distributions for the domain.
- The system cannot verify ownership, payment history, warranty status, or any claim requiring external verification.
- Non-English descriptions require language-specific calibration (see OPEN-04 in `docs/requirements-traceability.md`).

---

## 4. Capability 2 — Product Identification and Recognition

### 4.1 Purpose

Image Similarity must identify what product is depicted in submitted images and recognise it under varied photographic conditions (angle, background, lighting, distance, cropping). This supports description verification and image comparison.

### 4.2 Three Distinct Identification Levels

The system must distinguish:

| Level | What It Means | Evidence Required | AI Approach |
|---|---|---|---|
| **Same product category** | Both are smartphones | Visual category classification | ResNet-50 / CLIP classification |
| **Same product model** | Both are Samsung Galaxy S23 Ultra | Model-specific visual features | CLIP zero-shot or fine-tuned classifier |
| **Potentially same physical item** | Both are likely the same individual phone | Identical unique physical characteristics | Region-based matching, distinctive marks |

**Critical constraint:** Recognising two items as the same **model** does not imply they are the same **physical item**. The system must not assert physical-item identity unless there is specific distinguishing visual evidence (identical scratches, markings, stickers, or unique imperfections).

### 4.3 Use Cases

- Verifying that the submitted product matches the claimed category and model.
- Identifying when the same physical item (or strongly similar item) appears in multiple listings across one or more platforms.
- Supporting image-to-image comparison (CAP 4) with product context.

### 4.4 Technical Approach

| Task | Method | Confidence Note |
|---|---|---|
| Category classification | ResNet-50 feature extraction + category classifier | High for distinct categories |
| Model identification | CLIP zero-shot: `"a photo of a Samsung Galaxy S23 Ultra"` | Moderate — depends on visual distinctiveness |
| Physical-item matching | Region-based feature comparison (ORB/SIFT keypoints or fine-grained CNN features on distinctive regions) | Low reliability for clean, undamaged items; higher for items with unique markings |

### 4.5 Current Implementation Status

The existing `embedding_service.py` extracts ResNet-50 2048-dim embeddings suitable for category and model similarity. Physical-item identity from images alone is not reliably achievable with the current implementation. Product identification results feed into both the description verification pipeline (CAP 1) and the image comparison pipeline (CAP 4).

---

## 5. Capability 3 — Seller and Listing Behaviour Analysis

### 5.1 Purpose

Analyse seller and listing patterns to identify potentially suspicious behaviour that, in combination with other signals, may indicate fraudulent activity.

### 5.2 Signals Computed

| Signal | Computation | Flag Threshold | Note |
|---|---|---|---|
| **Listing velocity** | Count of listings by this seller (platform-scoped) in the past 1 hour, excluding the current listing | > τ_velocity (initial: 10/hr) | A new seller with one listing has no velocity history — do not flag |
| **Price anomaly** | Deviation from median price of same-platform, same-category, same-currency listings in the last 30 days | > 65% below median | Requires minimum 10 comparable listings; otherwise signal is `None` |
| **Cross-account image reuse** | Hamming distance ≤ τ_phash to a pHash held by a different seller across any platform | Any match | Reuse within the same seller is not flagged |
| **Listing change patterns** | Sudden price changes, repeated resubmissions, rapid category changes | Configurable | Stored in listing history; not yet implemented |
| **Multi-account patterns** | Same image pHash across multiple seller accounts on the same platform | Any match | Platform-scoped first; cross-platform with authorised intel |

### 5.3 Required Seller Information

| Field | Required/Optional | Purpose |
|---|---|---|
| `seller_account_ref` | Required | Platform-local seller identifier |
| `seller_display_name` | Optional | For moderator display only |
| Listing history | Derived | Computed from past submissions |
| Price history | Derived | Category price distribution |

### 5.4 Missing History Handling

A new seller with no history produces no velocity or price anomaly signals. Missing signals are recorded as `None` (not 0.0) in `signal_scores`. The risk aggregator redistributes the weight of `None` signals proportionally. A listing with only one suspicious signal (e.g. price anomaly) must not be automatically flagged as HIGH risk.

### 5.5 False Positive Reduction

- A new seller alone is not evidence of fraud.
- An unusual price alone is not evidence of fraud.
- Each signal requires a minimum confidence and a threshold before contributing to the risk score.
- Thresholds are calibrated on the evaluation dataset, not set arbitrarily.

---

## 6. Capability 4 — Image-to-Image Comparison

### 6.1 Purpose

Identify images that are duplicates, near-duplicates, or visually related to previously seen images. This is an **additional** detection capability, not the system's primary function.

### 6.2 Detection Methods

| Method | Use Case | Strength | Limitation |
|---|---|---|---|
| **pHash (DCT)** | Exact and near-exact duplicates | Fast, O(1) lookup | Fails on >30% crop, large rotation |
| **dHash (gradient)** | Brightness/contrast variants | Complementary to pHash | Same limitations as pHash |
| **ResNet-50 embeddings** | Near-duplicate detection under crop, resize, rotation | Robust to geometric transforms | Cannot distinguish same model vs same item |
| **CLIP visual embeddings** | Semantic similarity across product categories | Cross-modal capability | Does not locate specific duplicates reliably |
| **Region-based matching** | Same physical item with partial overlap | Potential for item-level identity | High computational cost; not yet implemented |

### 6.3 Similarity Scoring

A similarity match between two images produces:
- Similarity type: `EXACT_DUPLICATE`, `NEAR_DUPLICATE`, `SAME_MODEL_CLASS`, `RELATED`
- Similarity score (0.0–1.0)
- Match method: `PHASH`, `EMBEDDING_RESNET`, `EMBEDDING_CLIP`
- Source listing reference (redacted for cross-platform callers per privacy rules)

**Critical constraint:** A similarity match alone does not establish fraud. The same product can legitimately be sold by multiple legitimate sellers. Similarity is one signal among six that feeds the risk engine.

### 6.4 Current Implementation Status

pHash, dHash, and ResNet-50 embedding extraction are designed in `phash_service.py` and `embedding_service.py`. FAISS `IndexIDMap2(IndexFlatIP(2048))` is specified for the similarity search index. These are not yet implemented in code (see implementation status in `docs/project-plan.md`).

---

## 7. Capability 5 — Image Authenticity and Manipulation Analysis

### 7.1 Purpose

Examine submitted images for indicators of manipulation, compositing, or other editing that may indicate the image does not accurately represent the described product.

### 7.2 Detection Methods

| Method | What It Detects | Reliability | Limitation |
|---|---|---|---|
| **EXIF metadata analysis** | Editing software signatures (Photoshop, GIMP, Canva), GPS data, timestamps | Low-to-moderate | EXIF is easily stripped; absence of metadata does not prove manipulation |
| **Error Level Analysis (ELA)** | JPEG compression inconsistencies from compositing | Low-to-moderate | Known false positives on legitimately edited images; PNG/WebP not applicable |
| **Visual inconsistency** | Lighting discontinuities, shadow mismatches, resolution artefacts | Low | Requires VLM-level reasoning; not yet implemented |
| **AI image detection** | Probability that an image was AI-generated | Low | No reliable general-purpose detector exists; not claimed |

### 7.3 Verdict Boundaries

- Suspicious image characteristics ≠ confirmed manipulation.
- Missing EXIF metadata alone is not evidence of fraud.
- ELA anomalies alone are not evidence of fraud.
- These signals carry the **lowest weight (0.10)** in the risk formula precisely because they are weak indicators.
- The system must never state that an image has been manipulated unless the evidence is specific and high-confidence.

### 7.4 Evidence Structure

```json
{
  "finding_id": "f9e8d7c6-b5a4-3210-fedc-ba9876543210",
  "capability": "IMAGE_AUTHENTICITY",
  "image_id": "img-uuid-002",
  "indicators": [
    {
      "type": "EXIF_SOFTWARE_TAG",
      "value": "Adobe Photoshop 25.0",
      "severity": "LOW",
      "note": "Image was processed with Photoshop. This is common in product photography and is not evidence of fraudulent manipulation."
    },
    {
      "type": "ELA_ANOMALY",
      "ela_score": 0.42,
      "severity": "LOW",
      "note": "ELA score above baseline. May indicate prior editing. This is a weak indicator with known false positives."
    }
  ],
  "overall_authenticity_signal": 0.30,
  "limitations": "These are probabilistic indicators. The system cannot confirm or rule out image manipulation with certainty."
}
```

---

## 8. Capability 6 — Cross-Platform Fraud Intelligence

### 8.1 Purpose

Allow participating marketplaces to benefit from intelligence about suspicious listings and fraud patterns observed across other participating platforms, subject to strict privacy controls.

### 8.2 How Intelligence is Generated

1. A listing is submitted to Image Similarity from Platform A.
2. It is assessed and flagged as suspicious.
3. A moderator on Platform A reviews the listing and confirms fraud.
4. With `add_to_intelligence = true`, Image Similarity creates `FraudIntelligenceRecord` entries from confirmed image fingerprints (pHash, dHash, embeddings).
5. **No seller PII is stored in the intelligence record** — only image fingerprints, fraud category, source platform identifier (not name), and timestamps.

### 8.3 How Intelligence is Consumed

When Platform B submits a new listing:
1. Image Similarity computes fingerprints for the submitted images.
2. It queries the intelligence repository for matches (Hamming distance ≤ τ_intel).
3. If a match is found, it generates a `SHARED_INTELLIGENCE` evidence item.
4. The evidence item reveals: match reference, fraud category, date first confirmed, confidence — but **not** the original seller's identity, the original platform's listing ID, or the original platform's images.

### 8.4 Privacy Controls

| Data Element | Shared with Matching Platform? | Condition |
|---|---|---|
| Fraud category | Yes | Always |
| Date first confirmed | Yes | Always |
| Source platform name | Yes (redacted form) | Only if platform agreement permits |
| Source platform listing ID | No | Never automatically |
| Source seller identity | No | Never |
| Original image (pre-signed URL) | No | Never across platforms |
| Image fingerprint (pHash/embedding) | Computed internally | Never exposed in API response |
| Intelligence confidence | Yes | Always |

### 8.5 Platform Intelligence Permissions

Each platform configures what intelligence it contributes and what it receives:

| Permission | Description |
|---|---|
| `contribute_on_confirm` | Allow confirmed frauds to become intelligence records |
| `receive_intel_matches` | Allow the platform's listing submissions to be checked against the intelligence repository |
| `receive_source_platform_name` | Allow the source platform's display name to appear in match responses |

Permissions are configured by the Image Similarity administrator per platform agreement.

### 8.6 Intelligence Evidence Response

```json
{
  "finding_id": "a1b2c3d4-e5f6-7890-abcd-ef1234567891",
  "capability": "CROSS_PLATFORM_INTELLIGENCE",
  "match_type": "PHASH_MATCH",
  "confidence": 1.0,
  "intel_record_id": "33b2a9f1-44de-4a92-8012-6b9f1d0a2c34",
  "fraud_category": "STOLEN_PHOTO",
  "first_confirmed_at": "2026-11-15T08:30:00Z",
  "last_observed_at": "2026-11-15T08:30:00Z",
  "source_platform_name": "Kilimani Electronics",
  "source_listing_id": null,
  "source_seller_id": null,
  "note": "Source listing and seller identifiers are not shared across platforms.",
  "limitations": "This match is based on image fingerprint similarity. The system cannot confirm that the same physical item is being sold."
}
```

---

## 9. The Central Risk Assessment Engine

### 9.1 Purpose

All six capabilities contribute normalised signals to a single Risk Assessment Engine that produces a composite risk score, a risk tier, a recommendation, and a structured evidence report.

### 9.2 Signal Composition

```
score_raw = (w1 × description_verification_signal)
          + (w2 × image_similarity_signal)
          + (w3 × seller_behaviour_signal)
          + (w4 × product_identification_signal)
          + (w5 × forensics_signal)
          + (w6 × shared_intelligence_signal)

risk_score = round(score_raw × 100, 2)   ∈ [0.00, 100.00]
```

Initial default weights (require calibration before use):

| Signal | Initial Weight | Maps to Existing Signal |
|---|---|---|
| `description_verification` | 0.30 | Replaces/extends `text_consistency` |
| `image_similarity` | 0.20 | Maps to existing `visual_similarity` |
| `seller_behaviour` | 0.15 | Existing `seller_behaviour` |
| `product_identification` | 0.15 | New; feeds into `description_verification` |
| `forensics` | 0.10 | Existing `forensics` |
| `shared_intelligence` | 0.10 | Existing `shared_intelligence` |
| **Total** | **1.00** | |

> **Prototype compatibility:** The existing five-signal implementation uses weights `[0.35, 0.25, 0.15, 0.15, 0.10]`. The six-capability design above requires a migration to these new weights once CAP 1 and CAP 2 are fully implemented. `ModelVersion.risk_weights` must be updated via the `activate_model_version` management command.

### 9.3 Risk Tiers

| Tier | Score Range | Recommendation |
|---|---|---|
| LOW | 0–34 | APPROVE |
| MEDIUM | 35–69 | MANUAL_REVIEW |
| HIGH (review) | 70–84 | MANUAL_REVIEW |
| HIGH (hold) | ≥ 85 | AUTO_HOLD |

`AUTO_HOLD` routes the listing for mandatory human moderator review before publication. It is not an automated ban. Only a human moderator's `ModerationDecision` with `outcome = CONFIRMED_FRAUD` can result in a rejected listing.

### 9.4 Missing Signal Policy

If a signal module fails during processing, the signal is recorded as `None` in `signal_scores`. Its weight is redistributed proportionally across the remaining available signals. `recommendation` is forced to `MANUAL_REVIEW`. A `SIGNAL_UNAVAILABLE` evidence item is created recording the failure reason. The job status is `COMPLETED`, not `FAILED`.

### 9.5 Important Disclaimers

- The risk score is a **weighted indicator**, not a fraud probability. A score of 80 means the available signals are predominantly unfavourable; it does not mean there is an 80% chance the listing is fraudulent.
- Image Similarity must never automatically permanently ban sellers or declare them guilty based solely on AI findings.
- The participating marketplace retains full responsibility for its own moderation decisions and enforcement actions.

---

## 10. Moderator Evidence Report

Every completed assessment produces a full moderator evidence report containing:

| Field | Description |
|---|---|
| `assessment_id` | Unique reference for this assessment |
| `listing_reference` | Platform listing identifier |
| `seller_reference` | Seller identifier (platform-scoped, subject to permissions) |
| `risk_score` | Composite score (0.00–100.00) |
| `risk_tier` | LOW / MEDIUM / HIGH |
| `recommendation` | APPROVE / MANUAL_REVIEW / AUTO_HOLD |
| `findings[]` | Array of per-capability evidence items |
| `findings[].capability` | Which of the six capabilities generated this finding |
| `findings[].verdict` | CONSISTENT / CONTRADICTED / NOT_VISIBLE / UNCERTAIN (CAP 1) or finding-specific |
| `findings[].attribute_name` | For CAP 1: which attribute was checked |
| `findings[].claimed_value` | Exact text from the listing |
| `findings[].observed_description` | What the image actually shows |
| `findings[].confidence` | 0.0–1.0 |
| `findings[].image_reference` | Which image, same-platform or cross-platform reference |
| `findings[].image_region` | Bounding box if available |
| `findings[].limitations` | What cannot be concluded |
| `signal_scores{}` | Per-signal normalised input values (0.0–1.0) |
| `model_version` | Which model version produced this assessment |
| `assessed_at` | Assessment completion timestamp |

For image references, same-platform images can be retrieved via pre-signed URLs. Cross-platform image references follow the privacy controls in §8.4 and must not expose the other platform's private storage paths.

---

## 11. Image Storage and One-Year Deletion Policy

### 11.1 Policy Statement

**All original image files stored by Image Similarity must be automatically deleted one year after their upload date.** This rule applies consistently to all images regardless of fraud classification — normal listings, flagged listings, and confirmed-fraud listings are all subject to the same one-year original-image retention limit.

### 11.2 What is Deleted

After one year from `ListingImage.uploaded_at`:
- The original image binary in MinIO/S3 object storage is deleted.
- The database column `ListingImage.storage_deleted_at` is set to the deletion timestamp.
- The `object_key` field is set to `NULL` or retained as a tombstone reference.

### 11.3 What is Retained

After original image deletion, Image Similarity **retains**:
- `ListingImage.phash` and `dhash` (perceptual fingerprints)
- `ListingImage.embedding_faiss_id` (the ResNet-50 embedding remains in the FAISS index)
- `ListingImage.clip_embedding_ref` (the CLIP embedding blob in MinIO — this is a small processed artefact, not the original image)
- `FraudIntelligenceRecord` entries (image hashes and fraud category — no image binaries)
- `RiskAssessment`, `Evidence`, and `ModerationDecision` records

These retained artefacts allow Image Similarity to continue performing future similarity comparisons without the original image file.

### 11.4 Database Support

The `listing_images` table requires:

| Column | Type | Purpose |
|---|---|---|
| `uploaded_at` | TIMESTAMPTZ NOT NULL | Start of retention clock |
| `expires_at` | TIMESTAMPTZ | Computed: `uploaded_at + INTERVAL '1 year'` |
| `storage_deleted_at` | TIMESTAMPTZ NULLABLE | Set when object storage deletion is confirmed |
| `deletion_verified` | BOOLEAN DEFAULT false | Set to true after deletion is confirmed |
| `deletion_failed_count` | SMALLINT DEFAULT 0 | Incremented on failed deletion attempts |

### 11.5 Automated Deletion Process

A Celery Beat task `purge_expired_images` runs daily:
1. Queries `listing_images WHERE expires_at <= now() AND storage_deleted_at IS NULL`.
2. For each row, calls the MinIO/S3 delete API for `object_key`.
3. On success: sets `storage_deleted_at = now()`, `deletion_verified = true`.
4. On failure: increments `deletion_failed_count`; retries on the next daily run. After 7 failed attempts, the failure is logged as a critical alert requiring manual intervention.
5. The deletion is logged to the audit trail.

**A database row being removed does not constitute deletion of the image.** The object storage file must be verified deleted. If the original `object_key` is unknown (e.g. due to a data loss event), the deletion failure is recorded and flagged.

### 11.6 Backup and Replica Expiration

Object storage backups and replicas must honour the same one-year lifecycle:
- Production S3: Enable S3 Object Lifecycle rules so objects in the `images/` prefix expire at `uploaded_at + 1 year`. S3 Lifecycle rules are independent of the application-level deletion job and provide a safety net.
- Development MinIO: No lifecycle rules are applied by default. The application-level deletion job is the only mechanism.
- Backup archives: Document the backup retention schedule. If backups are retained beyond one year, the backup system must be configured to delete individual object replicas when the object expires, or the backup age must be limited to one year.

### 11.7 Handling References After Deletion

After `storage_deleted_at` is set:
- `GET /api/v1/images/{image_id}/presigned/` returns `410 Gone` with the message `"Original image has been deleted per the one-year retention policy. Fingerprints and embeddings remain available."`.
- Evidence reports that reference the deleted image retain the `image_id` reference but mark `image_available: false`.
- Moderator dashboard displays a tombstone placeholder for deleted images.

---

## 12. Implementation Status Summary

| Capability | Status |
|---|---|
| CAP 1: Image-to-Description Verification (PRIMARY) | Partial — `consistency_service.py` provides a single CLIP cosine score. Per-attribute verdicts, contradicted findings with explanations, and bounding-box regions are **not yet implemented** |
| CAP 2: Product Identification | Partial — ResNet-50 embeddings cover category/model similarity. Physical-item identity is **not implemented** |
| CAP 3: Seller Behaviour Analysis | Specified — `behavior_service.py` design covers velocity, price anomaly, cross-account reuse. **Not yet implemented** |
| CAP 4: Image-to-Image Comparison | Specified — pHash, dHash, FAISS design complete. **Not yet implemented** |
| CAP 5: Image Authenticity | Specified — EXIF and ELA design complete. **Not yet implemented** |
| CAP 6: Cross-Platform Intelligence | Specified — `fraud_intel_records` schema designed. **Not yet implemented** |
| Central Risk Assessment Engine | Specified — `risk_aggregator.py` design complete. **Not yet implemented** |
| One-Year Image Deletion | Specified in this document. Database columns and Celery task **not yet added to schema or project plan** |

This project is in the **documentation and architecture phase**. No production code exists. All capability descriptions define intended behaviour that must be implemented according to `docs/project-plan.md`.
