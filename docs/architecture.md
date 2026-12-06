# System Architecture — Image Similarity Fraud Detection

**Project:** Image Similarity — AI-Powered Image Similarity and Cross-Platform Fraud Detection System for E-Commerce Security  
**Author:** Emmanuel Kibet (P01/0339/2023)  
**Institution:** Mama Ngina University College | Department of Computer Science  
**Document Version:** 2.3  

---

## 1. Architecture Vision

Image Similarity is an independent, AI-powered, cross-platform fraud detection and product listing verification service. It is implemented as a **modular monolithic Django application with asynchronous AI background processing**. All backend logic lives inside a single deployable Django project organised into well-bounded Django apps. Heavy AI work runs in separate Celery worker processes, decoupled from the HTTP request cycle via a Redis message broker.

### 1.1 Six Core Capabilities

Image Similarity delivers **six core detection capabilities** described fully in `docs/capabilities.md`. In brief:

| Capability | Role in architecture | Signal weight (initial) |
|---|---|---|
| **CAP 1 — Image-to-Description Verification** | PRIMARY — CLIP + VLM compare listing claims against images | 0.30 |
| **CAP 2 — Product Identification** | Classify product category and model from images | 0.15 |
| **CAP 3 — Seller Behaviour Analysis** | Velocity, pricing, cross-account reuse signals | 0.15 |
| **CAP 4 — Image-to-Image Comparison** | pHash + ResNet-50 FAISS similarity | 0.20 |
| **CAP 5 — Image Authenticity** | EXIF metadata + ELA forensics | 0.10 |
| **CAP 6 — Cross-Platform Intelligence** | pHash lookup in shared intelligence repository | 0.10 |

CAP 1 (image-to-description verification) is the **primary detection function**. CAP 4 (image similarity) is an **additional** function, not the primary one.

### 1.2 Architecture Rationale

- A monolith is simpler to develop, test, and present than a microservices cluster at academic project scale.
- Celery worker decoupling keeps HTTP latency low while permitting realistic AI processing times.
- Every component boundary is defined clearly enough that individual modules can be replaced or extracted without rewriting the rest of the system.
- PostgreSQL is the single relational source of truth; FAISS is a derived, reconstructable search index.
- Original images are stored in object storage and automatically deleted one year after upload. Extracted fingerprints and embeddings are retained independently (see `docs/capabilities.md` §11).

---

## 2. Technology Stack

| Layer | Technology | Version Constraint | Rationale |
|---|---|---|---|
| **Language** | Python | 3.12+ | Modern typing, performance, broad AI library support |
| **Web Framework** | Django | 6.x (verify dependency compatibility) | ORM, admin, migrations, security defaults |
| **REST Layer** | Django REST Framework | 3.15+ | Serialisers, permission classes, viewsets |
| **Authentication** | Django SimpleJWT | 5.3+ | Stateless JWT for dashboard users |
| **Task Queue** | Celery | 5.3+ | Distributed async worker pool |
| **Message Broker** | Redis | 7.x | Low-latency task queue and result backend |
| **Database** | PostgreSQL | 16+ | ACID, JSONB, UUID support, reliable indexing |
| **Object Storage (Dev)** | S3-compatible local store | Pinned image digest (see note) | S3-compatible local object storage for development |
| **Object Storage (Prod)** | S3-compatible | — | AWS S3, Cloudflare R2, or equivalent |
| **Deep Learning** | PyTorch | 2.2+ | ResNet-50 and CLIP feature extraction |
| **Image Hashing** | ImageHash | 4.3+ | pHash and dHash fingerprinting |
| **Computer Vision** | OpenCV | 4.9+ | Preprocessing and ELA |
| **Image I/O** | Pillow | 10.x+ | Format conversion and EXIF parsing |
| **Vector Search** | FAISS | 1.7+ | Exact inner-product nearest-neighbour search |
| **ML Utilities** | scikit-learn, NumPy | Compatible | Normalisation, evaluation metrics |
| **Frontend Framework** | React | 19 | Moderator dashboard SPA |
| **Frontend Build** | Vite | 5.x+ | Fast HMR development server |
| **Frontend Language** | TypeScript | 5.x+ | Type safety |
| **CSS** | Tailwind CSS | 4.x | Utility-first responsive styling |
| **HTTP Client** | Axios | 1.x | API communication from React |
| **Routing (Frontend)** | React Router | 6.x+ | SPA navigation |
| **Reverse Proxy** | NGINX | 1.25+ | TLS termination, static files, upstream proxy |
| **Containerisation** | Docker + Docker Compose | 24+ / 2.x | Reproducible environments |
| **WooCommerce Plugin** | PHP | 8.1+ | WordPress product lifecycle hooks |

> **Dependency compatibility note:** Django 6.0 was released 3 December 2025. Before pinning, verify that `django-rest-framework`, `djangorestframework-simplejwt`, `django-storages`, and `celery[redis]` publish releases declaring Django 6 support in their classifiers; pin exact tested versions (every "x+" floor in this table is a minimum, not a verified pin). If a dependency has not declared Django 6 support, Django 5.2 LTS is the documented fallback.

> **Object storage for development (MinIO end-of-life):** Upstream MinIO was archived 13 February 2026 and receives no fixes. Decision: **pin the last community MinIO image by digest** in `docker-compose.yml` and treat it as a development-only, unpatched component; production uses a maintained S3 provider. Alternative local stores (SeaweedFS, Garage) remain unverified options. Because only `django-storages` and `boto3` touch the store, no architectural change is required to swap it. Server-side container env vars are `MINIO_ROOT_USER` / `MINIO_ROOT_PASSWORD` (the `MINIO_ACCESS_KEY`/`MINIO_SECRET_KEY` server variables are deprecated); Django keeps separate client variables. A `MINIO_PUBLIC_ENDPOINT` is required so pre-signed URLs use a browser-reachable host (the internal `minio:9000` host is unreachable from the browser).

---

## 3. Overall System Architecture

```mermaid
flowchart TD
    subgraph Clients["Client Integration Layer"]
        WC["WooCommerce Plugin\n(PHP 8)"]
        DEMO["Demo Marketplace\n(React / Vite)"]
        DASH["Moderator Dashboard\n(React 19 / TypeScript)"]
    end

    subgraph Gateway["API & Authentication Layer"]
        NGINX["NGINX\nReverse Proxy / TLS"]
        DRF["Django REST Framework\nRouting · Serialisation · Auth"]
        JWT["SimpleJWT\nBearer token auth"]
        APIKEY["Platform API-Key Auth\nHMAC-validated key middleware"]
    end

    subgraph DjangoApps["Marketplace Application (Django Apps)"]
        ACC["accounts app\nUser · Role · Session"]
        PLT["platforms app\nPlatform · PlatformCredential"]
        MKT["marketplace app\nSeller · Listing · ListingImage"]
        MOD["moderation app\nRiskAssessment · Evidence · ModerationDecision"]
        INTEL["intelligence app\nFraudIntelligenceRecord"]
        JOBS["jobs app\nAnalysisJob · ModelVersion"]
    end

    subgraph Ingestion["Image Ingestion & Preprocessing"]
        UPLOAD["Image Upload Handler\nMIME validation · size check"]
        MINIO["MinIO / S3\nObject Storage"]
    end

    subgraph AI["AI Fraud Detection Modules (Celery Workers)"]
        PREPRO["Preprocessor\n224×224 · RGB normalise"]
        PHASH["Perceptual Hashing\npHash · dHash · Hamming"]
        EMBED["Deep Embeddings\nResNet-50 · CLIP visual"]
        FAISS_SVC["FAISS Vector Search\nIndexFlatIP · cosine sim"]
        FORENSIC["Image Forensics\nEXIF · ELA"]
        CLIP_TXT["Image-Text Consistency\nCLIP multimodal cosine"]
        BEHAV["Seller Behaviour\nVelocity · Price Z-score · Reuse"]
        RISK["Risk Aggregation Engine\nWeighted multi-signal scorer"]
        EVID["Evidence Builder\nDiagnostic record construction"]
    end

    subgraph Async["Background Processing"]
        BROKER["Redis\nMessage Broker"]
        RESULTS["Redis Result Backend\nJob status · task state"]
    end

    subgraph DataLayer["Data Layer"]
        PG[("PostgreSQL 16\nRelational source of truth")]
        FAISS_IDX[("FAISS Index\nIn-memory + serialised .bin")]
    end

    WC -- "HTTPS + X-API-Key" --> NGINX
    DEMO -- "HTTPS + X-API-Key" --> NGINX
    DASH -- "HTTPS + Bearer JWT" --> NGINX
    NGINX --> DRF
    DRF --> JWT
    DRF --> APIKEY
    DRF --> ACC
    DRF --> PLT
    DRF --> MKT
    DRF --> MOD
    DRF --> INTEL
    DRF --> JOBS

    MKT --> UPLOAD
    UPLOAD --> MINIO
    MKT -->|"enqueue AnalysisJob"| BROKER
    BROKER --> PREPRO
    PREPRO --> PHASH --> EMBED --> FAISS_SVC
    PREPRO --> FORENSIC
    EMBED --> CLIP_TXT
    FAISS_SVC <--> FAISS_IDX
    PHASH --> RISK
    EMBED --> RISK
    FORENSIC --> RISK
    CLIP_TXT --> RISK
    BEHAV --> RISK
    MKT -->|"seller history"| BEHAV
    RISK --> EVID
    EVID -->|"write RiskAssessment + Evidence"| PG
    EVID --> RESULTS

    ACC --> PG
    PLT --> PG
    MKT --> PG
    MOD --> PG
    INTEL --> PG
    JOBS --> PG
```

