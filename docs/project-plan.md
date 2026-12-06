# Project Plan & 50-Day Engineering Roadmap

**Project:** Image Similarity — AI-Powered Image Similarity and Cross-Platform Fraud Detection System for E-Commerce Security  
**Author:** Emmanuel Kibet (P01/0339/2023)  
**Institution:** Mama Ngina University College | Department of Computer Science  
**Model:** Iterative and Incremental Development (Sommerville, 2016)  
**Duration:** 10 Weeks / 50 Working Days  

---

## 1. Implementation Sequence Rationale

The sequence below is ordered by dependency. Infrastructure and backend foundations must exist before AI modules are built. API contracts must be stable before the frontend is started. The WooCommerce plugin depends on the finalized listing submission endpoint. Evaluation can only begin after the full pipeline is operational.

The five phases map to the following concerns:

| Phase | Weeks | Focus |
|---|---|---|
| **Phase 1** | 1–2 | Environment, Django foundation, database, authentication, Celery wiring |
| **Phase 2** | 3–4 | Image ingestion, storage, fingerprinting, deep embeddings, FAISS |
| **Phase 3** | 5–6 | Forensics, text consistency, seller behaviour, risk aggregation, moderation API |
| **Phase 4** | 7–8 | Frontend dashboard, WooCommerce plugin, demo store |
| **Phase 5** | 9–10 | Dataset preparation, end-to-end testing, evaluation, documentation |

---

## 2. Milestone Gates

| Gate | End of | Goal | Verification |
|---|---|---|---|
| **Gate 1** | Week 2, Day 10 | Running Django project, all database migrations applied, JWT and API-key authentication working, Celery workers connecting to Redis | `python manage.py check` clean; all auth tests pass; Celery worker starts and receives a test task |
| **Gate 2** | Week 4, Day 20 | Image upload pipeline working end-to-end; pHash + dHash computed by worker; FAISS index updated with ResNet-50 embeddings | Worker computes pHash and stores in DB; FAISS index survives restart; similarity query returns results |
| **Gate 3** | Week 6, Day 30 | All six AI signal modules producing scores; risk aggregation writing complete `RiskAssessment` and `Evidence` to PostgreSQL | Manual test listing produces a completed `RiskAssessment` with all six `signal_scores` populated |
| **Gate 4** | Week 8, Day 40 | React moderator dashboard loading and displaying the moderation queue; WooCommerce plugin triggering API submission; demo store operating as an independent platform | Moderator can review a flagged listing and submit a decision through the UI |
| **Gate 5** | Week 10, Day 50 | Evaluation dataset assembled and evaluated; benchmark metrics computed on held-out test set; all documentation finalised | `evaluate.py` runs without errors; metrics table populated; final project documentation complete |

---

## 3. Phase 1 — Environment, Foundation & Infrastructure (Weeks 1–2, Days 1–10)

### Week 1: Environment Setup & Django Foundation

---

#### Day 1 — Project Setup & Repository Structure
**Description:** Initialise the Git repository, establish branching conventions, and create the full directory skeleton that matches the documented repository structure.

**Deliverable:** Clean repository at `main` branch with correct directory structure including `backend/`, `frontend/`, `plugin/woocommerce/`, `demo-store/`, `evaluation/datasets/`, `evaluation/benchmarks/`, and all documentation files committed.

**Acceptance criteria:**
- `git status` is clean on first commit.
- Directory structure matches the repository layout in `README.md`.
- `.gitignore` excludes `.env`, `*.pyc`, `__pycache__`, `node_modules`, `faiss_index.bin`, `media/`.
- `README.md` contains the project overview and documentation index.

---

#### Day 2 — Docker Compose & Infrastructure Configuration
**Description:** Write `docker-compose.yml` defining all seven containers: `nginx`, `django`, `celery-worker`, `celery-beat`, `postgres`, `redis`, `minio`. Define named volumes for `postgres_data`, `redis_data`, `minio_data`, `faiss_index`. Write `nginx/nginx.conf` as a reverse proxy to the Django container.

**Deliverable:** `docker-compose.yml`, `nginx/nginx.conf`, `.env.example` (with all required variable names, no values).

**Acceptance criteria:**
- `docker compose up` starts all containers without errors.
- NGINX proxies HTTP requests to the Django container port 8000.
- PostgreSQL, Redis, and MinIO are reachable from within the Django container.
- `.env.example` documents every required environment variable: `SECRET_KEY`, `DATABASE_URL`, `REDIS_URL`, `MINIO_ENDPOINT`, `MINIO_ACCESS_KEY`, `MINIO_SECRET_KEY`, `ALLOWED_HOSTS`.

**Dependencies:** Day 1 (repository structure).

---

#### Day 3 — Django Project Skeleton & Settings
**Description:** Create the Django project (`config/`) with environment-split settings (`settings/base.py`, `settings/development.py`, `settings/production.py`). Configure database (PostgreSQL via `dj-database-url`), installed apps structure, and static/media file roots. Configure Celery in `config/celery.py` pointing to Redis.

**Deliverable:** `backend/config/settings/`, `backend/config/celery.py`, `backend/manage.py`. Django project starts with `python manage.py check` returning zero errors.

**Acceptance criteria:**
- `python manage.py check` exits 0 (development settings).
- `python manage.py check --deploy` exits 0 when run with **production** settings (`DJANGO_SETTINGS_MODULE=config.settings.production`) — `--deploy` only produces meaningful warnings for deployment settings such as `SECURE_SSL_REDIRECT` and `SESSION_COOKIE_SECURE`; running it against development settings is misleading.
- `DATABASE_URL` from environment is correctly parsed.
- `DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"` is set; `DEFAULT_AUTO_FIELD` is never set to a UUID type.
- Celery app discovers tasks from installed apps.
- No secrets are present in any settings file; all are read from environment variables.

**Dependencies:** Day 2 (Docker Compose and environment variables available).

---

#### Day 4 — Custom User Model & JWT Authentication
**Description:** Create the `accounts` Django app. Define `CustomUser` extending **both** `AbstractBaseUser` and `PermissionsMixin`, with `CustomUserManager` (supporting `create_user` / `create_superuser`), `USERNAME_FIELD = 'email'`, `REQUIRED_FIELDS = ['username']`, UUID primary key, `role` field (`ADMIN`, `MODERATOR`, `ANALYST`), `is_active`, `is_staff`, `is_superuser`, `groups`, and `user_permissions`. Configure `django-simple-jwt` with 15-minute access tokens, 7-day refresh tokens, `ROTATE_REFRESH_TOKENS = True`, `BLACKLIST_AFTER_ROTATION = True`, and the `TokenBlacklist` app. Implement `TokenObtainPairView` returning **only the access token in the body** (the refresh token is set as a `Secure; HttpOnly; SameSite=Strict` cookie), a cookie-aware `TokenRefreshView` with CSRF double-submit protection, and `TokenBlacklistView` for logout.

**Deliverable:** `backend/accounts/models.py`, `backend/accounts/managers.py`, `backend/accounts/serializers.py`, `backend/accounts/views.py`, `backend/accounts/urls.py`. Migrations created and applied.

**Acceptance criteria:**
- `POST /api/v1/auth/token/` with valid credentials returns `{"access": "..."}` in the body and sets the refresh + CSRF cookies in response headers. The refresh token is **not in the response body**.
- `POST /api/v1/auth/token/refresh/` with the cookie returns a new access token **and rotates the refresh cookie**; the previous refresh token is blacklisted (using it again returns 401).
- A refresh without the matching `X-CSRFToken` header returns 403.
- An expired access token is rejected with `401`.
- `createsuperuser` works with email as the identifier.
- `user.has_perm(...)` functions correctly (PermissionsMixin inheritance verified by test).
- The `MODERATOR`/`ADMIN` role permission classes resolve correctly.

**Documentation reference:** `docs/api-specification.md` §2.1, §6.1; `docs/database-schema.md` §3.3.

