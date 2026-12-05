# Database Schema & Entity-Relationship Specification

**Project:** Image Similarity — AI-Powered Image Similarity and Cross-Platform Fraud Detection System for E-Commerce Security  
**Author:** Emmanuel Kibet (P01/0339/2023)  
**Document Version:** 2.0  

---

## 1. Design Principles

- **PostgreSQL 16+ is the single relational source of truth.** All persistent state lives here.
- **FAISS is a derived index.** It is rebuilt from data in PostgreSQL if lost. No business logic depends on FAISS being available.
- **UUID primary keys** are used for every domain entity. Django's `auth_user` integer PK is used only for `CustomUser` via Django's default.
- **Object storage keys, not file paths.** `ListingImage` stores an `object_key` (the MinIO/S3 object name). File system paths are never stored.
- **Monetary values** use `DECIMAL(14, 4)` to avoid floating-point rounding errors.
- **JSONB** is used only where the structure is genuinely variable (signal breakdowns, forensic metadata, risk configuration weights).
- **Platform scoping:** `Seller.account_ref` and `Listing.external_id` are unique only within their originating platform. Cross-platform uniqueness is not assumed.
- **Moderation history:** Multiple `ModerationDecision` records are allowed per `RiskAssessment` to preserve the full review history if a decision is appealed or re-examined.

---

## 2. Entity-Relationship Diagram (ERD)

```mermaid
erDiagram
    PLATFORM ||--o{ PLATFORM_CREDENTIAL : has
    PLATFORM ||--o{ SELLER : registers
    SELLER ||--o{ LISTING : owns
    LISTING ||--o{ LISTING_IMAGE : contains
    LISTING ||--o{ ANALYSIS_JOB : generates
    ANALYSIS_JOB ||--o| RISK_ASSESSMENT : produces
    RISK_ASSESSMENT ||--o{ EVIDENCE : justified_by
    RISK_ASSESSMENT ||--o{ MODERATION_DECISION : reviewed_by
    LISTING_IMAGE }o--o{ FRAUD_INTEL_RECORD : referenced_by
    EVIDENCE }o--o| LISTING_IMAGE : matched_to
    MODEL_VERSION ||--o{ RISK_ASSESSMENT : versioned_by
    CUSTOM_USER ||--o{ MODERATION_DECISION : records

    PLATFORM {
        uuid id PK
        string name
        string slug
        string webhook_url
        string status
        datetime created_at
        datetime updated_at
    }

    PLATFORM_CREDENTIAL {
        uuid id PK
        uuid platform_id FK
        string key_prefix
        string hashed_key
        boolean is_revoked
        datetime created_at
        datetime revoked_at
    }

    CUSTOM_USER {
        uuid id PK
        string username
        string email
        string role
        boolean is_active
        datetime date_joined
    }

    SELLER {
        uuid id PK
        uuid platform_id FK
        string account_ref
        string display_name
        decimal trust_score
        datetime registered_at
        datetime updated_at
    }

    LISTING {
        uuid id PK
        uuid seller_id FK
        string external_id
        string title
        text description
        decimal price
        string currency
        string category
        string status
        datetime created_at
        datetime updated_at
    }

    LISTING_IMAGE {
        uuid id PK
        uuid listing_id FK
        string object_key
        integer sort_order
        string phash
        string dhash
        integer embedding_faiss_id
        string clip_embedding_ref
        datetime uploaded_at
        datetime processed_at
    }

    ANALYSIS_JOB {
        uuid id PK
        uuid listing_id FK
        uuid model_version_id FK
        string status
        string celery_task_id
        datetime queued_at
        datetime started_at
        datetime completed_at
        jsonb error_detail
    }

    RISK_ASSESSMENT {
        uuid id PK
        uuid listing_id FK
        uuid analysis_job_id FK
        uuid model_version_id FK
        decimal risk_score
        string risk_tier
        jsonb signal_scores
        jsonb risk_config_snapshot
        string recommendation
        datetime assessed_at
    }

    EVIDENCE {
        uuid id PK
        uuid assessment_id FK
        uuid matched_image_id FK
        string signal_type
        decimal confidence
        jsonb details
        datetime created_at
    }

    MODERATION_DECISION {
        uuid id PK
        uuid assessment_id FK
        uuid moderator_id FK
        string outcome
        text notes
        boolean added_to_intelligence
        datetime decided_at
    }

    FRAUD_INTEL_RECORD {
        uuid id PK
        uuid source_listing_image_id FK
        uuid source_platform_id FK
        string phash
        string dhash
        string fraud_category
        string notes
        datetime confirmed_at
    }

    MODEL_VERSION {
        uuid id PK
        string name
        string weights_key
        jsonb risk_weights
        boolean is_active
        datetime created_at
    }
```