---

## 4. Backend Component Architecture

```mermaid
flowchart LR
    subgraph django["Django Project (backend/)"]
        subgraph config["config/"]
            SETTINGS["settings/\nbase · development · production"]
            URLS["urls.py\nRoot URL router"]
            CELERY_CFG["celery.py\nCelery app configuration"]
        end

        subgraph accounts["accounts/"]
            USER_MODEL["CustomUser model\nuuid pk · role · is_staff · is_superuser"]
            JWT_VIEWS["JWT views\nTokenObtainPair · Refresh · Verify"]
        end

        subgraph platforms["platforms/"]
            PLT_MODEL["Platform model"]
            CRED_MODEL["PlatformCredential model\nhashed_key · prefix · revoked"]
            KEY_GEN["key_service.py\nSecure generation · HMAC verify"]
        end

        subgraph marketplace["marketplace/"]
            SELLER_M["Seller model"]
            LISTING_M["Listing model"]
            IMG_M["ListingImage model"]
            SUBMIT_V["ListingSubmitView\nmultipart · async enqueue"]
            STATUS_V["AnalysisJobStatusView\npoll job state"]
        end

        subgraph jobs["jobs/"]
            JOB_M["AnalysisJob model\nstatus · celery_task_id"]
            MV_MODEL["ModelVersion model\nname · weights_path · active"]
        end

        subgraph fraud_engine["fraud_engine/"]
            TASKS["tasks.py\nrun_analysis_task (Celery)"]
            PREPRO_S["services/preprocessing.py"]
            PHASH_S["services/phash_service.py"]
            EMBED_S["services/embedding_service.py"]
            FAISS_S["services/vector_store.py"]
            FORENSIC_S["services/forensics_service.py"]
            CONSIST_S["services/consistency_service.py"]
            BEHAV_S["services/behavior_service.py"]
            RISK_S["services/risk_aggregator.py"]
            EVIDENCE_S["services/evidence_builder.py"]
        end

        subgraph moderation["moderation/"]
            ASSESS_M["RiskAssessment model"]
            EVID_M["Evidence model"]
            MODDEC_M["ModerationDecision model"]
            QUEUE_V["ModerationQueueView"]
            DECIDE_V["ModerationDecisionView"]
        end

        subgraph intelligence["intelligence/"]
            INTEL_M["FraudIntelligenceRecord model"]
            LOOKUP_V["IntelligenceLookupView"]
        end
    end

    URLS --> accounts
    URLS --> platforms
    URLS --> marketplace
    URLS --> jobs
    URLS --> moderation
    URLS --> intelligence
    TASKS --> fraud_engine
```

---

## 5. Image Processing Workflow

```mermaid
sequenceDiagram
    participant Client as Platform Client
    participant API as Django API (DRF)
    participant Storage as MinIO / S3
    participant DB as PostgreSQL
    participant Queue as Redis Broker
    participant Worker as Celery Worker

    Client->>API: POST /api/v1/listings/ (multipart)
    API->>API: Authenticate API key (HMAC check)
    API->>API: Validate image MIME, size ≤ 10 MB, dims ≥ 100×100
    API->>Storage: Upload raw image (store object key)
    API->>DB: INSERT Listing + ListingImage (object_key, status=PENDING)
    API->>DB: INSERT AnalysisJob (status=QUEUED)
    API-->>Client: 202 Accepted { job_id, listing_id, poll_url }

    Queue->>Worker: Deliver run_analysis_task(job_id)
    Worker->>DB: UPDATE AnalysisJob status=PROCESSING
    Worker->>Storage: Download image bytes (via object_key)
    Worker->>Worker: Preprocess → 224×224 RGB, ImageNet normalise
    Worker->>Worker: Compute pHash + dHash (apply EXIF orientation first)
    Worker->>Worker: Extract ResNet-50 embedding (2048-dim, L2-normalised)
    Worker->>Worker: Extract CLIP visual embedding (512-dim, L2-normalised)
    Worker->>Worker: L2-normalise both vectors
    Worker->>Worker: FAISS SEARCH (exclude self) — cosine to nearest non-self vector
    Worker->>Worker: Run forensics, text consistency, behaviour
    Worker->>Worker: Aggregate risk score + build evidence
    Worker->>DB: INSERT RiskAssessment + Evidence records
    Worker->>DB: UPDATE AnalysisJob status=COMPLETED
    Worker->>Queue: enqueue index_add_task (async, AFTER search)
    Note over Queue: index_write queue (single writer)
    Queue->>Worker: Writer task: add_with_ids, persist index
    Worker->>DB: Writer ONLY: UPDATE ListingImage.embedding_faiss_id
    Worker->>Client: POST webhook (if webhook_url configured)
```

---

## 6. Asynchronous Celery Processing

```mermaid
flowchart TD
    SUBMIT["POST /api/v1/listings/\nDjango view (synchronous)"]
    QUEUE_TASK["Celery .delay()\nenqueue run_analysis_task(job_id)"]
    REDIS["Redis Broker\nTask queue"]
    WORKER["Celery Worker\nrun_analysis_task(job_id)"]

    subgraph pipeline["AI Pipeline (inside Celery worker) — Six Capabilities"]
        P1["1. Download image from MinIO"]
        P2["2. Preprocess — EXIF-correct, 224×224 RGB, ImageNet normalise"]
        P3["3. Compute pHash + dHash (full-resolution EXIF-corrected image)"]
        P4["4. Check shared fraud intelligence (CAP 6 — hash lookup)"]
        P5["5. ★ CAP 1 PRIMARY: Description verification\n   Parse listing attributes → check each claim vs image\n   CLIP cosine + VLM attribute checking\n   Produce per-attribute verdicts + bounding boxes"]
        P6["6. CAP 2: Product identification\n   Category + model classification from image"]
        P7["7. Extract ResNet-50 2048-dim embedding (CAP 4)"]
        P8["8. FAISS similarity search (CAP 4 — non-self, before index-add)"]
        P9["9. Run image forensics — EXIF + ELA (CAP 5)"]
        P10["10. Compute seller behaviour score (CAP 3)"]
        P11["11. Aggregate weighted risk score (all six signals)"]
        P12["12. Build structured evidence report"]
    end

    PERSIST["Write RiskAssessment +\nEvidence to PostgreSQL"]
    NOTIFY["Update AnalysisJob status=COMPLETED\nStore assessment_id in Redis result backend"]
    WEBHOOK["Optional: POST result\nto platform webhook_url (HMAC-signed)"]

    SUBMIT --> QUEUE_TASK --> REDIS --> WORKER
    WORKER --> P1 --> P2 --> P3 --> P4 --> P5 --> P6
    P6 --> P7 --> P8 --> P9 --> P10 --> P11 --> P12
    P12 --> PERSIST --> NOTIFY --> WEBHOOK
```

The Django API view responds with `202 Accepted` immediately after enqueuing. The client platform polls `GET /api/v1/jobs/{job_id}/` or awaits the webhook callback to retrieve the completed risk assessment.

---

## 7. Deployment Architecture

```mermaid
flowchart TD
    subgraph Host["Docker Compose Host (8 services)"]
        NGINX_C["nginx container\n:443 TLS / :80 redirect"]
        DJANGO_C["django container\ngunicorn :8000"]
        WORKER_C["celery-worker container\nqueues: ai_processing + maintenance"]
        WRITER_C["celery-index-writer container\nqueue: index_write (concurrency=1)"]
        BEAT_C["celery-beat container\nperiodic maintenance tasks"]
        PG_C["postgres container\n:5432"]
        REDIS_C["redis container\n:6379 (AOF)"]
        MINIO_C["object-store container\n:9000 API / :9001 Console\n(pinned digest)"]
    end

    NGINX_C -->|"proxy_pass :8000"| DJANGO_C
    DJANGO_C -->|"SQL"| PG_C
    DJANGO_C -->|"broker"| REDIS_C
    DJANGO_C -->|"S3 API"| MINIO_C
    WORKER_C -->|"SQL"| PG_C
    WORKER_C -->|"broker + results"| REDIS_C
    WORKER_C -->|"S3 API"| MINIO_C
    WRITER_C -->|"SQL (embedding_faiss_id)"| PG_C
    WRITER_C -->|"S3 API"| MINIO_C
    BEAT_C -->|"broker"| REDIS_C

    subgraph Volumes["Named Docker Volumes"]
        PG_VOL["postgres_data"]
        REDIS_VOL["redis_data"]
        MINIO_VOL["minio_data"]
        FAISS_VOL["faiss_index\n(writer writes; workers read)"]
    end

    PG_C --- PG_VOL
    REDIS_C --- REDIS_VOL
    MINIO_C --- MINIO_VOL
    WRITER_C --- FAISS_VOL
    WORKER_C --- FAISS_VOL
    DJANGO_C --- FAISS_VOL
```

All secrets (database password, Django `SECRET_KEY`, MinIO credentials, JWT signing key) are injected via environment variables or a `.env` file listed in `.gitignore` and never committed to version control.