**Dependencies:** Day 3 (Django project skeleton).

---

#### Day 5 — Platform Model & API-Key Authentication
**Description:** Create the `platforms` Django app. Define `Platform` and `PlatformCredential` models (including `encrypted_webhook_secret` and `webhook_secret_prefix`). Implement the key generation service: 32 random bytes, base64url-encoded, prefixed `ims_live_`. Generate a matching webhook signing secret prefixed `ims_whs_`. Store only the HMAC-SHA256 digest of the inbound API key; store the webhook secret encrypted at rest using `django-cryptography` or equivalent. Implement the custom DRF `PlatformAPIKeyAuthentication` class using constant-time comparison. Implement `POST /api/v1/platforms/` (admin-only), credential listing, and `POST /api/v1/platforms/{id}/credentials/{id}/revoke/`.

**Deliverable:** `backend/platforms/models.py`, `backend/platforms/services/key_service.py` (generates both keys), `backend/platforms/services/webhook_service.py` (signs outbound payloads), `backend/platforms/authentication.py`, `backend/platforms/views.py`. Migrations including `encrypted_webhook_secret` column.

**Acceptance criteria:**
- `POST /api/v1/platforms/` (admin JWT) creates a platform and returns a credential with `raw_api_key` and `raw_webhook_secret` (each shown once only).
- `GET /api/v1/platforms/` returns platforms without exposing any raw key or webhook secret.
- An API request with the raw API key in `X-API-Key` is authenticated correctly.
- A revoked key returns `401`.
- `encrypted_webhook_secret` is stored encrypted; direct database inspection shows ciphertext, not plaintext.
- `FIELD_ENCRYPTION_KEY` environment variable is required; startup fails with a clear error if absent.

**Documentation reference:** `docs/api-specification.md` Sections 2.2, 7.1, 7.2; `docs/database-schema.md` Section 3.2.

**Dependencies:** Day 4 (CustomUser and JWT auth in place).

---

### Week 2: Database Models, MinIO Storage & Celery Integration

---

#### Day 6 — Seller, Listing, ListingImage & ModeratorPlatformAssignment Models
**Description:** Create the `marketplace` Django app. Define `Seller`, `Listing`, and `ListingImage` models as specified in `docs/database-schema.md`. Also define the `ModeratorPlatformAssignment` model (in the `platforms` app) with the partial unique constraint `UNIQUE(moderator_id, platform_id) WHERE revoked_at IS NULL`. Define all unique constraints, check constraints, and indexes using `Meta.constraints` and `Meta.indexes`. Run and apply migrations.

**Deliverable:** `backend/marketplace/models.py` with three models; `backend/platforms/models.py` extended with `ModeratorPlatformAssignment`. Migrations. `python manage.py migrate` succeeds.

**Acceptance criteria:**
- `UNIQUE(platform_id, account_ref)` prevents duplicate sellers within a platform.
- `UNIQUE(seller_id, external_id)` prevents duplicate listing submissions — the same `external_id` **is permitted** under a different seller (including a different platform), confirming platform scoping.
- `CHECK(price > 0)` is enforced at the database level.
- `ListingImage.object_key` is populated; `phash` and `embedding_faiss_id` are `NULL` by default.
- `Listing.attributes` JSONB column accepts structured product attributes (e.g. `{"brand":"Samsung","condition":"Brand New"}`).
- A second active `ModeratorPlatformAssignment` for the same moderator-platform pair raises an `IntegrityError`; a revoked row does not.

**Documentation reference:** `docs/database-schema.md` §3.4–3.6, §3.15.

**Dependencies:** Day 5 (Platform model exists for FK reference).

---

#### Day 7 — AnalysisJob & ModelVersion Models
**Description:** Create the `jobs` Django app. Define `AnalysisJob`, `ModelVersion`, and `FaissIndexState` models. Write a data migration that seeds the initial `ModelVersion` record and the single `FaissIndexState` sentinel row. Write a management command `activate_model_version <name>`. Configure **two Celery queues**: `ai_processing` (concurrency=4) and `index_write` (concurrency=1). Also add the **one-year image retention columns** to `ListingImage` (`expires_at` as a generated column = `uploaded_at + INTERVAL '1 year'`, `storage_deleted_at`, `deletion_verified`, `deletion_failed_count`) and implement the `purge_expired_images` Celery Beat task (daily sweep: query `listing_images WHERE expires_at <= now() AND storage_deleted_at IS NULL`, delete from MinIO/S3, set `storage_deleted_at`; after 7 failures set `deletion_failed_count` and alert). See `docs/capabilities.md` §11 and `docs/database-schema.md` §3.6 for the full policy.

**Deliverable:** `backend/jobs/models.py`, data migrations with seed records and image retention columns, `backend/jobs/management/commands/activate_model_version.py`, `backend/fraud_engine/tasks.py` purge task, updated `config/celery.py`, updated `docker-compose.yml` with separate `celery-index-writer` service.

**Acceptance criteria:**
- `ModelVersion` table has exactly one record with `is_active=True` after migration.
- `FaissIndexState` table has exactly one row with the sentinel UUID.
- `activate_model_version v1.0.0-resnet50-clip-vit-b32` sets that version active and deactivates all others.
- `celery-worker` container uses the `ai_processing` queue; `celery-index-writer` uses the `index_write` queue with `concurrency=1`.
- `listing_images.expires_at` is auto-computed as `uploaded_at + INTERVAL '1 year'`.
- Running `purge_expired_images` on a row with `expires_at <= now()` deletes the MinIO object and sets `storage_deleted_at`.
- Running it on a row still within the retention window makes no change.
- `GET /api/v1/images/{id}/presigned/` returns `410 Gone` for images with `storage_deleted_at IS NOT NULL`.

**Documentation reference:** `docs/capabilities.md` §11; `docs/database-schema.md` §3.6; `docs/requirements-traceability.md` FR-24, OP-05.

**Dependencies:** Day 6 (Listing model for FK).

---

#### Day 8 — MinIO Object Storage Integration
**Description:** Configure `django-storages` with the MinIO S3 backend. Write an `ImageStorageService` that accepts a file stream, generates a UUID-keyed object path (`images/{listing_uuid}/{n}_{uuid}.ext`), uploads to MinIO, and returns the `object_key`. Write a pre-signed URL generator that returns a 5-minute signed GET URL.

**Deliverable:** `backend/marketplace/services/storage_service.py`. MinIO bucket created on container startup via `docker-entrypoint` or Django `AppConfig.ready()`.

**Acceptance criteria:**
- Uploading a test image via `ImageStorageService` stores it in MinIO and returns a valid `object_key`.
- `generate_presigned_url(object_key)` returns a URL that serves the image when accessed within 5 minutes.
- Original filenames are never used as object keys.

**Dependencies:** Day 2 (MinIO container running), Day 6 (ListingImage model).

---

#### Day 9 — Image Upload API & Celery Task Scaffolding
**Description:** Implement `POST /api/v1/listings/` as a DRF view that: validates the multipart form, upserts the `Seller`, creates `Listing` and `ListingImage` records (uploading images to MinIO via `ImageStorageService`), checks for an existing active `AnalysisJob` for this listing (**duplicate-task idempotency**: if a QUEUED or PROCESSING job exists, return its `job_id` instead of creating a duplicate), otherwise creates an `AnalysisJob` (status=`QUEUED`), enqueues the Celery task `run_analysis_task(job_id)`, and returns `202 Accepted`. Implement the `run_analysis_task` Celery task shell (logs job start/end, sets status to PROCESSING then COMPLETED, no AI logic yet). Implement `GET /api/v1/jobs/{job_id}/` for status polling.

**Deliverable:** `backend/marketplace/views.py` (ListingSubmitView), `backend/marketplace/serializers.py`, `backend/fraud_engine/tasks.py` (skeleton task), `backend/jobs/views.py` (JobStatusView). URL routing registered.

