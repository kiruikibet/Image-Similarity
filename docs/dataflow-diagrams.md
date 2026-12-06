# System Data Flow Diagrams (DFD)

**Project:** Image Similarity — AI-Powered Image Similarity and Cross-Platform Fraud Detection System for E-Commerce Security  
**Author:** Emmanuel Kibet (P01/0339/2023)  
**Document Version:** 2.3  

---

## 1. Overview

This document models the data flows through the Image Similarity fraud detection system using structured DFD notation. It follows the original Level 0 / Level 1 decomposition approach and extends it with process-level diagrams for each major AI analysis stage.

**Six core capabilities:** All data flows are designed around the six capabilities defined in `docs/capabilities.md`. CAP 1 (Image-to-Description Verification) is the **primary** detection function and is modelled explicitly as Process 5.0. CAP 4 (Image-to-Image Comparison) is an additional function at Process 4.0. CAP 1 is not to be confused with the simpler CLIP cosine score used in earlier architecture versions — the full CAP 1 produces per-attribute verdicts with bounding-box evidence regions.

All processes that involve background execution run inside Celery workers, not inside the synchronous Django HTTP request cycle. This distinction is explicit in every diagram.

---

## 2. External Entities

| Entity | Role |
|---|---|
| **E-Commerce Platform (Client Store)** | Submits product listings and images via the REST API using a platform API key. Receives risk assessment results via webhook or polling. |
| **Seller / Merchant** | Interacts indirectly through their platform. Never contacts the system directly. |
| **Moderator / Admin** | Reviews flagged listings and records verdicts through the React moderator dashboard using JWT authentication. |
| **Participating Marketplace** | Same entity class as E-Commerce Platform. Contributes confirmed fraud fingerprints to the shared intelligence repository and queries it before listing publication. |

---

## 3. Data Stores

| Store ID | Name | Storage Technology | Tables |
|---|---|---|---|
| **D1** | Platforms & Credentials | PostgreSQL | `platforms`, `platform_credentials` (includes `encrypted_webhook_secret`) |
| **D2** | Sellers & Listings | PostgreSQL | `sellers`, `listings`, `listing_images` |
| **D3** | Analysis Jobs | PostgreSQL + Redis | `analysis_jobs` (state), Redis result backend (task state) |
| **D4** | Vector Index | FAISS `IndexIDMap2(IndexFlatIP(2048))` in-memory + serialised `faiss_resnet.bin` on shared Docker volume | 2048-dim L2-normalised ResNet-50 vectors; IDs map via `listing_images.embedding_faiss_id` |
| **D5** | Risk & Evidence Log | PostgreSQL | `risk_assessments`, `evidence` |
| **D6** | Moderation Audit | PostgreSQL | `moderation_decisions` |
| **D7** | Shared Fraud Intelligence | PostgreSQL | `fraud_intel_records` |
| **D8** | Object Storage | MinIO (dev) / S3 (prod) | Raw image binaries; keyed by `listing_images.object_key` |
| **D9** | Model Registry | PostgreSQL | `model_versions` |
| **D10** | Webhook Delivery Log | PostgreSQL | `webhook_deliveries` — delivery status, retry state, event IDs |
| **D11** | FAISS Index State | PostgreSQL | `faiss_index_state` — single-writer lock, vector count, checksum |

---

## 4. Context Diagram (Level 0 DFD)

The system boundary separates the Image Similarity engine from all external actors. This diagram shows only what crosses the boundary, not how it is processed internally.

```mermaid
flowchart TD
    SELLER["Seller / Merchant\n(indirect)"]
    STORE["E-Commerce Platform\n/ WooCommerce"]
    PARTICIPATING["Participating\nMarketplace"]
    MOD["Moderator /\nAdmin Dashboard"]
    SYSTEM["0.0\nImage Similarity\nFraud Detection Engine"]

    SELLER -. "Submits product\nlisting and images" .-> STORE
    STORE -->|"1 · Listing data, images,\nseller reference, API key"| SYSTEM
    SYSTEM -->|"2 · Job ID and poll URL\n(202 Accepted)"| STORE
    SYSTEM -->|"3 · Webhook: risk score,\nrisk tier, recommendation"| STORE

    PARTICIPATING -->|"4 · Confirmed fraud\nfingerprints"| SYSTEM
    SYSTEM -->|"5 · Intelligence lookup\nresults"| PARTICIPATING

    SYSTEM -->|"6 · Flagged listing queue,\nevidence, matched images"| MOD
    MOD -->|"7 · Moderation verdict\n(confirm / dismiss / escalate)"| SYSTEM
```

---

## 5. Level 1 Logical Data Flow Diagram

This diagram decomposes the system into its ten major processes and shows how data flows between them and the eleven data stores. Processes 2 through 8 execute inside Celery workers.

