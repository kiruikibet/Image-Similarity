# Requirements Traceability Matrix

**Project:** Image Similarity — AI-Powered Image Similarity and Cross-Platform Fraud Detection System for E-Commerce Security  
**Author:** Emmanuel Kibet (P01/0339/2023)  
**Institution:** Mama Ngina University College | Department of Computer Science  
**Document Version:** 2.2  

---

## 1. Purpose

This document maps every major requirement to its implementing architecture component, database entities, API endpoints, project milestone, and verification method. No requirement is complete unless it has both an implementation task with acceptance criteria and a verification method.

**Six core capabilities:** Requirements are organised around the six capabilities defined in `docs/capabilities.md`. CAP 1 (Image-to-Description Verification) is the primary capability and is listed first. See `docs/integration-guide.md` for the third-party integration requirements.

Requirements are categorised as:
- **FR** — Functional Requirement
- **NFR** — Non-Functional Requirement (performance, scalability)
- **SEC** — Security Requirement
- **AI** — AI and Machine Learning Requirement
- **AE** — Academic Evaluation Requirement
- **OP** — Operational Requirement

---

## 2. Functional Requirements

### FR-01: Platform Registration

| Field | Detail |
|---|---|
| **Requirement** | Authorised administrators must be able to register a participating e-commerce platform and receive API credentials. |
| **Architecture Component** | `platforms` Django app; `PlatformAPIKeyAuthentication`; `key_service.py` |
| **Database Entities** | `platforms`, `platform_credentials` |
| **API Endpoints** | `POST /api/v1/platforms/`, `GET /api/v1/platforms/`, `GET /api/v1/platforms/{id}/` |
| **Implementation Milestone** | Day 5 |
| **Verification Method** | API test: POST creates platform; raw key returned once; subsequent GET does not return raw key |
| **Expected Evidence** | Passing API test in `backend/tests/api/test_platforms.py` |

---

### FR-02: Platform API-Key Authentication

| Field | Detail |
|---|---|
| **Requirement** | Each platform authenticates API requests using a securely generated API key. Keys are stored only as HMAC-SHA256 digests. |
| **Architecture Component** | `PlatformAPIKeyAuthentication` DRF auth class; `key_service.py` |
| **Database Entities** | `platform_credentials` (`hashed_key`) |
| **API Endpoints** | All platform-authenticated endpoints |
| **Implementation Milestone** | Day 5 |
| **Verification Method** | Security test: valid key accepted; tampered key rejected; revoked key rejected; timing attack not possible (constant-time compare) |
| **Expected Evidence** | Passing tests in `backend/tests/security/test_platform_auth.py` |

---

### FR-03: Platform Credential Management

| Field | Detail |
|---|---|
| **Requirement** | Platforms can have multiple active credentials for zero-downtime rotation. Individual credentials can be revoked. |
| **Architecture Component** | `platforms` app; credential lifecycle |
| **Database Entities** | `platform_credentials` (`is_revoked`, `revoked_at`) |
| **API Endpoints** | `POST /api/v1/platforms/{id}/credentials/`, `GET /api/v1/platforms/{id}/credentials/`, `POST /api/v1/platforms/{id}/credentials/{id}/revoke/` |
| **Implementation Milestone** | Day 5 |
| **Verification Method** | API test: two credentials coexist; revoke one; second still works |
| **Expected Evidence** | Passing API tests |

---

### FR-04: Listing Submission

| Field | Detail |
|---|---|
| **Requirement** | Platforms submit product listings with 1–10 images. The system validates inputs, stores images in object storage, and returns a job ID immediately without blocking on AI processing. |
| **Architecture Component** | `marketplace` app; `ImageStorageService`; `ListingSubmitView` |
| **Database Entities** | `sellers`, `listings`, `listing_images`, `analysis_jobs` |
| **API Endpoints** | `POST /api/v1/listings/` |
| **Implementation Milestone** | Day 9 |
| **Verification Method** | Integration test: submit listing; verify 202 response; verify DB records; verify images in MinIO |
| **Expected Evidence** | Passing integration test in `backend/tests/integration/test_submission.py` |

---

### FR-05: Asynchronous Analysis Job

| Field | Detail |
|---|---|
| **Requirement** | AI analysis runs asynchronously in Celery workers. The HTTP response returns immediately. The client polls job status or receives a webhook callback. |
| **Architecture Component** | `fraud_engine` Celery tasks; Redis broker; `jobs` app |
| **Database Entities** | `analysis_jobs` (status lifecycle) |
| **API Endpoints** | `GET /api/v1/jobs/{job_id}/` |
| **Implementation Milestone** | Day 9 (skeleton), Day 27 (full pipeline) |
| **Verification Method** | Integration test: submit listing; poll job endpoint; verify transitions QUEUED → PROCESSING → COMPLETED |
| **Expected Evidence** | Passing integration test with timing assertions |

---

### FR-06: Image Fingerprinting

| Field | Detail |
|---|---|
| **Requirement** | Each uploaded image is fingerprinted with 64-bit pHash and dHash within the Celery worker after submission. Fingerprints are stored in `listing_images`. |
| **Architecture Component** | `fraud_engine/services/phash_service.py` |
| **Database Entities** | `listing_images` (`phash`, `dhash`, `processed_at`) |
| **API Endpoints** | Async (no direct endpoint; result visible via assessment) |
| **Implementation Milestone** | Day 12 (service), Day 17 (integrated into task) |
| **Verification Method** | Unit test: known image produces expected hash; integration test: `phash` column populated after job completes |
| **Expected Evidence** | `backend/tests/unit/test_phash_service.py`; `ListingImage.phash IS NOT NULL` after job |

---

### FR-07: Deep Embedding Extraction