**Acceptance criteria:**
- `POST /api/v1/listings/` with a valid platform key, listing data, and 2 images returns `202 Accepted` with `job_id`.
- Images are stored in MinIO with correct object keys.
- `AnalysisJob` record is created with `status=QUEUED`.
- Submitting the same listing twice while the first job is still QUEUED/PROCESSING returns the **same** `job_id` (no duplicate job) — duplicate-task idempotency verified.
- Celery worker picks up the task and sets status to `PROCESSING` then `COMPLETED` within 10 seconds.
- `GET /api/v1/jobs/{job_id}/` returns `status=COMPLETED` after the task finishes.

**Dependencies:** Days 6, 7, 8 (models and storage in place).

---

#### Day 10 — Gate 1 Review & Integration Smoke Test
**Description:** End-to-end smoke test of everything built in Phase 1. Verify authentication, platform registration, listing submission, image storage, and Celery task execution through a scripted test sequence. Fix any integration issues. Update documentation if any implementation detail differs from the specification.

**Deliverable:** A passing smoke test script (`evaluation/benchmarks/smoke_test_phase1.py`) that exercises every Gate 1 component. Any specification deviations documented in the relevant `docs/` file.

**Acceptance criteria:**
- All Gate 1 verification criteria pass.
- No hardcoded credentials or secret values in any committed file.
- `docker compose up` from a clean state produces a working system.

**Dependencies:** Days 1–9.

---

## 4. Phase 2 — Image Fingerprinting, Deep Embeddings & FAISS (Weeks 3–4, Days 11–20)

---

#### Day 11 — Image Preprocessing Service
**Description:** Implement `ImagePreprocessor` in `backend/fraud_engine/services/preprocessing.py`. Accepts an image binary stream; validates that dimensions meet the minimum; converts RGBA/greyscale to RGB; resizes to 224×224 using Lanczos resampling; returns a normalised NumPy array and a Pillow `Image` object for reuse by other services.

**Deliverable:** `backend/fraud_engine/services/preprocessing.py` with unit tests in `backend/tests/test_preprocessing.py`.

**Acceptance criteria:**
- Processes JPEG, PNG, and WebP files.
- Output array has shape `(224, 224, 3)` and dtype `float32` with values in `[0, 1]`.
- Corrupt or unreadable image files raise a documented exception, not an unhandled crash.

**Dependencies:** Day 9 (Celery task skeleton exists for integration).

---

#### Day 12 — Perceptual Hashing Service (pHash & dHash)
**Description:** Implement `pHashService` in `backend/fraud_engine/services/phash_service.py`. Uses the `imagehash` library to compute 64-bit pHash (DCT-based) and dHash (gradient-based) from the preprocessed image. Returns both hashes as 16-character hex strings. Implements `hamming_distance(h1, h2)` using Python's `bin(int(h1, 16) ^ int(h2, 16)).count('1')`.

**Deliverable:** `backend/fraud_engine/services/phash_service.py` with unit tests.

**Acceptance criteria:**
- Identical images produce `hamming_distance = 0`.
- An image and its JPEG-compressed variant (Q=90) produce `hamming_distance ≤ 5`.
- An image and an unrelated image produce `hamming_distance ≥ 20` in all test cases.
- Hash computation for a single 224×224 image completes in < 10 ms.

**Dependencies:** Day 11 (preprocessing service).

---

#### Day 13 — Shared Intelligence Hash Lookup
**Description:** Implement `IntelligenceLookupService` in `backend/intelligence/services.py`. Queries `fraud_intel_records` for all stored pHash values and returns those within Hamming distance ≤ τ (read from the active `ModelVersion.risk_weights` configuration or a default). Returns a list of matching `FraudIntelligenceRecord` objects with their distances.

**Deliverable:** `backend/intelligence/services.py`. `FraudIntelligenceRecord` model and migrations created in `backend/intelligence/models.py`.

**Acceptance criteria:**
- Lookup against an empty repository returns an empty list.
- Lookup of a hash that exactly matches a stored hash returns that record with distance=0.
- Lookup of a hash 8 bits different from a stored hash is returned when τ=10 and not returned when τ=5.
- Lookup latency < 50 ms over a table of 10,000 records.

**Dependencies:** Day 12 (pHash service), Day 7 (models structure).

---

#### Day 14 — ResNet-50 Deep Embedding Service
**Description:** Implement `EmbeddingService` in `backend/fraud_engine/services/embedding_service.py`. Loads a pre-trained ResNet-50 (`torchvision.models.resnet50(weights=ResNet50_Weights.IMAGENET1K_V2)`) with the final `fc` classification layer removed (replaced with `nn.Identity()`). After `layer4` and global average pooling, the output is a **2048-dimensional** feature vector — **no projection layer is applied** (an untrained projection would destroy the pre-trained feature geometry). Applies EXIF orientation correction, resize to 224×224, RGB conversion, and ImageNet normalisation (mean=[0.485, 0.456, 0.406], std=[0.229, 0.224, 0.225]). L2-normalises the output. Returns a 2048-dimensional float32 array with unit norm. Records the weight-file SHA-256 in `backend/fraud_engine/services/model_checksums.json`.

**Deliverable:** `backend/fraud_engine/services/embedding_service.py`. Model weights downloaded to a documented location (not committed; documented in README).

**Acceptance criteria:**
- Output vector has shape `(2048,)` and L2 norm = 1.0 ± 1e-6.
- The EXIF orientation test: a portrait photo and its landscape-encoded copy produce cosine similarity ≥ 0.99.
- Two crops of the same image produce cosine similarity ≥ 0.90.
- Two unrelated images produce cosine similarity ≤ 0.70 in all test cases.
- Embedding extraction for one image completes in < 2 s on CPU.
- The same image processed twice produces bit-identical embeddings (determinism).
- Weight checksum recorded and verified at worker startup.

**Documentation reference:** `docs/architecture.md` §10.2 (ResNet-50 preprocessing and dimensions).

**Dependencies:** Day 11 (preprocessing service).

---

#### Day 15 — FAISS Vector Store Service
**Description:** Implement `VectorStoreService` in `backend/fraud_engine/services/vector_store.py`. The index is **`IndexIDMap2(IndexFlatIP(2048))`** — the `IndexIDMap2` wrapper enables explicit integer ID assignment (`add_with_ids`) and vector deletion (`remove_ids`), which plain `IndexFlatIP` does not support. The dimension is **2048** to match the ResNet-50 embedding. Implements: `load_or_create()` (loads `faiss_resnet.bin` from the shared volume, verifying the SHA-256 checksum against `faiss_index_state`), read-mode `search(query_vector, k=10)`, write-mode `add_with_ids(vector, next_id)` (single-writer, `index_write` queue), `remove_ids(faiss_id)` for rejected listings, and atomic `save()` via write-then-rename. The next-ID counter is the monotonic `faiss_index_state.vector_count`. Implements the hourly `reconcile_faiss_index` Celery Beat task that repairs DB-rows-without-vectors and vectors-without-DB-rows discrepancies.

**Deliverable:** `backend/fraud_engine/services/vector_store.py`. `backend/fraud_engine/tasks.py` updated to route `index_add_task` to the `index_write` queue. Reconciliation task. Unit tests in `backend/tests/unit/test_vector_store.py`.

**Acceptance criteria:**
- Index dimension is 2048; inserting a 512-dim vector raises a dimension error.
- An index created, saved, and reloaded returns the same search results.
- `search()` over 10,000 vectors completes in < 10 ms.
- `add_with_ids` assigns the explicit ID from `faiss_index_state.vector_count` and increments the counter.
- `remove_ids` deletes a vector and the deleted ID is never reused (counter is monotonic).
- Two concurrent `index_add_task` calls are processed sequentially (verified by task timestamps).
- `faiss_resnet.bin` is never partially written (rename pattern verified by injecting a crash between write and rename in a test).
- `ListingImage.embedding_faiss_id` is updated after a successful `index_add_task`, and the UNIQUE constraint rejects a duplicate ID.
- Reconciliation task repairs a manually-introduced DB/index discrepancy in both directions.