**CAP 1 (Image-to-Description Verification) is modelled as Process 5.0 — the primary detection function. Process 4.0 (deep embeddings and FAISS similarity) is CAP 4 — an additional detection function.**

```mermaid
flowchart TD
    STORE["E-Commerce\nPlatform"]
    MOD["Moderator\nDashboard"]

    P1["1.0\nAuthenticate &\nReceive Listing"]
    P2["2.0\nIngest & Store\nImages"]
    P3["3.0\nCompute Image\nFingerprints\n(CAP 4 + CAP 6)"]
    P4["4.0\nExtract Deep Embeddings\n& FAISS Search\n(CAP 4)"]
    P5["5.0 ★ PRIMARY ★\nImage-to-Description\nVerification\n(CAP 1 + CAP 2)"]
    P6["6.0\nAnalyse Image\nForensics\n(CAP 5)"]
    P7["7.0\nAnalyse Seller\nBehaviour\n(CAP 3)"]
    P8["8.0\nAggregate Risk\n& Build Evidence\n(all 6 capabilities)"]
    P9["9.0\nReview &\nRecord Moderation Decision"]
    P10["10.0\nPurge Expired\nOriginal Images\n(1-year policy)"]

    D1[("D1\nPlatforms &\nCredentials")]
    D2[("D2\nSellers &\nListings")]
    D3[("D3\nAnalysis\nJobs")]
    D4[("D4\nVector\nIndex")]
    D5[("D5\nRisk &\nEvidence Log")]
    D6[("D6\nModeration\nAudit")]
    D7[("D7\nShared Fraud\nIntelligence")]
    D8[("D8\nObject\nStorage")]
    D9[("D9\nModel\nRegistry")]
    D10[("D10\nWebhook\nDelivery Log")]
    D11[("D11\nFAISS Index\nState")]

    %% Submission path (synchronous Django request)
    STORE -->|"Listing data +\nimage files + API key"| P1
    P1 <-->|"Verify API key"| D1
    P1 -->|"Persist seller,\nlisting + attributes"| D2
    P1 -->|"Create AnalysisJob\n(status=QUEUED)"| D3
    P1 -->|"202 + job_id\n+ poll_url"| STORE

    %% Image ingestion (synchronous Django request)
    P1 -->|"Image file streams"| P2
    P2 -->|"Store image binaries"| D8
    P2 -->|"Write ListingImage\n(object_key, expires_at)"| D2

    %% Celery worker pipeline
    D3 -->|"Dequeue job"| P3
    D8 -->|"Download image"| P3
    P3 -->|"Write phash, dhash\nto ListingImage"| D2
    P3 <-->|"Lookup known fraud\nhashes (CAP 6)"| D7

    P3 -->|"EXIF-corrected\nimage tensor"| P4
    D9 -->|"Active model\nweights + thresholds"| P4
    P4 -->|"Queue index_add_task\nto index_write queue\n(single-writer)"| D11
    D11 -->|"Serialised index\noperations"| D4
    P4 <-->|"Resolve FAISS IDs\nto ListingImage UUIDs"| D2

    %% CAP 1 PRIMARY — description verification
    D2 -->|"Listing title +\ndescription + attributes"| P5
    D8 -->|"Image binaries\nfor attribute checking"| P5
    D9 -->|"Active model\nweights + thresholds"| P5
    P5 -->|"Per-attribute verdicts\n(CONSISTENT/CONTRADICTED/\nNOT_VISIBLE/UNCERTAIN)\n+ bounding boxes"| P8

    D8 -->|"Image binary +\nEXIF headers"| P6
    P6 -->|"Forensic score\n+ anomaly flags (CAP 5)"| P8

    D2 -->|"Seller history,\nlisting counts"| P7
    P7 -->|"Behaviour anomaly\nscore + flags (CAP 3)"| P8

    P3 -->|"Visual similarity\nscore + intel match"| P8
    P4 -->|"Deep similarity\nscore (CAP 4)"| P8
    D9 -->|"Active risk weights"| P8
    P8 -->|"Write RiskAssessment\n+ Evidence records\n(all 6 capabilities)"| D5
    P8 -->|"Update AnalysisJob\nstatus=COMPLETED"| D3
    P8 -->|"Update Listing\nstatus=FLAGGED/ASSESSED"| D2
    P8 -->|"Create WebhookDelivery\nrecord (signed)"| D10
    D10 -->|"Celery retry sweep\ndeliver to platform"| STORE

    %% Moderation path (synchronous JWT request)
    D5 -->|"Flagged listings\n+ evidence"| P9
    MOD <-->|"Queue inspection\n+ decision submission"| P9
    P9 -->|"Write ModerationDecision"| D6
    P9 -->|"If CONFIRMED_FRAUD:\nwrite FraudIntelRecord"| D7

    %% One-year original image deletion (Celery Beat daily)
    D2 -->|"Query: expires_at <= now()\nAND storage_deleted_at IS NULL"| P10
    P10 -->|"Delete object from storage"| D8
    P10 -->|"Set storage_deleted_at,\ndeletion_verified"| D2
```
    P2 -->|"Write ListingImage\n(object_key)"| D2

