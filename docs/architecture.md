# System Architecture — Image Similarity Fraud Detection

**Project:** Image Similarity — AI-Powered Image Similarity and Cross-Platform Fraud Detection System for E-Commerce Security  
**Author:** Emmanuel Kibet (P01/0339/2023)  
**Institution:** Mama Ngina University College | Department of Computer Science  
**Document Version:** 2.0  

---

## 1. Architecture Vision

Image Similarity is a **modular monolithic Django application with asynchronous AI background processing**. All backend logic lives inside a single deployable Django project organised into well-bounded Django apps. Heavy AI work — embedding extraction, FAISS search, risk aggregation — runs in separate Celery worker processes, decoupled from the HTTP request cycle via a Redis message broker.

This architecture is chosen deliberately for a final-year academic project scope:

- A monolith is simpler to develop, test, and present than a microservices cluster.
- Celery worker decoupling keeps HTTP latency low while permitting realistic AI processing times.
- Every component boundary is defined clearly enough that individual modules can be replaced or extracted without rewriting the rest of the system.
- PostgreSQL is the single relational source of truth; FAISS is a derived, reconstructable search index.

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
| **Object Storage (Dev)** | MinIO | Latest stable | S3-compatible local object storage |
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

> **Dependency compatibility note:** Before pinning versions, verify that `django-storages`, `django-redis`, and `celery[redis]` have published releases compatible with Django 6. If a dependency has not yet published a Django 6 release, Django 5.2 LTS is an acceptable documented fallback with no architectural change required.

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
            USER_MODEL["CustomUser model\nuuid pk · role · is_verified"]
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
    Worker->>Worker: Preprocess → 224×224 RGB tensor
    Worker->>Worker: Compute pHash + dHash
    Worker->>Worker: Extract ResNet-50 embedding (512-dim)
    Worker->>Worker: Extract CLIP visual embedding (512-dim)
    Worker->>Worker: L2-normalise both vectors
    Worker->>DB: UPDATE ListingImage (phash, dhash, embedding_faiss_id)
    Worker->>Worker: Index ResNet vector in FAISS
    Worker->>Worker: Run forensics, text consistency, behaviour
    Worker->>Worker: Aggregate risk score + build evidence
    Worker->>DB: INSERT RiskAssessment + Evidence records
    Worker->>DB: UPDATE AnalysisJob status=COMPLETED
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

    subgraph pipeline["AI Pipeline (inside Celery worker)"]
        P1["1. Download image from MinIO"]
        P2["2. Preprocess — 224×224 RGB"]
        P3["3. Compute pHash + dHash"]
        P4["4. Check shared fraud intelligence (hash lookup)"]
        P5["5. Extract ResNet-50 + CLIP embeddings"]
        P6["6. FAISS similarity search (top-k nearest neighbours)"]
        P7["7. Run image forensics (EXIF + ELA)"]
        P8["8. Compute image-text consistency (CLIP cosine)"]
        P9["9. Compute seller behaviour score"]
        P10["10. Aggregate weighted risk score"]
        P11["11. Build evidence records"]
    end

    PERSIST["Write RiskAssessment +\nEvidence to PostgreSQL"]
    NOTIFY["Update AnalysisJob status=COMPLETED\nStore assessment_id in Redis result backend"]
    WEBHOOK["Optional: POST result\nto platform webhook_url (HMAC-signed)"]

    SUBMIT --> QUEUE_TASK --> REDIS --> WORKER
    WORKER --> P1 --> P2 --> P3 --> P4 --> P5 --> P6
    P6 --> P7 --> P8 --> P9 --> P10 --> P11
    P11 --> PERSIST --> NOTIFY --> WEBHOOK