**Documentation reference:** `docs/architecture.md` §13; `docs/database-schema.md` §3.14, §7.

**Dependencies:** Day 14 (embedding service), Day 7 (Celery queue configuration).

---

#### Day 16 — CLIP Visual Encoder Integration
**Description:** Extend `EmbeddingService` to also run the CLIP ViT-B/32 visual encoder (`openai/clip-vit-base-patch32`). CLIP has its **own preprocessing pipeline** (resize, centre-crop, CLIP-specific normalisation mean=[0.48145466, 0.4578275, 0.40821073], std=[0.26862954, 0.26130258, 0.27577711]) — it must not reuse the ResNet-50 ImageNet-normalised tensor. The CLIP 512-dim embedding is stored as a serialised NumPy array in MinIO (object key in `ListingImage.clip_embedding_ref`), **not in FAISS**. Record the CLIP checkpoint SHA-256 in `model_checksums.json`.

**Deliverable:** Extended `embedding_service.py` returning both ResNet-2048 and CLIP-512 embeddings. CLIP weights downloaded and documented.

**Acceptance criteria:**
- CLIP visual embedding has shape `(512,)` and unit norm.
- CLIP embedding of a product image and CLIP text embedding of its correct description produce cosine similarity ≥ 0.25 on a sample of 10 test pairs.
- CLIP embedding is stored in MinIO and `clip_embedding_ref` is updated in `ListingImage`.
- CLIP vectors are absent from the FAISS index (the index is 2048-dim; a 512-dim insert must fail).
- ResNet and CLIP preprocessing paths are separate functions with separate normalisation constants (verified by unit test).

**Documentation reference:** `docs/architecture.md` §10.2.

**Dependencies:** Day 15 (FAISS service), Day 8 (MinIO storage service).

---

#### Day 17 — Integrate Fingerprinting into Celery Task
**Description:** Replace the placeholder `run_analysis_task` body with the first two stages of the real pipeline: (1) image download from MinIO, (2) preprocessing, (3) pHash and dHash computation and DB write, (4) intelligence lookup and flag recording, (5) ResNet-50 and CLIP embedding extraction, (6) FAISS index update and DB write. The task does not yet call forensics, text consistency, behaviour, or risk aggregation.

**Deliverable:** Updated `backend/fraud_engine/tasks.py`. Submission of a listing now results in `ListingImage.phash`, `dhash`, and `embedding_faiss_id` being populated in PostgreSQL and the vector indexed in FAISS.

**Acceptance criteria:**
- After task completion, `ListingImage` has non-null `phash`, `dhash`, `embedding_faiss_id`, `processed_at`.
- FAISS index contains the new vector.
- A second image that is a compressed copy of the first produces a FAISS search result with cosine similarity ≥ 0.90.
- `AnalysisJob.status` transitions to `COMPLETED` (or `FAILED` with error logged).

**Dependencies:** Days 12–16 (all fingerprinting and embedding services complete).

---

#### Day 18 — Dataset Acquisition & Perturbation Generator
**Description:** Acquire 500+ base product images from open-licence image datasets (CC0 licensed). Organise into `evaluation/datasets/raw/` by category. Assign each base image a unique `image_family_id`. Write `evaluation/benchmarks/perturbation_generator.py` implementing all six perturbation categories from `docs/evaluation-metrics.md`; each variant inherits its base image's `image_family_id`. Output paired manifest JSON recording transformation type, intensity, source image UUID, and `image_family_id`.

**Deliverable:** `evaluation/datasets/raw/` with 500+ categorised images. `evaluation/benchmarks/perturbation_generator.py`. Transformation manifest JSON with `image_family_id` for every entry. 1,500+ synthetic test variants generated.

**Acceptance criteria:**
- No corrupt images in raw dataset.
- All images are at minimum 300×300 px.
- Perturbation generator produces at least 1,500 variants with a correctly formatted manifest.
- Every manifest entry has an `image_family_id` matching its source base image.
- Manifest JSON is committed; raw images are not committed.

**Documentation reference:** `docs/evaluation-metrics.md` Section 4.2 (group-aware splitting).

---

#### Day 19 — Synthetic Listing Dataset Generator
**Description:** Write `evaluation/benchmarks/synthetic_data_generator.py` that creates a labelled dataset of 1,000 listings: 700 legitimate and 300 fraudulent. All derivatives of the same base image share the same `image_family_id`. Outputs a JSON manifest `evaluation/datasets/labels.json` with listing records, labels, fraud sub-type tags, `image_family_id`, and **split assignment** (`calibration` or `test`). The 70/30 split is performed at the `image_family_id` level using stratified sampling so no image family straddles both splits.

**Deliverable:** `evaluation/benchmarks/synthetic_data_generator.py`. `evaluation/datasets/labels.json` with split assignments and `image_family_id` for every listing.

**Acceptance criteria:**
- 700 legitimate and 300 fraudulent listings generated.
- Each listing record includes `image_family_id`, `split` (`calibration` or `test`), `label`, and `fraud_subtype`.
- No `image_family_id` appears in both `calibration` and `test` splits.
- The fraud sub-category proportions in the calibration and test splits are approximately equal (stratified sampling verified by counting per-category).
- Manifest is committed with a fixed random seed (`RANDOM_SEED=42`) for reproducibility.

**Documentation reference:** `docs/evaluation-metrics.md` Sections 4.0–4.2.

---

#### Day 20 — Gate 2 Review & Fingerprinting Benchmarks
**Description:** Run the complete image fingerprinting pipeline on the synthetic test dataset. Measure pHash + FAISS recall and precision. Run latency benchmarks for fingerprinting and vector retrieval. Fix any performance or correctness issues found.

**Deliverable:** Gate 2 benchmark report documenting pHash precision/recall at selected τ values and FAISS search latency over the test index. Any issues found during this gate are fixed before Phase 3 begins.

**Acceptance criteria:**
- All Gate 2 verification criteria from Section 2 pass.
- Fingerprinting latency < 50 ms per image measured in isolation.
- FAISS search latency < 10 ms over 5,000 vectors.
- Near-duplicate recall on the perturbed test variants is measured and recorded (may not meet the 88% target yet; gap is documented).

**Dependencies:** Days 11–19.

---

## 5. Phase 3 — AI Signal Modules, Risk Aggregation & Moderation API (Weeks 5–6, Days 21–30)

---

#### Day 21 — Image Forensics: EXIF Analysis
**Description:** Implement the EXIF analysis component of `backend/fraud_engine/services/forensics_service.py`. Parses EXIF headers using Pillow's `ExifTags`. Checks for editing software tags (Photoshop, Canva, GIMP, Adobe Creative Suite), presence/absence of camera make/model, GPS data, and original date fields. Returns a dict of flags and a partial forensics score contribution. Documents in code comments that missing EXIF alone is not evidence of fraud.

**Deliverable:** `backend/fraud_engine/services/forensics_service.py` (EXIF component) with unit tests.

**Acceptance criteria:**
- Correctly identifies Adobe Photoshop and GIMP software tags in test images.
- Returns `exif_complete: True/False` for images with/without camera metadata.
- Does not set `forensics_score` above 0.3 on EXIF signals alone.
- Returns `exif_data: {}` gracefully for images with no EXIF, without raising an exception.

**Dependencies:** Day 11 (preprocessing service).

---

#### Day 22 — Image Forensics: Error Level Analysis
**Description:** Implement the ELA component of `forensics_service.py`. Re-saves the image at JPEG Q=90, computes pixel-wise absolute difference, extracts the top-5% mean error value, normalises to [0.0, 1.0]. Documents in code comments that ELA has known false positives and is used only as a contributing signal.

**Deliverable:** `compute_ela_score(image: Image) -> float` within `forensics_service.py`. Combined `compute_forensics_score(image) -> dict` returning `ela_score`, `exif_flags`, and `forensics_score` (0.0–1.0).