---

## 6. Process 1.0 — Authenticate & Receive Listing

**Execution context:** Synchronous Django HTTP request  
**Trigger:** `POST /api/v1/listings/` from an integrated platform

```mermaid
flowchart TD
    IN["Incoming multipart/form-data\nrequest"]
    AUTH["Extract X-API-Key header"]
    HASH["HMAC-SHA256 hash\nincoming key"]
    CRED[("D1: platform_credentials\nlookup by hashed_key")]
    REVOKE{"Is credential\nrevoked?"}
    DENY["Return 401\nAuthentication Required"]
    VALIDATE["Validate form fields:\nexternal_id · title · price\ncurrency · category · images"]
    VALID_ERR["Return 400\nValidation Error"]
    SELLER["Upsert Seller record\nby platform_id + account_ref"]
    LISTING["INSERT Listing\nstatus=PENDING"]
    JOB["INSERT AnalysisJob\nstatus=QUEUED"]
    ENQUEUE["Celery .delay()\nrun_analysis_task(job_id)"]
    RESPOND["Return 202 Accepted\n{ listing_id, job_id, poll_url }"]

    IN --> AUTH --> HASH --> CRED
    CRED -->|"Credential found"| REVOKE
    CRED -->|"Not found"| DENY
    REVOKE -->|"Yes"| DENY
    REVOKE -->|"No"| VALIDATE
    VALIDATE -->|"Invalid"| VALID_ERR
    VALIDATE -->|"Valid"| SELLER --> LISTING --> JOB --> ENQUEUE --> RESPOND
```

---

## 7. Process 2.0 — Image Ingestion & Storage

**Execution context:** Synchronous Django HTTP request (part of the listing submission handler)  
**Trigger:** Valid image files in the submission payload

```mermaid
flowchart TD
    FILES["Image file streams\n(1–10 files)"]
    MIME["Validate MIME type\nvia magic bytes\n(JPEG / PNG / WebP only)"]
    SIZE["Validate file size\n≤ 10 MB per file"]
    DIM["Decode image header\nCheck min dimensions ≥ 100×100"]
    REJECT["Return 422\nUnprocessable Image"]
    KEY["Generate object key:\nimages/{listing_uuid}/{n}_{uuid}.jpg"]
    UPLOAD["Upload binary to\nMinIO / S3 (D8)"]
    RECORD["INSERT ListingImage\n(object_key, sort_order)\nphash=NULL, embedding_faiss_id=NULL"]

    FILES --> MIME
    MIME -->|"Invalid MIME"| REJECT
    MIME -->|"Valid"| SIZE
    SIZE -->|"Too large"| REJECT
    SIZE -->|"OK"| DIM
    DIM -->|"Too small"| REJECT
    DIM -->|"OK"| KEY --> UPLOAD --> RECORD
```

**Key design decisions:**
- The original filename is never used as the storage key (prevents path traversal and name collisions).
- All validation uses magic bytes (`python-magic`), not file extension.
- `phash`, `dhash`, and `embedding_faiss_id` are `NULL` at this point; the Celery worker populates them.

---

## 8. Process 3.0 — Image Fingerprinting

**Execution context:** Celery worker  
**Trigger:** Worker dequeues `run_analysis_task(job_id)`

```mermaid
flowchart TD
    START["Worker receives job_id"]
    LOAD["UPDATE AnalysisJob\nstatus=PROCESSING"]
    FETCH["Download image binary\nfrom D8 (MinIO/S3)\nusing object_key"]
    PREPRO["Preprocess image:\n· EXIF orientation correction\n  (ImageOps.exif_transpose)\n· Decode to RGB\n· Resize to 224×224 (ResNet path)\n  or greyscale (hash path)"]
    PHASH["Compute pHash (DCT):\n· Resize to 32×32 greyscale\n· Apply 2D DCT\n· Compare low-freq coeffs to mean\n· Output: 64-bit hash → 16-char hex"]
    DHASH["Compute dHash (gradient):\n· Resize to 9×8 greyscale\n· Compare adjacent pixel pairs\n· Output: 64-bit hash → 16-char hex"]
    INTEL_QUERY["Query D7: SELECT * FROM\nfraud_intel_records WHERE\nhamming(phash, stored_phash) ≤ τ"]
    INTEL_HIT{"Intel\nmatch?"}
    INTEL_FLAG["Set intel_match=True\nRecord confidence=1.0"]
    WRITE["UPDATE ListingImage\nphash=..., dhash=...\nprocessed_at=now()"]
    NEXT["Pass preprocessed tensor\nto Process 4.0"]

    START --> LOAD --> FETCH --> PREPRO
    PREPRO --> PHASH --> DHASH
    DHASH --> INTEL_QUERY
    INTEL_QUERY --> INTEL_HIT
    INTEL_HIT -->|"Yes"| INTEL_FLAG --> WRITE
    INTEL_HIT -->|"No"| WRITE
    WRITE --> NEXT
```