| Field | Detail |
|---|---|
| **Requirement** | Each image is encoded into a unit-normalised **2048-dimensional ResNet-50 embedding** (global average pooling, fc head removed, **no projection layer**) and a unit-normalised 512-dimensional CLIP visual embedding. The ResNet embedding is indexed in FAISS (`IndexIDMap2(IndexFlatIP(2048))`). The CLIP embedding is stored in MinIO — never in FAISS. Both preprocessing pipelines (ImageNet stats for ResNet; CLIP-specific stats) are fully specified and reproducible. |
| **Architecture Component** | `fraud_engine/services/embedding_service.py`; `vector_store.py` |
| **Database Entities** | `listing_images` (`embedding_faiss_id`, `clip_embedding_ref`) |
| **API Endpoints** | Async |
| **Implementation Milestone** | Day 14 (ResNet), Day 16 (CLIP), Day 17 (integrated) |
| **Verification Method** | Unit test: ResNet vector shape `(2048,)` and L2 norm = 1.0 ± 1e-6; CLIP vector shape `(512,)` and unit norm; determinism test (same image → bit-identical embedding); EXIF orientation invariance test |
| **Expected Evidence** | `backend/tests/unit/test_embedding_service.py` |

---

### FR-08: FAISS Vector Similarity Search

| Field | Detail |
|---|---|
| **Requirement** | The system searches the FAISS index for near-duplicate images using cosine similarity. The index uses a single-writer architecture to prevent concurrent write corruption. |
| **Architecture Component** | `fraud_engine/services/vector_store.py`; `index_write` Celery queue (concurrency=1) |
| **Database Entities** | `listing_images` (`embedding_faiss_id`); `faiss_index_state` |
| **API Endpoints** | Async (result in `evidence` and `risk_assessments`) |
| **Implementation Milestone** | Day 15 |
| **Verification Method** | Unit test: add vector, search, verify retrieval; concurrency test: two sequential index_add tasks produce correct sequential IDs |
| **Expected Evidence** | `backend/tests/unit/test_vector_store.py` |

---

### FR-09: Shared Fraud Intelligence

| Field | Detail |
|---|---|
| **Requirement** | Confirmed fraudulent image fingerprints are stored in a shared repository accessible to all platforms. No PII is stored. |
| **Architecture Component** | `intelligence` app; `IntelligenceLookupService` |
| **Database Entities** | `fraud_intel_records` |
| **API Endpoints** | `GET /api/v1/intelligence/lookup/`, `GET /api/v1/intelligence/` |
| **Implementation Milestone** | Day 13 (service), Day 29 (API endpoint) |
| **Verification Method** | Integration test: confirm fraud → check intelligence record exists; second platform lookup returns match; verify no PII columns in response |
| **Expected Evidence** | `backend/tests/integration/test_intelligence.py` |

---

### FR-10: Image Forensics Analysis

| Field | Detail |
|---|---|
| **Requirement** | Each image is analysed for EXIF metadata anomalies and ELA compression inconsistencies. Neither signal alone is treated as conclusive fraud evidence. |
| **Architecture Component** | `fraud_engine/services/forensics_service.py` |
| **Database Entities** | `evidence` (JSONB details) |
| **API Endpoints** | Async (result in evidence) |
| **Implementation Milestone** | Days 21–22 |
| **Verification Method** | Unit test: known Photoshop-edited image produces positive software tag flag; unedited JPEG produces ELA score < 0.3 |
| **Expected Evidence** | `backend/tests/unit/test_forensics_service.py` |

---

### FR-11: Image-Text Consistency Analysis

| Field | Detail |
|---|---|
| **Requirement** | **CAP 1 (primary capability).** CLIP cross-modal cosine similarity between the product image and its title+description is computed as the prototype signal; the full implementation produces per-attribute verdicts (CONSISTENT / CONTRADICTED / NOT_VISIBLE / UNCERTAIN) against `Listing.attributes`. A calibrated threshold flags mismatched listings. NOT_VISIBLE must not be treated as evidence of fraud. |
| **Architecture Component** | `fraud_engine/services/consistency_service.py` (prototype); `description_verifier.py` (full CAP 1, planned) |
| **Database Entities** | `evidence` (capability=DESCRIPTION_VERIFICATION, attribute_name, verdict, image_region_*, limitations) |
| **API Endpoints** | Async (output in assessment evidence) |
| **Implementation Milestone** | Day 23 (prototype); FR-22 for the full implementation |
| **Verification Method** | Unit test: matching pair produces mismatch_score < 0.4; irrelevant pair produces score > 0.6. Full CAP 1: see FR-22 / FR-23. |
| **Expected Evidence** | `backend/tests/unit/test_consistency_service.py` |

---

### FR-12: Seller Behaviour Analysis

| Field | Detail |
|---|---|
| **Requirement** | Listing velocity (1h count), price Z-score anomaly, and cross-account image reuse are computed per submission. |
| **Architecture Component** | `fraud_engine/services/behavior_service.py` |
| **Database Entities** | `listings` (velocity queries), `listing_images` (reuse check) |
| **API Endpoints** | Async |
| **Implementation Milestone** | Day 24 |
| **Verification Method** | Unit test with Django fixtures: 15 listings in 1h triggers velocity flag; price at 10% median triggers price flag |
| **Expected Evidence** | `backend/tests/unit/test_behavior_service.py` |

---

### FR-13: Risk Aggregation and Assessment