**Acceptance criteria:**
- An unedited raw JPEG returns `ela_score` < 0.3.
- A known composited test image returns `ela_score` > 0.5.
- ELA computation for one 224×224 image completes in < 500 ms.
- `forensics_score` is correctly bounded to [0.0, 1.0].

**Dependencies:** Day 21.

---

#### Day 23 — CLIP Text Encoder & Image-Text Consistency Service
**Description:** Implement `backend/fraud_engine/services/consistency_service.py`. Uses the CLIP text tokeniser and encoder to produce a 512-dim unit-normalised text embedding from `title + " " + description` (truncated to 77 tokens). Computes cosine similarity with the CLIP visual embedding (from `clip_embedding_ref` in MinIO). Computes `mismatch_score = (1 − cosine_similarity) / 2`. Initial threshold τ_text = 0.60 (to be calibrated on dataset).

**Deliverable:** `backend/fraud_engine/services/consistency_service.py` with unit tests.

**Acceptance criteria:**
- A product image with a correct matching description produces `mismatch_score < 0.4`.
- A product image paired with a completely irrelevant description produces `mismatch_score > 0.6`.
- The service handles Swahili-language descriptions without raising exceptions (scores may differ; this is documented).
- Returns `{"mismatch_score": float, "clip_cosine_similarity": float}`.

**Dependencies:** Day 16 (CLIP visual encoder, `clip_embedding_ref` populated).

---

#### Day 24 — Seller Behaviour Analytics Service
**Description:** Implement `backend/fraud_engine/services/behavior_service.py` with the three sub-signals defined in the DFD: listing velocity (1-hour and 24-hour count queries), price anomaly Z-score (rolling category distribution), and cross-account image reuse (pHash match across different sellers). Returns `{"behaviour_score": float, "velocity_flag": bool, "price_flag": bool, "reuse_flag": bool}`.

**Deliverable:** `backend/fraud_engine/services/behavior_service.py` with unit tests using Django test database fixtures.

**Acceptance criteria:**
- A seller with 15 listings in the past hour triggers `velocity_flag = True`.
- A listing priced at 10% of category median triggers `price_flag = True`.
- An image pHash appearing under two different seller IDs triggers `reuse_flag = True`.
- A seller with 2 listings per day at median price triggers all flags as `False`.
- `behaviour_score` is correctly bounded to [0.0, 1.0].

**Dependencies:** Day 13 (pHash lookup), Day 6 (Seller and Listing models).

---

#### Day 25 — Risk Aggregation Engine
**Description:** Implement `backend/fraud_engine/services/risk_aggregator.py`. Accepts the six signal scores (all float in [0.0, 1.0] or `None`), reads risk weights from the active `ModelVersion.risk_weights`, applies the weighted formula, scales to 0–100, determines the risk tier, and returns `{"risk_score": Decimal, "risk_tier": str, "recommendation": str, "signal_scores": dict, "risk_config_snapshot": dict}`. The `risk_config_snapshot` captures the weights used so the assessment is reproducible even if weights are later updated. Signal names: `description_verification`, `image_similarity`, `product_identification`, `seller_behaviour`, `forensics`, `shared_intelligence`. Weights: 0.30, 0.20, 0.15, 0.15, 0.10, 0.10 (sum 1.00; see `docs/capabilities.md` §9.2).

**Deliverable:** `backend/fraud_engine/services/risk_aggregator.py` with unit tests.

**Acceptance criteria:**
- With all signals at 0.0, `risk_score = 0.00`.
- With all signals at 1.0, `risk_score = 100.00`.
- Risk tier boundaries: LOW (< 35), MEDIUM (35–69.99), HIGH (≥ 70) are correctly applied.
- Weights sum to 1.0 is validated on load; a misconfigured `ModelVersion` raises a startup-time error.
- `risk_config_snapshot` in the returned dict matches the active `ModelVersion.risk_weights`.
- **Missing signal handling:** a signal value of `None` (module exception) is NOT treated as 0.0. Its weight is redistributed proportionally across the remaining signals, `recommendation` is forced to `MANUAL_REVIEW`, and a `SIGNAL_UNAVAILABLE` evidence item records the failure.
- With forensics = `None` and the other four signals at 0.0, the score is 0.00 and the recommendation is `MANUAL_REVIEW` (not `APPROVE`).
- `AUTO_HOLD` is only assigned to HIGH-tier assessments and never sets `Listing.status` to `REJECTED` — only a human `ModerationDecision` can do that (verified by test).

**Dependencies:** Day 7 (ModelVersion model), Days 21–24 (all signal services producing scores).

---

#### Day 26 — Evidence Builder
**Description:** Implement `backend/fraud_engine/services/evidence_builder.py`. Takes all signal results and builds a list of `Evidence` model instances (not yet saved): one per active signal, with `signal_type`, `confidence`, `matched_image_id`, and `details` JSONB populated as defined in the database schema.

**Deliverable:** `backend/fraud_engine/services/evidence_builder.py`. `RiskAssessment` and `Evidence` models in `backend/moderation/models.py`. Migrations.

**Acceptance criteria:**
- A `VECTOR_SIMILARITY` evidence item is created with `matched_image_id` populated when FAISS returns a result with cosine ≥ 0.80.
- A `PRICE_ANOMALY` evidence item records `offered_price`, `category_median`, and `z_score` in `details`.
- Evidence items are created only for signals that fired (not for all six signals unconditionally).
- `Evidence.confidence` is bounded to [0.000, 1.000].

**Dependencies:** Day 25 (risk aggregator), Days 21–24 (all signal services).

---

#### Day 27 — Full Celery Task Integration
**Description:** Complete `run_analysis_task` by wiring in all six signal services (CAP 1–6) and the risk aggregator and evidence builder. The pipeline runs: download → EXIF-correct → pHash/dHash → embed → **FAISS search (non-self, before index-add)** → CAP 1 description verification (per-attribute verdicts) → CAP 2 product identification → forensics → seller behaviour → risk aggregation → evidence creation → DB write → job completion → enqueue `index_add_task`. **Webhook dispatch is not wired here** — it is added on Day 29 after the webhook service exists. The pipeline uses signal normalisation formulas from `docs/architecture.md` §10.6a. Missing-signal exceptions set signal to `None` with `SIGNAL_UNAVAILABLE` evidence; job status remains `COMPLETED`.

**Deliverable:** Complete `backend/fraud_engine/tasks.py`. Submitting a listing now produces a fully populated `RiskAssessment` with `Evidence` records. FAISS search runs before index insertion.

**Acceptance criteria:**
- A listing submission produces a `RiskAssessment` with all six `signal_scores` populated (or `None` with `SIGNAL_UNAVAILABLE` evidence if a module fails).
- `AnalysisJob.status = COMPLETED` and `analysis_job_id` FK is set on the `RiskAssessment`.
- For a `SIGNAL_UNAVAILABLE` signal, `recommendation` is `MANUAL_REVIEW` regardless of computed score.
- Submitting an image that is already in the index does **not** match itself (`matched_listing_id != current_listing_id` for all FAISS results).
- An exception in a single signal module leaves the other four signals unaffected and the job `COMPLETED`.
- `AnalysisJob.error_detail` records module failures (not the full job failure).
- No `dispatch_webhook_task` is called from this task on Day 27.

**Dependencies:** Days 25, 26 (risk aggregator and evidence builder), Day 17 (fingerprinting/embedding pipeline).

---

#### Day 28 — Moderation Models & Queue API
**Description:** Complete `ModerationDecision` model in `backend/moderation/models.py`. Implement `GET /api/v1/moderation/queue/` returning flagged listings sorted by `risk_score DESC`, with platform filtering and pagination. Implement `GET /api/v1/assessments/{assessment_id}/` returning the full assessment with evidence. Implement `GET /api/v1/images/{image_id}/presigned/`.

