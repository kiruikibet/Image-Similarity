# Database Schema & Entity-Relationship Specification

**Project:** Image Similarity — AI-Powered Image Similarity and Cross-Platform Fraud Detection System for E-Commerce Security  
**Author:** Emmanuel Kibet (P01/0339/2023)  
**Document Version:** 2.3  

---

## 1. Design Principles

- **PostgreSQL 16+ is the single relational source of truth.** All persistent state lives here.
- **FAISS is a derived index.** It is rebuilt from data in PostgreSQL if lost. No business logic depends on FAISS being available.
- **UUID primary keys** are used for every domain entity **including `CustomUser`**. `DEFAULT_AUTO_FIELD` **must remain** `"django.db.models.BigAutoField"` — Django validates that this setting names an `AutoField` subclass and raises `ImproperlyConfigured` ("must subclass AutoField") at startup for any UUID value (ticket #32577 still open). UUID primary keys are instead provided by an **abstract base model** inherited by every domain model:

```python
# backend/common/models.py
import uuid
from django.db import models

class UUIDModel(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    class Meta:
        abstract = True
```

  Every domain model (`Platform`, `Seller`, `Listing`, …) and `CustomUser` inherits `UUIDModel` (or declares the same UUID `id` field directly). `DEFAULT_AUTO_FIELD = BigAutoField` continues to govern implicit auto keys (e.g. `auth_group`), which is correct. All foreign keys that reference `CustomUser` (e.g. `ModerationDecision.moderator_id`) are therefore `UUID` columns.
- **Object storage keys, not file paths.** `ListingImage` stores an `object_key` (the MinIO/S3 object name). File system paths are never stored.
- **Monetary values** use `DECIMAL(14, 4)` to avoid floating-point rounding errors.
- **JSONB** is used only where the structure is genuinely variable (signal breakdowns, forensic metadata, risk configuration weights, product attributes).
- **Platform scoping:** `Seller.account_ref` and `Listing.external_id` are unique only within their originating platform. Cross-platform uniqueness is not assumed.
- **Moderation history:** Multiple `ModerationDecision` records are allowed per `RiskAssessment` to preserve the full review history if a decision is appealed or re-examined.
- **One-year original image retention:** All original image files are automatically deleted one year after `ListingImage.uploaded_at`. Extracted fingerprints and embeddings are retained independently. See `docs/capabilities.md` §11.

---

## 2. Entity-Relationship Diagram (ERD)

```mermaid
erDiagram
    PLATFORM ||--o{ PLATFORM_CREDENTIAL : has
    PLATFORM ||--o{ SELLER : registers
    PLATFORM ||--o{ MODERATOR_PLATFORM_ASSIGNMENT : authorises
    CUSTOM_USER ||--o{ MODERATOR_PLATFORM_ASSIGNMENT : assigned_to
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
    PLATFORM ||--o{ WEBHOOK_DELIVERY : receives
    ANALYSIS_JOB ||--o{ WEBHOOK_DELIVERY : triggers
    WEBHOOK_DELIVERY ||--o{ WEBHOOK_DELIVERY_ATTEMPT : attempted_as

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
        text encrypted_webhook_secret
        string webhook_secret_prefix
        boolean is_revoked
        datetime created_at
        datetime revoked_at
    }

    MODERATOR_PLATFORM_ASSIGNMENT {
        uuid id PK
        uuid moderator_id FK
        uuid platform_id FK
        string role
        datetime assigned_at
        datetime revoked_at
    }

    CUSTOM_USER {
        uuid id PK
        string email
        string username
        string role
        boolean is_active
        boolean is_staff
        boolean is_superuser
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
        bigint embedding_faiss_id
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

    WEBHOOK_DELIVERY {
        uuid id PK
        uuid platform_id FK
        uuid analysis_job_id FK
        string event_type
        uuid event_id
        jsonb payload
        smallint attempt_count
        string status
        datetime next_attempt_at
        datetime created_at
        datetime delivered_at
    }

    WEBHOOK_DELIVERY_ATTEMPT {
        uuid id PK
        uuid delivery_id FK
        smallint attempt_number
        datetime attempted_at
        smallint response_status_code
        string failure_reason
        string response_body_snippet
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

Each platform also has a separate **webhook signing secret** used to sign outbound webhook deliveries. This is a distinct secret from the inbound API key — the inbound key is stored only as an HMAC digest and cannot be recovered, so it cannot be used for outbound signing. The webhook signing secret is stored encrypted at rest using Django's `django-cryptography` or equivalent field-level encryption library, and is revealed only once at creation or rotation.

| Column | Type | Constraints | Description |
|---|---|---|---|
| `id` | UUID | PK | Credential record identifier |
| `platform_id` | UUID | FK → `platforms.id` ON DELETE CASCADE | Owning platform |
| `key_prefix` | VARCHAR(16) | NOT NULL, indexed | First 13 characters of the raw key — `ims_live_` (9 chars) + 4 characters of entropy — enough to identify the key in logs without exposing it |
| `hashed_key` | VARCHAR(128) | NOT NULL, UNIQUE | HMAC-SHA256 hex digest of the raw inbound API key |
| `encrypted_webhook_secret` | TEXT | NULLABLE | Field-level encrypted webhook signing secret (current). Decrypted only when signing outbound deliveries. |
| `previous_encrypted_webhook_secret` | TEXT | NULLABLE | Superseded webhook secret retained for the 24-hour rotation grace period; cleared after expiry |
| `secret_rotated_at` | TIMESTAMPTZ | NULLABLE | Timestamp of the most recent webhook secret rotation (start of the 24-hour grace period) |
| `webhook_secret_prefix` | VARCHAR(12) | NULLABLE | First 12 characters of the raw webhook secret — `ims_whs_` (9 chars) + 3 characters — for log identification |
| `is_revoked` | BOOLEAN | NOT NULL, default `false` | Revocation flag; revokes both the API key and webhook secret simultaneously |
| `created_at` | TIMESTAMPTZ | NOT NULL, default `now()` | Creation timestamp |
| `revoked_at` | TIMESTAMPTZ | NULLABLE | Revocation timestamp |

**Indexes:** `hashed_key` (unique, global — covers revoked and active keys alike, which is both stricter and correct: a revoked key's digest must never be re-issued), `platform_id`, `is_revoked`  
**Security notes:**
- The raw inbound API key is generated and returned to the platform exactly once. Only `hashed_key` persists.
- The raw webhook signing secret is generated and returned to the platform exactly once. `encrypted_webhook_secret` stores it encrypted; it is never stored in plaintext.
- **Secret rotation with 24-hour grace period:** When the webhook secret is rotated, the **previous** secret remains valid for verification by platforms for 24 hours after rotation. During this window the system signs outbound deliveries with the **new** secret, and platforms should accept signatures from either the old or new secret. To support this, the superseded secret is retained (encrypted) in a `previous_encrypted_webhook_secret` column with `secret_rotated_at`, and is cleared or marked expired after 24 hours. This prevents in-flight deliveries from failing verification during rotation.
- Revocation of a credential invalidates the inbound API key, the current webhook signing secret, and any grace-period previous secret simultaneously.
- Platforms must implement signature verification using the webhook secret. See `docs/api-specification.md` Section 7 for the verification protocol.

---

### 3.3 Table: `accounts_customuser` (Django custom user)

Used for dashboard moderators and system administrators.

**Complete Django custom user implementation requirements:** The model must extend **both** `AbstractBaseUser` and `PermissionsMixin`. Omitting `PermissionsMixin` breaks Django's entire permission system — DRF's `IsAuthenticated`, `IsAdminUser`, group-based permission checks, and the Django admin all rely on `user.has_perm()`, `is_superuser`, `groups`, and `user_permissions`, all of which come from `PermissionsMixin`.

```python
class CustomUserManager(BaseUserManager):
    """Manager that supports create_user / create_superuser with email as the identifier."""
    def create_user(self, email, username, password=None, **extra_fields):
        if not email:
            raise ValueError("The Email field must be set")
        email = self.normalize_email(email)
        user = self.model(email=email, username=username, **extra_fields)
        user.set_password(password)
        user.save(using=self._db)
        return user

    def create_superuser(self, email, username, password=None, **extra_fields):
        extra_fields.setdefault("is_staff", True)
        extra_fields.setdefault("is_superuser", True)
        extra_fields.setdefault("role", "ADMIN")     # superuser must pass IsAdmin
        return self.create_user(email, username, password, **extra_fields)


class CustomUser(AbstractBaseUser, PermissionsMixin):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    email = models.EmailField(unique=True)
    username = models.CharField(max_length=150, unique=True)
    role = models.CharField(max_length=20, default="MODERATOR")
    is_active = models.BooleanField(default=True)
    is_staff = models.BooleanField(default=False)       # Django admin access
    # is_superuser, groups, user_permissions inherited from PermissionsMixin
    date_joined = models.DateTimeField(default=timezone.now)

    USERNAME_FIELD = "email"                            # login by email
    REQUIRED_FIELDS = ["username"]                     # for createsuperuser

    objects = CustomUserManager()
```

**Setup ordering requirement:** `AUTH_USER_MODEL = "accounts.CustomUser"` must be set in `settings/base.py` **before the first `migrate` run**. The initial migration must be generated from a clean database; there is no supported path from an integer-PK `auth_user` table.

| Column | Type | Constraints | Description |
|---|---|---|---|
| `id` | UUID | PK, default `uuid.uuid4`, not editable | User identifier |
| `email` | VARCHAR(254) | UNIQUE, NOT NULL, indexed | Login identifier (`USERNAME_FIELD`) |
| `username` | VARCHAR(150) | UNIQUE, NOT NULL, indexed | Display name (`REQUIRED_FIELDS`) |
| `role` | VARCHAR(20) | NOT NULL, default `'MODERATOR'` | `'ADMIN'`, `'MODERATOR'`, `'ANALYST'` |
| `is_active` | BOOLEAN | NOT NULL, default `true` | Account enabled flag |
| `is_staff` | BOOLEAN | NOT NULL, default `false` | Django admin access |
| `is_superuser` | BOOLEAN | NOT NULL, default `false` | From `PermissionsMixin` |
| `password` | VARCHAR(128) | NOT NULL | PBKDF2-SHA256 hash (from `AbstractBaseUser`) |
| `last_login` | TIMESTAMPTZ | NULLABLE | From `AbstractBaseUser` |
| `date_joined` | TIMESTAMPTZ | NOT NULL, default `now()` | Account creation |
| `groups` | M2M → `auth_group` | — | From `PermissionsMixin` |
| `user_permissions` | M2M → `auth_permission` | — | From `PermissionsMixin` |

**Indexes:** `email` (unique), `username` (unique), `role`  
**FK reference:** `ModerationDecision.moderator_id` and `ModeratorPlatformAssignment.moderator_id` are UUID columns because they reference this UUID PK.

**Authorisation definitions (single source of truth):** `IsAdmin` permits a request when `user.is_superuser OR user.role == 'ADMIN'`. `is_staff` gates **only** the Django admin UI and is never an API authorisation signal. `IsModerator` permits `user.is_authenticated AND role IN ('MODERATOR', 'ADMIN')`. `IsPlatform` is satisfied by `PlatformAPIKeyAuthentication` (see `docs/architecture.md` §8.2). These definitions apply in this document, `docs/api-specification.md`, and `docs/architecture.md`.

---

### 3.4 Table: `sellers`

Merchant accounts registered on participating platforms. A seller is scoped to exactly one platform; the same real-world merchant operating on two platforms appears as two separate seller records.

| Column | Type | Constraints | Description |
|---|---|---|---|
| `id` | UUID | PK | Internal seller identifier |
| `platform_id` | UUID | FK → `platforms.id` ON DELETE RESTRICT | Owning platform |
| `account_ref` | VARCHAR(150) | NOT NULL | Platform-specific merchant identifier (e.g. `"merchant_49"`) |
| `display_name` | VARCHAR(255) | NULLABLE | Optional merchant display name, copied from the optional `seller_display_name` submission field. **No email or contact field exists on this table** — any seller contact data remains on the originating platform (KDPA minimisation). |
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
| `attributes` | JSONB | NULLABLE, default `'{}'` | Structured product attributes for CAP 1 description verification: `{"brand": "Samsung", "model": "Galaxy S23 Ultra", "colour": "Phantom Black", "condition": "Brand New", "accessories_included": ["charger", "earphones"]}`. Used by the description verification service to perform per-attribute claim checking. |
| `status` | VARCHAR(20) | NOT NULL, default `'PENDING'`, indexed | `'PENDING'`, `'PROCESSING'`, `'ASSESSED'`, `'FLAGGED'`, `'APPROVED'`, `'REJECTED'` |
| `created_at` | TIMESTAMPTZ | NOT NULL, default `now()` | Submission timestamp |
| `updated_at` | TIMESTAMPTZ | NOT NULL, default `now()` | Last modification timestamp |

**Indexes:** `seller_id`, `external_id`, `status`, `category`, composite `(seller_id, created_at)` for velocity queries  
**Constraints:** `UNIQUE(seller_id, external_id)`; `status IN ('PENDING', 'PROCESSING', 'ASSESSED', 'FLAGGED', 'APPROVED', 'REJECTED')`

**Platform scoping of `external_id`:** Uniqueness is enforced as `UNIQUE(seller_id, external_id)`. Because a `Seller` belongs to exactly one `Platform` (via `Seller.platform_id`), this constraint is transitively platform-scoped: the same `external_id` value can exist on two different platforms (via different sellers), and even twice on the same platform under two different sellers. It is **not globally unique**. This matches the requirement that external listing IDs are scoped to their originating platform. The API validation for `external_id` (see `docs/api-specification.md` §6.4) likewise checks uniqueness per seller, not globally.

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
| `embedding_faiss_id` | BIGINT | NULLABLE, indexed, UNIQUE | Explicit integer ID in the ResNet-2048 FAISS index (`IndexIDMap2`), assigned via `add_with_ids()` |
| `clip_embedding_ref` | VARCHAR(300) | NULLABLE | Object key for a serialised CLIP embedding blob in MinIO (small processed artefact, not the original image) |
| `uploaded_at` | TIMESTAMPTZ | NOT NULL, default `now()` | Upload timestamp — start of the one-year original-image retention clock |
| `expires_at` | TIMESTAMPTZ | NOT NULL, generated always as `uploaded_at + INTERVAL '1 year'` | Date when the original image file must be deleted |
| `processed_at` | TIMESTAMPTZ | NULLABLE | Fingerprinting completion timestamp |
| `storage_deleted_at` | TIMESTAMPTZ | NULLABLE | Set when the original object storage file is confirmed deleted; `NULL` means the file still exists |
| `deletion_verified` | BOOLEAN | NOT NULL, default `false` | True after `storage_deleted_at` is confirmed |
| `deletion_failed_count` | SMALLINT | NOT NULL, default `0` | Incremented on each failed deletion attempt; alert threshold: 7 |

**Indexes:** `listing_id`, `phash`, `dhash`, `embedding_faiss_id`  
**Constraints:** `UNIQUE(listing_id, sort_order)` — one position per listing  
**Additional indexes for image deletion:** `expires_at` (for the daily `purge_expired_images` sweep), composite `(storage_deleted_at, expires_at)` (for finding overdue deletions)  
**FAISS mapping note:** `embedding_faiss_id` is the explicit 64-bit integer ID assigned when the vector is inserted via `index.add_with_ids(vector, np.array([id], dtype=np.int64))` on the `IndexIDMap2(IndexFlatIP(2048))` index. IDs are allocated sequentially by the index-writer worker from the `faiss_index_state.vector_count` counter, but existing IDs are never reused even after vector deletion (the counter only increments). The UNIQUE constraint on this column prevents two images from mapping to the same vector ID. The index stores 2048-dimensional L2-normalised ResNet-50 vectors. CLIP 512-dim embeddings are **not** stored in FAISS; they live in MinIO via `clip_embedding_ref`.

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
| `signal_scores` | JSONB | NOT NULL, default `'{}'` | Individual signal values: `{"description_verification": 0.0, "image_similarity": 0.0, "product_identification": 0.0, "seller_behaviour": 0.0, "forensics": 0.0, "shared_intelligence": 0.0}` (or `null` per signal when unavailable) |
| `risk_config_snapshot` | JSONB | NOT NULL, default `'{}'` | Copy of the risk weights used (for reproducibility) |
| `recommendation` | VARCHAR(30) | NOT NULL | `'APPROVE'`, `'MANUAL_REVIEW'`, `'AUTO_HOLD'` |
| `assessed_at` | TIMESTAMPTZ | NOT NULL, default `now()` | Assessment completion timestamp |

**Indexes:** `listing_id`, `risk_tier`, `risk_score` (for queue sorting), `assessed_at`  
**Constraints:** `risk_tier IN ('LOW', 'MEDIUM', 'HIGH')`, `recommendation IN ('APPROVE', 'MANUAL_REVIEW', 'AUTO_HOLD')`

---

### 3.9 Table: `evidence`

Individual diagnostic evidence items that justify a risk assessment. Each item maps to one of the six capabilities.

| Column | Type | Constraints | Description |
|---|---|---|---|
| `id` | UUID | PK | Evidence item identifier |
| `assessment_id` | UUID | FK → `risk_assessments.id` ON DELETE CASCADE | Parent assessment |
| `matched_image_id` | UUID | FK → `listing_images.id` ON DELETE SET NULL, NULLABLE | The matched image, if this evidence involves a visual duplicate |
| `capability` | VARCHAR(30) | NOT NULL, indexed | `'DESCRIPTION_VERIFICATION'`, `'PRODUCT_IDENTIFICATION'`, `'SELLER_BEHAVIOUR'`, `'IMAGE_SIMILARITY'`, `'IMAGE_AUTHENTICITY'`, `'CROSS_PLATFORM_INTELLIGENCE'` |
| `signal_type` | VARCHAR(50) | NOT NULL, indexed | Specific signal within the capability: `'ATTRIBUTE_CONTRADICTED'`, `'ATTRIBUTE_CONSISTENT'`, `'ATTRIBUTE_NOT_VISIBLE'`, `'ATTRIBUTE_UNCERTAIN'`, `'PHASH_DUPLICATE'`, `'VECTOR_SIMILARITY'`, `'SHARED_INTELLIGENCE'`, `'FORENSICS_EXIF'`, `'FORENSICS_ELA'`, `'LISTING_VELOCITY'`, `'PRICE_ANOMALY'`, `'CROSS_ACCOUNT_REUSE'`, `'SIGNAL_UNAVAILABLE'` |
| `attribute_name` | VARCHAR(100) | NULLABLE | For `DESCRIPTION_VERIFICATION` findings: the attribute being checked (e.g. `'condition'`, `'colour'`, `'brand'`) |
| `claimed_value` | TEXT | NULLABLE | For `DESCRIPTION_VERIFICATION`: the exact text from the listing being examined |
| `verdict` | VARCHAR(20) | NULLABLE | For `DESCRIPTION_VERIFICATION`: `'CONSISTENT'`, `'CONTRADICTED'`, `'NOT_VISIBLE'`, `'UNCERTAIN'` |
| `observed_description` | TEXT | NULLABLE | For `DESCRIPTION_VERIFICATION`: plain-text description of what the image shows |
| `discrepancy_explanation` | TEXT | NULLABLE | For `DESCRIPTION_VERIFICATION`: plain-text explanation of the discrepancy |
| `confidence` | DECIMAL(4,3) | NOT NULL, CHECK (0 ≤ x ≤ 1) | Signal-specific confidence or severity (0.000–1.000) |
| `image_region_x` | DECIMAL(5,4) | NULLABLE | Normalised bounding box left edge (0–1) |
| `image_region_y` | DECIMAL(5,4) | NULLABLE | Normalised bounding box top edge (0–1) |
| `image_region_w` | DECIMAL(5,4) | NULLABLE | Normalised bounding box width (0–1) |
| `image_region_h` | DECIMAL(5,4) | NULLABLE | Normalised bounding box height (0–1) |
| `image_region_description` | VARCHAR(500) | NULLABLE | Human-readable description of the image region |
| `limitations` | TEXT | NULLABLE | Documented limitations affecting the conclusion |
| `details` | JSONB | NOT NULL, default `'{}'` | Signal-specific metadata (cosine score, ELA ratio, price Z-score, etc.) |
| `created_at` | TIMESTAMPTZ | NOT NULL, default `now()` | Creation timestamp |

**Indexes:** `assessment_id`, `signal_type`, `capability`, `verdict`  
**Constraints:** `verdict IN ('CONSISTENT', 'CONTRADICTED', 'NOT_VISIBLE', 'UNCERTAIN')` when `NOT NULL`; `capability IN ('DESCRIPTION_VERIFICATION', 'PRODUCT_IDENTIFICATION', 'SELLER_BEHAVIOUR', 'IMAGE_SIMILARITY', 'IMAGE_AUTHENTICITY', 'CROSS_PLATFORM_INTELLIGENCE')`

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
| `phash` | BIGINT | NOT NULL, indexed, signed 64-bit | pHash stored as a signed 64-bit integer (converted from the 16-char hex form). Enables PostgreSQL-native Hamming lookup: `bit_count(a # b) <= τ` |
| `dhash` | BIGINT | NULLABLE, indexed | dHash, same signed-int encoding |
| `fraud_category` | VARCHAR(50) | NOT NULL, default `'STOLEN_PHOTO'` | `'STOLEN_PHOTO'`, `'COUNTERFEIT'`, `'SCAM_LISTING'`, `'IDENTITY_FRAUD'`; supplied by the moderator decision (see `docs/api-specification.md` §6.9 — `fraud_category` is required when `add_to_intelligence` is true) |
| `notes` | VARCHAR(500) | NULLABLE | Brief non-PII case summary |
| `confirmed_at` | TIMESTAMPTZ | NOT NULL, default `now()` | Confirmation timestamp |

**Indexes:** `phash`, `dhash`, `source_platform_id`, `confirmed_at`  
**Constraints:** `fraud_category IN ('STOLEN_PHOTO', 'COUNTERFEIT', 'SCAM_LISTING', 'IDENTITY_FRAUD')`; `UNIQUE(phash, source_platform_id)` — the same hash reported by the same platform is stored once; the same hash reported by **different** platforms creates separate records (a deliberate design: cross-platform corroboration is signal, not duplication). The "duplicate not created" rule in the moderation API enforces this constraint.  
**PII constraint:** No seller name, email, IP address, or buyer data may be stored in this table.  
**Hamming lookup implementation:** PostgreSQL has no `hamming()` function over hex text. Intel hashes are stored as signed 64-bit integers, so lookups use the native `bit_count(? # phash) <= :tau` expression with a btree index on `phash` as a pre-filter (`phash BETWEEN ? - 2^33 AND ? + 2^33` prunes candidates before the exact bit count — optional optimisation; a linear scan is acceptable at ≤ 10⁵ rows).

---

### 3.12 Table: `model_versions`

Registry of AI model and risk configuration versions. Enables traceability of assessments back to the specific model that produced them.

| Column | Type | Constraints | Description |
|---|---|---|---|
| `id` | UUID | PK | Model version identifier |
| `name` | VARCHAR(100) | NOT NULL, UNIQUE | Version label (e.g. `"v1.0.0-resnet50-clip-vit-b32"`) |
| `weights_key` | VARCHAR(300) | NULLABLE | Object storage key for the model weights bundle |
| `risk_weights` | JSONB | NOT NULL | Serialised risk aggregation weights: `{"description_verification": 0.30, "image_similarity": 0.20, "product_identification": 0.15, "seller_behaviour": 0.15, "forensics": 0.10, "shared_intelligence": 0.10}` (sums to 1.00; see `docs/capabilities.md` §9.2 for the prototype-to-six-capability migration) |
| `thresholds` | JSONB | NOT NULL | Runtime decision thresholds, calibrated on the calibration split: `{"tau_phash": 10, "tau_intel": 10, "theta_lo": 0.80, "c_hi": 0.30, "c_lo": 0.15, "tau_risk": 55, "tau_hold": 85, "tau_velocity": 10, "tau_price": 0.65}`. All values are initial defaults, replaced by the Day 42 calibration, which writes both `thresholds.json` (evaluation artefact) and a fixture updating this column. Services read thresholds from the active `ModelVersion` — never from a file. |
| `is_active` | BOOLEAN | NOT NULL, default `false` | Exactly one version should be active at a time |
| `created_at` | TIMESTAMPTZ | NOT NULL, default `now()` | Version registration timestamp |

**Indexes:** `is_active`, `name` (unique)  
**Constraints:** Application logic (not database constraint) ensures at most one `is_active = true` row at a time.

---

### 3.13 Table: `webhook_deliveries`

Audit trail and reliability tracking for every outbound webhook attempt. Supports retry, dead-letter inspection, and manual re-trigger.

| Column | Type | Constraints | Description |
|---|---|---|---|
| `id` | UUID | PK | Delivery record identifier |
| `platform_id` | UUID | FK → `platforms.id` ON DELETE CASCADE | Target platform |
| `analysis_job_id` | UUID | FK → `analysis_jobs.id` ON DELETE CASCADE | Associated job |
| `event_type` | VARCHAR(50) | NOT NULL | e.g. `'assessment.completed'`, `'assessment.failed'` |
| `event_id` | UUID | NOT NULL, UNIQUE, default `gen_random_uuid()` | Idempotency key; platforms should deduplicate on this |
| `payload` | JSONB | NOT NULL | Serialised webhook payload (snapshot at dispatch time) |
| `attempt_count` | SMALLINT | NOT NULL, default `0` | Total delivery attempts made |
| `status` | VARCHAR(20) | NOT NULL, default `'PENDING'`, indexed | `'PENDING'`, `'DELIVERED'`, `'FAILED'`, `'DEAD'` |
| `last_attempt_at` | TIMESTAMPTZ | NULLABLE | Timestamp of most recent attempt |
| `next_attempt_at` | TIMESTAMPTZ | NULLABLE, indexed | Scheduled time for next retry attempt |
| `response_status_code` | SMALLINT | NULLABLE | HTTP status code from the last attempt |
| `response_body` | TEXT | NULLABLE | First 500 characters of the last response body (for debugging) |
| `created_at` | TIMESTAMPTZ | NOT NULL, default `now()` | Initial dispatch timestamp |
| `delivered_at` | TIMESTAMPTZ | NULLABLE | Timestamp of successful delivery |

**Indexes:** `platform_id`, `status`, `next_attempt_at`, `event_id` (unique)  
**Constraints:** `status IN ('PENDING', 'DELIVERED', 'FAILED', 'DEAD')`  
**Retry policy:** Celery Beat schedules retry sweeps. A maximum of **5 total attempts per cycle** are made, with backoff between failures: +5 s, +25 s, +125 s, +625 s. After the **5th** failed attempt, `status` is set to `'DEAD'`. Dead deliveries can be manually re-queued via `POST /api/v1/platforms/{platform_id}/webhook-deliveries/{delivery_id}/retry/`, which **increments the attempt cycle** (see §3.16) and resets `attempt_count` to 0. Each individual attempt is recorded as a `WebhookDeliveryAttempt` row. **Signature freshness:** each attempt is signed with a fresh `X-Image Similarity-Timestamp` at dispatch time — signatures are never stored and reused, so no retry is rejected as stale (see `docs/api-specification.md` §7.3).  
**Retention:** Delivery payloads and attempts are retained for 30 days, then purged by a Celery Beat cleanup task. The payload contains listing titles and risk metadata that must not accumulate indefinitely (KDPA data-minimisation).

---

### 3.14 Table: `faiss_index_state`

Tracks the state of the FAISS index for safe single-writer management and recovery. Only one active index record should exist at a time.

| Column | Type | Constraints | Description |
|---|---|---|---|
| `id` | UUID | PK | State record identifier |
| `index_file_key` | VARCHAR(300) | NOT NULL | Path to `faiss_resnet.bin` on the shared volume |
| `vector_count` | BIGINT | NOT NULL, default `0` | Total vectors ever assigned; the **next available ID** is `vector_count` (counter is monotonic — IDs are never reused even after deletion) |
| `dimension` | INTEGER | NOT NULL, default `2048` | Embedding dimension of the ResNet-50 index (fixed at 2048) |
| `index_type` | VARCHAR(50) | NOT NULL, default `'IndexIDMap2(IndexFlatIP(2048))'` | FAISS index construction; recorded for recovery verification |
| `last_rebuilt_at` | TIMESTAMPTZ | NULLABLE | Timestamp of last full rebuild from PostgreSQL |
| `last_updated_at` | TIMESTAMPTZ | NOT NULL, default `now()` | Timestamp of last vector insertion |
| `checksum` | VARCHAR(64) | NULLABLE | SHA-256 of the index file at last persist (for integrity verification) |
| `is_locked` | BOOLEAN | NOT NULL, default `false` | Write-lock flag; set by the index-writer worker during mutation |
| `locked_by_task_id` | VARCHAR(50) | NULLABLE | Celery task ID currently holding the write lock |
| `locked_at` | TIMESTAMPTZ | NULLABLE | Lock acquisition timestamp (for stale-lock detection) |

**Indexes:** `is_locked`, `last_updated_at`  
**Constraints:** Only one row should exist. Application logic enforces this via `get_or_create` with a fixed sentinel UUID.  
**Purpose:** Coordinates the single-writer FAISS architecture described in `docs/architecture.md` Section 13.

---

### 3.15 Table: `moderator_platform_assignments`

Maps moderators to the platforms they are authorised to review. All moderation endpoint queryset filters consult this table. Without it, the "moderators see only their assigned platforms" claim in the architecture cannot be enforced.

| Column | Type | Constraints | Description |
|---|---|---|---|
| `id` | UUID | PK | Assignment record identifier |
| `moderator_id` | UUID | FK → `accounts_customuser.id` ON DELETE CASCADE | The moderator |
| `platform_id` | UUID | FK → `platforms.id` ON DELETE CASCADE | The platform the moderator may review |
| `role` | VARCHAR(20) | NOT NULL, default `'REVIEWER'` | `'REVIEWER'`, `'LEAD'` (lead can re-assign others; reserved for future use) |
| `assigned_at` | TIMESTAMPTZ | NOT NULL, default `now()` | Assignment timestamp |
| `revoked_at` | TIMESTAMPTZ | NULLABLE | Revocation timestamp; a non-null value means the assignment is inactive |

**Indexes:** `moderator_id`, `platform_id`, composite `(moderator_id, platform_id)` (unique **partial**, where `revoked_at IS NULL`)  
**Constraints:** `UNIQUE(moderator_id, platform_id) WHERE revoked_at IS NULL` — a moderator has at most **one active** assignment per platform at a time. Historical (revoked) assignments are retained for the audit trail.  
**Authorization behaviour:**
- A moderator's platform scope is: `SELECT platform_id FROM moderator_platform_assignments WHERE moderator_id = :user AND revoked_at IS NULL`.
- Moderation endpoints intersect the requested queryset with this scope.
- Admins (`is_staff=True` or `role='ADMIN'`) bypass the assignment filter and see all platforms.
- Assignments are managed via the Django admin or `POST /api/v1/admin/moderator-assignments/` (admin-only).

---

### 3.16 Table: `webhook_delivery_attempts`

Individual record for every webhook delivery attempt (both successes and failures). Provides the complete delivery history that `webhook_deliveries.attempt_count` summarises.

| Column | Type | Constraints | Description |
|---|---|---|---|
| `id` | UUID | PK | Attempt record identifier |
| `delivery_id` | UUID | FK → `webhook_deliveries.id` ON DELETE CASCADE | Parent delivery |
| `cycle` | SMALLINT | NOT NULL, default `1` | Retry cycle: 1 for the original sequence, incremented by each manual retry (supports attempt-number reuse after manual re-queue) |
| `attempt_number` | SMALLINT | NOT NULL | 1 through 5 within a cycle |
| `attempted_at` | TIMESTAMPTZ | NOT NULL, default `now()` | When the HTTP request was made |
| `response_status_code` | SMALLINT | NULLABLE | HTTP status returned (NULL on timeout or connection error) |
| `failure_reason` | VARCHAR(200) | NULLABLE | `'TIMEOUT'`, `'CONNECTION_ERROR'`, `'DNS_FAILURE'`, `'SSRF_BLOCKED'`, `'NON_2XX_RESPONSE'`, `'STALE_SIGNATURE'`, NULL on success |
| `response_body_snippet` | TEXT | NULLABLE | First 500 characters of the response body (debugging) |
| `latency_ms` | INTEGER | NULLABLE | Round-trip request latency in milliseconds |

**Indexes:** `delivery_id`, composite `(delivery_id, cycle, attempt_number)` (unique)  
**Constraints:** `UNIQUE(delivery_id, cycle, attempt_number)` — one row per attempt number per cycle per delivery. `attempt_number` between 1 and 5 (enforced by application; the retry sweep refuses to create a 6th attempt within a cycle and marks the delivery `DEAD` instead). **The manual retry endpoint increments `webhook_deliveries`' current cycle and resets `attempt_count` to 0** — the next attempt #1 inserts under `cycle = 2`, avoiding the unique-key collision that a plain reset would cause.  
**Retention:** Purged alongside the parent `webhook_deliveries` row after 30 days.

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
| `RiskAssessment` → `Evidence` | One-to-many | Multiple evidence items; each maps to one of the six capabilities |
| `RiskAssessment` → `ModerationDecision` | One-to-many | Multiple decisions allowed for appeal history |
| `ListingImage` → `FraudIntelligenceRecord` | Many-to-many (soft) | An intelligence record references the source image (nullable) |
| `Evidence` → `ListingImage` | Many-to-one (nullable) | Evidence may reference the matched duplicate image |
| `ModelVersion` → `RiskAssessment` | One-to-many | Each assessment records its model version |
| `CustomUser` → `ModerationDecision` | One-to-many | A moderator makes many decisions |
| `CustomUser` → `ModeratorPlatformAssignment` | One-to-many | A moderator has assignments to one or more platforms |
| `Platform` → `ModeratorPlatformAssignment` | One-to-many | A platform can have multiple assigned moderators |
| `Platform` → `WebhookDelivery` | One-to-many | Each platform accumulates a delivery audit trail |
| `AnalysisJob` → `WebhookDelivery` | One-to-many | A job may trigger multiple delivery attempts |
| `WebhookDelivery` → `WebhookDeliveryAttempt` | One-to-many | Up to 5 attempts per delivery, each individually recorded |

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

The FAISS index is an `IndexIDMap2(IndexFlatIP(2048))` storing L2-normalised 2048-dimensional ResNet-50 vectors. `IndexIDMap2` allows explicit integer ID assignment (`add_with_ids`) and vector removal (`remove_ids`), which the plain `IndexFlatIP` does not support.

**Insertion flow:**
1. Worker extracts the 2048-dim embedding for image with UUID `A`.
2. Worker dispatches `index_add_task` to the single-writer `index_write` queue.
3. The index-writer reads the next available ID from `faiss_index_state.vector_count` (a monotonic counter), e.g. `42`.
4. It calls `index.add_with_ids(vector, np.array([42], dtype=np.int64))`.
5. It persists the index atomically (write-then-rename), increments `vector_count` to `43`, and writes `UPDATE listing_images SET embedding_faiss_id = 42 WHERE id = 'A'`.

**Search flow:**
1. Query image 2048-dim embedding extracted (same preprocessing pipeline).
2. `index.search(query_vector, k=10)` returns explicit integer IDs and inner products (= cosine similarity for unit vectors).
3. `SELECT id, listing_id FROM listing_images WHERE embedding_faiss_id IN (42, 7, 99, ...)` resolves UUIDs.

**Deletion flow:**
1. When a listing is rejected/deleted, the worker calls `index.remove_ids(np.array([42], dtype=np.int64))`.
2. `UPDATE listing_images SET embedding_faiss_id = NULL WHERE id = 'A'`.
3. The ID `42` is **not reused**; `vector_count` never decreases. Gaps in the ID space are expected and harmless.

**Reconciliation (PostgreSQL ↔ FAISS):** A Celery Beat task (`reconcile_faiss_index`) runs hourly:
- **DB row without vector:** `SELECT id, embedding_faiss_id FROM listing_images WHERE embedding_faiss_id IS NOT NULL` is compared against `index.ntotal` and the index ID set. Any DB ID missing from the index is re-queued for `index_add_task`.
- **Vector without DB row:** Any index ID whose `listing_images.embedding_faiss_id` no longer resolves (e.g. a listing was hard-deleted while the index was stale) is removed via `remove_ids`.
- Discrepancies are logged for monitoring.

**Rebuild flow:**
1. If `faiss_resnet.bin` is lost or checksum-fails: query `SELECT id, embedding_faiss_id FROM listing_images WHERE embedding_faiss_id IS NOT NULL ORDER BY embedding_faiss_id ASC`.
2. Re-extract 2048-dim embeddings in `embedding_faiss_id` order and rebuild the index via `add_with_ids` preserving the original IDs.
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
- **UUID CustomUser migration:** `AUTH_USER_MODEL` must be set before the first `migrate` run on a fresh database. If migrating an existing project with integer PKs, a full database reset is required. This project assumes a fresh database; there is no migration path from an integer user PK.
- The `faiss_index_state` table is seeded in a data migration with one sentinel row (fixed UUID `00000000-0000-0000-0000-000000000001`) so the application can always `get_or_create` safely.
- The `webhook_deliveries` table uses `next_attempt_at` as a scheduler index; a Celery Beat periodic task sweeps for `status='PENDING'` rows where `next_attempt_at <= now()`.
- `encrypted_webhook_secret` on `platform_credentials` requires the `django-cryptography` (or equivalent) library to be in `INSTALLED_APPS` and `FIELD_ENCRYPTION_KEY` to be set in the environment before running migrations that add this column.

---

## 9. Data Dictionary Summary

| Table | Record Lifecycle |
|---|---|
| `platforms` | Created by admin; updated on status change; never deleted (soft status) |
| `platform_credentials` | Created on platform registration or key rotation; revoked (never deleted) |
| `accounts_customuser` | Created by admin; deactivated (never deleted) to preserve audit trail |
| `sellers` | Created on first listing submission from an unknown `account_ref`; `display_name` copied from the optional `seller_display_name` submission field; deleted only via the soft-delete procedure below |

**Seller deletion procedure (KDPA erasure).** A hard `DELETE` of a seller row is impossible by design: `listings.seller_id` and downstream `moderation_decisions.assessment_id` FKs are `ON DELETE RESTRICT` to preserve the moderation audit trail. Erasure is a soft-delete: (1) `DELETE /api/v1/admin/sellers/{id}/` sets `sellers.status` to `'ERASED'`, clears `display_name`, and clears the platform-held contact field; (2) the seller's listings are anonymised (`title`/`description` replaced with `[erased]`, images removed from MinIO and their FAISS vectors `remove_ids`-ed); (3) `fraud_intel_records` and `moderation_decisions` rows are **retained** (they contain no PII by design and are the audit trail); (4) the pre-signed URLs of the removed images expire naturally. This procedure — not "cascading deletes" — is what `docs/architecture.md` §14.6 refers to.

| `listings` | Created on submission; status transitions: PENDING → PROCESSING → ASSESSED → FLAGGED or APPROVED; `attributes` JSONB populated from the `attributes` submission field |
| `listing_images` | Created with listing; fingerprints populated by Celery worker; `storage_deleted_at` set by `purge_expired_images` task one year after `uploaded_at`; embeddings and fingerprints retained after original deletion |
| `analysis_jobs` | Created on listing submission; terminal states: COMPLETED, FAILED, CANCELLED |
| `risk_assessments` | Created by Celery worker on job completion; immutable after creation |
| `evidence` | Created with risk assessment; immutable; includes per-attribute CAP 1 findings with verdicts, image regions, and limitations |
| `moderation_decisions` | Created by moderator action; immutable (new decision appended, not updated) |
| `fraud_intel_records` | Created by moderation workflow; persists indefinitely; no PII |
| `model_versions` | Created by deployment workflow; immutable after creation; activation toggled separately |
| `webhook_deliveries` | Created when an AnalysisJob completes and the platform has a webhook URL; terminal states: DELIVERED, DEAD; purged after 30 days |
| `webhook_delivery_attempts` | Created per attempt (max 5); purged with parent delivery after 30 days |
| `faiss_index_state` | Single row; updated on every index mutation and rebuild; embeddings in this index are retained after original image deletion |
| `moderator_platform_assignments` | Created by admin; revoked (never deleted) to preserve authorization audit trail |