| Field | Detail |
|---|---|
| **Requirement** | Six normalised signal scores (description_verification, image_similarity, product_identification, seller_behaviour, forensics, shared_intelligence) are combined into a composite risk score (0–100) using documented weights. A risk tier (LOW/MEDIUM/HIGH) and recommendation are assigned. All inputs and config snapshot are persisted. |
| **Architecture Component** | `fraud_engine/services/risk_aggregator.py`; `evidence_builder.py` |
| **Database Entities** | `risk_assessments`, `evidence` |
| **API Endpoints** | `GET /api/v1/assessments/{id}/` |
| **Implementation Milestone** | Days 25–26 (services), Day 27 (integrated), Day 28 (API endpoint) |
| **Verification Method** | Unit test: all signals at 0 → score=0; all at 1 → score=100; tier boundaries correct. Integration test: completed job produces populated assessment. |
| **Expected Evidence** | `backend/tests/unit/test_risk_aggregator.py` |

---

### FR-14: Moderation Queue

| Field | Detail |
|---|---|
| **Requirement** | Moderators can retrieve flagged listings sorted by risk score, filtered by platform and risk tier. |
| **Architecture Component** | `moderation` app; `ModerationQueueView` |
| **Database Entities** | `risk_assessments`, `listings`, `sellers`, `platforms` |
| **API Endpoints** | `GET /api/v1/moderation/queue/` |
| **Implementation Milestone** | Day 28 |
| **Verification Method** | API test: JWT moderator retrieves queue; platform API key returns 403; results sorted by risk_score DESC |
| **Expected Evidence** | `backend/tests/api/test_moderation.py` |

---

### FR-15: Moderation Decisions

| Field | Detail |
|---|---|
| **Requirement** | Moderators record verdicts. CONFIRMED_FRAUD with add_to_intelligence=true creates FraudIntelligenceRecords. Decision history is preserved. |
| **Architecture Component** | `moderation` app; `ModerationDecisionView` |
| **Database Entities** | `moderation_decisions`, `fraud_intel_records` |
| **API Endpoints** | `POST /api/v1/moderation/decisions/`, `GET /api/v1/assessments/{id}/decisions/` |
| **Implementation Milestone** | Day 29 |
| **Verification Method** | Integration test: confirm fraud → verify intelligence records created; submit second decision on same assessment → both records exist |
| **Expected Evidence** | `backend/tests/integration/test_moderation_decision.py` |

---

### FR-16: Webhook Delivery

| Field | Detail |
|---|---|
| **Requirement** | On job completion, the system delivers a signed webhook to the platform's configured URL. Delivery is tracked, retried on failure, and dead-lettered after 4 attempts. |
| **Architecture Component** | `webhook_service.py`; `dispatch_webhook_task`; `retry_failed_webhooks` Celery Beat task |
| **Database Entities** | `webhook_deliveries` |
| **API Endpoints** | `GET /api/v1/platforms/{id}/webhook-deliveries/`, `POST /api/v1/platforms/{id}/webhook-deliveries/{id}/retry/` |
| **Implementation Milestone** | Day 29 |
| **Verification Method** | Integration test: mock webhook endpoint; verify delivery record created; simulate 4 failures; verify status=DEAD |
| **Expected Evidence** | `backend/tests/integration/test_webhooks.py` |

---

### FR-17: React Moderator Dashboard

| Field | Detail |
|---|---|
| **Requirement** | A React SPA provides login, moderation queue, side-by-side evidence inspection, and decision submission. |
| **Architecture Component** | `frontend/` |
| **Database Entities** | Via API (read-only) |
| **API Endpoints** | All JWT-authenticated endpoints |
| **Implementation Milestone** | Days 31–35 |
| **Verification Method** | Playwright E2E test: login → queue loads → review listing → submit decision → listing removed from queue |
| **Expected Evidence** | `frontend/e2e/moderator_flow.spec.ts` |

---

### FR-18: WooCommerce Plugin Integration

| Field | Detail |
|---|---|
| **Requirement** | A WooCommerce plugin submits product listings on save events and displays risk badges in the admin. |
| **Architecture Component** | `plugin/woocommerce/` (PHP) |
| **Database Entities** | Via API |
| **API Endpoints** | `POST /api/v1/listings/`, `GET /api/v1/jobs/{id}/` |
| **Implementation Milestone** | Days 36–38 |
| **Verification Method** | Manual test: save product in WooCommerce; verify API request dispatched; verify risk badge rendered |
| **Expected Evidence** | Demonstration screenshot + manual test log |

---

### FR-19: Demo Marketplace

| Field | Detail |
|---|---|
| **Requirement** | A lightweight demonstration store operates as an independent platform for testing cross-platform intelligence. |
| **Architecture Component** | `demo-store/` (React) |
| **Database Entities** | Via API |
| **API Endpoints** | `POST /api/v1/listings/`, `GET /api/v1/jobs/{id}/` |
| **Implementation Milestone** | Day 39 |
| **Verification Method** | End-to-end test: FR-15 cross-platform test scenario (Section Day 46 in project plan) |
| **Expected Evidence** | Passing `evaluation/benchmarks/test_cross_platform.py` |

---

## 3. Non-Functional Requirements

### NFR-01: API Submission Latency

| Field | Detail |
|---|---|
| **Requirement** | `POST /api/v1/listings/` returns `202 Accepted` in < 500 ms (P50) under normal load. |
| **Architecture Component** | NGINX + Gunicorn + Django view (no AI in request path) |
| **Implementation Milestone** | Day 9 (baseline), Day 45 (load test) |
| **Verification Method** | Locust load test: 20 concurrent users; measure P50 and P95 |
| **Expected Evidence** | `evaluation/benchmarks/load_test_results.md` |

---

### NFR-02: Background AI Processing Latency