**Deliverable:** `backend/moderation/views.py` and `backend/moderation/serializers.py` for the queue and assessment endpoints. URL routing registered.

**Acceptance criteria:**
- `GET /api/v1/moderation/queue/` requires JWT moderator auth; returns flagged listings sorted by risk score.
- `GET /api/v1/assessments/{id}/` returns full signal scores and evidence array.
- A platform API key cannot access the moderation queue (returns `403`).
- Pagination cursor works correctly for > 20 results.

**Dependencies:** Day 27 (full pipeline producing assessments), Day 5 (auth system).

---

#### Day 29 — Moderation Decision & Intelligence APIs
**Description:** Implement `POST /api/v1/moderation/decisions/` to record moderation verdicts. When `outcome=CONFIRMED_FRAUD` and `add_to_intelligence=true`, creates `FraudIntelligenceRecord` entries from each image's pHash and dHash (no PII). Implement `GET /api/v1/intelligence/lookup/` for hash lookup by participating platforms. Implement `GET /api/v1/health/` and `GET /api/v1/health/ready/`. Implement the outbound webhook Celery task (`dispatch_webhook_task`) routed to the `ai_processing` queue: creates a `WebhookDelivery` record, signs the payload with the decrypted `webhook_signing_secret`, applies SSRF protection (DNS resolution + private IP blocklist + HTTPS-only + no redirects), dispatches the HTTP request with 10s timeout, records the result. Implement the Celery Beat retry sweep task (`retry_failed_webhooks`) that picks up `WebhookDelivery` rows with `status='PENDING'` and `next_attempt_at <= now()`.

**Deliverable:** Decision and intelligence views, serialisers, and URL routing. Health check views. `backend/platforms/services/webhook_service.py` (signing + SSRF guard). `backend/jobs/tasks.py` or `backend/platforms/tasks.py` for delivery and retry tasks.

**Acceptance criteria:**
- `POST /api/v1/moderation/decisions/` with `CONFIRMED_FRAUD` creates intelligence records with no seller PII.
- `GET /api/v1/intelligence/lookup/?phash=<hash>` returns matches within the specified Hamming threshold.
- Duplicate pHash entries in `fraud_intel_records` are not created if the hash already exists.
- `GET /api/v1/health/ready/` returns `503` when PostgreSQL is unreachable.
- Outbound webhook to `https://localhost` is rejected (private IP blocklist).
- Outbound webhook to an `http://` URL is rejected at platform registration.
- A webhook `WebhookDelivery` record is created for every completed job with a configured webhook URL.
- Each delivery attempt (success or failure) creates a `WebhookDeliveryAttempt` row.
- After **5** failed delivery attempts, `status='DEAD'`; the 6th attempt is never dispatched.

**Documentation reference:** `docs/api-specification.md` Sections 7.3–7.5; `docs/database-schema.md` Section 3.13.

**Dependencies:** Day 28 (moderation queue), Day 13 (intelligence service).

---

#### Day 30 — Gate 3 Review & AI Pipeline Integration Test
**Description:** End-to-end test of the complete backend pipeline. Submit a set of test listings covering all fraud types from the evaluation dataset. Verify that each produces a `RiskAssessment` with plausible scores. Verify the moderation workflow end-to-end: submit → flagged → moderator reviews → confirms fraud → intelligence record created → second platform sees match on intelligence lookup.

**Deliverable:** Passing integration test suite in `backend/tests/test_integration_phase3.py`. Gate 3 report documenting any gaps against the expected scores.

**Acceptance criteria:**
- All Gate 3 verification criteria from Section 2 pass.
- An exact duplicate image submitted by a second platform is flagged via intelligence lookup immediately after the first platform confirms fraud.
- No unhandled exceptions in any AI service on any test listing.
- All six `signal_scores` in `RiskAssessment` are populated with float values in [0.0, 1.0] (or `null` with `SIGNAL_UNAVAILABLE` evidence for unavailable signals).

**Dependencies:** Days 21–29.

---

## 6. Phase 4 — Frontend, WooCommerce Plugin & Demo Store (Weeks 7–8, Days 31–40)

---

#### Day 31 — React Frontend Project Scaffold
**Description:** Initialise the React 19 + Vite + TypeScript + Tailwind CSS 4 project in `frontend/`. Configure `vite.config.ts` to proxy `/api/` to the Django backend during development. Configure the Axios instance with the following token management behaviour:

1. **Access token stored in React application memory only** (React Context / `useRef`), never in `localStorage` or `sessionStorage`.
2. **Refresh token stored in `Secure; HttpOnly; SameSite=Strict` cookie** — set by the server on login, never accessible to JavaScript.
3. The Axios interceptor: attaches `Authorization: Bearer <access_token>` from memory on every request; on `401`, reads the CSRF cookie, calls `POST /api/v1/auth/token/refresh/` with the `X-CSRFToken` header (browser auto-sends the refresh cookie), stores the new access token in memory, then retries the original request once.
4. On successful login, the server sets the refresh cookie; the React app stores only the access token in memory.
5. On logout, calls `POST /api/v1/auth/logout/` which blacklists the refresh token and clears the cookie server-side, then clears the in-memory access token.

**Deliverable:** `frontend/` with Vite project, Tailwind CSS configured, `frontend/src/api/axiosInstance.ts` (Axios instance with correct interceptor), `frontend/src/context/AuthContext.tsx` (in-memory token state), React Router 6 with placeholder routes for `/login`, `/dashboard`, `/queue`, `/review/:assessmentId`.

**Acceptance criteria:**
- `npm run dev` starts without errors.
- `npm run build` produces a production build without TypeScript errors.
- The access token is **never written to `localStorage`, `sessionStorage`, or any cookie by the frontend**.
- The Axios interceptor correctly retries a `401` once after refreshing.
- After logout, in-memory access token is cleared and user is redirected to `/login`.
- Opening browser DevTools → Application → Local Storage shows no tokens.

**Documentation reference:** `docs/api-specification.md` Section 2.1.

**Dependencies:** Day 29 (all required API endpoints exist).

---

#### Day 32 — Login Page & JWT Auth State
**Description:** Implement the Login page component: **email**/password form (not username — `USERNAME_FIELD = 'email'`), calls `POST /api/v1/auth/token/`, stores the access token **in React Context memory only** (never `localStorage`), and redirects to `/dashboard`. The server sets the refresh token as an `HttpOnly` cookie — the frontend never touches it. `AuthContext.logout()` calls `POST /api/v1/auth/logout/` (which blacklists and clears the cookie), then clears in-memory state. Add a `PrivateRoute` wrapper. **On page reload**, `AuthContext.onMount` calls `POST /api/v1/auth/token/refresh/` before rendering any protected route — if the refresh cookie is valid, a new access token is obtained and the user stays logged in; if not, they are redirected to `/login`. Without this, users are logged out on every page reload despite holding a valid 7-day refresh cookie.

**Deliverable:** `frontend/src/pages/LoginPage.tsx`, `frontend/src/context/AuthContext.tsx`, `frontend/src/components/PrivateRoute.tsx`.

**Acceptance criteria:**
- Login form uses the `email` field, not `username`.
- Logging in with valid credentials redirects to `/dashboard`.
- Access token is stored in React Context only; `localStorage` is empty after login (verified with DevTools).
- An invalid password shows an inline error message.
- **Page reload while refresh cookie is valid** keeps the user logged in (access token is restored via refresh before protected routes render).
- Navigating to `/dashboard` while unauthenticated and no refresh cookie redirects to `/login`.
- Logging out clears the in-memory access token and the refresh cookie is cleared by the server.

**Dependencies:** Day 31 (frontend scaffold and Axios interceptor).

---

#### Day 33 — Moderation Queue Page
**Description:** Implement the moderation queue page: fetches `GET /api/v1/moderation/queue/`, renders a sortable, filterable table of flagged listings with risk score badges (colour-coded by tier), platform name, title, price, and assessment date. Implements cursor-based pagination with "Load more" functionality.