```

The Django API view responds with `202 Accepted` immediately after enqueuing. The client platform polls `GET /api/v1/jobs/{job_id}/` or awaits the webhook callback to retrieve the completed risk assessment.

---

## 7. Deployment Architecture

```mermaid
flowchart TD
    subgraph Host["Docker Compose Host"]
        NGINX_C["nginx container\n:443 TLS / :80 redirect"]
        DJANGO_C["django container\ngunicorn :8000"]
        WORKER_C["celery-worker container\ncelery -A config worker"]
        BEAT_C["celery-beat container\nperiodic maintenance tasks"]
        PG_C["postgres container\n:5432"]
        REDIS_C["redis container\n:6379"]
        MINIO_C["minio container\n:9000 API / :9001 Console"]
    end

    NGINX_C -->|"proxy_pass :8000"| DJANGO_C
    DJANGO_C -->|"SQL"| PG_C
    DJANGO_C -->|"broker"| REDIS_C
    DJANGO_C -->|"S3 API"| MINIO_C
    WORKER_C -->|"SQL"| PG_C
    WORKER_C -->|"broker + results"| REDIS_C
    WORKER_C -->|"S3 API"| MINIO_C
    BEAT_C -->|"broker"| REDIS_C

    subgraph Volumes["Named Docker Volumes"]
        PG_VOL["postgres_data"]
        REDIS_VOL["redis_data"]
        MINIO_VOL["minio_data"]
        FAISS_VOL["faiss_index\n(shared between django + worker)"]
    end

    PG_C --- PG_VOL
    REDIS_C --- REDIS_VOL
    MINIO_C --- MINIO_VOL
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
| **NGINX** | TLS termination, HTTP→HTTPS redirect, static file serving, `multipart/form-data` buffering, upstream proxy to Gunicorn. |
| **Django REST Framework** | URL routing, request parsing, serialiser validation, response formatting, pagination, throttling. |
| **SimpleJWT** | Issues short-lived access tokens (15 min) and long-lived refresh tokens (7 days) for dashboard users. |
| **Platform API-Key Auth** | Custom DRF authentication class. Extracts `X-API-Key`, hashes it with HMAC-SHA256, and compares against `PlatformCredential.hashed_key` using constant-time comparison to prevent timing attacks. |

### 8.3 Django Application Layer

| App | Models Owned | Primary Responsibility |
|---|---|---|
| `accounts` | `CustomUser` | User management, JWT auth views, role enforcement |
| `platforms` | `Platform`, `PlatformCredential` | Platform registration, credential lifecycle, key rotation |
| `marketplace` | `Seller`, `Listing`, `ListingImage` | Listing submission, image upload, enqueuing analysis jobs |
| `jobs` | `AnalysisJob`, `ModelVersion` | Job status tracking, model version registry |
| `fraud_engine` | — (services + Celery tasks) | AI pipeline orchestration; no Django models of its own |
| `moderation` | `RiskAssessment`, `Evidence`, `ModerationDecision` | Assessment storage, moderator queue, decision audit |
| `intelligence` | `FraudIntelligenceRecord` | Cross-platform hash repository, lookup endpoint |

### 8.4 Image Ingestion & Preprocessing

Uploaded image files are validated (MIME type must be `image/jpeg`, `image/png`, or `image/webp`; file size ≤ 10 MB; minimum resolved dimensions ≥ 100 × 100 px), stored in MinIO using a UUID-derived object key, and recorded in `ListingImage` with that key. The original filename is never used as the storage key. Preprocessing (resize to 224 × 224, RGB normalisation) happens inside the Celery worker at analysis time, not during the HTTP upload request.

### 8.5 AI Fraud Detection Modules

Each module is a stateless Python service class with no Django ORM dependency. This isolation makes the modules independently testable and replaceable. See Section 10 for detailed design of each module.

### 8.6 Background Processing (Celery)

The Celery app is defined in `config/celery.py` and auto-discovers tasks from each app. Workers share the FAISS index via a Docker named volume. A single Celery Beat container runs scheduled maintenance tasks (e.g. FAISS index compaction, stale job cleanup). The Redis result backend stores task state and the resulting `assessment_id` for job status polling.

### 8.7 Redis

Serves two roles: Celery message broker (task routing) and Celery result backend (task state). It is not used as a primary data cache in this initial architecture. Redis data is non-critical; a Redis restart causes in-flight Celery tasks to be requeued by Celery's built-in acknowledgement mechanism.

### 8.8 PostgreSQL

The authoritative store for all relational data. FAISS indices are derived from the `embedding_faiss_id` values recorded in `ListingImage`. If the FAISS index file is lost, it can be rebuilt by re-extracting embeddings for all `ListingImage` rows that have a non-null `embedding_faiss_id`.

### 8.9 FAISS Vector Search