**Hamming distance computation:** Applied across all stored pHash values in `fraud_intel_records`. For large repositories, a linear scan is feasible at the academic dataset scale. At scale, a BK-tree index or PostgreSQL trigram index on the hash string could reduce lookup time.

---

## 9. Process 4.0 — Deep Embedding Extraction & FAISS Search

**Execution context:** Celery worker (continuation of `run_analysis_task`)

```mermaid
flowchart TD
    TENSOR["EXIF-orientation-corrected\nRGB image"]

    subgraph RESNET["ResNet-50 Extraction (2048-dim)"]
        R1["Load pre-trained ResNet-50\n(IMAGENET1K_V2, fc head removed)"]
        R2["ImageNet preprocessing:\nresize 224×224, normalise\nmean=[0.485,0.456,0.406]\nstd=[0.229,0.224,0.225]"]
        R3["Forward pass through\nconvolutional backbone"]
        R4["Global Average Pooling\n→ 2048-dim vector\nNO projection layer"]
        R5["L2 normalise\n||v||₂ = 1.0"]
    end

    subgraph CLIP_VIS["CLIP Visual Extraction (512-dim)"]
        C1["Load CLIP ViT-B/32\nvisual encoder"]
        C2["CLIP-specific preprocessing\n(resize, centre-crop, CLIP normalisation)"]
        C3["Encode image\n→ 512-dim joint embedding"]
        C4["L2 normalise"]
    end

    subgraph FAISS_SEARCH["FAISS IndexIDMap2(IndexFlatIP(2048)) Search"]
        F1["Load index from D4\n(shared volume faiss_resnet.bin)"]
        F2["query: index.search(v, k=10)\nReturns: explicit integer IDs + inner products"]
        F3["inner_product = cosine_similarity\n(because vectors are unit-normalised)"]
        F4["Resolve integer IDs\n→ ListingImage UUIDs via D2"]
        F5["Filter: cosine_sim ≥ 0.80\nRecords matched listing info"]
    end

    WRITE_DB["UPDATE ListingImage\nembedding_faiss_id = next_id\nclip_embedding_ref = object_key\nprocessed_at = now()"]
    INDEX_QUEUE["Dispatch index_add_task\nto index_write queue\n(concurrency=1 — single writer)\nadd_with_ids(vector, [next_id])"]
    NEXT["Pass CLIP embedding +\nsimilarity results to\nProcesses 5.0, 6.0, 8.0"]

    TENSOR --> R1 --> R2 --> R3 --> R4 --> R5
    TENSOR --> C1 --> C2 --> C3 --> C4

    R5 --> FAISS_SEARCH
    R5 --> INDEX_QUEUE
    INDEX_QUEUE --> WRITE_DB

    F1 --> F2 --> F3 --> F4 --> F5

    WRITE_DB --> NEXT
    C4 --> NEXT
    F5 --> NEXT
```

**Key design decisions:**
- ResNet-50 produces a **2048-dimensional** global-average-pooled feature vector. **No linear projection to 512 dimensions is applied.** An untrained projection layer would destroy the pre-trained feature geometry. The FAISS index is configured for 2048-dim vectors accordingly.
- ResNet-50 preprocessing uses ImageNet statistics (mean/std) to match the pre-trained weight distribution. CLIP uses its own preprocessing — the two pipelines are separate and never share a tensor.
- CLIP 512-dim visual embeddings are **not stored in FAISS**. They are serialised to MinIO via `clip_embedding_ref`. ResNet-50 and CLIP vectors have different dimensionalities and different training normalisations; mixing them in one index is not supported by FAISS and would produce meaningless similarities.
- FAISS `IndexIDMap2(IndexFlatIP(2048))` performs exact (brute-force) inner-product search with **explicit stable integer IDs**, enabling deletion via `remove_ids()` and a monotonic ID counter maintained in `faiss_index_state` (D11).
- **Single-writer FAISS architecture:** Index mutations (`add_with_ids`) are dispatched as `index_add_task` to a dedicated Celery queue (`index_write`) configured with `concurrency=1`. Only one process ever writes to the index file. Search queries are read-only and available to all workers. See `docs/architecture.md` Section 13.
- `faiss_index_state` (D11) tracks the monotonic next-ID counter, vector count, checksum, and lock state after each index write.
- EXIF orientation correction is applied before resizing; without it, the same photo in portrait vs landscape produces different embeddings and pHashes, defeating duplicate detection.