---

## 3. Table Specifications

### 3.1 Table: `platforms`

Registered e-commerce platforms authorised to submit listings.

| Column | Type | Constraints | Description |
|---|---|---|---|
| `id` | UUID | PK, default `gen_random_uuid()` | Unique platform identifier |
| `name` | VARCHAR(150) | NOT NULL | Display name (e.g. "Nairobi Electronics Market") |
| `slug` | VARCHAR(80) | UNIQUE, NOT NULL, indexed | URL-safe machine identifier |
| `webhook_url` | VARCHAR(500) | NULLABLE | Callback URL for async result delivery |
| `status` | VARCHAR(20) | NOT NULL, default `'ACTIVE'` | `'ACTIVE'`, `'SUSPENDED'`, `'INACTIVE'` |
| `created_at` | TIMESTAMPTZ | NOT NULL, default `now()` | Registration timestamp |
| `updated_at` | TIMESTAMPTZ | NOT NULL, default `now()` | Last modification timestamp |

**Indexes:** `slug` (unique), `status`  
**Constraints:** `status IN ('ACTIVE', 'SUSPENDED', 'INACTIVE')`

---

### 3.2 Table: `platform_credentials`

Hashed API keys for platform authentication. A platform may have multiple active credentials to support zero-downtime key rotation.

| Column | Type | Constraints | Description |
|---|---|---|---|
| `id` | UUID | PK | Credential record identifier |
| `platform_id` | UUID | FK → `platforms.id` ON DELETE CASCADE | Owning platform |
| `key_prefix` | VARCHAR(16) | NOT NULL, indexed | First 8 characters of the raw key (for log identification without exposing the secret) |
| `hashed_key` | VARCHAR(128) | NOT NULL, UNIQUE | HMAC-SHA256 hex digest of the raw key |
| `is_revoked` | BOOLEAN | NOT NULL, default `false` | Revocation flag |
| `created_at` | TIMESTAMPTZ | NOT NULL, default `now()` | Creation timestamp |
| `revoked_at` | TIMESTAMPTZ | NULLABLE | Revocation timestamp |

**Indexes:** `hashed_key` (unique, for O(1) auth lookup), `platform_id`, `is_revoked`  
**Security note:** The raw key is generated and returned to the platform exactly once. Only `hashed_key` persists.

---

### 3.3 Table: `accounts_customuser` (Django custom user)

Extends Django's `AbstractBaseUser`. Used for dashboard moderators and system administrators.

| Column | Type | Constraints | Description |
|---|---|---|---|
| `id` | UUID | PK | User identifier (UUID, overrides Django default integer PK) |
| `username` | VARCHAR(150) | UNIQUE, NOT NULL, indexed | Login username |
| `email` | VARCHAR(254) | UNIQUE, NOT NULL, indexed | Email address |
| `role` | VARCHAR(20) | NOT NULL, default `'MODERATOR'` | `'ADMIN'`, `'MODERATOR'`, `'ANALYST'` |
| `is_active` | BOOLEAN | NOT NULL, default `true` | Account enabled flag |
| `is_staff` | BOOLEAN | NOT NULL, default `false` | Django admin access |
| `date_joined` | TIMESTAMPTZ | NOT NULL, default `now()` | Account creation timestamp |

**Indexes:** `username` (unique), `email` (unique), `role`

---

### 3.4 Table: `sellers`

Merchant accounts registered on participating platforms. A seller is scoped to exactly one platform; the same real-world merchant operating on two platforms appears as two separate seller records.