A single `IndexFlatIP` (exact inner-product search) index is loaded into Celery worker memory at startup. Vectors are L2-normalised before insertion so that inner product equals cosine similarity. The index is periodically serialised to `faiss_index.bin` on the shared Docker volume. Because `IndexFlatIP` performs exact (brute-force) search, similarity scores are exact and reproducible; no approximation parameters need tuning at this dataset scale.

### 8.10 Object Storage (MinIO / S3)

All image files are stored as binary objects in MinIO (development) or an S3-compatible provider (production). `ListingImage.object_key` is the reference stored in PostgreSQL. The API never serves image bytes directly; it generates pre-signed URLs for the frontend or client to fetch images securely. Switching from MinIO to S3 in production requires only an environment variable change (`MINIO_ENDPOINT`, credentials), not a code change.

### 8.11 Risk Aggregation Engine

A pure Python service that receives five normalised signal scores (0.0–1.0) and applies the weighted formula. The result is scaled to 0–100 and banded into risk tiers. All inputs and the final score are persisted in `RiskAssessment`. The weights are stored in the active `ModelVersion.risk_weights` JSONB field so they can be adjusted for recalibration without deploying a code change.

### 8.12 Moderation & Shared Intelligence

Moderators review flagged assessments via the React dashboard. When a moderator confirms fraud, the `ModerationDecision` is written to PostgreSQL and, optionally, a `FraudIntelligenceRecord` is created from the confirmed image's pHash and dHash. The intelligence record contains no customer PII: only image hashes, fraud category, source platform UUID, and timestamp.

### 8.13 React Frontend

A TypeScript React 19 SPA built with Vite and styled with Tailwind CSS 4. It communicates with the backend exclusively through the versioned REST API. It is served as static files by NGINX in production. It has no server-side rendering component.

---

## 9. Authentication Architecture

Two independent authentication mechanisms operate on the same API:

**JWT (dashboard users):** `POST /api/v1/auth/token/` returns `access` (15-minute expiry) and `refresh` (7-day expiry) tokens. Access tokens are passed as `Authorization: Bearer <token>`. Refresh tokens are stored in an `httpOnly` cookie in production; they are never stored in `localStorage`.

**Platform API keys (machine-to-machine):** A key is generated as 32 cryptographically random bytes, base64url-encoded, prefixed with `nxk_live_` for readability. The raw key is returned to the platform exactly once at creation and never stored. Only an HMAC-SHA256 hex digest is stored in `PlatformCredential.hashed_key`. Revocation sets `PlatformCredential.is_revoked = True`. Each platform may have multiple active credentials to support zero-downtime rotation.

---

## 10. AI Component Design

### 10.1 Perceptual Hashing

**pHash (DCT-based):** The image is resized to 32 × 32, converted to greyscale, and a 2D Discrete Cosine Transform is applied. The low-frequency DCT coefficients are compared against their mean to produce a 64-bit binary hash encoded as a 16-character hex string. Similar images produce hashes with low Hamming distance.

**dHash (gradient-based):** Captures the direction of intensity changes between adjacent pixels in an 8 × 9 greyscale image, producing a complementary 64-bit fingerprint that is robust against brightness and contrast shifts.

**Hamming distance:** `distance(h1, h2) = popcount(h1 XOR h2)`. The working threshold τ for near-duplicate detection is initially set to 10 bits and must be calibrated against the held-out evaluation dataset. A threshold of 10 out of 64 bits allows minor compression and watermark artefacts while rejecting clearly different images.

**Limitation:** pHash degrades on aggressive crops (>30%), large rotations, and colour-space transformations. These cases are handled by the deep embedding pipeline.

### 10.2 Deep Embeddings

**ResNet-50:** A pre-trained ResNet-50 (ImageNet weights) with the final classification head removed. The global average-pooled feature map produces a 2048-dimensional vector, projected to 512 dimensions by a linear layer. The vector is L2-normalised to unit norm. Used for FAISS visual similarity search.

**CLIP visual encoder:** OpenAI CLIP (ViT-B/32) produces a 512-dimensional visual embedding jointly trained with a text encoder. Because image and text share the same embedding space, the CLIP visual embedding is reused for image-text consistency scoring without a second model load.

Both embeddings are computed and stored. ResNet-50 is the primary FAISS similarity signal; CLIP visual is used for text-image consistency and as a secondary similarity signal.

### 10.3 Vector Search (FAISS)