**Deliverable:** `frontend/src/pages/QueuePage.tsx`, `frontend/src/components/RiskBadge.tsx`, `frontend/src/hooks/useQueue.ts`.

**Acceptance criteria:**
- Queue loads and displays listings from the backend.
- Risk tier badges: HIGH = red, MEDIUM = amber, LOW = green.
- Filtering by `risk_tier` sends the correct query parameter.
- "Load more" appends the next page of results without replacing existing items.

**Dependencies:** Day 32 (auth in place), Day 28 (queue API working).

---

#### Day 34 — Assessment Review & Evidence Inspector
**Description:** Implement the review page accessed from the queue. Displays listing details, risk score gauge, signal score breakdown, and an evidence panel. For `VECTOR_SIMILARITY` evidence items, renders side-by-side images (source and matched duplicate) using pre-signed URLs. Renders PRICE_ANOMALY evidence with a comparison bar chart. Provides "Confirm Fraud", "Dismiss", and "Escalate" action buttons.

**Deliverable:** `frontend/src/pages/ReviewPage.tsx`, `frontend/src/components/EvidencePanel.tsx`, `frontend/src/components/ImageComparison.tsx`, `frontend/src/components/SignalScoreBar.tsx`.

**Acceptance criteria:**
- Navigating to `/review/:assessmentId` loads the full assessment and evidence.
- Side-by-side image comparison renders for VECTOR_SIMILARITY evidence items.
- Clicking "Confirm Fraud" opens a confirmation modal with a notes text area.
- Submitting the modal calls `POST /api/v1/moderation/decisions/` and redirects back to the queue.

**Dependencies:** Day 33 (queue page), Day 29 (decisions API).

---

#### Day 35 — Dashboard Summary & Platform Stats
**Description:** Implement the dashboard landing page showing aggregate statistics: total flagged listings today, HIGH risk count, confirmed fraud count this week, and a simple risk score histogram. Data fetched from the moderation queue endpoint with appropriate filters.

**Deliverable:** `frontend/src/pages/DashboardPage.tsx`, `frontend/src/components/StatCard.tsx`, `frontend/src/components/RiskHistogram.tsx`.

**Acceptance criteria:**
- Dashboard renders correctly with zero data (empty state).
- Statistics update when listings are submitted and assessed.
- No runtime errors when the queue is empty.

**Dependencies:** Day 33 (queue page and API hooks).

---

#### Day 36 — WooCommerce Plugin Skeleton & Settings
**Description:** Create the WooCommerce PHP plugin in `plugin/woocommerce/`. Implement `Image Similarity-woocommerce.php` plugin header, activation/deactivation hooks, and an admin settings page (registered under WooCommerce → Settings → Image Similarity) with fields for API Base URL and Platform API Key. Store settings in `wp_options` via `update_option()`.

**Deliverable:** `plugin/woocommerce/Image Similarity-woocommerce.php`, `plugin/woocommerce/admin/settings-page.php`.

**Acceptance criteria:**
- Plugin activates in a WordPress environment without PHP errors.
- Settings page is visible under WooCommerce → Settings.
- API URL and key are saved and re-displayed correctly on page reload.
- API key is stored in `wp_options` with a prefixed key (e.g. `Image Similarity_api_key`), not in a public-facing location.

**Dependencies:** Day 9 (listing submission API endpoint stable and documented).

---

#### Day 37 — WooCommerce Product Event Hooks
**Description:** Hook into `woocommerce_new_product` and `woocommerce_update_product` action hooks. Serialise the product title, description, price, category, and primary images into a multipart POST request to `POST /api/v1/listings/`. Use WordPress's `wp_remote_post()` for the HTTP call. Store the returned `job_id` and `listing_id` as post meta (`_Image Similarity_job_id`, `_Image Similarity_listing_id`).

**Deliverable:** Event hook handlers in `Image Similarity-woocommerce.php`.

**Acceptance criteria:**
- Saving a new product in the WooCommerce admin dispatches the API request.
- The returned `job_id` is stored in post meta and readable via `get_post_meta()`.
- API call failures are logged to the WordPress error log and do not crash the product save operation.
- Images are serialised correctly from WooCommerce product gallery.

**Dependencies:** Day 36 (plugin skeleton), Day 9 (listing submission API).

---

#### Day 38 — WooCommerce Admin Fraud Badges
**Description:** Add a custom column to the WooCommerce Products list table showing the Image Similarity risk tier badge (using the stored post meta). Add a meta box to the product edit screen showing the risk score, risk tier, and a link to the full assessment (deep link to the moderator dashboard).

**Deliverable:** WooCommerce admin hooks for custom column and meta box in `Image Similarity-woocommerce.php`.

**Acceptance criteria:**
- Products table shows a "HIGH", "MEDIUM", or "LOW" badge for assessed products.
- Products with no assessment show "Pending" or no badge.
- Meta box on the product edit screen displays risk score and risk tier.
- Badge colour matches the risk tier (red/amber/green).

**Dependencies:** Day 37 (job_id stored in post meta), Days 28–29 (assessment API working).

---

#### Day 39 — Demo Marketplace Setup
**Description:** Set up the `demo-store/` as a minimal React application representing an independent e-commerce platform. It has a product listing form (title, description, price, category, image upload) that submits to the Image Similarity API using its own registered platform API key. It displays the job status and assessment result after polling the job endpoint.

**Deliverable:** `demo-store/` React application with product submission form and assessment result display.

**Acceptance criteria:**
- Demo store can register as a separate platform (distinct `platform_id` from other test platforms).
- Submitting a product through the demo store form results in a `202 Accepted` and shows the `job_id`.
- Polling the job endpoint and displaying the final risk tier when `status=COMPLETED`.
- Demo store operates completely independently from the WooCommerce plugin (different API key).

**Dependencies:** Day 31 (React scaffold), Day 9 (listing submission API).

---

#### Day 40 — Gate 4 Review & End-to-End Demonstration
**Description:** Full end-to-end demonstration: (1) submit a legitimate listing via demo store → receives LOW risk → displayed as approved; (2) submit a stolen image via WooCommerce → worker processes → flagged HIGH; (3) moderator reviews in dashboard → confirms fraud → intelligence record created; (4) demo store submits the same image → flagged immediately via intelligence lookup.

**Deliverable:** A step-by-step demonstration script. All Gate 4 criteria passing. Bug fixes for any issues found.

**Acceptance criteria:**
- All Gate 4 verification criteria from Section 2 pass.
- Cross-platform intelligence sharing demonstrated end-to-end.
- React dashboard functions correctly in a production build served by NGINX.
- No hardcoded API keys, secrets, or database passwords anywhere in the codebase.

**Dependencies:** Days 31–39.

---

## 7. Phase 5 — Evaluation, Testing & Finalisation (Weeks 9–10, Days 41–50)

---

#### Day 41 — Benchmark Runner Implementation
**Description:** Implement `evaluation/benchmarks/benchmark_runner.py`. Script submits all 1,000 labelled listings from the evaluation dataset through `POST /api/v1/listings/`, polls for completion, retrieves each `RiskAssessment`, and writes results to `evaluation/benchmarks/results.jsonl`. Implements retry logic and progress logging.

**Deliverable:** `evaluation/benchmarks/benchmark_runner.py`. Results file `results.jsonl` after first run.

**Acceptance criteria:**
- Script submits all 1,000 listings without crashing.
- Handles API rate limits with backoff.
- Records `assessment_id`, `risk_score`, `risk_tier`, `signal_scores`, and ground-truth label for each listing.
- Logs completion percentage and estimated time remaining.

**Dependencies:** Day 30 (full backend pipeline operational).

---

#### Day 42 — Threshold Calibration on Training Split
**Description:** Using the calibration split (700 listings), run the threshold sweep scripts for pHash τ, FAISS cosine θ, CLIP τ_text, and overall risk score τ_risk. Plot precision-recall curves for each. Select operational thresholds that achieve the target precision at maximum recall. Write the selected thresholds to `evaluation/benchmarks/thresholds.json`.