---

## 10. Process 5.0 — Image Forensics Analysis

**Execution context:** Celery worker (parallel to Process 4.0)

```mermaid
flowchart TD
    IMG["Raw image binary\n(from D8)"]

    subgraph EXIF["EXIF Metadata Analysis"]
        E1["Parse EXIF headers\nusing Pillow ExifTags"]
        E2{"Camera make/model\npresent?"}
        E3["Check for editing software tags:\nPhotoshop · Canva · GIMP · Adobe"]
        E4["Check for GPS data\nor original timestamp"]
        E5["Assess metadata completeness:\ncompletely stripped EXIF is a\nweak indicator, not proof of fraud"]
    end

    subgraph ELA["Error Level Analysis"]
        L1["Re-save image at\nJPEG quality Q=90"]
        L2["Compute pixel-wise\nabsolute difference matrix:\nΔ = |original − resaved|"]
        L3["Compute ELA anomaly score:\nmean of top-5% Δ values\nnormalised to [0.0, 1.0]"]
        L4["High ELA in isolated regions\nmay indicate compositing.\nThis is a probabilistic indicator;\nnot conclusive evidence of fraud."]
    end

    SCORE["forensics_score = weighted average\nof EXIF flag count and ELA score\nOutput: 0.0 – 1.0"]
    NEXT["Pass forensics_score\n+ anomaly_flags to Process 8.0"]

    IMG --> E1 --> E2 --> E3 --> E4 --> E5
    IMG --> L1 --> L2 --> L3 --> L4

    E5 --> SCORE
    L4 --> SCORE
    SCORE --> NEXT
```

**Important limitations documented:**
- Missing EXIF data is common on legitimately edited product photos and is not by itself evidence of fraud.
- ELA has known false positives on images saved multiple times through legitimate workflows.
- The forensics signal carries the lowest weight (0.10) in risk aggregation precisely because of these limitations.

---

## 11. Process 5.0 — Image-to-Description Verification (★ PRIMARY CAPABILITY — CAP 1)

**Execution context:** Celery worker  
**Trigger:** Image-to-description verification step in `run_analysis_task`

This is the **primary detection function**. It compares each structured attribute claim in `Listing.attributes` (and inferred claims from the description prose) against the submitted images, producing per-attribute verdicts.

```mermaid
flowchart TD
    ATTRS["Listing.attributes JSONB\n+ title + description\n(from D2)"]
    IMAGES["Image binaries\n(from D8)"]

    PARSE["Parse structured attribute claims:\ne.g. condition='Brand New'\ncolour='Phantom Black'\naccessories=['charger','earphones']"]

    subgraph FOR_EACH["For each attribute claim"]
        EXTRACT["Extract visual features\nrelevant to this attribute\nusing CLIP zero-shot or VLM"]
        COMPARE["Compare claim vs visual evidence"]
        VERDICT{"Verdict?"}
        V1["CONSISTENT\nVisual evidence supports claim"]
        V2["CONTRADICTED\nVisual evidence conflicts with claim"]
        V3["NOT_VISIBLE\nInsufficient visual evidence"]
        V4["UNCERTAIN\nModel cannot reach reliable conclusion"]
        REGION["Identify bounding box region\nsupporting finding (if available)"]
    end

    EVIDENCE_ROW["CREATE Evidence row:\ncapability=DESCRIPTION_VERIFICATION\nattribute_name, claimed_value\nverdict, confidence\nobserved_description\ndiscrepancy_explanation\nimage_region_x/y/w/h\nlimitations"]

    NEXT["Pass description_verification signal\n(0.0–1.0) to Process 8.0"]

    ATTRS --> PARSE --> FOR_EACH
    IMAGES --> FOR_EACH
    VERDICT -->|"CONSISTENT"| V1 --> EVIDENCE_ROW
    VERDICT -->|"CONTRADICTED"| V2 --> REGION --> EVIDENCE_ROW
    VERDICT -->|"NOT_VISIBLE"| V3 --> EVIDENCE_ROW
    VERDICT -->|"UNCERTAIN"| V4 --> EVIDENCE_ROW
    COMPARE --> VERDICT
    EXTRACT --> COMPARE
    EVIDENCE_ROW --> NEXT
```