An `IndexFlatIP` index stores L2-normalised 512-dimensional vectors. Because vectors are unit-normalised, inner product equals cosine similarity. The index returns exact nearest neighbours — there is no approximation. For the expected dataset size (tens of thousands of listing images), exact search is feasible within the latency budget of a background Celery task.

The mapping between FAISS sequential integer IDs and `ListingImage.id` (UUID) is maintained via `ListingImage.embedding_faiss_id`. FAISS assigns integer IDs at insertion time; PostgreSQL maps them back to UUIDs. If the index is rebuilt, `embedding_faiss_id` values are updated.

### 10.4 Image Forensics

**EXIF metadata:** Parsed with Pillow's `ExifTags`. Checks for editing software tags (Photoshop, Canva, GIMP, Adobe), camera make/model, GPS data, and original capture timestamps. Missing or sanitised EXIF alone is not treated as evidence of fraud; it is one input signal among five with the lowest weight (0.10).

**Error Level Analysis (ELA):** The image is re-saved at JPEG quality Q=90. The pixel-difference matrix between the original and re-saved versions highlights regions with inconsistent compression history. The ELA anomaly score is the mean of the top-5% pixel error values, normalised to 0.0–1.0. ELA anomalies alone are not conclusive evidence of fraud; ELA has known false positives on legitimately edited product images.

### 10.5 Image-Text Consistency

CLIP's text encoder encodes the concatenation of `title + " " + description` (truncated to 77 tokens). The cosine similarity between the resulting text embedding and the CLIP visual embedding produces a raw score in [−1, 1], converted to a mismatch score in [0, 1] as `(1 − cosine) / 2`. High mismatch score = poor alignment between image and text.

**Calibration requirement:** The threshold that separates "consistent" from "mismatched" must be calibrated on a representative sample of legitimate listings from the target category domain (Kenyan e-commerce). CLIP was pre-trained on English web text; non-English descriptions may produce lower raw similarity scores that are not indicative of fraud.

### 10.6 Seller Behaviour

Three sub-signals:

1. **Listing velocity:** Count of listings created by the same seller in the past 1 hour. Flag raised if count exceeds configurable threshold (initial: 10 listings/hour).
2. **Price anomaly:** Z-score of the submitted price relative to the rolling distribution of recent listings in the same category. Flag raised if price is more than 65% below category median.
3. **Cross-account image reuse:** Checks whether the computed pHash appears in a `ListingImage` record associated with a different seller. Reuse within the same seller is not flagged.

Behaviour score = weighted proportion of flags raised (velocity 0.4, price 0.4, reuse 0.2).

### 10.7 Risk Aggregation

```
score_raw = (0.35 × visual_similarity)
          + (0.25 × shared_intelligence_match)
          + (0.15 × seller_behaviour)
          + (0.15 × text_image_consistency)
          + (0.10 × forensics)

risk_score = round(score_raw × 100, 2)
```

Risk tiers:
- **LOW:** risk_score < 35
- **MEDIUM:** 35 ≤ risk_score < 70
- **HIGH:** risk_score ≥ 70

**Important:** The risk score is an aggregated indicator, not a fraud probability. A score of 80/100 means the weighted signals are predominantly unfavourable; it does not mean there is an 80% probability the listing is fraudulent. The score informs human moderator judgment and must not trigger automated punitive actions.

Weights are stored in `ModelVersion.risk_weights` JSONB so they can be adjusted for recalibration without code changes.

---

## 11. Security Design

| Concern | Control |
|---|---|
| **Passwords** | Django's default PBKDF2-SHA256 with high iteration count |
| **JWT expiry** | Access token: 15 minutes. Refresh token: 7 days, stored in `httpOnly` cookie in production |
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
| `IndexFlatIP` exact FAISS search | Exact results at academic dataset scale | `IndexIVFFlat` or `IndexHNSW` for production-scale indices (millions of vectors) |
| Local MinIO for image storage | No cloud dependency during development | Direct S3 or Cloudflare R2 in production by changing environment variables only |
| No pgvector | FAISS is a stated research requirement; pgvector would duplicate the concern | pgvector could be considered if FAISS is replaced, not alongside it |
| Single FAISS index file | Simplest persistence strategy | Sharded indices or Milvus for multi-million-vector scale |