| Field | Detail |
|---|---|
| **Requirement** | End-to-end Celery worker time from task pickup to COMPLETED < 60 s per listing (1 image). |
| **Architecture Component** | Celery worker pool; all AI service modules |
| **Implementation Milestone** | Day 27 (full pipeline), Day 45 (measured) |
| **Verification Method** | Benchmark: `AnalysisJob.completed_at − started_at` measured across 100 test listings |
| **Expected Evidence** | `evaluation/benchmarks/final_metrics.md` latency table |

---

### NFR-03: FAISS Search Latency

| Field | Detail |
|---|---|
| **Requirement** | `index.search(v, k=10)` over the loaded in-memory index completes in < 10 ms. |
| **Architecture Component** | `fraud_engine/services/vector_store.py`; FAISS `IndexFlatIP` |
| **Implementation Milestone** | Day 15 |
| **Verification Method** | Unit benchmark: 100 consecutive searches over 10,000 vectors; median < 10 ms |
| **Expected Evidence** | `backend/tests/unit/test_vector_store.py` timing assertion |

---

### NFR-04: System Availability

| Field | Detail |
|---|---|
| **Requirement** | Zero HTTP 5xx errors during load test (20 concurrent users). |
| **Architecture Component** | Full stack |
| **Implementation Milestone** | Day 45 |
| **Verification Method** | Locust load test error rate = 0% |
| **Expected Evidence** | Locust HTML report |

---

## 4. Security Requirements

### SEC-01: API Key Hashing

| Field | Detail |
|---|---|
| **Requirement** | Inbound platform API keys are stored only as HMAC-SHA256 digests. The raw key is never stored. |
| **Architecture Component** | `platforms/services/key_service.py`; `platform_credentials.hashed_key` |
| **Database Entities** | `platform_credentials` |
| **API Endpoints** | `POST /api/v1/platforms/{id}/credentials/` |
| **Implementation Milestone** | Day 5 |
| **Verification Method** | Direct DB query: `SELECT hashed_key FROM platform_credentials` — value must be a 64-char hex string, not the raw key |
| **Expected Evidence** | Security checklist item SEC-01 in `docs/security-checklist.md` |

---

### SEC-02: Webhook Signing Secret Separation

| Field | Detail |
|---|---|
| **Requirement** | Outbound webhook signatures use a separate encrypted secret distinct from the inbound API key. |
| **Architecture Component** | `platforms/services/webhook_service.py`; `platform_credentials.encrypted_webhook_secret` |
| **Database Entities** | `platform_credentials` |
| **API Endpoints** | Outbound webhook delivery headers |
| **Implementation Milestone** | Day 5 (storage), Day 29 (signing implementation) |
| **Verification Method** | Verify `encrypted_webhook_secret` stores ciphertext; verify signature header on outbound delivery uses decrypted secret not the inbound key hash |
| **Expected Evidence** | Security checklist item SEC-02 |

---

### SEC-03: JWT Refresh Token in HttpOnly Cookie

| Field | Detail |
|---|---|
| **Requirement** | JWT refresh tokens are stored in `Secure; HttpOnly; SameSite=Strict` cookies. Access tokens are stored in application memory only. `localStorage` is prohibited. |
| **Architecture Component** | `accounts` app JWT views; `frontend/src/context/AuthContext.tsx` |
| **API Endpoints** | `POST /api/v1/auth/token/`, `POST /api/v1/auth/token/refresh/`, `POST /api/v1/auth/logout/` |
| **Implementation Milestone** | Day 4 (backend), Day 31 (frontend) |
| **Verification Method** | Browser DevTools: Local Storage shows no tokens; Application → Cookies shows `HttpOnly` refresh cookie |
| **Expected Evidence** | Security checklist item SEC-03; Playwright E2E test inspecting DevTools storage |

---

### SEC-04: Platform Data Isolation

| Field | Detail |
|---|---|
| **Requirement** | A platform API key can only access data belonging to that platform. |
| **Architecture Component** | DRF permission classes; all queryset filters scoped by `platform_id` |
| **Database Entities** | All tables via `sellers.platform_id` FK chain |
| **API Endpoints** | `GET /api/v1/listings/{id}/`, `GET /api/v1/assessments/{id}/`, etc. |
| **Implementation Milestone** | Days 5, 9, 28 (each endpoint as implemented) |
| **Verification Method** | Security test: register two platforms; submit listing on Platform A; query it using Platform B's key → 403 |
| **Expected Evidence** | `backend/tests/security/test_platform_isolation.py` |

---

### SEC-05: SSRF Protection on Webhooks

| Field | Detail |
|---|---|
| **Requirement** | Outbound webhook requests to private IP ranges, loopback, and non-HTTPS URLs are blocked. |
| **Architecture Component** | `platforms/services/webhook_service.py` SSRF guard |
| **API Endpoints** | Webhook delivery (async) |
| **Implementation Milestone** | Day 29 |
| **Verification Method** | Unit test: `validate_webhook_url("https://192.168.1.1/hook")` raises `SSRFBlockedException`; `validate_webhook_url("http://...")` raises `InsecureSchemeException` |
| **Expected Evidence** | `backend/tests/security/test_webhook_ssrf.py` |

---

### SEC-06: PII Exclusion from Intelligence Repository

| Field | Detail |
|---|---|
| **Requirement** | `fraud_intel_records` contains no seller name, email, IP address, buyer data, or any customer PII. |
| **Architecture Component** | `intelligence` app; `ModerationDecisionView` intelligence creation logic |
| **Database Entities** | `fraud_intel_records` (column definition) |
| **API Endpoints** | `GET /api/v1/intelligence/lookup/` response |
| **Implementation Milestone** | Day 29 |
| **Verification Method** | Schema review: column list has no PII columns; integration test: confirm fraud; query intelligence; verify no PII fields in response |
| **Expected Evidence** | Security checklist item SEC-06 |

---

### SEC-07: Image Upload Validation