**Critical constraints:**
- `NOT_VISIBLE` does not mean the claim is false. It means the images do not provide visual evidence to verify or refute the claim.
- `CONTRADICTED` requires a minimum confidence threshold before being reported (calibrated on the calibration split).
- Photographs cannot establish hidden attributes (storage capacity, ownership, warranty status, internal condition).
- Every `CONTRADICTED` finding must include `discrepancy_explanation` and `limitations` fields.

**Current implementation note:** The `consistency_service.py` prototype produces a single CLIP cosine score for the whole listing. Full per-attribute verdict generation requires the extended `description_verifier.py` service (planned). Until that is implemented, the CLIP cosine score contributes to the `description_verification` signal using the normalisation formula in `docs/architecture.md` §10.5.

---

## 12. Process 6.0 (old 11) — Image-Text Consistency (CLIP coarse signal — CAP 1 prototype)

**Execution context:** Celery worker

```mermaid
flowchart TD
    CLIP_VEC["CLIP visual embedding\n512-dim unit vector\n(from Process 4.0)"]
    TEXT["Listing title + description\n(from D2)"]

    T1["Concatenate: title + ' ' + description"]
    T2["Truncate to 77 CLIP tokens"]
    T3["CLIP text encoder\n→ 512-dim text embedding"]
    T4["L2 normalise text vector"]

    COS["cosine_similarity =\ndot(image_vec, text_vec)\n(both unit-normalised)"]
    SCALE["Scale raw cosine similarity\nfrom [−1, 1] to [0.0, 1.0]:\nmismatch_score = (1 − cosine_similarity) / 2"]
    THRESH{"mismatch_score\n> calibrated_threshold τ_text?"}
    FLAG["Set text_mismatch_flag = True\nRecord clip_cosine_similarity in evidence"]
    PASS["Set text_mismatch_flag = False"]
    NEXT["Pass description_verification signal\n(CAP 1 score, from both the prototype\nCLIP path and per-attribute verdicts)\nto Process 8.0"]

    CLIP_VEC --> COS
    TEXT --> T1 --> T2 --> T3 --> T4 --> COS
    COS --> SCALE --> THRESH
    THRESH -->|"Yes (mismatch)"| FLAG --> NEXT
    THRESH -->|"No (consistent)"| PASS --> NEXT
```

**Calibration requirement:** The threshold `τ_text` must be determined empirically on a representative calibration dataset of Kenyan e-commerce listings (covering both English and Swahili text) before the system is used in production. CLIP's pre-training corpus is predominantly English; non-English descriptions systematically produce lower raw cosine scores that are unrelated to semantic fraud.

---

## 12. Process 7.0 — Seller Behaviour Analysis

**Execution context:** Celery worker

```mermaid
flowchart TD
    REF["seller_id from D2"]

    subgraph VELOCITY["Listing Velocity"]
        V1["COUNT listings by this seller\nin last 1 hour"]
        V2["COUNT listings by this seller\nin last 24 hours"]
        V3{"1h count > τ_velocity\n(initial: 10)"}
        V4["Set velocity_flag = True"]
        V5["Set velocity_flag = False"]
    end

    subgraph PRICE["Price Anomaly"]
        P1["SELECT price FROM listings\nWHERE category = this_category\nAND created_at > now() - 30 days"]
        P2["Compute rolling median\nand standard deviation"]
        P3["Z-score = (this_price − median)\n/ std_dev"]
        P4{"price < median × (1 − τ_price)\n(initial: 65% below median)"}
        P5["Set price_flag = True"]
        P6["Set price_flag = False"]
    end

    subgraph REUSE["Cross-Account Image Reuse"]
        R1["SELECT listing_id, seller_id\nFROM listing_images li\nJOIN listings l ON li.listing_id=l.id\nWHERE li.phash = this_phash\nAND l.seller_id != this_seller_id"]
        R2{"Match found\nacross different seller?"}
        R3["Set reuse_flag = True"]
        R4["Set reuse_flag = False"]
    end

    SCORE["behaviour_score =\n(velocity_flag × 0.4)\n+ (price_flag × 0.4)\n+ (reuse_flag × 0.2)\nOutput: 0.0 – 1.0"]
    NEXT["Pass behaviour_score\n+ flags to Process 8.0"]

    REF --> V1 --> V2 --> V3
    V3 -->|"Yes"| V4 --> SCORE
    V3 -->|"No"| V5 --> SCORE

    REF --> P1 --> P2 --> P3 --> P4
    P4 -->|"Yes"| P5 --> SCORE
    P4 -->|"No"| P6 --> SCORE

    REF --> R1 --> R2
    R2 -->|"Yes"| R3 --> SCORE
    R2 -->|"No"| R4 --> SCORE

    SCORE --> NEXT
```

---

## 13. Process 8.0 — Risk Aggregation & Evidence Building