| Column | Type | Constraints | Description |
|---|---|---|---|
| `id` | UUID | PK | Internal seller identifier |
| `platform_id` | UUID | FK → `platforms.id` ON DELETE RESTRICT | Owning platform |
| `account_ref` | VARCHAR(150) | NOT NULL | Platform-specific merchant identifier (e.g. `"merchant_49"`) |
| `display_name` | VARCHAR(255) | NULLABLE | Seller display name |
| `trust_score` | DECIMAL(4,3) | NOT NULL, default `1.000`, CHECK (0 ≤ x ≤ 1) | Historical reliability index |
| `registered_at` | TIMESTAMPTZ | NOT NULL, default `now()` | First seen timestamp |
| `updated_at` | TIMESTAMPTZ | NOT NULL, default `now()` | Last update timestamp |

**Indexes:** `platform_id`, composite `(platform_id, account_ref)` (unique — a seller's account_ref is unique within a platform)  
**Constraints:** `UNIQUE(platform_id, account_ref)`

---

### 3.5 Table: `listings`

Product listings submitted for fraud screening.

| Column | Type | Constraints | Description |
|---|---|---|---|
| `id` | UUID | PK | Unique listing record identifier |
| `seller_id` | UUID | FK → `sellers.id` ON DELETE RESTRICT | Submitting seller |
| `external_id` | VARCHAR(150) | NOT NULL, indexed | Source platform product ID (e.g. `"wc_prod_5021"`) |
| `title` | VARCHAR(255) | NOT NULL | Product advertisement title |
| `description` | TEXT | NULLABLE | Full product description |
| `price` | DECIMAL(14,4) | NOT NULL, CHECK (price > 0) | Offered price |
| `currency` | VARCHAR(10) | NOT NULL, default `'KES'` | ISO 4217 currency code |
| `category` | VARCHAR(100) | NOT NULL, indexed | Product category classification |
| `status` | VARCHAR(20) | NOT NULL, default `'PENDING'`, indexed | `'PENDING'`, `'PROCESSING'`, `'ASSESSED'`, `'FLAGGED'`, `'APPROVED'`, `'REJECTED'` |
| `created_at` | TIMESTAMPTZ | NOT NULL, default `now()` | Submission timestamp |
| `updated_at` | TIMESTAMPTZ | NOT NULL, default `now()` | Last modification timestamp |

**Indexes:** `seller_id`, `external_id`, `status`, `category`, composite `(seller_id, created_at)` for velocity queries  
**Constraints:** `UNIQUE(seller_id, external_id)` — a seller cannot submit the same external product ID twice; `status IN ('PENDING', 'PROCESSING', 'ASSESSED', 'FLAGGED', 'APPROVED', 'REJECTED')`

---

### 3.6 Table: `listing_images`

Product images associated with listings. Stores object storage keys and computed fingerprints.

| Column | Type | Constraints | Description |
|---|---|---|---|
| `id` | UUID | PK | Unique image identifier |
| `listing_id` | UUID | FK → `listings.id` ON DELETE CASCADE | Parent listing |
| `object_key` | VARCHAR(300) | NOT NULL | MinIO / S3 object key (e.g. `"images/uuid/original.jpg"`) — not a URL |
| `sort_order` | SMALLINT | NOT NULL, default `0` | Display order within listing |
| `phash` | VARCHAR(16) | NULLABLE, indexed | 64-bit pHash as 16-char hex string; set after processing |
| `dhash` | VARCHAR(16) | NULLABLE, indexed | 64-bit dHash as 16-char hex string; set after processing |
| `embedding_faiss_id` | BIGINT | NULLABLE, indexed | FAISS sequential integer ID mapping to this image UUID |
| `clip_embedding_ref` | VARCHAR(300) | NULLABLE | Optional object key for a serialised CLIP embedding blob |
| `uploaded_at` | TIMESTAMPTZ | NOT NULL, default `now()` | Upload timestamp |
| `processed_at` | TIMESTAMPTZ | NULLABLE | Fingerprinting completion timestamp |

**Indexes:** `listing_id`, `phash`, `dhash`, `embedding_faiss_id`  
**Constraints:** `UNIQUE(listing_id, sort_order)`  
**FAISS mapping note:** `embedding_faiss_id` is the integer row index assigned by FAISS during `index.add()`. PostgreSQL maps this integer back to `listing_images.id` (UUID). When the FAISS index is rebuilt, this column is updated. The index never stores UUIDs directly.

---

### 3.7 Table: `analysis_jobs`

Tracks the lifecycle of each background AI analysis task.

| Column | Type | Constraints | Description |
|---|---|---|---|
| `id` | UUID | PK | Job identifier |
| `listing_id` | UUID | FK → `listings.id` ON DELETE CASCADE | Listing being analysed |
| `model_version_id` | UUID | FK → `model_versions.id` ON DELETE RESTRICT, NULLABLE | Active model version at job creation |
| `status` | VARCHAR(20) | NOT NULL, default `'QUEUED'`, indexed | `'QUEUED'`, `'PROCESSING'`, `'COMPLETED'`, `'FAILED'`, `'CANCELLED'` |
| `celery_task_id` | VARCHAR(50) | NULLABLE, indexed | Celery task UUID for direct status lookup |
| `queued_at` | TIMESTAMPTZ | NOT NULL, default `now()` | Enqueue timestamp |
| `started_at` | TIMESTAMPTZ | NULLABLE | Worker pickup timestamp |
| `completed_at` | TIMESTAMPTZ | NULLABLE | Completion or failure timestamp |
| `error_detail` | JSONB | NULLABLE | Serialised exception info if status is `'FAILED'` |

**Indexes:** `listing_id`, `status`, `celery_task_id`  
**Constraints:** `status IN ('QUEUED', 'PROCESSING', 'COMPLETED', 'FAILED', 'CANCELLED')`

---

### 3.8 Table: `risk_assessments`

Completed multi-signal fraud evaluations. One assessment is produced per completed `AnalysisJob`.

| Column | Type | Constraints | Description |
|---|---|---|---|
| `id` | UUID | PK | Assessment identifier |
| `listing_id` | UUID | FK → `listings.id` ON DELETE CASCADE | Assessed listing |
| `analysis_job_id` | UUID | FK → `analysis_jobs.id` ON DELETE RESTRICT, UNIQUE | Source job (one-to-one) |
| `model_version_id` | UUID | FK → `model_versions.id` ON DELETE RESTRICT | Model version that produced this assessment |
| `risk_score` | DECIMAL(5,2) | NOT NULL, CHECK (0 ≤ x ≤ 100) | Composite risk score (0.00–100.00) |
| `risk_tier` | VARCHAR(10) | NOT NULL, indexed | `'LOW'`, `'MEDIUM'`, `'HIGH'` |
| `signal_scores` | JSONB | NOT NULL, default `'{}'` | Individual signal values: `{"visual_similarity": 0.0, "shared_intelligence": 0.0, "seller_behaviour": 0.0, "text_consistency": 0.0, "forensics": 0.0}` |
| `risk_config_snapshot` | JSONB | NOT NULL, default `'{}'` | Copy of the risk weights used (for reproducibility) |
| `recommendation` | VARCHAR(30) | NOT NULL | `'APPROVE'`, `'MANUAL_REVIEW'`, `'AUTO_HOLD'` |
| `assessed_at` | TIMESTAMPTZ | NOT NULL, default `now()` | Assessment completion timestamp |

**Indexes:** `listing_id`, `risk_tier`, `risk_score` (for queue sorting), `assessed_at`  
**Constraints:** `risk_tier IN ('LOW', 'MEDIUM', 'HIGH')`, `recommendation IN ('APPROVE', 'MANUAL_REVIEW', 'AUTO_HOLD')`

---

### 3.9 Table: `evidence`

Individual diagnostic evidence items that justify a risk assessment.

| Column | Type | Constraints | Description |
|---|---|---|---|
| `id` | UUID | PK | Evidence item identifier |
| `assessment_id` | UUID | FK → `risk_assessments.id` ON DELETE CASCADE | Parent assessment |
| `matched_image_id` | UUID | FK → `listing_images.id` ON DELETE SET NULL, NULLABLE | The matched image, if this evidence involves a visual duplicate |
| `signal_type` | VARCHAR(50) | NOT NULL, indexed | `'PHASH_DUPLICATE'`, `'VECTOR_SIMILARITY'`, `'SHARED_INTELLIGENCE'`, `'FORENSICS_EXIF'`, `'FORENSICS_ELA'`, `'TEXT_MISMATCH'`, `'PRICE_ANOMALY'`, `'LISTING_VELOCITY'`, `'CROSS_ACCOUNT_REUSE'` |
| `confidence` | DECIMAL(4,3) | NOT NULL, CHECK (0 ≤ x ≤ 1) | Signal-specific confidence or severity (0.000–1.000) |
| `details` | JSONB | NOT NULL, default `'{}'` | Signal-specific metadata (cosine score, ELA ratio, price Z-score, etc.) |
| `created_at` | TIMESTAMPTZ | NOT NULL, default `now()` | Creation timestamp |

**Indexes:** `assessment_id`, `signal_type`

---

### 3.10 Table: `moderation_decisions`

Human moderator review records. Multiple decisions per assessment are permitted (e.g. initial review and subsequent appeal).

| Column | Type | Constraints | Description |
|---|---|---|---|
| `id` | UUID | PK | Decision record identifier |
| `assessment_id` | UUID | FK → `risk_assessments.id` ON DELETE RESTRICT | Reviewed assessment |
| `moderator_id` | UUID | FK → `accounts_customuser.id` ON DELETE RESTRICT | Reviewing moderator |
| `outcome` | VARCHAR(30) | NOT NULL, indexed | `'CONFIRMED_FRAUD'`, `'DISMISSED_LEGITIMATE'`, `'ESCALATED'`, `'NEEDS_MORE_EVIDENCE'` |
| `notes` | TEXT | NULLABLE | Moderator rationale |
| `added_to_intelligence` | BOOLEAN | NOT NULL, default `false` | Whether this decision created a `FraudIntelligenceRecord` |
| `decided_at` | TIMESTAMPTZ | NOT NULL, default `now()` | Decision timestamp |

**Indexes:** `assessment_id`, `moderator_id`, `outcome`, `decided_at`  
**Constraints:** `outcome IN ('CONFIRMED_FRAUD', 'DISMISSED_LEGITIMATE', 'ESCALATED', 'NEEDS_MORE_EVIDENCE')`

---

### 3.11 Table: `fraud_intel_records`

Cross-platform shared repository of confirmed fraudulent image fingerprints. Contains zero customer PII.

| Column | Type | Constraints | Description |
|---|---|---|---|
| `id` | UUID | PK | Intelligence record identifier |
| `source_listing_image_id` | UUID | FK → `listing_images.id` ON DELETE SET NULL, NULLABLE | Source image if the original was processed by this system |
| `source_platform_id` | UUID | FK → `platforms.id` ON DELETE RESTRICT | Platform that reported the confirmed fraud |
| `phash` | VARCHAR(16) | NOT NULL, indexed | pHash of the confirmed fraudulent image |
| `dhash` | VARCHAR(16) | NULLABLE, indexed | dHash fingerprint |
| `fraud_category` | VARCHAR(50) | NOT NULL, default `'STOLEN_PHOTO'` | `'STOLEN_PHOTO'`, `'COUNTERFEIT'`, `'SCAM_LISTING'`, `'IDENTITY_FRAUD'` |
| `notes` | VARCHAR(500) | NULLABLE | Brief non-PII case summary |
| `confirmed_at` | TIMESTAMPTZ | NOT NULL, default `now()` | Confirmation timestamp |

**Indexes:** `phash`, `dhash`, `source_platform_id`, `confirmed_at`  
**Constraints:** `fraud_category IN ('STOLEN_PHOTO', 'COUNTERFEIT', 'SCAM_LISTING', 'IDENTITY_FRAUD')`  
**PII constraint:** No seller name, email, IP address, or buyer data may be stored in this table.

---

### 3.12 Table: `model_versions`

Registry of AI model and risk configuration versions. Enables traceability of assessments back to the specific model that produced them.

| Column | Type | Constraints | Description |
|---|---|---|---|
| `id` | UUID | PK | Model version identifier |
| `name` | VARCHAR(100) | NOT NULL, UNIQUE | Version label (e.g. `"v1.0.0-resnet50-clip-vit-b32"`) |
| `weights_key` | VARCHAR(300) | NULLABLE | Object storage key for the model weights bundle |
| `risk_weights` | JSONB | NOT NULL | Serialised risk aggregation weights: `{"visual_similarity": 0.35, "shared_intelligence": 0.25, "seller_behaviour": 0.15, "text_consistency": 0.15, "forensics": 0.10}` |
| `is_active` | BOOLEAN | NOT NULL, default `false` | Exactly one version should be active at a time |
| `created_at` | TIMESTAMPTZ | NOT NULL, default `now()` | Version registration timestamp |

**Indexes:** `is_active`, `name` (unique)  
**Constraints:** Application logic (not database constraint) ensures at most one `is_active = true` row at a time.

---

## 4. Relationship Summary

| Relationship | Type | Notes |
|---|---|---|
| `Platform` → `PlatformCredential` | One-to-many | A platform may have multiple credentials for key rotation |
| `Platform` → `Seller` | One-to-many | Sellers are scoped to a platform |
| `Seller` → `Listing` | One-to-many | A seller may have many listings |
| `Listing` → `ListingImage` | One-to-many | Each listing may have 1–10 images |
| `Listing` → `AnalysisJob` | One-to-many | A re-submission creates a new job |
| `AnalysisJob` → `RiskAssessment` | One-to-one | Each completed job produces exactly one assessment |
| `RiskAssessment` → `Evidence` | One-to-many | Multiple evidence items justify an assessment |
| `RiskAssessment` → `ModerationDecision` | One-to-many | Multiple decisions allowed for appeal history |
| `ListingImage` → `FraudIntelligenceRecord` | Many-to-many (soft) | An intelligence record references the source image (nullable) |
| `Evidence` → `ListingImage` | Many-to-one (nullable) | Evidence may reference the matched duplicate image |
| `ModelVersion` → `RiskAssessment` | One-to-many | Each assessment records its model version |
| `CustomUser` → `ModerationDecision` | One-to-many | A moderator makes many decisions |

---

## 5. Indexing Strategy

### 5.1 Primary Lookup Indexes

```sql
-- Platform auth (hot path — every API request)
CREATE UNIQUE INDEX idx_platform_credentials_hashed_key
  ON platform_credentials (hashed_key)
  WHERE is_revoked = false;

-- Moderation queue sort
CREATE INDEX idx_risk_assessments_risk_score
  ON risk_assessments (risk_score DESC);

CREATE INDEX idx_risk_assessments_risk_tier_assessed
  ON risk_assessments (risk_tier, assessed_at DESC);

-- Listing status filtering
CREATE INDEX idx_listings_status
  ON listings (status);

-- pHash and dHash lookups for fraud intelligence
CREATE INDEX idx_listing_images_phash
  ON listing_images (phash)
  WHERE phash IS NOT NULL;

CREATE INDEX idx_fraud_intel_records_phash
  ON fraud_intel_records (phash);

-- FAISS ID reverse lookup
CREATE INDEX idx_listing_images_embedding_faiss_id
  ON listing_images (embedding_faiss_id)
  WHERE embedding_faiss_id IS NOT NULL;
```

### 5.2 Composite Indexes for Query Patterns

```sql
-- Seller velocity queries (count listings per seller in time window)
CREATE INDEX idx_listings_seller_created
  ON listings (seller_id, created_at DESC);

-- Platform-scoped seller lookup
CREATE UNIQUE INDEX idx_sellers_platform_account_ref
  ON sellers (platform_id, account_ref);

-- Analysis job polling
CREATE INDEX idx_analysis_jobs_listing_status
  ON analysis_jobs (listing_id, status);

-- Evidence retrieval per assessment
CREATE INDEX idx_evidence_assessment_id
  ON evidence (assessment_id);

-- Moderation queue per platform (via listing → seller → platform join)
CREATE INDEX idx_listings_seller_status
  ON listings (seller_id, status);
```

---

## 6. Integrity Constraints

| Constraint | Implementation |
|---|---|
| A seller's `account_ref` is unique within its platform | `UNIQUE(platform_id, account_ref)` on `sellers` |
| An external listing ID is unique per seller | `UNIQUE(seller_id, external_id)` on `listings` |
| `ListingImage.sort_order` is unique within a listing | `UNIQUE(listing_id, sort_order)` on `listing_images` |
| `RiskAssessment` is unique per `AnalysisJob` | `UNIQUE(analysis_job_id)` on `risk_assessments` |
| `risk_score` is in [0, 100] | `CHECK(risk_score >= 0 AND risk_score <= 100)` |
| `trust_score` is in [0, 1] | `CHECK(trust_score >= 0 AND trust_score <= 1)` |
| `confidence` is in [0, 1] | `CHECK(confidence >= 0 AND confidence <= 1)` |
| `price` is positive | `CHECK(price > 0)` |
| Credential `hashed_key` is globally unique | `UNIQUE(hashed_key)` on `platform_credentials` |
| `PlatformCredential` raw key never stored | Enforced at application layer; no raw key column exists |
| No PII in `fraud_intel_records` | Enforced by column definition (no email, name, or IP columns) |

---

## 7. FAISS Vector-to-UUID Mapping

FAISS `IndexFlatIP` stores vectors indexed by sequential integers (0, 1, 2, …). PostgreSQL maps these integers back to image UUIDs via `listing_images.embedding_faiss_id`.

**Insertion flow:**
1. Worker extracts embedding for image with UUID `A`.
2. Worker calls `index.add(vector)` — FAISS assigns the next available integer ID, e.g. `42`.
3. Worker writes `UPDATE listing_images SET embedding_faiss_id = 42 WHERE id = 'A'`.

**Search flow:**
1. Query image embedding extracted.
2. `index.search(query_vector, k=10)` returns integer IDs `[42, 7, 99, ...]` and distances.
3. `SELECT id, listing_id FROM listing_images WHERE embedding_faiss_id IN (42, 7, 99, ...)` resolves UUIDs.

**Rebuild flow:**
1. If `faiss_index.bin` is lost: query `SELECT id, embedding_faiss_id FROM listing_images WHERE embedding_faiss_id IS NOT NULL ORDER BY embedding_faiss_id`.
2. Re-extract embeddings in `embedding_faiss_id` order and rebuild the index.
3. This rebuild process is documented and must be part of disaster recovery runbooks.

---

## 8. Database Migration Considerations

- Django migrations are the authoritative schema management tool. No manual DDL is applied outside of migrations.
- The initial `0001_initial` migration creates all tables. Subsequent migrations handle additive changes (new columns, new indexes).
- UUID primary keys are generated by PostgreSQL (`gen_random_uuid()`) or Django (`uuid.uuid4()`). Both are acceptable.
- JSONB columns (e.g. `signal_scores`, `risk_weights`) are defined with `default=dict` in Django models, never `default='{}'` as a string.
- Existing deployments may have pending analysis jobs during a migration. Migrations that alter `analysis_jobs` or `risk_assessments` must be coordinated with Celery worker restarts.
- The `model_versions` table is seeded with an initial record (v1.0.0) in a data migration, not in application code.
- The `is_active` flag on `ModelVersion` should be managed via a Django management command (`./manage.py activate_model_version <name>`) to prevent accidentally activating two versions simultaneously.

---

## 9. Data Dictionary Summary

| Table | Record Lifecycle |
|---|---|
| `platforms` | Created by admin; updated on status change; never deleted (soft status) |
| `platform_credentials` | Created on platform registration or key rotation; revoked (never deleted) |
| `accounts_customuser` | Created by admin; deactivated (never deleted) to preserve audit trail |
| `sellers` | Created on first listing submission from an unknown `account_ref`; updated on trust score recalculation |
| `listings` | Created on submission; status transitions: PENDING → PROCESSING → ASSESSED → FLAGGED or APPROVED; may be re-submitted |
| `listing_images` | Created with listing; fingerprints populated by Celery worker |
| `analysis_jobs` | Created on listing submission; terminal states: COMPLETED, FAILED, CANCELLED |
| `risk_assessments` | Created by Celery worker on job completion; immutable after creation |
| `evidence` | Created with risk assessment; immutable |
| `moderation_decisions` | Created by moderator action; immutable (new decision appended, not updated) |
| `fraud_intel_records` | Created by moderation workflow; persists indefinitely; no PII |
| `model_versions` | Created by deployment workflow; immutable after creation; activation toggled separately |