| Field | Detail |
|---|---|
| **Requirement** | Uploaded images are validated by magic bytes, capped at 10 MB, and checked for minimum 100×100 px dimensions. |
| **Architecture Component** | `marketplace/views.py` upload handler; `python-magic` |
| **API Endpoints** | `POST /api/v1/listings/` |
| **Implementation Milestone** | Day 9 |
| **Verification Method** | API test: upload PHP file with `.jpg` extension → 422; upload valid JPEG > 10 MB → 422; upload 50×50 px image → 422 |
| **Expected Evidence** | `backend/tests/api/test_image_upload.py` |

---

## 5. AI and Machine Learning Requirements

### AI-01: Perceptual Hash Accuracy

| Field | Detail |
|---|---|
| **Requirement** | Exact duplicate detection precision ≥ 99% at Hamming threshold τ = 5. |
| **Architecture Component** | `fraud_engine/services/phash_service.py` |
| **Implementation Milestone** | Day 42 (calibration), Day 43 (final measurement) |
| **Verification Method** | Evaluation: exact duplicate sub-dataset; sweep τ; report precision at τ=5 |
| **Expected Evidence** | `evaluation/benchmarks/final_metrics.md` Row "Exact Duplicate Precision" |

---

### AI-02: Near-Duplicate Recall

| Field | Detail |
|---|---|
| **Requirement** | Near-duplicate recall ≥ 88% across all perturbation categories combined. |
| **Architecture Component** | Combined pHash + FAISS pipeline |
| **Implementation Milestone** | Day 43 |
| **Verification Method** | Evaluation: perturbed test variants; combined detection rate |
| **Expected Evidence** | `evaluation/benchmarks/final_metrics.md` Row "Near-Duplicate Recall" |

---

### AI-03: Image-Text Consistency F1

| Field | Detail |
|---|---|
| **Requirement** | CLIP text-image consistency F1-score ≥ 82% on deliberately mismatched listings. |
| **Architecture Component** | `fraud_engine/services/consistency_service.py` |
| **Implementation Milestone** | Day 42 (threshold calibration on calibration split), Day 43 (F1 on test split) |
| **Verification Method** | Evaluation on held-out test set using calibrated τ_text |
| **Expected Evidence** | `evaluation/benchmarks/final_metrics.md` Row "Image-Text Consistency F1" |

---

### AI-04: Overall ROC-AUC

| Field | Detail |
|---|---|
| **Requirement** | End-to-end system ROC-AUC ≥ 0.90 on the held-out test set. |
| **Architecture Component** | Full 5-signal pipeline + risk aggregator |
| **Implementation Milestone** | Day 43 |
| **Verification Method** | `scikit-learn roc_auc_score` on 300-listing held-out test set |
| **Expected Evidence** | `evaluation/benchmarks/final_metrics.md` Row "Overall ROC-AUC" |

---

### AI-05: False Positive Rate

| Field | Detail |
|---|---|
| **Requirement** | FPR ≤ 5% at the operational risk threshold. |
| **Architecture Component** | Full pipeline at selected τ_risk |
| **Implementation Milestone** | Day 43 |
| **Verification Method** | Confusion matrix on held-out test set: `FP / (FP + TN) ≤ 0.05` |
| **Expected Evidence** | `evaluation/benchmarks/final_metrics.md` Row "FPR" |

---

### AI-06: False Negative Rate

| Field | Detail |
|---|---|
| **Requirement** | FNR ≤ 10% at the operational risk threshold. |
| **Architecture Component** | Full pipeline at selected τ_risk |
| **Implementation Milestone** | Day 43 |
| **Verification Method** | Confusion matrix on held-out test set: `FN / (TP + FN) ≤ 0.10` |
| **Expected Evidence** | `evaluation/benchmarks/final_metrics.md` Row "FNR" |

---

### AI-07: No Data Leakage in Evaluation

| Field | Detail |
|---|---|
| **Requirement** | Threshold calibration uses only the 700-listing calibration split. The 300-listing test set is locked until final evaluation. Image families are not split across calibration and test sets. |
| **Architecture Component** | `evaluation/benchmarks/synthetic_data_generator.py`; `calibration.py` |
| **Implementation Milestone** | Day 19 (group-aware split), Day 42 (calibration discipline) |
| **Verification Method** | Verify manifest: no `image_family_id` appears in both splits; verify `thresholds.json` committed before any test-split data accessed |
| **Expected Evidence** | Manifest consistency check script; committed `thresholds.json` with timestamp before `evaluate.py` run |

---

### AI-08: Risk Score is an Indicator, not a Probability

| Field | Detail |
|---|---|
| **Requirement** | Documentation must state clearly that the risk score is a weighted indicator, not a fraud probability. No automated punitive action is triggered by the score. |
| **Architecture Component** | `risk_aggregator.py` code comments; `RiskAssessment.recommendation` values |
| **Implementation Milestone** | Day 25 |
| **Verification Method** | Code review: `risk_aggregator.py` docstring includes the disclaimer. API response includes `recommendation` field, not an `action` field. |
| **Expected Evidence** | Code review checklist |

---

## 6. Academic Evaluation Requirements

### AE-01: Perturbation Test Matrix

| Field | Detail |
|---|---|
| **Requirement** | Detection recall must be reported independently for each perturbation category and intensity level. |
| **Implementation Milestone** | Day 44 |
| **Verification Method** | `robustness_analysis.py` produces a completed robustness table |
| **Expected Evidence** | `evaluation/benchmarks/robustness_results.md` with no TBD cells |

---

### AE-02: Latency Decomposition