**Execution context:** Celery worker (final step of `run_analysis_task`)

```mermaid
flowchart TD
    SIGNALS["Input signals (all 0.0–1.0):\n· description_verification (CAP 1)\n· image_similarity (CAP 4)\n· product_identification (CAP 2)\n· seller_behaviour (CAP 3)\n· forensics (CAP 5)\n· shared_intelligence (CAP 6)"]

    WEIGHTS["Load risk weights from D9\n(active ModelVersion.risk_weights):\ndescription: 0.30 · similarity: 0.20\nproduct_id: 0.15 · behaviour: 0.15\nforensics: 0.10 · intel: 0.10"]

    FORMULA["risk_score_raw =\n(0.30 × description_verification)\n+ (0.20 × image_similarity)\n+ (0.15 × product_identification)\n+ (0.15 × seller_behaviour)\n+ (0.10 × forensics)\n+ (0.10 × shared_intelligence)"]

    SCALE["risk_score = round(risk_score_raw × 100, 2)\nRange: 0.00 – 100.00"]

    TIER{"Determine risk tier"}
    LOW["risk_tier = LOW\nrecommendation = APPROVE"]
    MEDIUM["risk_tier = MEDIUM\nrecommendation = MANUAL_REVIEW"]
    HIGH["risk_tier = HIGH\nrecommendation = MANUAL_REVIEW\nor AUTO_HOLD"]

    EVIDENCE["Build Evidence records\nfor each active signal:\n· signal_type, confidence, details\n· matched_image_id if applicable"]

    WRITE_ASSESS["INSERT RiskAssessment\n(risk_score, risk_tier,\nsignal_scores, risk_config_snapshot,\nrecommendation, model_version_id)"]

    WRITE_EVID["INSERT Evidence records\n(one per active signal)"]

    UPDATE_LISTING["UPDATE Listing.status:\nLOW → ASSESSED\nMEDIUM/HIGH → FLAGGED"]

    UPDATE_JOB["UPDATE AnalysisJob\nstatus=COMPLETED\nassessment_id=new_assessment_id"]

    WEBHOOK["If platform.webhook_url set:\n1. Decrypt webhook_signing_secret from D1\n2. Sign payload with HMAC-SHA256\n3. INSERT WebhookDelivery record (D10)\n4. Dispatch deliver_webhook_task\nwith SSRF protection"]

    SIGNALS --> WEIGHTS --> FORMULA --> SCALE --> TIER
    TIER -->|"score < 35"| LOW
    TIER -->|"35 ≤ score < 70"| MEDIUM
    TIER -->|"score ≥ 70"| HIGH
    LOW --> EVIDENCE
    MEDIUM --> EVIDENCE
    HIGH --> EVIDENCE
    EVIDENCE --> WRITE_ASSESS --> WRITE_EVID
    WRITE_EVID --> UPDATE_LISTING --> UPDATE_JOB --> WEBHOOK
```

**Webhook signing note:** The outbound webhook is signed using the `encrypted_webhook_secret` stored in `platform_credentials` (D1), not the inbound API key. The inbound API key is stored only as an HMAC digest and cannot be recovered. The webhook signing secret is decrypted from `encrypted_webhook_secret` at delivery time. See `docs/api-specification.md` Section 7 and `docs/database-schema.md` Section 3.2 for the full specification.

**Important note on score interpretation:** The risk score is a weighted sum of normalised indicator signals. It is not a calibrated fraud probability. A score of 80 means the weighted signals are strongly unfavourable; it does not mean there is an 80% chance the listing is fraudulent. The score is an input to human moderator judgment, not a basis for automated punitive action.

---

## 14. Process 9.0 — Moderation Decision & Shared Intelligence

**Execution context:** Synchronous Django HTTP request  
**Trigger:** `POST /api/v1/moderation/decisions/` from an authenticated moderator

