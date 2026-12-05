# Image Similarity
### AI-Powered Image Similarity and Cross-Platform Fraud Detection System for E-Commerce Security

[![Python](https://img.shields.io/badge/Python-3.12+-blue.svg)](https://www.python.org/)
[![Django](https://img.shields.io/badge/Django-6.x-green.svg)](https://docs.djangoproject.com/)
[![React](https://img.shields.io/badge/React-19-cyan.svg)](https://react.dev/)
[![PyTorch](https://img.shields.io/badge/PyTorch-2.2+-red.svg)](https://pytorch.org/)
[![FAISS](https://img.shields.io/badge/FAISS-1.7+-orange.svg)](https://faiss.ai/)
[![PostgreSQL](https://img.shields.io/badge/PostgreSQL-16+-blue.svg)](https://www.postgresql.org/)
[![Celery](https://img.shields.io/badge/Celery-5.3+-brightgreen.svg)](https://docs.celeryq.dev/)
[![License](https://img.shields.io/badge/License-Academic-lightgrey.svg)]()

**Author:** Emmanuel Kibet (P01/0339/2023)  
**Institution:** Mama Ngina University College | Department of Computer Science (SPAS / CIT)  
**Classification:** Bachelor of Science in Computer Science — Final Year Project  
**Target Duration:** 10 Weeks / 50 Working Days  

> **Status:** Architecture and documentation phase complete. Implementation not yet started.

---

## 1. Project Overview

Online marketplaces face persistent visual listing fraud: sellers steal product photography from legitimate vendors, create near-duplicate images by cropping, compressing, or watermarking originals to defeat simple hash checks, pair misleading descriptions with unrelated images, and migrate banned listings across platforms to evade per-platform enforcement.

**Image Similarity** is a multi-layered fraud detection and cross-platform intelligence service that evaluates product listings through an **explainable multi-signal AI pipeline**. Rather than making automated bans, it produces a composite risk score, a risk tier, and structured diagnostic evidence that empower human moderators to make informed decisions.

The system is designed as a shared service: multiple independent e-commerce platforms (WooCommerce stores, demonstration marketplaces) each register as participants. When a moderator on one platform confirms a fraudulent image, that image's fingerprint is added to a shared intelligence repository so that all participating platforms can detect the same image on future submissions — without exposing any customer or seller PII.

---

## 2. Project Objectives

1. Build an AI pipeline that detects visually similar and near-duplicate product images across participating platforms using perceptual hashing (pHash / dHash), deep feature embeddings (ResNet-50, CLIP), and approximate nearest-neighbour vector search (FAISS).
2. Detect image-text semantic mismatches using CLIP cross-modal embeddings to flag listings where the product title and description do not match the uploaded image.
3. Identify anomalous seller behaviour through listing velocity analysis, price Z-score outlier detection, and cross-account image reuse detection.
4. Aggregate all five signals into an explainable, weighted composite risk score with human-readable evidence records.
5. Provide a cross-platform shared fraud intelligence repository that stores confirmed fraud image fingerprints (no PII) and enables instant detection of migrated fraudulent listings.
6. Expose the entire system as a versioned REST API consumed by a WooCommerce plugin, a demonstration marketplace, and a React moderator dashboard.
7. Evaluate system performance against defined academic benchmarks (Precision ≥ 99%, Recall ≥ 88%, ROC-AUC ≥ 0.90) using a systematic image perturbation methodology.

---

## 3. Technology Stack

### Backend
| Technology | Version | Role |
|---|---|---|
| Python | 3.12+ | Primary backend language |
| Django | 6.x | Web framework, ORM, migrations |
| Django REST Framework | 3.15+ | REST API layer |
| Django SimpleJWT | 5.3+ | JWT authentication for dashboard users |
| Celery | 5.3+ | Asynchronous background task queue |
| Redis | 7.x | Celery broker and result backend |
| PostgreSQL | 16+ | Primary relational database |
| Gunicorn | 21+ | WSGI server |

### AI and Computer Vision
| Technology | Version | Role |
|---|---|---|
| PyTorch | 2.2+ | ResNet-50 and CLIP model execution |
| FAISS | 1.7+ | Exact vector similarity search (IndexFlatIP) |
| ImageHash | 4.3+ | pHash and dHash fingerprinting |
| OpenCV | 4.9+ | Image preprocessing and ELA |
| Pillow | 10.x+ | Image I/O and EXIF parsing |
| NumPy | 1.26+ | Vector operations and normalisation |
| scikit-learn | 1.4+ | Evaluation metrics (ROC-AUC, confusion matrix) |

### Frontend
| Technology | Version | Role |
|---|---|---|
| React | 19 | Moderator dashboard SPA |
| TypeScript | 5.x | Type-safe frontend code |
| Vite | 5.x | Frontend build tool and dev server |
| Tailwind CSS | 4.x | Utility-first responsive styling |
| Axios | 1.x | HTTP client with JWT interceptor |
| React Router | 6.x | SPA navigation |

### Infrastructure
| Technology | Version | Role |
|---|---|---|
| Docker | 24+ | Containerisation |
| Docker Compose | 2.x | Multi-container orchestration |
| NGINX | 1.25+ | Reverse proxy, TLS termination, static files |
| MinIO | Latest stable | S3-compatible local object storage (development) |
| Git + GitHub | — | Version control |

### Client Integration
| Technology | Version | Role |
|---|---|---|
| PHP | 8.1+ | WooCommerce plugin |
| WooCommerce | 8.x+ | E-commerce platform hooks |

> **Dependency compatibility note:** Before pinning versions, verify that `django-storages`, `django-redis`, and `celery[redis]` have published releases compatible with Django 6.x. If a dependency has not yet published a Django 6 release, Django 5.2 LTS is an acceptable documented fallback.

---

## 4. Architecture Overview

The system is a **modular monolithic Django application with asynchronous AI background processing**.

```
┌─────────────────────────────────────────────────────────────────┐
│  Client Integration Layer                                       │
│  WooCommerce Plugin (PHP) · Demo Marketplace · Moderator SPA   │
└───────────────────────┬─────────────────────────────────────────┘
                        │ HTTPS
┌───────────────────────▼─────────────────────────────────────────┐
│  API & Authentication Layer                                     │
│  NGINX → Gunicorn → Django REST Framework                       │
│  JWT (dashboard users) · Platform API-Key (marketplaces)       │
└───────────────────────┬─────────────────────────────────────────┘
                        │ Celery .delay()
┌───────────────────────▼─────────────────────────────────────────┐
│  Background AI Processing (Celery Workers via Redis)            │
│  pHash · dHash · ResNet-50 Embeddings · CLIP · FAISS Search     │
│  ELA Forensics · Image-Text Consistency · Seller Behaviour      │
│  Risk Aggregation (5-signal weighted score) · Evidence Builder  │
└───────────────────────┬─────────────────────────────────────────┘
                        │
┌───────────────────────▼─────────────────────────────────────────┐
│  Data Layer                                                     │
│  PostgreSQL 16 (source of truth) · FAISS Index (derived)       │
│  MinIO / S3 (image object storage)                             │
└─────────────────────────────────────────────────────────────────┘
```

**Key architectural decisions:**
- **Async by default.** API calls return `202 Accepted` immediately. All AI processing happens in Celery workers. Clients poll `GET /api/v1/jobs/{id}/` or await a webhook callback.
- **Platform isolation.** Every platform has its own API credentials. All data queries are scoped by `platform_id`. Moderators cannot access data outside their assigned platforms.
- **FAISS is derived, not authoritative.** The vector index is rebuilt from PostgreSQL if lost. `ListingImage.embedding_faiss_id` maps FAISS integer IDs back to image UUIDs.
- **No PII in shared intelligence.** The `fraud_intel_records` table stores only image hashes, fraud category, source platform UUID, and timestamp. Seller identity is never shared.
- **Human-in-the-loop.** The system never automatically bans or removes listings. All HIGH and MEDIUM risk listings go to a human moderator queue.

For the full architecture specification, see [docs/architecture.md](docs/architecture.md).

---

## 5. Repository Structure

```
Image-Similarity/
│
├── README.md                          # Project overview and documentation index
├── .gitignore                         # Excludes .env, media, model weights, node_modules
├── docker-compose.yml                 # Multi-container orchestration
├── .env.example                       # Required environment variable names (no values)
│
├── docs/                              # Technical specifications (all implementation-ready)
│   ├── architecture.md                # Modular monolith design, component diagrams, security
│   ├── database-schema.md             # ERD, 12 tables, indexes, constraints, data dictionary
│   ├── api-specification.md           # REST API v1 — all endpoints, auth, payloads, errors
│   ├── dataflow-diagrams.md           # Level 0 / Level 1 DFDs and 9 process diagrams
│   ├── evaluation-metrics.md          # Benchmarks, methodology, perturbation matrix
│   └── project-plan.md                # 50-day roadmap with deliverables and acceptance criteria
│
├── backend/                           # Django REST API + Celery worker
│   ├── config/                        # Django project settings, URL root, Celery config
│   │   ├── settings/                  # base.py · development.py · production.py
│   │   ├── celery.py
│   │   └── urls.py
│   ├── accounts/                      # CustomUser model, JWT auth views
│   ├── platforms/                     # Platform model, PlatformCredential, API-key auth
│   ├── marketplace/                   # Seller, Listing, ListingImage, submission API
│   ├── jobs/                          # AnalysisJob, ModelVersion, job status API
│   ├── fraud_engine/                  # Celery tasks + all AI service modules
│   │   ├── tasks.py                   # run_analysis_task
│   │   └── services/
│   │       ├── preprocessing.py
│   │       ├── phash_service.py
│   │       ├── embedding_service.py
│   │       ├── vector_store.py
│   │       ├── forensics_service.py
│   │       ├── consistency_service.py
│   │       ├── behavior_service.py
│   │       ├── risk_aggregator.py
│   │       └── evidence_builder.py
│   ├── moderation/                    # RiskAssessment, Evidence, ModerationDecision, queue API
│   ├── intelligence/                  # FraudIntelligenceRecord, lookup API
│   ├── tests/                         # Unit and integration test suites
│   ├── manage.py
│   └── requirements/                  # base.txt · ai.txt · dev.txt · prod.txt
│
├── frontend/                          # React 19 + TypeScript moderator dashboard
│   ├── src/
│   │   ├── pages/                     # LoginPage · DashboardPage · QueuePage · ReviewPage
│   │   ├── components/                # RiskBadge · EvidencePanel · ImageComparison · StatCard
│   │   ├── context/                   # AuthContext
│   │   ├── hooks/                     # useQueue · useAssessment
│   │   └── api/                       # Axios instance and typed API helpers
│   ├── vite.config.ts
│   ├── tailwind.config.ts
│   └── tsconfig.json
│
├── plugin/
│   └── woocommerce/                   # WordPress / WooCommerce PHP plugin
│       ├── nexora-woocommerce.php     # Plugin entry point, hooks, settings
│       └── admin/
│           └── settings-page.php
│
├── demo-store/                        # Standalone demo marketplace (React)
│
├── nginx/
│   └── nginx.conf                     # Reverse proxy configuration
│
└── evaluation/
    ├── datasets/
    │   ├── raw/                       # Base product images (not committed)
    │   └── labels.json                # Ground-truth labels for 1,000 listings
    └── benchmarks/
        ├── perturbation_generator.py  # Image transformation pipeline
        ├── synthetic_data_generator.py
        ├── benchmark_runner.py
        ├── calibration.py
        ├── evaluate.py
        ├── robustness_analysis.py
        ├── locust_load_test.py
        └── thresholds.json            # Locked calibration thresholds (committed)
```

---

## 6. Documentation Index

| Document | Contents |
|---|---|
| [docs/architecture.md](docs/architecture.md) | Modular monolith design, all 13 component descriptions, 5 Mermaid diagrams, security design, technology rationale |
| [docs/database-schema.md](docs/database-schema.md) | ERD, 12 table definitions with types/constraints/indexes, FAISS ID mapping, migration notes |
| [docs/api-specification.md](docs/api-specification.md) | All REST endpoints, dual auth mechanisms, request/response payloads, rate limits, permission matrix |
| [docs/dataflow-diagrams.md](docs/dataflow-diagrams.md) | Context diagram, Level 1 DFD, 9 detailed process diagrams, data store catalogue |
| [docs/evaluation-metrics.md](docs/evaluation-metrics.md) | Target metrics, math formulations, perturbation test matrix, evaluation methodology per component |
| [docs/project-plan.md](docs/project-plan.md) | 50-day roadmap, 5 milestone gates, daily tasks with deliverables and acceptance criteria |

---

## 7. Local Development Prerequisites

The following must be installed on the development machine before attempting setup:

| Prerequisite | Minimum Version | Notes |
|---|---|---|
| Docker Desktop | 24.x | Includes Docker Compose v2 |
| Git | 2.x | For repository management |
| Python | 3.12+ | For running management commands outside Docker (optional) |
| Node.js | 20 LTS+ | For frontend development outside Docker (optional) |
| PHP | 8.1+ | For WooCommerce plugin development |

All backend Python dependencies, PostgreSQL, Redis, and MinIO run inside Docker containers. Local Python installation is not required to run the system.

---

## 8. High-Level Startup Instructions

> **Note:** These instructions describe the intended startup procedure. The implementation has not yet begun; these steps will work once the codebase is built according to the project plan.

### Step 1 — Clone the repository
```bash
git clone https://github.com/<org>/image-similarity.git
cd image-similarity
```

### Step 2 — Configure environment variables
```bash
cp .env.example .env
# Edit .env and fill in all required values:
# SECRET_KEY, DATABASE_URL, REDIS_URL,
# MINIO_ENDPOINT, MINIO_ACCESS_KEY, MINIO_SECRET_KEY, ALLOWED_HOSTS
```

### Step 3 — Start all containers
```bash
docker compose up --build
```

This starts: `postgres`, `redis`, `minio`, `django` (with Gunicorn), `celery-worker`, `celery-beat`, and `nginx`.

### Step 4 — Apply database migrations
```bash
docker compose exec django python manage.py migrate
```

### Step 5 — Create a superuser (admin)
```bash
docker compose exec django python manage.py createsuperuser
```

### Step 6 — Activate the initial model version
```bash
docker compose exec django python manage.py activate_model_version v1.0.0-resnet50-clip-vit-b32
```

### Step 7 — Access the system
| Interface | URL |
|---|---|
| Django REST API | http://localhost/api/v1/ |
| React Moderator Dashboard | http://localhost/ |
| MinIO Object Storage Console | http://localhost:9001/ |
| Django Admin | http://localhost/admin/ |

### Step 8 — Frontend development (optional, outside Docker)
```bash
cd frontend
npm install
npm run dev
# Dev server starts at http://localhost:5173 and proxies /api/ to the backend
```

---

## 9. Development Milestones

| Gate | End of | Description |
|---|---|---|
| **Gate 1** | Week 2 | Running Django project, all migrations applied, JWT + API-key auth working, Celery workers connecting to Redis |
| **Gate 2** | Week 4 | Image upload pipeline end-to-end; pHash + dHash computed by worker; FAISS index populated and queryable |
| **Gate 3** | Week 6 | All five AI signal modules producing scores; risk aggregation writing complete `RiskAssessment` and `Evidence` to PostgreSQL |
| **Gate 4** | Week 8 | React dashboard loading moderation queue; WooCommerce plugin triggering submissions; demo store operating as independent platform |
| **Gate 5** | Week 10 | Evaluation dataset assembled and evaluated; benchmark metrics on held-out test set; all documentation finalised |

---

## 10. AI Detection Pipeline Summary

| Signal | Technology | Weight |
|---|---|---|
| **Visual Similarity** | pHash (Hamming ≤ τ) + ResNet-50 FAISS cosine similarity | 0.35 |
| **Shared Fraud Intelligence** | pHash lookup in `fraud_intel_records` repository | 0.25 |
| **Seller Behaviour** | Listing velocity + price Z-score + cross-account image reuse | 0.15 |
| **Image-Text Consistency** | CLIP cross-modal cosine similarity (image vs. title + description) | 0.15 |
| **Image Forensics** | EXIF software tag analysis + Error Level Analysis (ELA) | 0.10 |

Risk tiers: **LOW** (< 35) · **MEDIUM** (35–69) · **HIGH** (≥ 70)  
All risk scores are weighted indicators, not fraud probabilities. Human moderator review is required before any action is taken on a listing.

---

## 11. Security & Privacy

- API keys are generated from 256 bits of entropy and stored only as HMAC-SHA256 digests. The raw key is returned once and never stored.
- JWT access tokens expire after 15 minutes; refresh tokens expire after 7 days.
- All image uploads are validated by magic bytes (not file extension), capped at 10 MB, and stored with UUID-keyed object paths in MinIO.
- The shared fraud intelligence repository contains no seller name, email, IP address, or buyer data.
- The system is designed in consideration of the **Kenya Data Protection Act 2019**: seller contact information is stored only within the originating platform's data scope and is never shared across platforms.
- All secrets are injected via environment variables. No secrets appear in source code, Docker images, or committed configuration files.

For the complete security design, see Section 11 of [docs/architecture.md](docs/architecture.md).

---

## 12. Academic Evaluation Targets

| Metric | Target |
|---|---|
| Exact Duplicate Precision | ≥ 99.0% |
| Near-Duplicate Recall (Transformed) | ≥ 88.0% |
| Image-Text Consistency F1 | ≥ 82.0% |
| Overall ROC-AUC | ≥ 0.90 |
| False Positive Rate | ≤ 5.0% |
| False Negative Rate | ≤ 10.0% |
| API Submission Latency P50 | < 500 ms |
| Background AI Processing Latency | < 60 s per listing |

> These are design targets. No benchmarks have been run. All reported results will come from the held-out evaluation dataset using the protocol defined in [docs/evaluation-metrics.md](docs/evaluation-metrics.md).

---

*For technical specifications, architecture diagrams, database design, API contracts, and the implementation roadmap, refer to the documents listed in Section 6.*