| Field | Detail |
|---|---|
| **Requirement** | Five distinct latency measurements are reported separately: API submission, fingerprinting, vector retrieval, background AI processing, and end-to-end. |
| **Implementation Milestone** | Day 45 |
| **Verification Method** | Locust report + internal timing logs |
| **Expected Evidence** | `evaluation/benchmarks/load_test_results.md` with all five latency measurements |

---

### AE-03: Cross-Platform Intelligence Scenario

| Field | Detail |
|---|---|
| **Requirement** | A scripted test demonstrates cross-platform fraud migration detection end-to-end. |
| **Implementation Milestone** | Day 46 |
| **Verification Method** | `test_cross_platform.py` passes; output shows Platform B flagged via intelligence match from Platform A's confirmation |
| **Expected Evidence** | Passing test output |

---

## 7. Operational Requirements

### OP-01: CI/CD Pipeline

| Field | Detail |
|---|---|
| **Requirement** | GitHub Actions runs lint, tests, TypeScript check, frontend build, and Docker build on every push. |
| **Architecture Component** | `.github/workflows/ci.yml` |
| **Implementation Milestone** | Day 1 (scaffold), Day 10 (all backend tests), Day 35 (frontend tests) |
| **Verification Method** | GitHub Actions green on a clean push to `main` |
| **Expected Evidence** | Green CI badge on GitHub repository |

---

### OP-02: FAISS Index Recovery

| Field | Detail |
|---|---|
| **Requirement** | A management command rebuilds the FAISS index from PostgreSQL without data loss. |
| **Architecture Component** | `fraud_engine/management/commands/rebuild_faiss_index.py` |
| **Database Entities** | `listing_images`, `faiss_index_state` |
| **Implementation Milestone** | Day 15 (service), Day 48 (verified in security audit) |
| **Verification Method** | Delete `faiss_index.bin`; run `rebuild_faiss_index`; verify search results match pre-deletion results |
| **Expected Evidence** | Operational test log |

---

### OP-03: PostgreSQL Backup and Restore

| Field | Detail |
|---|---|
| **Requirement** | Daily PostgreSQL backups are documented and restorable. |
| **Architecture Component** | `pg_dump` script + MinIO backup bucket |
| **Implementation Milestone** | Day 2 (documented), Day 48 (verified) |
| **Verification Method** | Restore backup to temporary DB; run `python manage.py check` against restored DB |
| **Expected Evidence** | Restoration test log in `docs/security-checklist.md` |

---

### OP-04: Security Checklist Sign-Off

| Field | Detail |
|---|---|
| **Requirement** | All security checklist items pass before final demonstration. |
| **Architecture Component** | Full system |
| **Implementation Milestone** | Day 48 |
| **Verification Method** | `docs/security-checklist.md` all items marked PASS |
| **Expected Evidence** | Committed `docs/security-checklist.md` with all PASS |

---

## 8. Requirements Coverage Summary

| Category | Total Requirements | Fully Traced | Implementation Milestone Assigned | Verification Method Defined |
|---|---|---|---|---|
| Functional (FR) | 24 | 24 | 24 | 24 |
| Non-Functional (NFR) | 5 | 5 | 5 | 5 |
| Security (SEC) | 9 | 9 | 9 | 9 |
| AI / ML (AI) | 12 | 12 | 12 | 12 |
| Academic Evaluation (AE) | 4 | 4 | 4 | 4 |
| Operational (OP) | 5 | 5 | 5 | 5 |
| **Total** | **59** | **59** | **59** | **59** |

**Coverage:** 100% of documented requirements have an architecture component, implementation milestone, and verification method.

**Coverage:** 100% of documented requirements have an architecture component, implementation milestone, and verification method.

---

## 9. Unresolved Requirements Requiring Clarification

The following items are recorded here because they affect traceability but their final form is not yet determined. They must be resolved before the relevant implementation milestone begins.

| ID | Open Item | Blocking Milestone |
|---|---|---|
| OPEN-01 | Django 6.x release status and dependency compatibility (django-storages, celery[redis]). If not released, Django 5.2 LTS is the fallback. | Day 3 |
| OPEN-02 | Specific open-licence image dataset source for the evaluation dataset (e.g. Amazon Berkeley Objects, Open Images). Licence must permit research use. | Day 18 |
| ~~OPEN-03~~ | **RESOLVED.** `ModeratorPlatformAssignment` is now fully specified in `docs/database-schema.md` §3.15 with admin endpoints in `docs/api-specification.md` §6.13, implemented on Day 6 (model) and Day 28 (authorization enforcement). | — |
| OPEN-04 | Swahili-language CLIP calibration. If the calibration dataset includes Swahili listings, a separate threshold calibration pass is needed. The acceptable performance gap is not yet defined. | Day 23 (service), Day 42 (calibration) |
| OPEN-05 | CLIP model variant (ViT-B/32 vs ViT-L/14). ViT-B/32 is the documented default. If evaluation shows insufficient F1, switching to ViT-L/14 must be allowed before the final test-set evaluation. This switch counts as a calibration change, not a test-set peek. | Day 16 |
| OPEN-06 | WooCommerce test environment. A local WordPress installation or dedicated Docker container is needed for plugin integration testing on Day 37. | Day 36 |

---

## 10. Requirements Added in Technical Audit (v2.1)

### FR-20: Moderator Platform Assignment Enforcement

| Field | Detail |
|---|---|
| **Requirement** | Moderators can only access moderation data for platforms to which they hold an active assignment (`revoked_at IS NULL`). Admins bypass the filter. |
| **Architecture Component** | `platforms` app; queryset filters on all moderation endpoints |
| **Database Entities** | `moderator_platform_assignments` |
| **API Endpoints** | `POST/GET /api/v1/admin/moderator-assignments/`, `POST .../revoke/`, `GET /api/v1/moderation/queue/` (filtered) |
| **Implementation Milestone** | Day 6 (model), Day 28 (enforcement) |
| **Verification Method** | Security test: moderator with one assignment queries another platform's assessment → 403/empty; after revocation → same result; admin sees all |
| **Expected Evidence** | `backend/tests/security/test_moderator_scope.py` |