---

## 8. Component Responsibilities

### 8.1 Client Integration Layer

| Component | Responsibility |
|---|---|
| **WooCommerce Plugin (PHP 8)** | Hooks into `woocommerce_new_product` and `woocommerce_update_product`. Serialises product data and images; dispatches an HTTPS POST using the platform's API key. Displays fraud badges and evidence meta-boxes in the WooCommerce admin. |
| **Demo Marketplace (React)** | A headless simulated store for controlled testing. Operates as an independent registered platform with its own API key. |
| **Moderator Dashboard (React 19 / TS)** | An SPA providing the flagged listing inbox, side-by-side visual evidence inspector, and decision submission. Authenticates via JWT. |

### 8.2 API & Authentication Layer

| Component | Responsibility |
|---|---|
| **NGINX** | TLS termination, HTTP→HTTPS redirect, static file serving, `multipart/form-data` buffering (`client_max_body_size 110m` to permit 10 × 10 MB submissions), upstream proxy to Gunicorn. |
| **Django REST Framework** | URL routing, request parsing, serialiser validation, response formatting, pagination, throttling. |
| **SimpleJWT** | Issues short-lived access tokens (15 min) and long-lived refresh tokens (7 days) for dashboard users. |
| **Platform API-Key Auth** | Custom DRF authentication class. Its `authenticate()` returns `(PlatformPrincipal, credential)` where `PlatformPrincipal` is a lightweight object with `is_authenticated = True`, `is_platform = True`, `platform_id`, and `credential_id` — platform API-key callers are **not** Django users, and every permission/throttle class is written against these attributes. It extracts `X-API-Key`, computes the HMAC-SHA256 digest, and looks the credential up by `hashed_key` (an indexed DB equality query — no secret-dependent comparison; `hmac.compare_digest` is used only if a prefix pre-filter is ever added). The class implements `authenticate_header()` returning `WWW-Authenticate: X-API-Key` so unauthenticated requests receive **401**, not 403. |

**Permission classes:** `IsPlatform` (platform API key via `PlatformPrincipal`), `IsModerator`, `IsAdmin`, `IsModeratorOrAdmin` (definitions in `docs/database-schema.md` §3.3). A `PlatformKeyThrottle` (DRF `UserRateThrottle` subclass keyed on `credential_id`) implements per-key rate limiting.

**Model loading (worker memory):** ResNet-50 and CLIP are loaded **once per worker process** via a `worker_process_init` signal — not per task (per-task loading would cost ~10 s and ~0.5 GB per invocation, blowing both the <60 s processing target and the memory budget at concurrency 4). `torch.set_num_threads` is set from the `TORCH_NUM_THREADS` environment variable to prevent thread oversubscription.

**Cross-platform evidence redaction (C9):** when an assessment is served to a platform API key, the `evidence` array redacts `matched_image_id`, `matched_image_url`, `source_listing_id`, and `source_platform_name` for `VECTOR_SIMILARITY`/`SHARED_INTELLIGENCE` items — platforms never see other platforms' data, and the pre-signed URL of another platform's image would 403 anyway. Moderators and admins receive the full evidence.
### 8.3 Django Application Layer

| App | Models Owned | Primary Responsibility |
|---|---|---|
| `accounts` | `CustomUser` | User management, JWT auth views, role enforcement. `CustomUser` extends `AbstractBaseUser` and `PermissionsMixin`, with `CustomUserManager`, `USERNAME_FIELD = 'email'`, `REQUIRED_FIELDS = ['username']`, UUID PK, `role`, `is_active`, `is_staff`, `is_superuser`, `groups`, `user_permissions`. |
| `platforms` | `Platform`, `PlatformCredential`, `ModeratorPlatformAssignment` | Platform registration, credential lifecycle, key rotation, moderator-platform scope assignments |
| `marketplace` | `Seller`, `Listing`, `ListingImage` | Listing submission, image upload, enqueuing analysis jobs |
| `jobs` | `AnalysisJob`, `ModelVersion` | Job status tracking, model version registry |
| `fraud_engine` | — (services + Celery tasks) | AI pipeline orchestration; no Django models of its own |
| `moderation` | `RiskAssessment`, `Evidence`, `ModerationDecision` | Assessment storage, moderator queue, decision audit |
| `intelligence` | `FraudIntelligenceRecord` | Cross-platform hash repository, lookup endpoint |

### 8.4 Image Ingestion & Preprocessing

Uploaded image files are validated (MIME type must be `image/jpeg`, `image/png`, or `image/webp`; file size ≤ 10 MB; minimum resolved dimensions ≥ 100 × 100 px), stored in MinIO using a UUID-derived object key, and recorded in `ListingImage` with that key. The original filename is never used as the storage key.

Preprocessing happens inside the Celery worker at analysis time, not during the HTTP upload request. The preprocessing pipeline applied before ResNet-50 feature extraction is:

1. **EXIF orientation correction** (`Pillow.ImageOps.exif_transpose`) — applied before any resize. JPEG images from phones and cameras embed orientation in EXIF. Without this step, the same physical image stored in portrait vs landscape orientation produces a different embedding and a different pHash, breaking duplicate detection.
2. **RGB conversion** — RGBA, palette (P), and greyscale images are converted to RGB.
3. **Resize to 224 × 224** — the exact transform is `ResNet50_Weights.IMAGENET1K_V2.transforms()`: resize to 232 (shortest side, bilinear) → centre-crop to 224 → scale to [0,1] → normalise with ImageNet mean/std. This single pipeline is used for **both** gallery and query images. It replaces any hand-rolled resize (bilinear-to-224, Lanczos, or aspect-preserving variants) — use the weights-bundled transform so preprocessing can never drift from the pre-training distribution.
4. **(Included in step 3)** ImageNet normalisation (`mean=[0.485, 0.456, 0.406]`, `std=[0.229, 0.224, 0.225]`) is part of the weights-bundled transform. CLIP applies its own separate preprocessing (§10.2) — the two pipelines never share a tensor.

**pHash/dHash operate on the full EXIF-corrected RGB image**, downsampled to greyscale by the `imagehash` library itself (32×32 for pHash, 9×8 for dHash — width × height). Hashes are **never** computed on the 224-crop: cropping before hashing changes the hash and defeats duplicate detection. The ResNet transform (step 3) is only for the deep-embedding path.

### 8.5 AI Fraud Detection Modules

Each module is a stateless Python service class with no Django ORM dependency. This isolation makes the modules independently testable and replaceable. See Section 10 for detailed design of each module.

### 8.6 Background Processing (Celery)

The Celery app is defined in `config/celery.py` and auto-discovers tasks from each app. Workers share the FAISS index via a Docker named volume. A single Celery Beat container runs scheduled maintenance tasks (e.g. FAISS index compaction, stale job cleanup). The Redis result backend stores task state and the resulting `assessment_id` for job status polling.

**Duplicate task prevention:** A listing submission is idempotent at the `AnalysisJob` level. Before enqueuing a new `run_analysis_task`, the API view checks whether an `AnalysisJob` already exists for this `listing_id` with `status IN ('QUEUED', 'PROCESSING')`. If one exists, the existing `job_id` is returned in the `202 Accepted` response instead of creating a duplicate job. A new job is created only if no active job exists, or if the previous job reached a terminal state (`COMPLETED`, `FAILED`, `CANCELLED`) and the client explicitly calls the `resubmit` endpoint.

### 8.7 Redis