**Deliverable:** `evaluation/benchmarks/calibration.py`. `evaluation/benchmarks/thresholds.json`. Precision-recall curve plots in `evaluation/benchmarks/plots/`.

**Acceptance criteria:**
- Each threshold selection is justified by a precision-recall curve.
- `thresholds.json` is committed to the repository.
- Selected thresholds are not reused or adjusted after examining the test split.

**Dependencies:** Day 41 (benchmark results for calibration split available).

---

#### Day 43 — Final Metric Evaluation on Held-Out Test Set
**Description:** Implement `evaluation/benchmarks/evaluate.py`. Using the locked thresholds from `thresholds.json`, classify the 300-listing held-out test set. Compute confusion matrix, Precision, Recall, F1, FPR, FNR, and ROC-AUC using scikit-learn. Generate ROC curve and PR curve plots. Output a formatted metrics table in `evaluation/benchmarks/final_metrics.md`.

**Deliverable:** `evaluation/benchmarks/evaluate.py`. `evaluation/benchmarks/final_metrics.md`. ROC and PR curve plots.

**Acceptance criteria:**
- `final_metrics.md` contains a completed metrics table comparing achieved results against targets.
- ROC-AUC value is computed and recorded.
- If any target is not met, the gap is explicitly noted in the metrics file (not omitted).
- Script is reproducible: re-running with the same `results.jsonl` and `thresholds.json` produces identical results.

**Dependencies:** Day 42 (thresholds locked), Day 41 (held-out test results available).

---

#### Day 44 — Transformation Robustness Breakdown
**Description:** Run the perturbation test matrix: for each transformation category and intensity level, record detection rate from pHash, FAISS, and combined. Populate the transformation robustness table in `docs/evaluation-metrics.md` with actual experimental results.

**Deliverable:** `evaluation/benchmarks/robustness_analysis.py`. Completed robustness table in `evaluation/benchmarks/robustness_results.md`. Updated `docs/evaluation-metrics.md` with actual results.

**Acceptance criteria:**
- Each cell in the perturbation matrix is filled with an experimental result (not "TBD").
- Results show the threshold at which pHash recall drops below 80% for each transformation.
- Completed table is committed to the repository.

**Dependencies:** Day 41 (benchmark runner can be reused), Days 18–19 (perturbation dataset).

---

#### Day 45 — API Load Testing
**Description:** Write a Locust test file (`evaluation/benchmarks/locust_load_test.py`) simulating 20 concurrent platform clients each submitting a listing every 10 seconds. Measure API submission P50 and P95 latency, error rate, and queue depth under load. Document results.

**Deliverable:** `evaluation/benchmarks/locust_load_test.py`. Load test results CSV.

**Acceptance criteria:**
- P50 API submission latency < 500 ms under 20 concurrent users.
- P95 API submission latency < 1,200 ms.
- Zero HTTP 500 responses during the 5-minute load test.
- Results documented in `evaluation/benchmarks/load_test_results.md`.

**Dependencies:** Day 40 (complete system operational).

---

#### Day 46 — Cross-Platform Fraud Migration Test
**Description:** Write a scripted integration test demonstrating the cross-platform fraud migration scenario: (1) Platform A submits a fraudulent listing; (2) moderator confirms fraud and adds to intelligence; (3) Platform B submits the same image; (4) system returns a `SHARED_INTELLIGENCE` evidence item with `confidence=1.0` immediately from the intelligence lookup. This test validates the core cross-platform research contribution.

**Deliverable:** `evaluation/benchmarks/test_cross_platform.py`. Test output demonstrating the scenario.

**Acceptance criteria:**
- Platform B's listing is returned with a `SHARED_INTELLIGENCE` evidence item referencing the fraud record from Platform A.
- No PII from Platform A appears in Platform B's response.
- The scenario completes in under 2 minutes total (excluding AI processing time).

**Dependencies:** Day 43 (full pipeline and moderation workflow tested).

---

#### Day 47 — Bug Fixes & Edge Case Handling
**Description:** Address edge cases found during evaluation: corrupt image files in the benchmark dataset, listings with very short descriptions (< 10 characters) that may cause CLIP to produce noisy results, prices of zero or negative values in the synthetic dataset, and any performance issues found during load testing.

**Deliverable:** Bug fix commits with accompanying regression tests. Updated documentation if any behaviour differs from the specification.

**Acceptance criteria:**
- All benchmark scripts run to completion without unhandled exceptions.
- Edge cases produce graceful error responses (400 or logged failures), not worker crashes.
- Any specification changes are reflected in the relevant `docs/` file.

**Dependencies:** Days 41–46.

---

#### Day 48 — Security Audit & Hardening
**Description:** Review the complete implementation against the security design in `docs/architecture.md` Sections 11 and 14.6. Verify the following checklist items and document pass/fail for each:

Security checklist:
- No secrets in source code (grep for hardcoded API keys, passwords, secrets)
- Rate limiting enforced on all endpoints
- Platform isolation: a platform API key cannot retrieve another platform's data
- Moderator scope: JWT cannot access admin-only endpoints
- Image upload validation: MIME via magic bytes, size limit, dimension limit enforced
- No PII in intelligence records (direct DB query verification)
- `ims_live_` raw API key not stored in `platform_credentials.hashed_key` column
- `encrypted_webhook_secret` stores ciphertext, not plaintext (direct DB query)
- Refresh token stored in HttpOnly cookie, not in DB (verify SimpleJWT blacklist config)
- Webhook SSRF protection: private IP webhook URLs are rejected
- Outbound webhooks are signed with `webhook_signing_secret`, not the inbound API key
- FAISS index writes are single-writer only (verify `index_write` queue concurrency=1)

Model management checklist:
- `model_checksums.json` exists and contains SHA-256 for all weight files
- Worker startup script verifies model weight checksums before accepting tasks
- `ModelVersion.is_active` has exactly one `true` row

**Deliverable:** `docs/security-checklist.md` with pass/fail status for each item. All failing items fixed before Day 49.

**Acceptance criteria:**
- All checklist items pass.
- No high-severity issues remain open.

**Documentation reference:** `docs/architecture.md` Sections 11, 14.6, 14.7.

---

#### Day 49 — Final Documentation Compilation
**Description:** Review all six `docs/` files and `README.md` for consistency with the implemented system. Update any section that describes planned behaviour differently from what was actually built. Compile the academic project report incorporating: system overview, architecture description, evaluation methodology, benchmark results, discussion of results against targets, and conclusions.

**Deliverable:** All seven documentation files reviewed and updated. Academic project report draft completed.

**Acceptance criteria:**
- Every claim in the documentation that relates to performance is backed by a result from `evaluation/benchmarks/final_metrics.md`.
- No "TBD" entries remain in any documentation except planned future work sections.
- Repository structure in `README.md` matches the actual directory tree.

**Dependencies:** Days 43–48 (evaluation complete).

---

#### Day 50 — Final Demonstration Rehearsal & Project Sign-Off
**Description:** Full dry run of the live demonstration sequence: (1) `docker compose up` from clean state; (2) system health checks pass; (3) WooCommerce plugin submits a fraudulent listing; (4) Celery worker processes it; (5) moderator reviews and confirms fraud in React dashboard; (6) demo store submits the same image and receives an instant high-risk response via shared intelligence; (7) evaluation metrics table presented. Record or screenshot the demonstration.

**Deliverable:** Final demonstration recording or screenshot evidence. Signed-off repository with all documentation complete. Git tag `v1.0.0` applied.

**Acceptance criteria:**
- All five milestone gates passed. (Note: "five" refers to the milestone gates, not the signal count — the system has six signals.)
- Complete demonstration executes without errors.
- All documentation is committed and consistent.
- No unresolved TODOs in source files related to core functionality.
- Git repository is clean with a tagged release commit.

**Dependencies:** All previous days.