---

### FR-21: Duplicate Analysis Job Prevention (Idempotency)

| Field | Detail |
|---|---|
| **Requirement** | A listing submission while a QUEUED/PROCESSING job exists returns the existing `job_id`; no duplicate job or duplicate FAISS insertion occurs. |
| **Architecture Component** | `marketplace` app `ListingSubmitView` pre-enqueue check |
| **Database Entities** | `analysis_jobs` (status guard) |
| **API Endpoints** | `POST /api/v1/listings/` |
| **Implementation Milestone** | Day 9 |
| **Verification Method** | Integration test: double submission returns same job_id; FAISS vector count increases by one, not two |
| **Expected Evidence** | `backend/tests/integration/test_submission.py` |

---

### SEC-08: Refresh Token Rotation and Blacklisting

| Field | Detail |
|---|---|
| **Requirement** | Every refresh issues a new refresh token and blacklists the replaced one (`ROTATE_REFRESH_TOKENS`, `BLACKLIST_AFTER_ROTATION`). Refresh tokens are never returned in JSON bodies — only via `Set-Cookie`. |
| **Architecture Component** | SimpleJWT config; cookie-aware refresh view |
| **API Endpoints** | `POST /api/v1/auth/token/`, `POST /api/v1/auth/token/refresh/` |
| **Implementation Milestone** | Day 4 |
| **Verification Method** | API test: refresh response body contains no `refresh` field; previous refresh token rejected after rotation; refresh without CSRF header → 403 |
| **Expected Evidence** | `backend/tests/api/test_auth_rotation.py` |

---

### SEC-09: Webhook Secret 24-Hour Rotation Grace Period

| Field | Detail |
|---|---|
| **Requirement** | After rotating the webhook signing secret, the previous secret remains valid for platform-side verification for 24 hours; the old secret is then cleared. |
| **Architecture Component** | `platforms` app credential lifecycle; `previous_encrypted_webhook_secret` + `secret_rotated_at` |
| **Database Entities** | `platform_credentials` |
| **API Endpoints** | `POST /api/v1/platforms/{id}/credentials/{id}/rotate-webhook-secret/` |
| **Implementation Milestone** | Day 5 (storage), Day 29 (rotation endpoint) |
| **Verification Method** | Test: signature produced with the new secret verifies; a signature produced with the old secret verifies only within 24h of `rotated_at`; after 24h, old-secret verification fails |
| **Expected Evidence** | `backend/tests/api/test_webhook_rotation.py` |

---

### AI-09: AI Pipeline Reproducibility

| Field | Detail |
|---|---|
| **Requirement** | Another developer can reproduce identical embeddings from the documented instructions: exact checkpoints (ResNet50 IMAGENET1K_V2, CLIP ViT-B/32), exact preprocessing (EXIF orientation, ImageNet/CLIP normalisation constants), L2 normalisation, 2048-dim output, and weight SHA-256 checksums verified at startup. |
| **Architecture Component** | `embedding_service.py`; `model_checksums.json` |
| **Implementation Milestone** | Day 14–16 |
| **Verification Method** | Determinism test: same image → bit-identical embedding across two runs and two worker restarts; checksum verification test |
| **Expected Evidence** | `backend/tests/ai/test_reproducibility.py` |

---

### AI-10: Missing Signal Weight Redistribution

| Field | Detail |
|---|---|
| **Requirement** | A failed/absent signal is recorded as `None` (never 0.0); its weight is redistributed proportionally; `recommendation` is forced to `MANUAL_REVIEW`; a `SIGNAL_UNAVAILABLE` evidence item is created. |
| **Architecture Component** | `risk_aggregator.py`; `evidence_builder.py` |
| **Database Entities** | `risk_assessments.signal_scores`, `evidence` |
| **Implementation Milestone** | Day 25 |
| **Verification Method** | Unit test: forensics=None with others at 0.0 → score 0.00, recommendation MANUAL_REVIEW (not APPROVE) |
| **Expected Evidence** | `backend/tests/unit/test_risk_aggregator.py` |

---

### NFR-05: EXIF Orientation Invariance

| Field | Detail |
|---|---|
| **Requirement** | The same physical image in different EXIF orientations produces cosine similarity ≥ 0.99 and identical pHash values. |
| **Architecture Component** | `preprocessing.py` (exif_transpose), `phash_service.py` |
| **Implementation Milestone** | Day 11–12 |
| **Verification Method** | Unit test: portrait vs EXIF-rotated landscape copy of the same photo |
| **Expected Evidence** | `backend/tests/unit/test_preprocessing.py` |

---

## 11. Requirements Added for Six-Capability Audit (v2.2)

### FR-22: CAP 1 — Image-to-Description Verification (PRIMARY CAPABILITY)

| Field | Detail |
|---|---|
| **Requirement** | The system compares structured listing attribute claims against submitted images and produces per-attribute verdicts: CONSISTENT, CONTRADICTED, NOT_VISIBLE, or UNCERTAIN. CONTRADICTED findings include an observed_description, discrepancy_explanation, confidence, and bounding-box image region where available. |
| **Architecture Component** | `fraud_engine/services/description_verifier.py` (planned); `consistency_service.py` (prototype) |
| **Database Entities** | `listings.attributes` JSONB; `evidence` (capability=DESCRIPTION_VERIFICATION, attribute_name, verdict, image_region_*) |
| **API Endpoints** | Async (output in `GET /api/v1/assessments/{id}/` evidence array) |
| **Implementation Milestone** | Day 23 (prototype CLIP signal); Full CAP 1 implementation requires additional planning beyond Day 50 |
| **Verification Method** | Unit test: submit listing with `condition=Brand New` and an image showing visible damage → evidence contains CONTRADICTED verdict with discrepancy_explanation. Submit same attribute with no visible damage → CONSISTENT. |
| **Expected Evidence** | `backend/tests/ai/test_description_verifier.py` |