Serves two roles: Celery message broker (task routing) and Celery result backend (task state). It is not used as a primary data cache in this initial architecture. **Reliability settings:** `task_acks_late = True` and `task_reject_on_worker_lost = True` are configured so a task lost to a worker crash is re-delivered (Celery's default early-ack loses it); Redis runs with `--appendonly yes` for persistence; all Celery tasks are idempotent (a re-delivered `run_analysis_task` sees the job already COMPLETED and exits; a re-delivered `index_add_task` sees the embedding already indexed and exits).

### 8.8 PostgreSQL

The authoritative store for all relational data. FAISS indices are derived from the `embedding_faiss_id` values recorded in `ListingImage`. If the FAISS index file is lost, it can be rebuilt by re-extracting embeddings for all `ListingImage` rows that have a non-null `embedding_faiss_id`.

### 8.9 FAISS Vector Search

A single `IndexIDMap2(IndexFlatIP(2048))` index is loaded into the index-writer Celery worker's memory at startup. Vectors are L2-normalised 2048-dimensional ResNet-50 features. Inner product between unit vectors equals cosine similarity. The index is periodically serialised to `faiss_resnet.bin` on the shared Docker volume. Because `IndexFlatIP` performs exact (brute-force) search, similarity scores are exact and reproducible; no approximation parameters need tuning at this dataset scale. `IndexIDMap2` enables stable integer ID assignment and vector deletion without rebuilding the entire index.

### 8.10 Object Storage (MinIO / S3)

All image files are stored as binary objects in MinIO (development) or an S3-compatible provider (production). `ListingImage.object_key` is the reference stored in PostgreSQL. The API never serves image bytes directly; it generates pre-signed URLs for the frontend or client to fetch images securely. Switching from MinIO to S3 in production requires only an environment variable change (`MINIO_ENDPOINT`, credentials), not a code change.

### 8.11 Risk Aggregation Engine

A pure Python service that receives five normalised signal scores (0.0–1.0) and applies the weighted formula. The result is scaled to 0–100 and banded into risk tiers. All inputs and the final score are persisted in `RiskAssessment`. The weights are stored in the active `ModelVersion.risk_weights` JSONB field so they can be adjusted for recalibration without deploying a code change.

### 8.12 Moderation & Shared Intelligence

Moderators review flagged assessments via the React dashboard. When a moderator confirms fraud, the `ModerationDecision` is written to PostgreSQL and, optionally, a `FraudIntelligenceRecord` is created from the confirmed image's pHash and dHash. The intelligence record contains no customer PII: only image hashes, fraud category, source platform UUID, and timestamp.

**Webhook delivery reliability:** Failed deliveries are retried up to **5 total attempts** with exponential backoff (5 s, 25 s, 125 s, 625 s, 3125 s after the previous failure). After the 5th failed attempt, the delivery status is set to `'DEAD'` and is visible for manual retry in the Django admin. Each attempt is recorded as a separate `WebhookDeliveryAttempt` row (see `docs/database-schema.md` §3.16). Webhook payloads and attempt records are retained for **30 days**, then purged by a Celery Beat cleanup task — the payload contains listing metadata that should not accumulate indefinitely (see §14.6 data governance).

### 8.13 React Frontend

A TypeScript React 19 SPA built with Vite and styled with Tailwind CSS 4. It communicates with the backend exclusively through the versioned REST API. It is served as static files by NGINX in production. It has no server-side rendering component.

---

## 9. Authentication Architecture

Two independent authentication mechanisms operate on the same API:

**JWT (dashboard users):** `POST /api/v1/auth/token/` returns `access` (15-minute expiry) in the JSON response. The **refresh token (7-day expiry) is returned ONLY as a `Set-Cookie` header** with attributes `Secure; HttpOnly; SameSite=Strict; Path=/api/v1/auth/`. The refresh token is **never included in the JSON response body** — returning it in the body would force clients to handle it in JavaScript, defeating the HttpOnly cookie protection. The response body contains only `{"access": "..."}`.

**Refresh token rotation:** `ROTATE_REFRESH_TOKENS = True` and `BLACKLIST_AFTER_ROTATION = True` are configured in SimpleJWT settings. Every successful refresh issues a new refresh token (as a new HttpOnly cookie) and blacklists the previous one. A stolen refresh token is therefore invalid after the legitimate user's next refresh.

**Logout:** `POST /api/v1/auth/logout/` blacklists the current refresh token and clears the cookie (`Max-Age=0`). Access tokens continue to work until natural expiry (15 minutes maximum) — an acceptable trade-off at this token lifetime.

**CSRF on refresh:** Because the refresh token travels in a cookie, the refresh endpoint requires an `X-CSRFToken` header matching the `csrftoken` cookie (double-submit pattern). This prevents cross-site silent refresh.

**Platform API keys (machine-to-machine):** A key is generated as 32 cryptographically random bytes, base64url-encoded, prefixed with `ims_live_` for readability. The raw key is returned to the platform exactly once at creation and never stored. Only an HMAC-SHA256 hex digest is stored in `PlatformCredential.hashed_key`. Revocation sets `PlatformCredential.is_revoked = True`. Each platform may have multiple active credentials to support zero-downtime rotation.

**Moderator platform scope:** `ModeratorPlatformAssignment` (see `docs/database-schema.md` §3.15) maps moderators to the platforms they are authorised to review. Authorization checks on all moderation endpoints filter querysets by the moderator's active assignments. Admins (`is_staff=True`) bypass the assignment check and see all platforms.

---

## 10. AI Component Design

### 10.1 Perceptual Hashing

**pHash (DCT-based):** The image is resized to 32 × 32, converted to greyscale, and a 2D Discrete Cosine Transform is applied. The low-frequency DCT coefficients are compared against their mean to produce a 64-bit binary hash encoded as a 16-character hex string. Similar images produce hashes with low Hamming distance.

**dHash (gradient-based):** Captures the direction of intensity changes between adjacent pixels in an 8 × 9 greyscale image, producing a complementary 64-bit fingerprint that is robust against brightness and contrast shifts.

**Hamming distance:** `distance(h1, h2) = popcount(h1 XOR h2)`. The working threshold τ for near-duplicate detection is initially set to 10 bits and must be calibrated against the held-out evaluation dataset. A threshold of 10 out of 64 bits allows minor compression and watermark artefacts while rejecting clearly different images.

**Limitation:** pHash degrades on aggressive crops (>30%), large rotations, and colour-space transformations. These cases are handled by the deep embedding pipeline.

### 10.2 Deep Embeddings

**ResNet-50 (primary visual similarity signal):**

Pre-trained ResNet-50 (PyTorch `torchvision.models.ResNet50_Weights.IMAGENET1K_V2`) with the final `fc` classification layer removed. After `layer4` and global average pooling, the output is a **2048-dimensional feature vector**. This vector is L2-normalised to unit norm before being stored in FAISS.

**No linear projection layer is used.** An untrained 2048→512 projection would destroy the pre-trained feature relationships. The 2048-dimensional space is used directly. The FAISS `IndexIDMap2(IndexFlatIP(2048))` index is configured for 2048-dimensional vectors.

**Preprocessing for ResNet-50 (must match ImageNet training distribution):**
1. Apply EXIF orientation correction (Pillow `ImageOps.exif_transpose`) before any resize.
2. Resize to 224 × 224 pixels using bilinear interpolation.
3. Convert to RGB (3-channel float32).
4. Normalise with ImageNet statistics: `mean = [0.485, 0.456, 0.406]`, `std = [0.229, 0.224, 0.225]`.
5. L2-normalise the resulting 2048-dim feature vector to unit norm (`||v||₂ = 1.0`).

This exact preprocessing pipeline must be applied identically to both gallery images (at index time) and query images (at search time). Any deviation between the two pipelines will degrade similarity scores.

**CLIP visual encoder (secondary signal and text-image consistency):**

OpenAI CLIP ViT-B/32 (`openai/clip-vit-base-patch32`). The CLIP visual encoder produces a **512-dimensional embedding**. CLIP has its own preprocessing pipeline — it must be applied using `clip.load()` or the equivalent `CLIPProcessor`, not the ResNet-50 preprocessing above. CLIP's preprocessing: resize to 224×224, centre-crop, normalise with CLIP-specific mean/std (`mean=[0.48145466, 0.4578275, 0.40821073]`, `std=[0.26862954, 0.26130258, 0.27577711]`).

**Two separate FAISS indices are maintained:**
- `faiss_resnet.bin`: `IndexIDMap2(IndexFlatIP(2048))` — stores L2-normalised ResNet-50 2048-dim vectors. Used for visual similarity search.
- CLIP embeddings are stored as serialised numpy arrays in MinIO (via `clip_embedding_ref`), not in FAISS. CLIP is not used for FAISS retrieval; it is used only for image-text consistency scoring.

**Do not mix ResNet-50 and CLIP vectors in the same FAISS index.** They have different dimensionalities (2048 vs 512) and were trained with different normalisation statistics. Mixing them would produce meaningless similarity scores.

**Embedding storage:**
- `ListingImage.embedding_faiss_id` (BIGINT): integer ID in the ResNet-50 FAISS index.
- `ListingImage.clip_embedding_ref` (VARCHAR): MinIO object key for the serialised 512-dim CLIP embedding numpy array.

Both embeddings are computed and stored. ResNet-50 is the primary FAISS similarity signal; CLIP is used for image-text consistency and optionally for CLIP-based visual similarity reporting.

### 10.3 Vector Search (FAISS)

**Index type:** `IndexIDMap2(IndexFlatIP(2048))`

`IndexIDMap2` wraps `IndexFlatIP` and allows explicit integer ID assignment, stable ID-to-vector mapping, and vector deletion via `remove_ids()`. Without `IndexIDMap2`, `IndexFlatIP` assigns only sequential 0-based IDs and cannot remove individual vectors. Using `IndexIDMap2` resolves both the stable-ID requirement (mapping to PostgreSQL `embedding_faiss_id`) and the deletion requirement (when a listing is rejected and its vectors should be removed from the index).

**Vectors:** L2-normalised 2048-dimensional ResNet-50 feature vectors. Because vectors are unit-normalised, inner product equals cosine similarity.

**Search:** `index.search(query_vector_2048, k=10)` returns the top-k nearest neighbours by inner product (= cosine similarity for unit vectors). The result is exact (brute-force) — no approximation parameters.

**ID management:** When adding a vector, the caller provides an explicit 64-bit integer ID matching `ListingImage.embedding_faiss_id`. The sequence of IDs is maintained in PostgreSQL (`faiss_index_state.vector_count` tracks the next available ID). The index-writer worker reads the next ID from `faiss_index_state`, inserts the vector with that ID via `index.add_with_ids(vector, [id])`, increments the counter, and writes `embedding_faiss_id` back to PostgreSQL.

**Deletion:** When a listing is deleted or rejected, its vectors are removed from the index via `index.remove_ids(np.array([faiss_id], dtype=np.int64))`. PostgreSQL `embedding_faiss_id` is set to NULL.

**Recovery:** If the index file is missing or checksum-fails on startup, the index is rebuilt from PostgreSQL by re-extracting embeddings for all rows with a non-null `embedding_faiss_id`. See §13.5.

**CLIP vectors are not stored in FAISS.** CLIP 512-dim embeddings are serialised numpy arrays stored in MinIO, not in the ResNet-50 FAISS index. Mixing different-dimensionality vectors in the same index is not supported by FAISS.

### 10.4 Image Forensics

**EXIF metadata:** Parsed with Pillow's `ExifTags`. Checks for editing software tags (Photoshop, Canva, GIMP, Adobe), camera make/model, GPS data, and original capture timestamps. Missing or sanitised EXIF alone is not treated as evidence of fraud; it is one input signal among five with the lowest weight (0.10).

**Error Level Analysis (ELA):** The image is re-saved at JPEG quality Q=90. The pixel-difference matrix between the original and re-saved versions highlights regions with inconsistent compression history. The ELA anomaly score is the mean of the top-5% pixel error values, normalised to 0.0–1.0. ELA anomalies alone are not conclusive evidence of fraud; ELA has known false positives on legitimately edited product images.

### 10.5 Capability 1 — Image-to-Description Verification (PRIMARY)

This is Image Similarity's **primary detection function**. See `docs/capabilities.md` §3 for the full specification. The architecture component responsible is `fraud_engine/services/consistency_service.py` (current prototype) and `fraud_engine/services/description_verifier.py` (full CAP 1 implementation, planned).

**Current prototype implementation (`consistency_service.py`):**

CLIP's text encoder encodes the concatenation of `title + " " + description` (truncated to 77 tokens). The cosine similarity between the resulting text embedding and the CLIP visual embedding of the primary image is converted to a `text_consistency` signal using the normalisation formula in §10.6a. This provides a coarse whole-listing text-image alignment score.

**Limitations of the prototype:** The prototype produces a single numeric score, not per-attribute verdicts. It does not identify which specific claim is contradicted, does not produce bounding-box regions, and does not distinguish between CONSISTENT, CONTRADICTED, NOT_VISIBLE, and UNCERTAIN verdicts.

**Full CAP 1 implementation (planned):**

1. Parse `Listing.attributes` JSONB into individual claim objects (e.g. `{"attribute": "condition", "claimed_value": "Brand New"}`).
2. For each claim, use a vision-language model (CLIP zero-shot or VLM with structured prompting) to assess the claim against each submitted image.
3. Produce a verdict (`CONSISTENT` / `CONTRADICTED` / `NOT_VISIBLE` / `UNCERTAIN`) with confidence.
4. Where possible, identify the image region (bounding box) supporting the finding.
5. Record the finding as an `Evidence` row with `capability = 'DESCRIPTION_VERIFICATION'`, `attribute_name`, `claimed_value`, `verdict`, `observed_description`, `discrepancy_explanation`, and `image_region_*` columns.

**Calibration requirement:** CAP 1 verdict thresholds must be calibrated on the calibration split. CLIP was pre-trained on OpenAI's private WebImageText (WIT) corpus, predominantly English; non-English descriptions require separate calibration (see OPEN-04).

### 10.6 Seller Behaviour

Three sub-signals:

1. **Listing velocity:** Count of listings created by the same seller in the past 1 hour, **excluding the current listing** (the listing under assessment is not yet "history" — counting it would flag every 11th legitimate listing). The 24-hour count is logged for evidence only and does not raise a flag. Flag raised if the 1-hour count ≥ τ_velocity (initial: 10).
2. **Price anomaly:** Percentage deviation from the median price of **same-platform, same-category, same-currency** listings created in the last 30 days. Scope: platform-scoped (respects platform isolation) and currency-filtered (medians are not computed across currencies). **Minimum sample:** if fewer than 10 comparable listings exist, `price_flag = None` (signal excluded — a std/median over <10 samples is noise) and the price sub-signal contributes 0 to the behaviour score numerator. Flag raised if price < (1 − τ_price) × median (τ_price initial: 0.65, i.e. >65% below median). The Z-score is recorded as evidence metadata but the median-deviation rule is the flag decision.
3. **Cross-account image reuse:** Checks whether any of the listing's image pHashes has Hamming distance ≤ τ_phash (not exact equality — exact matching defeats the near-duplicate purpose) to a pHash held by a **different seller on any platform**. Cross-platform matching is deliberate here: image reuse across platforms is the fraud pattern this signal detects, and it exposes only the fact of a hash match — never the other platform's data — to the evidence record. Reuse within the same seller is not flagged. The evidence `details` for platform-key callers is redacted per `docs/api-specification.md` §6.6.

Behaviour score = weighted proportion of flags raised (velocity 0.4, price 0.4, reuse 0.2), with `None` flags excluded from both numerator and denominator, renormalising the remaining weights.

### 10.6a Signal Normalisation (normative)

Every signal entering the risk aggregation is a float in [0.0, 1.0] computed by exactly these formulas. All thresholds are read from the active `ModelVersion.thresholds` (see `docs/database-schema.md` §3.12) and are calibrated on the calibration split only (Day 42). Initial defaults are shown; all must be re-measured before being trusted.

z**`image_similarity` (CAP 4)** — over all images of the listing, take the maximum of `max(phash_score, cos_score)` per image, then the maximum over images:

```
phash_score = clamp(1 − d_H/(τ_phash + 1), 0, 1)
    where d_H = Hamming distance to the nearest NON-SELF gallery pHash
              (exclude the listing's own images and same-listing resubmissions)
cos_score   = clamp((cos − θ_lo)/(1 − θ_lo), 0, 1)
    where cos = cosine similarity to the nearest NON-SELF gallery vector,
           excluding the current listing's own vectors
initials: τ_phash = 10, θ_lo = 0.80
```

The non-self exclusion is mandatory: without it, a newly-indexed image matches itself at cosine 1.0 and every listing is a perfect duplicate of itself. The search runs **before** the image's own vector is enqueued for indexing (see §13.2a ordering).

**`description_verification` (CAP 1, PRIMARY)** — derived from the per-attribute verdicts:

```
description_verification = max over CONTRADICTED attributes of
    clamp(verdict_confidence, 0, 1), or 0.0 if no attribute is CONTRADICTED
```

Only `CONTRADICTED` verdicts raise the signal. `NOT_VISIBLE` and `UNCERTAIN` contribute 0.0 — they are explicitly *not* treated as evidence of fraud. `CONSISTENT` verdicts also contribute 0.0 (consistent attributes are expected, not noteworthy). In the interim, before the full per-attribute verdict implementation exists, the prototype CLIP coarse score feeds this signal via:

```
description_verification = clamp((c_hi − cos)/(c_hi − c_lo), 0, 1)
initials: c_hi = 0.30, c_lo = 0.15
```

**`product_identification` (CAP 2)** — 1.0 minus the normalised confidence that the claimed product category/model matches the image:

```
product_identification = clamp((p_hi − model_match_conf)/(p_hi − p_lo), 0, 1)
initials: p_hi = 0.90, p_lo = 0.60
```

A high-confidence model match (confidence ≥ 0.90) yields 0.0; a low-confidence match (≤ 0.60) yields 1.0, meaning the image does not clearly support the claimed model. Calibration required.

**`shared_intelligence` (CAP 6)** — binary:

```
shared_intelligence = 1.0 if any fraud_intel_record has
    bit_count(query_phash # record_phash) ≤ τ_intel   (τ_intel initial: 10)
else 0.0
```

Matches Day 46 (`confidence=1.0`) and the API example.

**`forensics`** — composite with fixed sub-weights:

```
forensics = 0.3 × exif_component + 0.7 × ela_component
```

- `exif_component` ∈ [0,1]: 1.0 if an editing-software tag (Photoshop/Canva/GIMP/Adobe) is present; 0.5 if EXIF is completely stripped; 0.0 otherwise (camera make/model present, no editing tags). EXIF alone therefore cannot push `forensics` above 0.3, satisfying Day 21.
- `ela_component` ∈ [0,1]: `clamp(ela_raw/E_SCALE, 0, 1)` where `ela_raw` = mean of the top-5% pixel errors from the ELA difference matrix computed on the **original-resolution** JPEG (never the 224×224 resize — resizing destroys the compression grid). `E_SCALE` is a calibration constant (initial: 12.0 on the 0–255 error scale, i.e. raw errors ~0–20 map to 0–1); it must be recalibrated on the calibration split. For PNG/WebP sources, ELA is undefined → `ela_component = None`, not 0.0.

**`text_consistency` (prototype fallback for `description_verification`):** see the CAP 1 entry above. The full `description_verification` signal replaces this once per-attribute verdicts are implemented. The prototype mapping is:

```
prototype_score = clamp((c_hi − cos)/(c_hi − c_lo), 0, 1)
initials: c_hi = 0.30, c_lo = 0.15
```

At the initial constants: cos ≥ 0.30 → 0.0 (consistent); cos ≤ 0.15 → 1.0 (mismatched); cos = 0.22 → ≈ 0.53. This spans the empirically expected CLIP range (matching pairs ~0.25–0.35; unrelated ~0.05–0.20). The old `(1 − cos)/2` mapping would require cos ≤ −0.20 to reach 0.60 — unreachable for CLIP — and is deleted. `c_hi`/`c_lo` must be measured on the calibration split before the operational system uses this signal; all published CLIP cosine ranges in these documents are expectations, not measurements.

**Multi-image listings:** `image_similarity` and the hash/intel signals use the per-image maximum (one stolen image among ten is still fraud); `forensics` uses the per-image maximum; `description_verification` uses the primary image (`sort_order = 0`) because CLIP is scored against a single listing text. The per-image values are stored in `Evidence.details`; only the aggregated [0,1] values appear in `RiskAssessment.signal_scores`.

### 10.7 Risk Aggregation

```
score_raw = (0.30 × description_verification)
          + (0.20 × image_similarity)
          + (0.15 × product_identification)
          + (0.15 × seller_behaviour)
          + (0.10 × forensics)
          + (0.10 × shared_intelligence)

risk_score = round(score_raw × 100, 2)
```

Risk tiers:
- **LOW:** risk_score < 35
- **MEDIUM:** 35 ≤ risk_score < 70
- **HIGH:** risk_score ≥ 70

**Missing signal handling:** If a signal module raises an exception during processing (e.g. CLIP model OOM, FAISS index unavailable during search), the signal is recorded as `None` in `signal_scores` JSONB — it is **not** substituted with 0.0. When a signal is `None`:

1. The weight of the missing signal is redistributed proportionally across the available signals so the remaining weights still sum to 1.0.
2. The assessment `recommendation` is automatically set to `'MANUAL_REVIEW'` regardless of the computed score, because the score is known to be incomplete.
3. A `'SIGNAL_UNAVAILABLE'` evidence item is created for each missing signal, documenting the failure reason.
4. `AnalysisJob.error_detail` records the exception, but the job status is `'COMPLETED'` (not `'FAILED'`), because a partial assessment is more useful than no assessment.

Treating a missing signal as 0.0 is explicitly forbidden. A missing forensics score of 0.0 would signal "no forensic anomalies", which is false — it means the analysis was not performed.

**AUTO_HOLD definition:** `AUTO_HOLD` is a `recommendation` value that means "route this listing for mandatory human moderator review before publication is permitted on the client platform." It is not an automated fraud determination and does not update `Listing.status` to `'REJECTED'`. The client platform should interpret `AUTO_HOLD` as a temporary hold pending human review. The human moderator's `ModerationDecision` is the only record that may result in a final `'REJECTED'` or `'APPROVED'` status.

**Selection rule between MANUAL_REVIEW and AUTO_HOLD (HIGH tier only):** `HIGH AND risk_score ≥ τ_hold` (τ_hold initial: 85, calibrated) → `AUTO_HOLD`; otherwise `MANUAL_REVIEW`. There is no other source of `AUTO_HOLD`.

**Status and queue routing:** `Listing.status = FLAGGED` is set whenever `recommendation == MANUAL_REVIEW` **or** `AUTO_HOLD` — regardless of risk tier. This closes the gap where a LOW-tier listing with a missing signal (forced `MANUAL_REVIEW`) would otherwise land in `ASSESSED` and never enter the moderation queue (which lists `FLAGGED` only). Clean LOW listings (`APPROVE`) remain `ASSESSED` and are never queued.

**Important:** The risk score is an aggregated indicator, not a fraud probability. A score of 80/100 means the weighted signals are predominantly unfavourable; it does not mean there is an 80% probability the listing is fraudulent. The score informs human moderator judgment and must not trigger automated punitive actions.

Weights are stored in `ModelVersion.risk_weights` JSONB so they can be adjusted for recalibration without code changes.

---

## 11. Security Design

| Concern | Control |
|---|---|
| **Passwords** | Django's default PBKDF2-SHA256 with high iteration count |
| **JWT expiry** | Access token: 15 minutes. Refresh token: 7 days, stored in a `Secure; HttpOnly; SameSite=Strict` cookie in **all** environments (this is non-negotiable, not a production-only rule) |
| **API key storage** | Only HMAC-SHA256 hex digest stored. Raw key displayed once. Constant-time comparison |
| **API key rotation** | New credential issued; old credential revoked. Both can be active simultaneously during rotation window |
| **Role-based permissions** | DRF permission classes: `IsAuthenticated`, `IsModerator`, `IsAdmin` on each view. Platform API key grants access only to platform-scoped endpoints |
| **Platform isolation** | Every query that returns listing or seller data is scoped with `platform_id`. Moderators see only their assigned platforms or all platforms if `is_staff` |
| **Image upload validation** | MIME type checked via `python-magic` (magic bytes, not extension). Max 10 MB. Min 100×100 px. Max 10 images per listing |
| **Rate limiting** | DRF throttle classes: anonymous (20/min), platform key (60/min), moderator (120/min) |
| **Audit logging** | Every moderation decision, API key creation, and API key revocation is written to a structured audit log |
| **Secrets management** | All secrets in environment variables. `.env` in `.gitignore`. No secrets in source code or Docker images |
| **PII protection** | `FraudIntelligenceRecord` stores only image hashes, fraud category, and platform UUID. No seller email, name, or IP address |
| **Kenya Data Protection Act 2019** | Seller email is stored only within the originating platform's data scope. It is not shared with other platforms or included in intelligence records |
| **TLS** | All external traffic over HTTPS. NGINX handles TLS termination with strong cipher suites |

---

## 12. Architectural Constraints and Future Considerations

| Constraint | Rationale | Future Path |
|---|---|---|
| Modular monolith, not microservices | Lower operational complexity for a solo academic project | Individual Django apps can be extracted into separate services when scale demands |
| Single Celery worker pool | Sufficient for academic demonstration | Multiple specialised worker queues (e.g. `gpu_queue`, `hash_queue`) for production |
| `IndexIDMap2(IndexFlatIP(2048))` exact FAISS search | Exact results at academic dataset scale; `IndexIDMap2` enables stable IDs and deletion | `IndexIVFFlat` or `IndexHNSW` with `IndexIDMap2` for production-scale indices |
| Local MinIO for image storage | No cloud dependency during development | Direct S3 or Cloudflare R2 in production by changing environment variables only |
| No pgvector | FAISS is a stated research requirement; pgvector would duplicate the concern | pgvector could be considered if FAISS is replaced, not alongside it |
| Single FAISS index file | Simplest persistence strategy | Sharded indices or Milvus for multi-million-vector scale |

---

## 13. FAISS Concurrency and Index Management

Multiple Celery workers sharing a single `faiss_resnet.bin` file will corrupt it if they write simultaneously. This section defines the safe single-writer architecture used in this project.

### 13.1 Architecture: Separation of Read and Write Paths

```mermaid
flowchart TD
    subgraph workers["Celery Worker Pool (many workers)"]
        W1["Worker 1\nread-only FAISS search"]
        W2["Worker 2\nread-only FAISS search"]
        W3["Worker N\nread-only FAISS search"]
    end

    subgraph writer["Index Writer (one dedicated worker)"]
        WW["index_writer_task\nserial queue: add + save"]
    end

    subgraph queues["Redis Queues"]
        AQ["ai_processing queue\n(multi-worker)"]
        IQ["index_write queue\n(single-worker, concurrency=1)"]
    end

    EMBED["Embedding extraction\n(all workers)"]
    FAISS_VOL[("faiss_resnet.bin\nDocker volume")]
    PG_IDX[("PostgreSQL\nembedding_faiss_id")]

    EMBED -->|"embedding + image_uuid"| IQ
    IQ --> WW
    WW -->|"index.add() + serialise"| FAISS_VOL
    WW -->|"UPDATE embedding_faiss_id"| PG_IDX

    W1 -->|"index.search() read-only"| FAISS_VOL
    W2 -->|"index.search() read-only"| FAISS_VOL
    W3 -->|"index.search() read-only"| FAISS_VOL
```

### 13.2 Single-Writer Implementation

- A dedicated Celery queue named `index_write` is configured with `concurrency=1`. Only one worker process ever writes to the FAISS index.
- All other Celery workers use the `ai_processing` queue with higher concurrency for embedding extraction, forensics, text consistency, and behaviour analysis.
- Embedding extraction runs inside `run_analysis_task` (queue `ai_processing`). It computes the vectors, performs the search, and then dispatches `index_add_task` to the `index_write` queue. There is no separate `extract_embedding_task`; the complete Celery task inventory is: `run_analysis_task` (ai_processing), `index_add_task` (index_write), `dispatch_webhook_task` + `retry_failed_webhooks` + `detect_stale_faiss_lock` + `reconcile_faiss_index` + `purge_webhook_deliveries` + `health_check_task` (beat/default — routed to a `maintenance` queue consumed by a general worker).
- `index_add_task` receives the vector bytes and `image_uuid`, loads the current index from disk, adds the vector via `add_with_ids`, notes the new FAISS integer ID, persists the index, and — **only the writer task** — updates `listing_images.embedding_faiss_id` in PostgreSQL. (The DFD's "WRITE_DB" node under Process 4.0 is implemented by this task, not by the analysis worker; acceptance tests must poll for `embedding_faiss_id IS NOT NULL` rather than assume it on job completion, because the async index write may complete after the job.)

### 13.2a Search-Before-Index Ordering (mandatory)

The analysis worker must complete the FAISS **search before** enqueueing its own vectors, in this order:

1. Compute pHash/dHash and the ResNet-2048 + CLIP-512 embeddings for each image.
2. Run the similarity **search** against the current index, excluding self-matches. `IndexIDMap2` returns explicit integer IDs; the query code resolves them to `ListingImage` UUIDs and **excludes** any result whose `listing_id` equals the current listing, and any same-listing resubmission of the same images. Same-seller (different listing) matches are **included** by default (a seller re-listing the same image is legitimate evidence for moderators, not auto-suppressed) and are marked `is_same_seller = true` in the evidence details.
3. Then enqueue `index_add_task` for each vector.

Without this ordering, the first search of any newly-indexed image returns the image itself at cosine 1.0 and every listing is a "perfect duplicate" of itself.

**Reader staleness:** read workers do **not** use a fixed 5-minute reload interval. Before each search batch, a reader compares the `faiss_resnet.bin` file mtime (or `faiss_index_state.checksum`) against the version it loaded; if changed, it reloads before searching. `FAISS_RELOAD_INTERVAL_SECONDS` is a **fallback maximum** (default 300) for cases where mtime is unavailable; for tests and evaluation it is set to `0` (reload check on every search) so the Day 17 "compressed copy ≥ 0.90" criterion and Day 41 benchmark are not racy against the async writer queue.
- Because `concurrency=1`, no file lock is needed for the `index_write` queue; sequential processing is guaranteed by Celery.

### 13.3 Stale-Lock Detection

The `faiss_index_state.is_locked` and `locked_at` columns provide stale-lock detection. If a worker crashes while holding the in-memory lock flag:

- Celery Beat runs a periodic task (`detect_stale_faiss_lock`) every 5 minutes.
- If `is_locked=True` and `now() − locked_at > 10 minutes`, the lock is force-released and the incident is logged.
- The orphaned vector addition is retried by re-queuing the `index_add_task`.

### 13.4 Atomic Index Persistence

Index writes follow a write-then-rename pattern to prevent partial writes corrupting the live index:

1. Write the updated index to `faiss_resnet.tmp.bin` on the volume.
2. Compute SHA-256 of the new file.
3. Atomically rename `faiss_resnet.tmp.bin` → `faiss_resnet.bin` (POSIX `rename()` is atomic on the same filesystem).
4. Update `faiss_index_state.checksum` and `last_updated_at` in PostgreSQL.

If the process crashes between steps 1 and 3, the original `faiss_resnet.bin` is intact. If it crashes after step 3, the checksum stored in `faiss_index_state` can be used to verify integrity on next startup.

### 13.5 Index Rebuild Procedure

If `faiss_resnet.bin` is missing, corrupted (checksum mismatch on startup), or intentionally discarded:

1. The index-writer worker detects the missing or corrupted file on startup.
2. It queries PostgreSQL: `SELECT id, embedding_faiss_id FROM listing_images WHERE embedding_faiss_id IS NOT NULL ORDER BY embedding_faiss_id ASC`.
3. For each row (in `embedding_faiss_id` order), it re-downloads the image from MinIO, runs the ResNet-50 embedding service, and adds the 2048-dim vector with its explicit integer ID via `index.add_with_ids()` to a fresh `IndexIDMap2(IndexFlatIP(2048))` index.
4. After all vectors are added, it saves the index to `faiss_resnet.bin` and updates `faiss_index_state`.
5. The rebuild is logged as a `faiss_index_state.last_rebuilt_at` timestamp.

**Rebuild is a maintenance operation.** During rebuild, similarity search returns no results (read workers serve queries against an empty or stale index). The Django API continues accepting submissions; new embeddings are queued for the index writer. Rebuild duration is proportional to the number of stored images and the speed of the embedding service.

### 13.6 Read Consistency

Workers that perform FAISS search load the index from the shared volume at worker startup, and — as specified in §13.2a — re-check the file's mtime/checksum before each search batch and reload on change, with `FAISS_RELOAD_INTERVAL_SECONDS` as a fallback ceiling (not a fixed reload period). Between a vector's insertion and the next reader reload, search results may not include that vector; under the mtime-check regime this window is bounded by the index-writer's persist latency (seconds), not minutes. For the evaluation runs the fallback interval is set to 0.

---

## 14. Operational Requirements

### 14.1 Testing Strategy

| Test Type | Scope | Tool | Location |
|---|---|---|---|
| Unit tests | Individual service classes (phash, embedding, risk aggregator, etc.) | pytest | `backend/tests/unit/` |
| API tests | DRF views, auth, serialisers, permissions | pytest + DRF APIClient | `backend/tests/api/` |
| Integration tests | End-to-end pipeline: submit listing → worker → assessment | pytest + Celery `task_always_eager` | `backend/tests/integration/` |
| AI service tests | Signal modules with known inputs and expected score ranges | pytest | `backend/tests/ai/` |
| Database tests | Constraints, migrations, FK behaviour | pytest + Django test runner | `backend/tests/db/` |
| Platform isolation tests | One platform's API key cannot access another's data | pytest | `backend/tests/security/` |
| Permission tests | Role enforcement on every endpoint | pytest | `backend/tests/security/` |
| Frontend unit tests | React components, Axios interceptor, auth context | Vitest + React Testing Library | `frontend/src/__tests__/` |
| End-to-end tests | Full user journey: login → queue → review → decide | Playwright | `frontend/e2e/` |

**Test execution commands:**
```bash
# Backend unit + API + integration tests
docker compose exec django pytest backend/tests/ -v --cov=backend --cov-report=term-missing

# AI service tests (requires model weights)
docker compose exec celery-worker pytest backend/tests/ai/ -v

# Frontend unit tests
cd frontend && npm run test

# Frontend E2E tests (requires running system)
cd frontend && npm run e2e
```

**Coverage target:** 80% line coverage on `backend/` before Gate 5.

### 14.2 CI/CD Pipeline (GitHub Actions)

The `.github/workflows/ci.yml` pipeline runs on every push to `main` and every pull request:

```
Jobs (parallel where independent):
├── lint-backend
│   ├── pip install ruff
│   └── ruff check backend/
├── test-backend
│   ├── spin up postgres + redis via docker compose
│   ├── pip install -r requirements/dev.txt
│   └── pytest backend/tests/ --cov
├── lint-frontend
│   ├── npm ci
│   └── npm run lint (ESLint + Prettier)
├── typecheck-frontend
│   └── npm run typecheck (tsc --noEmit)
├── build-frontend
│   └── npm run build (Vite production build)
└── build-docker
    └── docker compose build (verify images build without error)
```

No deployment step is automated in the CI pipeline for this academic project. Deployment is manual following the procedure in Section 14.3.

### 14.3 Deployment Procedure

**Development environment:**
```bash
cp .env.example .env        # Fill in all values
docker compose up --build   # Builds all images and starts all containers
docker compose exec django python manage.py migrate
docker compose exec django python manage.py createsuperuser
docker compose exec django python manage.py activate_model_version v1.0.0-resnet50-clip-vit-b32
```

**Environment variables — this table is the single authoritative list.** `.env.example` in the repository root must contain exactly these keys and nothing else; README and the project plan reference this table rather than repeating it.

| Variable | Description |
|---|---|
| `SECRET_KEY` | Django secret key (50+ random characters) |
| `DEBUG` | `True` (dev) or `False` (prod) |
| `DJANGO_SETTINGS_MODULE` | `config.settings.development` or `config.settings.production` |
| `ALLOWED_HOSTS` | Comma-separated hostnames |
| `DATABASE_URL` | PostgreSQL connection string (Django, via `dj-database-url`) |
| `POSTGRES_USER` / `POSTGRES_PASSWORD` / `POSTGRES_DB` | Credentials for the **postgres container** itself |
| `REDIS_URL` | Redis connection string (Django cache/coordination) |
| `CELERY_BROKER_URL` | Redis URL for Celery broker |
| `CELERY_RESULT_BACKEND` | Redis URL for Celery results |
| `MINIO_ENDPOINT` | Internal S3 endpoint (e.g. `object-store:9000`) |
| `MINIO_PUBLIC_ENDPOINT` | Browser-reachable endpoint for pre-signed URLs (e.g. `localhost:9000` in dev) |
| `MINIO_ACCESS_KEY` | S3 access key ID (Django-side client variable) |
| `MINIO_SECRET_KEY` | S3 secret access key (Django-side client variable) |
| `MINIO_BUCKET_NAME` | Object storage bucket name |
| `MINIO_ROOT_USER` / `MINIO_ROOT_PASSWORD` | Root credentials for the **object-store container** (server-side; replaces deprecated `MINIO_ACCESS_KEY`/`MINIO_SECRET_KEY` server vars) |
| `FIELD_ENCRYPTION_KEY` | Fernet key (44-char urlsafe-base64) for `encrypted_webhook_secret` field encryption; generated per §14.3 Rollback note |
| `API_KEY_HMAC_SECRET` | Server-side HMAC secret used to derive `hashed_key` digests from raw platform API keys |
| `JWT_ACCESS_TOKEN_LIFETIME_MINUTES` | Default: 15 |
| `JWT_REFRESH_TOKEN_LIFETIME_DAYS` | Default: 7 |
| `COOKIE_SECURE` | `True` in production; `False` only for the HTTP dev profile (Safari drops `Secure` cookies on `http://localhost`) |
| `CSRF_TRUSTED_ORIGINS` | Comma-separated origins allowed to make CSRF-protected requests |
| `FAISS_INDEX_PATH` | Path to `faiss_resnet.bin` on the shared volume (e.g. `/data/faiss/faiss_resnet.bin`) |
| `FAISS_RELOAD_INTERVAL_SECONDS` | Fallback max staleness for readers (default 300; **0 for tests/evaluation**) |
| `TORCH_NUM_THREADS` | Thread count for PyTorch inference per worker process |
| `THROTTLE_ANON_PER_MIN` / `THROTTLE_PLATFORM_PER_MIN` / `THROTTLE_USER_PER_MIN` | Throttle overrides — raised for benchmark runs (see `docs/evaluation-metrics.md` §7) |
| `DJANGO_SUPERUSER_EMAIL` / `DJANGO_SUPERUSER_PASSWORD` | Non-interactive `createsuperuser` for deployment scripts |
| `JWT_REFRESH_TOKEN_LIFETIME_DAYS` | Default: 7 |
| `FAISS_INDEX_PATH` | Path to `faiss_resnet.bin` on shared volume |
| `FAISS_RELOAD_INTERVAL_SECONDS` | How often read workers reload the index; default 300 |

**Production additions:**
- Set `DEBUG=False` and configure `ALLOWED_HOSTS` to the actual domain.
- Provide a valid TLS certificate to NGINX (via Let's Encrypt / certbot or a managed certificate).
- Use a managed PostgreSQL instance (e.g. Cloud SQL, AWS RDS) instead of the Docker container.
- Use a managed Redis instance (e.g. Redis Cloud, ElastiCache) instead of the Docker container.
- Replace MinIO with AWS S3 or Cloudflare R2 by updating `MINIO_ENDPOINT` and credentials.

**Rollback procedure:**
1. `git checkout <previous_tag>`
2. `docker compose build`
3. Reverse migrations explicitly: `python manage.py migrate <app_label> <previous_migration_name>` for each affected app (`--fake-initial` only adopts existing tables; it does not reverse anything and must not be used for rollback)
4. `docker compose up -d`

**Field encryption:** `django-cryptography` is unmaintained and derives its key from `SECRET_KEY`, so a separate `FIELD_ENCRYPTION_KEY` does not map to it. Instead implement a small custom encrypted field using `cryptography.fernet` (`MultiFernet` for key rotation). `FIELD_ENCRYPTION_KEY` must be a Fernet key — 44-character urlsafe-base64 of 32 bytes — generated with:
```bash
python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"
```

### 14.4 Monitoring

| Concern | Approach |
|---|---|
| **Application logs** | Django logs to stdout/stderr; collected by Docker logging driver; in production, forward to a log aggregator (e.g. Loki, CloudWatch) |
| **Celery worker health** | Celery Beat sends a periodic `health_check_task`; failure to complete within 60s is logged as an error |
| **Queue depth monitoring** | `celery inspect active` and `celery inspect reserved` commands; alert if `index_write` queue depth > 100 |
| **API health checks** | `GET /api/v1/health/ready/` polled by **Docker `healthcheck:` entries** on the django service (30 s interval, 3 retries). Active upstream health checks are an NGINX Plus feature and are not available in open-source NGINX |
| **Error reporting** | Unhandled exceptions in Django views and Celery tasks are logged with full traceback; in production, integrate `sentry-sdk` |
| **Storage monitoring** | MinIO console (`:9001`) shows bucket usage; alert at 80% capacity |
| **Failed webhook deliveries** | `webhook_deliveries` rows with `status='DEAD'` are surfaced in the Django admin |

### 14.5 Backups and Recovery

**PostgreSQL:**
- Daily `pg_dump` to a compressed archive stored in a separate MinIO bucket (`backups/postgres/`).
- Command: `pg_dump $DATABASE_URL | gzip > backup_$(date +%Y%m%d).sql.gz`
- Restoration: `gunzip -c backup_YYYYMMDD.sql.gz | psql $DATABASE_URL`
- Retention: 30 days of daily backups.
- Backup verification: Monthly test restoration to a temporary database; verified by running `python manage.py check` against the restored DB.

**Object storage (MinIO / S3):**
- In development: MinIO data persists on the `minio_data` Docker volume. Manual backup of the volume directory.
- In production: Enable S3 versioning and cross-region replication on the production bucket.
- **One-year original image lifecycle:** All original images must be automatically deleted one year after their `uploaded_at` date. See `docs/capabilities.md` §11 for the full policy. Two enforcement mechanisms run in parallel:
  1. **Application-level:** Celery Beat task `purge_expired_images` runs daily, queries `listing_images WHERE expires_at <= now() AND storage_deleted_at IS NULL`, calls the MinIO/S3 delete API for each `object_key`, and records `storage_deleted_at` on success.
  2. **Storage-level (production):** Configure S3 Lifecycle rules on the `images/` prefix to expire objects at one year. This is a safety net independent of the application.
- **After original image deletion:** `ListingImage.phash`, `dhash`, `embedding_faiss_id`, and `clip_embedding_ref` (the CLIP embedding blob) are **retained indefinitely**. These are small extracted artefacts, not copies of the original image. The FAISS index continues to serve similarity searches using retained embeddings. `GET /api/v1/images/{id}/presigned/` returns `410 Gone` for deleted images.

**FAISS index:**
- The FAISS index is derived from PostgreSQL and can always be rebuilt (Section 13.5). It is not independently backed up.
- If the index volume is lost, run: `docker compose exec celery-index-writer python manage.py rebuild_faiss_index` (the writer service — never `celery-worker` — preserves the single-writer rule)
- The rebuild creates a fresh `IndexIDMap2(IndexFlatIP(2048))` index from all stored embeddings.
- Rebuild duration: approximately 1–2 seconds per image on CPU.

**Recovery priority order:**
1. Restore PostgreSQL (source of truth).
2. Restore MinIO image objects.
3. Rebuild FAISS index from restored PostgreSQL data.

### 14.6 Data Governance and Kenya Data Protection Act 2019

| Requirement | Implementation |
|---|---|
| **Data retention** | Listing data, assessments, and evidence are retained indefinitely for moderation audit purposes during the academic project. In a production deployment, a retention policy of 2 years from last activity is recommended. |
| **Data deletion** | Seller data can be deleted by admin via `DELETE /api/v1/admin/sellers/{id}/` (admin-only). Cascading deletes are defined in the schema. `fraud_intel_records` are not deleted even if the source listing is deleted, because they contain no PII. |
| **Data archival** | Assessment records older than the retention threshold can be archived to cold storage (a separate MinIO bucket) using a Celery Beat scheduled task. Archived records are not queryable from the API. |
| **Data access** | Sellers cannot access their own assessment details through the system (the API is B2B, not B2C). Platforms can retrieve assessments for their own listings. Moderators can access assessments for their assigned platforms. |
| **Breach response** | In the event of a data breach: (1) immediately revoke all platform credentials; (2) notify affected platforms within 72 hours as required by the KDPA; (3) assess which personal data was exposed; (4) notify the Office of the Data Protection Commissioner (ODPC) if the breach is likely to result in risk to data subjects. |
| **Platform responsibilities** | Each participating platform is a data controller for its own seller and buyer data. The Image Similarity system is a data processor acting on the platform's behalf. The platform–processor relationship should be documented in a data processing agreement before production deployment. |
| **Cross-border storage** | In development, all data resides on the developer's local machine. In a cloud-hosted production deployment, data storage must comply with KDPA requirements regarding cross-border transfers. Data stored outside Kenya requires either ODPC approval or an adequacy determination for the destination country. |
| **PII minimisation** | The `fraud_intel_records` table stores no PII by design. Seller email addresses stored in `sellers.display_name` (nullable) are used only for platform-side identification and are not shared between platforms or with the intelligence repository. |

### 14.7 AI Model Management

| Concern | Decision |
|---|---|
| **ResNet-50 weights source** | `torchvision.models.resnet50(weights=ResNet50_Weights.IMAGENET1K_V2)` — PyTorch official weights, downloaded on first use |
| **CLIP weights source** | `openai/clip-vit-base-patch32` via the `transformers` library (`CLIPModel` / `CLIPProcessor`) — the exact Hugging Face ID; `openai/clip-vit-b-32` does not exist |
| **Model licences** | ResNet-50 (torchvision): BSD 3-Clause. CLIP: MIT Licence. Both permit research and educational use. |
| **Weight checksums** | SHA-256 of downloaded weight files recorded in `backend/fraud_engine/services/model_checksums.json`. Verified on worker startup. |
| **Weight storage** | Weight files are not committed to the Git repository. They are downloaded to `backend/fraud_engine/model_weights/` (in `.gitignore`) on first use. In production, they are pre-loaded into the Docker image at build time. |
| **Model versioning** | Model selection is controlled by the active `ModelVersion` record. The `weights_key` field can point to custom fine-tuned weights in MinIO. |
| **Reproducibility** | Inference is deterministic because weights are frozen and no random sampling occurs. Given the same image input and the same model weights (verified by checksum), the output is always identical. |
| **Updating a model** | (1) Download new weights; (2) compute checksum; (3) run calibration on the calibration split with new weights; (4) if performance improves, create a new `ModelVersion` record; (5) activate via `manage.py activate_model_version`; (6) the previous `ModelVersion` remains in the database for historical traceability. |
| **Rollback** | Reactivate the previous `ModelVersion` using `manage.py activate_model_version <previous_name>`. All new analysis jobs will use the previous model. Existing assessments are not affected. |