```mermaid
flowchart TD
    MOD_INPUT["Moderator submits:\nassessment_id · outcome\nnotes · add_to_intelligence"]

    AUTH_CHECK{"Is moderator\nauthorised for\nthis platform?"}
    DENY["Return 403\nPermission Denied"]

    WRITE_DEC["INSERT ModerationDecision\n(assessment_id, moderator_id,\noutcome, notes, decided_at)"]

    OUTCOME{"outcome?"}

    CONFIRMED["outcome = CONFIRMED_FRAUD"]
    DISMISSED["outcome = DISMISSED_LEGITIMATE\nor ESCALATED\nor NEEDS_MORE_EVIDENCE"]

    ADD_INTEL{"add_to_intelligence\n= true?"}

    INTEL_LOOP["For each ListingImage\nin the assessed listing:"]
    CHECK_DUP{"phash already\nin D7?"}
    SKIP["Skip duplicate\nintelligence record"]
    CREATE_INTEL["INSERT FraudIntelligenceRecord\n(phash, dhash, fraud_category,\nsource_platform_id, confirmed_at)\nNO PII stored"]

    UPDATE_LISTING["UPDATE Listing.status\nbased on outcome:\nCONFIRMED_FRAUD → REJECTED\nDISMISSED → APPROVED"]

    RESPOND["Return 201 Created\n{ decision_id, outcome,\nadded_to_intelligence,\nintel_records_created }"]

    MOD_INPUT --> AUTH_CHECK
    AUTH_CHECK -->|"Not authorised"| DENY
    AUTH_CHECK -->|"Authorised"| WRITE_DEC
    WRITE_DEC --> OUTCOME
    OUTCOME -->|"CONFIRMED_FRAUD"| CONFIRMED --> ADD_INTEL
    OUTCOME -->|"Other"| DISMISSED --> UPDATE_LISTING
    ADD_INTEL -->|"Yes"| INTEL_LOOP
    ADD_INTEL -->|"No"| UPDATE_LISTING
    INTEL_LOOP --> CHECK_DUP
    CHECK_DUP -->|"Already exists"| SKIP --> UPDATE_LISTING
    CHECK_DUP -->|"New"| CREATE_INTEL --> UPDATE_LISTING
    UPDATE_LISTING --> RESPOND
```

---

## 15. Data Flow Consistency Notes

The following cross-document consistency rules are enforced by this specification:

| DFD Process | Architecture Component | Database Tables | API Endpoint |
|---|---|---|---|
| P1 Authenticate & Receive | Django API + Platform API-Key Auth | `platforms`, `platform_credentials` (hashed_key), `sellers`, `listings` (+ `attributes`), `analysis_jobs` | `POST /api/v1/listings/` |
| P2 Image Ingestion | Django API + MinIO handler | `listing_images` (object_key, expires_at) | Part of `POST /api/v1/listings/` |
| P3 Fingerprinting | Celery worker, `phash_service.py` | `listing_images` (phash, dhash), `fraud_intel_records` | Async (polled via `GET /api/v1/jobs/{id}/`) |
| P4 Embedding + FAISS (CAP 4) | Celery worker, `embedding_service.py`, `vector_store.py`; `index_write` queue (concurrency=1) | `listing_images` (embedding_faiss_id), `faiss_index_state` | Async |
| **P5 Description Verification (★ CAP 1 PRIMARY)** | **Celery worker, `description_verifier.py` (planned); `consistency_service.py` (prototype)** | **`evidence` (capability=DESCRIPTION_VERIFICATION, attribute_name, verdict, image_region_*)** | **Async** |
| P6 Forensics (CAP 5) | Celery worker, `forensics_service.py` | Evidence JSONB details | Async |
| P7 Seller Behaviour (CAP 3) | Celery worker, `behavior_service.py` | Queries `listings`, `listing_images` | Async |
| P8 Risk Aggregation + Webhook | Celery worker, `risk_aggregator.py`, `evidence_builder.py`, `webhook_service.py` | `risk_assessments`, `evidence`, `analysis_jobs`, `webhook_deliveries` | Result at `GET /api/v1/assessments/{id}/`; delivery audit at `GET /api/v1/platforms/{id}/webhook-deliveries/` |
| P9 Moderation | Django API, `moderation` app | `moderation_decisions`, `fraud_intel_records` | `POST /api/v1/moderation/decisions/` |
| P10 Image Deletion (Celery Beat) | `purge_expired_images` task | `listing_images` (expires_at, storage_deleted_at, deletion_verified) | N/A (automated) |

**Data store to document cross-reference:**

| Store | Schema section | Architecture section | DFD processes |
|---|---|---|---|
| D1 Platforms & Credentials | §3.1, §3.2 | §8.2 | P1 |
| D2 Sellers & Listings | §3.4, §3.5, §3.6 | §8.3 | P1, P2, P3, P4, P7 |
| D3 Analysis Jobs | §3.7 | §8.3 | P1, P8 |
| D4 Vector Index | §7 | §8.9, §13 | P4 |
| D5 Risk & Evidence Log | §3.8, §3.9 | §8.11 | P8 |
| D6 Moderation Audit | §3.10 | §8.12 | P9 |
| D7 Shared Fraud Intelligence | §3.11 | §8.12 | P3, P9 |
| D8 Object Storage | §3.6 (object_key) | §8.10 | P2, P3 |
| D9 Model Registry | §3.12 | §8.11 | P4, P8 |
| D10 Webhook Delivery Log | §3.13 | §14.4 | P8 |
| D11 FAISS Index State | §3.14 | §13.3, §13.4 | P4 |