---

### FR-23: CAP 1 — Attribute Verdict Constraints

| Field | Detail |
|---|---|
| **Requirement** | NOT_VISIBLE must not be reported as evidence of fraud. CONTRADICTED requires minimum calibrated confidence. The system must never invent findings or present uncertain outputs as confirmed facts. |
| **Architecture Component** | `description_verifier.py`; `evidence_builder.py` |
| **Database Entities** | `evidence.verdict`, `evidence.limitations` |
| **API Endpoints** | Assessment evidence response |
| **Implementation Milestone** | Day 23 |
| **Verification Method** | Test: submit listing with `accessories_included=[charger]` and image with no accessories visible → verdict is NOT_VISIBLE, not CONTRADICTED. Limitations field must be populated. |
| **Expected Evidence** | `backend/tests/ai/test_description_verifier.py` |

---

### FR-24: One-Year Original Image Deletion

| Field | Detail |
|---|---|
| **Requirement** | All original image files in object storage are automatically deleted one year after their `uploaded_at` date. This applies to all images regardless of fraud classification. After deletion, fingerprints and embeddings are retained. The database is not considered deleted until object storage deletion is confirmed. |
| **Architecture Component** | `purge_expired_images` Celery Beat task; `listing_images` table |
| **Database Entities** | `listing_images` (expires_at, storage_deleted_at, deletion_verified, deletion_failed_count) |
| **API Endpoints** | `GET /api/v1/images/{id}/presigned/` returns `410 Gone` after deletion |
| **Implementation Milestone** | Day 7 (model columns); Day 29 (Celery task) |
| **Verification Method** | Integration test: upload image, manually set `expires_at = now() - 1 minute`, run `purge_expired_images`, verify `storage_deleted_at` is set and MinIO object is gone. `GET /api/v1/images/{id}/presigned/` returns 410. FAISS embedding still returns search results. |
| **Expected Evidence** | `backend/tests/integration/test_image_deletion.py` |

---

### FR-25: Third-Party Marketplace Integration (Complete)

| Field | Detail |
|---|---|
| **Requirement** | An independent third-party marketplace engineering team can register, authenticate, submit listings, receive webhook results, retrieve evidence, display moderator reports, and submit moderation outcomes using the documentation alone. |
| **Architecture Component** | Full API + authentication + webhook + moderator decision stack |
| **Database Entities** | `platforms`, `platform_credentials`, `sellers`, `listings`, `listing_images`, `webhook_deliveries`, `moderation_decisions` |
| **API Endpoints** | All endpoints in `docs/integration-guide.md` §16 |
| **Implementation Milestone** | Days 1–30 (backend), Days 31–40 (frontend/plugins) |
| **Verification Method** | Complete the third-party integration checklist in `docs/integration-guide.md` §14.2. All 9 items pass. |
| **Expected Evidence** | `evaluation/benchmarks/test_cross_platform.py` and manual integration test log |

---

### FR-26: Cross-Platform Evidence Privacy (CAP 6)

| Field | Detail |
|---|---|
| **Requirement** | Cross-platform intelligence findings must never expose the source platform's listing ID, seller identity, or image files to the receiving platform. Only fraud category, date confirmed, source platform name (if permitted), and confidence are shared. |
| **Architecture Component** | `moderation` app evidence serialiser; API permission classes |
| **Database Entities** | `fraud_intel_records` (no PII); `evidence` serialiser redaction for platform API key callers |
| **API Endpoints** | `GET /api/v1/assessments/{id}/` — platform key callers receive redacted cross-platform evidence |
| **Implementation Milestone** | Day 29 |
| **Verification Method** | Security test: platform A confirms fraud; platform B receives assessment with SHARED_INTELLIGENCE finding; response body contains no source_listing_id, source_seller_id, or cross-platform presigned URL |
| **Expected Evidence** | `backend/tests/security/test_cross_platform_privacy.py` |

---

### AE-04: CAP 1 Evaluation on Attribute Dataset

| Field | Detail |
|---|---|
| **Requirement** | Per-attribute verdict accuracy (CONTRADICTED vs not-CONTRADICTED) must be evaluated on a human-labelled attribute dataset using the held-out test split. Target F1 ≥ 80%. |
| **Architecture Component** | `description_verifier.py` |
| **Implementation Milestone** | Day 42 (calibration), Day 43 (final evaluation) |
| **Verification Method** | Attribute labelling of test listings; run evaluation; report Precision, Recall, F1 per verdict class; report NOT_VISIBLE rate per attribute type |
| **Expected Evidence** | `evaluation/benchmarks/final_metrics.md` row "CAP 1 Description Verification F1" |

---

### OP-05: Image Deletion Monitoring

| Field | Detail |
|---|---|
| **Requirement** | Failed image deletions (after 7 attempts) must be surfaced as critical alerts. The system must not silently retain images beyond their expiry date. |
| **Architecture Component** | `purge_expired_images` task; monitoring alerts |
| **Implementation Milestone** | Day 29 |
| **Verification Method** | Inject a failing MinIO delete; verify `deletion_failed_count` increments; verify alert is triggered after 7 failures |
| **Expected Evidence** | `backend/tests/integration/test_image_deletion.py` failure path |
