# Evaluation & Performance Metrics Specification

**Project:** Image Similarity — AI-Powered Image Similarity and Cross-Platform Fraud Detection System for E-Commerce Security  
**Author:** Emmanuel Kibet (P01/0339/2023)  
**Document Version:** 2.3  

---

## 1. Purpose

This document defines the quantitative evaluation framework for the Image Similarity fraud detection system. It specifies the target performance metrics, mathematical formulations, latency measurement methodology, experimental dataset design, perturbation test matrix, and evaluation protocols for each major AI pipeline component, including all six capabilities.

**Primary capability note:** CAP 1 (Image-to-Description Verification) is the primary detection function and receives its own evaluation protocol in §6.0a. The existing evaluation methodology in §6.1–§6.6 covers the supporting capabilities (CAP 4, CAP 5, CAP 3, CAP 6).

**Important disclaimer:** All target figures in this document are design goals, not measured results. No benchmark has been run at the time of writing. Claims about system performance must cite actual experimental results from the evaluation scripts in `evaluation/benchmarks/`.

---

## 2. Target Performance Metrics

### 2.1 Detection Accuracy Targets

| Metric | Target | Measurement Scope |
|---|---|---|
| **Exact Duplicate Precision** | ≥ 99.0% | pHash Hamming distance ≤ 5 on uncompressed identical copies |
| **Near-Duplicate Recall (Transformed)** | ≥ 88.0% | Combined pHash + FAISS on cropped, rotated, and compressed variants |
| **CAP 1 Description Verification F1** | ≥ 80.0% | Per-attribute verdict accuracy (CONTRADICTED vs not-CONTRADICTED) on a labelled attribute dataset; measured on held-out test split |
| **Image-Text Consistency F1-Score** | ≥ 82.0% | CLIP cross-modal cosine similarity on deliberately mismatched listings (CAP 1 prototype signal) |
| **Overall System ROC-AUC** | ≥ 0.90 | End-to-end binary fraud/legitimate classification on 1,000 labelled listings |
| **False Positive Rate (FPR)** | ≤ 5.0% | Legitimate listings erroneously assessed as HIGH risk |
| **False Negative Rate (FNR)** | ≤ 10.0% | Fraudulent listings that receive LOW risk assessment |

These targets reflect academic research goals established before any experimental work. After evaluation, actual results must be reported alongside the targets. If a target is not met, the gap must be discussed, and potential improvements documented.

### 2.2 Latency Targets

The original single API latency target has been decomposed into five distinct measurements because they serve different purposes and are influenced by different system components.

| Latency Measure | Definition | Target |
|---|---|---|
| **API Submission Latency (P50)** | Time from client sending `POST /api/v1/listings/` to receiving the `202 Accepted` response. This covers authentication, validation, DB writes, and task enqueue only — not AI processing. | < 500 ms |
| **API Submission Latency (P95)** | 95th-percentile of the above under 10 concurrent submissions. | < 1,200 ms |
| **Image Fingerprinting Latency** | Time for `phash_service.py` to process a single image inside the Celery worker. Measured in isolation. | < 50 ms per image |
| **Vector Retrieval Latency** | Time for FAISS `index.search(v, k=10)` over the loaded in-memory index. Measured in isolation. | < 10 ms per query |
| **Background AI Processing Latency** | End-to-end Celery worker time from task pickup to `AnalysisJob.status=COMPLETED`, covering all six AI capability modules and database writes. Measured per listing (1 image). | < 60 s per listing |
| **End-to-End Assessment Latency** | Wall-clock time from client submission to webhook delivery or first successful `GET /api/v1/jobs/{id}/` returning `status=COMPLETED`. Includes queue wait time. | < 90 s per listing (at ≤ 5 concurrent submissions) |

**Measurement methodology:** API latency is measured from client dispatch to response delivery using `time.perf_counter()` in the benchmark runner or Locust's built-in timing. Background processing latency is measured as `AnalysisJob.completed_at − AnalysisJob.started_at`. Queue wait time is `AnalysisJob.started_at − AnalysisJob.queued_at`.

---

## 3. Mathematical Formulations

### 3.1 Confusion Matrix Terms

Given binary classification (fraud = positive, legitimate = negative):

| Actual \ Predicted | Predicted Fraud | Predicted Legitimate |
|---|---|---|
| **Actual Fraud** | True Positive (TP) | False Negative (FN) |
| **Actual Legitimate** | False Positive (FP) | True Negative (TN) |

### 3.2 Classification Metrics

**Precision (Positive Predictive Value):**

$$\text{Precision} = \frac{TP}{TP + FP}$$

Measures what fraction of listings flagged as fraud are actually fraudulent. Low precision means many legitimate sellers are wrongly flagged.

**Recall (Sensitivity / True Positive Rate):**

$$\text{Recall} = \frac{TP}{TP + FN}$$

Measures what fraction of truly fraudulent listings are detected. Low recall means fraudulent listings are escaping detection.

**F1-Score (Harmonic Mean of Precision and Recall):**

$$F_1 = 2 \cdot \frac{\text{Precision} \cdot \text{Recall}}{\text{Precision} + \text{Recall}}$$

Used as the primary metric for image-text consistency evaluation, where both precision and recall matter for usability.

**False Positive Rate:**

$$\text{FPR} = \frac{FP}{FP + TN}$$

Fraction of legitimate listings wrongly flagged. Must remain ≤ 5% to avoid unacceptably high moderator burden.

**False Negative Rate (Miss Rate):**

$$\text{FNR} = \frac{FN}{TP + FN}$$

Fraction of fraudulent listings that evade detection. Must remain ≤ 10%.

### 3.3 Receiver Operating Characteristic (ROC-AUC)

$$\text{AUC} = \int_{0}^{1} \text{TPR}(\text{FPR})\, d(\text{FPR})$$

The ROC curve plots the True Positive Rate (Recall) against the False Positive Rate at every classification threshold τ ∈ [0, 1]. AUC = 1.0 represents a perfect classifier; AUC = 0.5 represents random guessing.

For the system evaluation, the risk score (0.0–100.0) is normalised to [0, 1] and treated as the classifier output. The scikit-learn function `roc_auc_score` is used to compute this metric on the held-out test set.

### 3.4 Hamming Distance for pHash Similarity

$$d_H(h_1, h_2) = \text{popcount}(h_1 \oplus h_2)$$

Where `popcount` counts the number of set bits in the XOR of two 64-bit hashes. A distance of 0 means the images are perceptually identical. The initial near-duplicate threshold is τ = 10. **Threshold calibration must be performed exclusively on the 700-listing calibration split.** The held-out test split must not be examined or used during threshold selection.

### 3.5 Cosine Similarity for Embedding Search

$$\text{cosine}(u, v) = \frac{u \cdot v}{\|u\|_2 \cdot \|v\|_2}$$

Because all stored vectors are L2-normalised to unit length before insertion into FAISS (`||v||₂ = 1`), cosine similarity equals the inner product:

$$\text{cosine}(u, v) = u \cdot v \quad \text{(when } \|u\|_2 = \|v\|_2 = 1\text{)}$$

This is why `IndexFlatIP` (inner product) produces cosine similarity results without additional normalisation at search time.

### 3.6 Risk Aggregation Formula

$$S_{\text{raw}} = 0.30 \cdot s_{\text{description}} + 0.20 \cdot s_{\text{similarity}} + 0.15 \cdot s_{\text{product\_id}} + 0.15 \cdot s_{\text{behaviour}} + 0.10 \cdot s_{\text{forensics}} + 0.10 \cdot s_{\text{intel}}$$

$$\text{risk\_score} = \text{round}(S_{\text{raw}} \times 100,\ 2) \in [0.00,\ 100.00]$$

Where each signal $s_i \in [0.0, 1.0]$ and the six weights sum to 1.0. The formula produces a risk indicator, not a fraud probability. (Historical note: the original five-signal prototype used weights 0.35/0.25/0.15/0.15/0.10; the six-capability redesign redistributes these — see `docs/capabilities.md` §9.2.)

---

## 4. Dataset Design

### 4.0 Terminology: Training vs. Calibration vs. Testing

This project does not train neural network weights from scratch. ResNet-50 and CLIP are used as pre-trained feature extractors with frozen weights. The vocabulary is therefore:

| Term | Definition in this project |
|---|---|
| **Training** | Not applicable for model weights. ResNet-50 and CLIP weights are pre-trained on ImageNet and LAION respectively and are not fine-tuned. |
| **Calibration** | Using the 700-listing calibration split to select decision thresholds (τ for pHash, θ for FAISS cosine similarity, τ_text for CLIP text-image, τ_risk for the overall risk score) and to select behaviour sub-signal weights. No test-set data is used during this phase. |
| **Testing** | Running the pipeline with locked thresholds against the 300-listing held-out test split to produce the final reported metrics. This happens once and the results are reported as-is. |

If any threshold is adjusted after examining test-set predictions, the reported results are invalidated. This would constitute data leakage and must not occur.

### 4.1 Dataset Partitioning

The evaluation dataset is constructed and split before any calibration work begins. The split is performed at the **image family** level, not at the individual listing level, to prevent data leakage from transformed image variants.

For each split, the dataset has a **gallery/query structure** mirroring the production retrieval task:

| Role | Contents | Purpose |
|---|---|---|
| **Gallery** | The original (unperturbed) images of the split | Indexed into FAISS — simulates previously-seen legitimate listings |
| **Query** | The perturbed / fraudulent variants of the *same split's* gallery images | Searched against the gallery — simulates a fraudster submitting a modified copy |

The gallery of the **test split** is what the FAISS index contains during final evaluation. Test queries are matched against the test gallery. Because families do not cross splits, a test query's original is guaranteed to be in the test gallery — the retrieval task is well-formed without leakage from the calibration split.

| Split | Size | Purpose |
|---|---|---|
| **Calibration** | ~700 listings (70%) | Threshold calibration only. No test-set data may be accessed during this phase. |
| **Held-Out Test** | ~300 listings (30%) | Final evaluation. Locked until all thresholds are committed to `thresholds.json`. |

**Exact allocation note:** If family-level grouping makes an exact 700/300 split impossible (family sizes do not divide evenly), the actual allocation is documented in `labels.json` (e.g. 684/316) and the reason recorded. The split must remain approximately 70/30 with stratified fraud sub-category proportions in both splits.

**Critical rule:** Calibration thresholds must be tuned using only the calibration split. Final metrics reported in the academic paper are computed exclusively on the held-out test split. Reporting test-set performance as if it were calibration performance inflates results and misrepresents the system's generalisation ability.

### 4.2 Group-Aware Splitting

Naively splitting individual listings into calibration and test sets creates data leakage when an original image and its perturbed variants end up in different splits. If the original image is in the calibration set and a cropped variant is in the test set, the FAISS index (built on calibration data) already contains the original embedding, making the test query trivially easy.

**Group-aware split procedure:**

1. Assign each **base image** a unique `image_family_id` before generating any variants.
2. Assign all perturbed variants of a base image the same `image_family_id` as the original.
3. Perform the 70/30 split at the `image_family_id` level using stratified sampling (preserving the fraud sub-category proportions in each split).
4. All listings that share an `image_family_id` are assigned to the same split, regardless of how many listings they appear in.
5. Record the split assignment in `evaluation/datasets/labels.json` alongside each listing's `image_family_id`.

**Gallery/query structure per split:**

For each split, the FAISS index contains only the **original (unperturbed)** images of that split — these form the gallery. The perturbed derivatives and fraudulent variants of that split form the query set. This mirrors the production retrieval task: the gallery simulates previously-seen legitimate listings; queries simulate a fraudster submitting a modified copy.

**Critical — FAISS index rebuild between phases:** The calibration phase builds a FAISS index from calibration-split gallery originals and uses it for threshold calibration. Before final evaluation, **this index must be cleared and rebuilt** using only test-split gallery originals. The database must also be reset (all `AnalysisJob`, `RiskAssessment`, and `Evidence` rows from calibration runs deleted) so the evidence store does not contain calibration artefacts. The `evaluation/benchmarks/reset_for_test.py` script performs these steps. Without resetting, test queries find calibration-split matches and produce inflated recall scores.

**Exact allocation note:** Family-level grouping makes an exact 700/300 split unlikely (family sizes do not divide evenly by definition). The actual allocation is recorded in `labels.json` after the split (e.g. 684/316) and must be reported alongside results. The split must maintain approximately 70/30 with stratified fraud sub-category proportions in both halves. All acceptance criteria that name "300 listings" or "700 listings" should be read as "the test split" or "the calibration split".

| Class | Target Proportion | Description |
|---|---|---|
| **Legitimate (Negative)** | 70% | Real product listings with matching images, accurate titles, and normal pricing |
| **Fraudulent (Positive)** | 30% | Synthetic and real examples of stolen images, mismatched descriptions, extreme pricing |

The 30% fraud prevalence is higher than real-world rates but is set intentionally to provide sufficient positive examples for statistical analysis at this dataset size.

### 4.4 Fraud Sub-Categories in Dataset

| Fraud Type | Count (approx.) | Primary Detection Signal |
|---|---|---|
| Exact duplicate image | 50 | pHash (Hamming ≤ 5) |
| Near-duplicate (crop/resize) | 60 | FAISS embedding similarity |
| Near-duplicate (rotation/noise) | 40 | FAISS embedding similarity |
| Near-duplicate (compression) | 40 | pHash + ELA |
| Stolen image with edited watermark | 30 | FAISS + Forensics |
| Image-description mismatch | 60 | CLIP text-image consistency |
| Price anomaly only | 20 | Seller behaviour |
| Multi-signal combined fraud | 0 (computed from above) | Risk aggregation |

### 4.6 Benchmark Evaluation Procedure — Validation Gaps

The following must be addressed before the benchmark produces valid results (see also §8 Benchmark Execution Protocol):

1. **Gallery loading order:** Gallery originals must be indexed into FAISS **before** queries are submitted. The benchmark runner loads the gallery in `image_family_id` order first, then submits query variants. The order is recorded in the manifest so it is reproducible.
2. **Velocity flag interference:** The benchmark submits 700 listings in a short window over a small number of seller accounts. This trips the velocity flag (>10/hr) on otherwise legitimate sellers and inflates false positives. Resolution: use `THROTTLE_PLATFORM_PER_MIN = 600` in the benchmark environment and allocate at least one seller account per 10 listings to distribute velocity.
3. **Rate limiting:** 60 requests/min per key, combined with polling (each `GET /jobs/{id}/` counts), throttles a 700-listing calibration run. Use multiple platform API keys or raise `THROTTLE_PLATFORM_PER_MIN` for the benchmark environment.
4. **Intel repository:** `fraud_intel_records` is empty at evaluation start, so the `shared_intelligence` signal (weight 0.25) is always 0.0 and the maximum achievable score is 75.0. This is the **correct evaluation design** — the intel repository is populated only by human decisions, so it is legitimately empty at first run. Report maximum achievable score (75 when intel is empty) and actual achieved score separately. τ_risk calibration must account for this.
5. **Score ceiling for exact duplicates:** An exact duplicate with no intel match scores at most 35.0 (visual only) → MEDIUM — never HIGH. This is the expected system behaviour. The robustness report must state which score tier each attack type produces, not just detection rate.
6. **Exact test split size:** Replace all hard-coded "300 listings" in scripts with `len(test_split)` from `labels.json`.

---

The following perturbations are systematically applied to base images to generate fraudster-simulation test variants. Each perturbation category is evaluated independently to understand individual signal robustness.

| Transformation Category | Applied Parameters | Primary Signal Under Test | Expected Behaviour |
|---|---|---|---|
| **Bounding-box crop** | 10%, 20%, 30%, 40% crop from centre or corners | pHash and FAISS embeddings | pHash expected to degrade at >20% crop; FAISS embeddings expected to remain robust |
| **Aspect-ratio resize** | Downscale to 50%, 75%; non-uniform horizontal/vertical stretch | pHash scale invariance | pHash relatively robust to uniform scale; may degrade under non-uniform stretch |
| **Rotation** | ±5°, ±15°; horizontal flip | Deep embeddings (rotational invariance) | FAISS embeddings expected to handle small rotations; large rotations may challenge both signals |
| **JPEG re-compression** | Quality Q=70, Q=50, Q=30 | pHash and ELA | pHash expected to survive Q=70; ELA sensitivity tested across quality levels |
| **Visual element injection** | Watermark text overlay; simulated coloured border frame | Forensics + FAISS | Tests robustness of FAISS embeddings and ELA anomaly detection |
| **Colour-space manipulation** | Brightness ±30%, hue shift ±20°, saturation ×0.5 | FAISS embeddings (colour invariance) | CLIP and ResNet embeddings expected to be partially invariant to colour shifts |
| **Deceptive description pairing** | Correct image with deliberately incorrect title/description | CLIP image-text consistency | Consistency module directly targeted |

For each perturbation, the test reports:
- Detection rate (% of perturbed variants correctly identified as near-duplicate)
- Signal responsible for the detection
- Failure threshold (at what perturbation level does detection drop below 80%)

---

## 6. Evaluation Methodology by Component

### 6.0a Capability 1 — Image-to-Description Verification (PRIMARY)

**Purpose:** Measure how accurately the system identifies when a specific listing attribute claim is CONTRADICTED by the submitted images, while correctly classifying CONSISTENT and NOT_VISIBLE attributes.

**Dataset requirements:** A labelled attribute dataset is needed in addition to the main listing dataset. For each listing in the evaluation set:
- Annotate each attribute (condition, colour, brand, model, accessories) with a human-assigned ground-truth verdict: CONSISTENT / CONTRADICTED / NOT_VISIBLE / UNCERTAIN.
- For CONTRADICTED attributes, record which image region shows the evidence.
- This annotation must be done independently of the system's output.

**Protocol:**
1. Run the description verification pipeline on the calibration split's attribute claims.
2. For each attribute claim, compare the system verdict against the human-assigned ground truth.
3. Compute confusion matrix across verdict classes.
4. Focus primary metric on binary CONTRADICTED (positive) vs not-CONTRADICTED (negative): Precision, Recall, F1.
5. Lock the confidence threshold at which CONTRADICTED is reported (from calibration).
6. Apply to the held-out test split and report F1 ≥ 80%.

**Limitations to report:**
- If `Listing.attributes` is empty (no structured attributes submitted), CAP 1 falls back to the CLIP coarse score. Measure separately for structured vs unstructured submissions.
- Language: report English-only and Swahili-only subsets separately.
- NOT_VISIBLE rate: report the proportion of claims that could not be verified visually (high NOT_VISIBLE rates indicate the need for submission guidelines encouraging informative photographs).

**Metrics:** Precision, Recall, F1 for CONTRADICTED class. Accuracy per verdict class. NOT_VISIBLE rate per attribute type.

---

### 6.0b Capability 2 — Product Identification

**Purpose:** Measure product category and model identification accuracy.

**Protocol:** Use a product category/model labelled subset of the evaluation images. Measure top-1 and top-5 accuracy for category classification and model identification. Report limitations for visually similar models.

---

### 6.1 Perceptual Hashing (pHash / dHash)

**Protocol:**
1. From the Day 18 calibration-split dataset, select the perturbed variants corresponding to the four perturbation categories (crop, resize, compression, injection) covering all intensities — this is the pHash sub-protocol subset, approximately 200 variants from ~50 calibration-split base images.
2. For each variant, compute Hamming distance to the **calibration gallery** pHash of the same `image_family_id`'s original.
3. Classify as "detected" if distance ≤ τ.
4. Sweep τ from 0 to 20 and plot precision-recall curve on the **calibration split only**.
5. Report the τ value that achieves ≥ 99% precision at the highest recall.
6. Lock τ in `thresholds.json`. The final precision must be ≥ 99% at τ = 5 for exact duplicates when measured on the **held-out test set**.

**Metrics:** Precision, Recall, F1 at selected τ. Precision must meet ≥ 99% at τ = 5 for exact duplicates.

---

### 6.2 Deep Embedding Similarity (ResNet-50 / FAISS)

**Protocol:**
1. Build a FAISS `IndexIDMap2(IndexFlatIP(2048))` index from the **calibration gallery** images (during calibration) or the **test gallery** images (during final evaluation).
2. For each perturbed query variant, run `index.search(v, k=10)`.
3. Mark as "detected" if the cosine similarity to any returned gallery entry ≥ θ (sweep θ from 0.6 to 0.99) **and** the returned entry belongs to the same image family as the query.
4. Report precision and recall at each θ value.

**Retrieval ground truth:** A query is a positive match if and only if the top-k results contain at least one gallery image from the same `image_family_id`. Results from other families are false positives regardless of similarity score.

**Metrics:** Precision, Recall, F1 at the selected θ. Additionally, because retrieval quality matters beyond a single binary decision:
- **Precision@K** (K=10): fraction of the top-10 returned neighbours that belong to the query's true family.
- **Recall@K** (K=10): fraction of same-family gallery images found within the top-10.
- **Mean Average Precision (MAP)** across all queries: summarises ranking quality across the whole query set.

Near-duplicate recall ≥ 88% at the operational θ remains the primary target.

---

### 6.3 Image-Text Consistency (CLIP)

**Dataset source:** The image-text consistency sub-protocol uses the 60 `image-description-mismatch` listings from `labels.json` plus an equal number of legitimate listings with matching descriptions, all drawn from the **calibration split** (family-based). This avoids defining a separate 300-pair dataset with its own split (which would create a third split with its own leakage risk).

**Protocol:**
1. For each calibration-split listing in both classes, compute CLIP cosine similarity between the primary image (sort_order=0) and the listing text using the `text_score` formula from `architecture.md` §10.6a.
2. Sweep `c_hi` from 0.20 to 0.40 and `c_lo` from 0.10 to 0.25 on the calibration split to maximise F1.
3. Lock the selected `c_hi` / `c_lo` values in `ModelVersion.thresholds` and `thresholds.json`.
4. Apply to the test-split listings and report F1.

**Metrics:** F1-Score ≥ 82%, Precision, Recall on the held-out test split. Report the distribution of CLIP raw cosine scores for both classes to show empirical separation quality. Report English-only and Swahili-only subsets separately if present.

---

### 6.4 Image Forensics (ELA)

**Protocol:**
1. Collect 100 unedited product images (ELA should be low) and 50 composited images known to have been digitally spliced.
2. Compute ELA anomaly scores.
3. Report the distribution of scores for each class.
4. Because ELA is used only as a contributing signal (weight 0.10), report its standalone AUC on this sub-dataset, not as a primary metric.

**Metrics:** AUC on the forensics sub-dataset. Note that standalone AUC < 0.70 is expected and acceptable, given ELA's role as one input signal among five.

---

### 6.5 Seller Behaviour

**Protocol:**
1. Simulate 50 seller accounts with normal listing patterns and 25 accounts with anomalous patterns (burst velocity, extreme pricing, cross-account image reuse).
2. Submit simulated listing streams through the API.
3. Record the behaviour scores produced by the system.
4. Report the detection rate for each anomaly type independently.

**Metrics:** Per-signal detection rate (velocity, price anomaly, cross-account reuse). Report false trigger rates on normal seller accounts.

---

### 6.6 Risk Aggregation (End-to-End)

**Protocol:**
1. Run the complete pipeline on the 300-listing held-out test set.
2. Record the final risk score for each listing.
3. Apply threshold τ_risk (sweep from 30 to 80) to classify listings as fraud or legitimate.
4. Compute confusion matrix, Precision, Recall, FPR, FNR, F1, and ROC-AUC.
5. Report the τ_risk that minimises FPR while maintaining FNR ≤ 10%.

**Metrics:** ROC-AUC ≥ 0.90, FPR ≤ 5%, FNR ≤ 10% at the selected operational threshold.

---

## 7. Load & Concurrency Testing

**Tool:** Locust (Python-based load testing framework)  
**Scenario:** 20 concurrent virtual platforms each submitting a listing with 2 images simultaneously.

| Measurement | Target |
|---|---|
| API Submission P50 latency under 20 concurrent users | < 500 ms |
| API Submission P95 latency under 20 concurrent users | < 1,200 ms |
| Zero HTTP 5xx errors under 20 concurrent users | Required |
| Celery queue depth does not grow unboundedly | Required (bounded by worker count × processing time) |

Load testing results are distinct from AI accuracy results. Load tests measure the operational viability of the API and infrastructure, not the detection quality of the AI pipeline.

---

## 8. Benchmark Execution Protocol

### Phase 1 — Dataset Preparation (before any calibration)
1. Acquire 500+ base product images from open-licence sources across electronics, apparel, and footwear categories.
2. Assign each base image a unique `image_family_id`.
3. Run the perturbation generator (`evaluation/benchmarks/perturbation_generator.py`) to produce transformed variants; each variant inherits the `image_family_id` of its base image.
4. Run the synthetic data generator to pair images with matching and mismatched descriptions; all derivatives of the same base image share its `image_family_id`.
5. Assign fraud/legitimate labels; record labels and `image_family_id` in the manifest (`evaluation/datasets/labels.json`).
6. Perform **group-aware** train/test split (70/30) at the `image_family_id` level using stratified sampling. Commit the split assignment to `labels.json`. Do not examine test-set labels during calibration.

### Phase 2 — Calibration (calibration split **only**)
1. Build the FAISS index using only calibration-split original images (the gallery).
2. Run each AI module independently on the calibration split.
3. Sweep decision thresholds and plot precision-recall curves.
4. Select operational thresholds (τ_phash, τ_intel, θ_lo, c_hi, c_lo, τ_risk, τ_hold, τ_velocity, τ_price, E_SCALE).
5. Write the selected thresholds to **both** `evaluation/benchmarks/thresholds.json` (evaluation artefact) **and** a Django fixture or data migration that updates `ModelVersion.thresholds` in the running database. Services read thresholds from `ModelVersion.thresholds` at runtime — never from the JSON file. The JSON file is the audit trail and reproducibility record.
6. **Do not look at test-split labels or run any evaluation step on the test split during this phase.**

### Phase 3 — Final Evaluation (held-out test split)
1. Run the full pipeline on the 300-listing held-out test set using the locked thresholds from Phase 2.
2. Record all predictions and risk scores.
3. Compute confusion matrix and all classification metrics using `evaluation/benchmarks/evaluate.py`.
4. Record latency measurements at each stage.

### Phase 4 — Reporting
1. Generate ROC curve and precision-recall curve plots.
2. Produce the transformation robustness breakdown table (recall per perturbation category).
3. Document the final results against targets in the academic report.
4. If a target is not achieved, document the gap and discuss its cause.

---

## 9. Transformation Robustness Reporting Template

This table must be completed with actual experimental results during Week 10.

| Transformation | Intensity | pHash Detection (%) | FAISS Detection (%) | Combined (%) |
|---|---|---|---|---|
| Crop | 10% | TBD | TBD | TBD |
| Crop | 20% | TBD | TBD | TBD |
| Crop | 30% | TBD | TBD | TBD |
| Crop | 40% | TBD | TBD | TBD |
| Resize (uniform) | 75% | TBD | TBD | TBD |
| Resize (uniform) | 50% | TBD | TBD | TBD |
| Resize (non-uniform stretch) | Horizontal ×1.3 | TBD | TBD | TBD |
| Rotation | ±5° | TBD | TBD | TBD |
| Rotation | ±15° | TBD | TBD | TBD |
| Horizontal flip | — | TBD | TBD | TBD |
| JPEG Q=70 | — | TBD | TBD | TBD |
| JPEG Q=50 | — | TBD | TBD | TBD |
| JPEG Q=30 | — | TBD | TBD | TBD |
| Watermark overlay | — | TBD | TBD | TBD |
| Border frame injection | — | TBD | TBD | TBD |
| Colour: brightness | +30% | TBD | TBD | TBD |
| Colour: brightness | −30% | TBD | TBD | TBD |
| Colour: hue shift | +20° | TBD | TBD | TBD |
| Colour: saturation | ×0.5 | TBD | TBD | TBD |

TBD = To Be Determined through experimental evaluation.

---

## 10. Evaluation Tools

| Tool | Purpose |
|---|---|
| `scikit-learn` | `roc_auc_score`, `confusion_matrix`, `classification_report`, `precision_recall_curve` |
| `matplotlib` / `seaborn` | ROC curve, PR curve, and distribution plots |
| Locust | API load testing and latency measurement |
| `time.perf_counter()` | Fine-grained in-process latency measurement |
| `evaluation/benchmarks/benchmark_runner.py` | Automated pipeline execution on labelled dataset |
| `evaluation/benchmarks/evaluate.py` | Metric calculation and report generation |
| `evaluation/benchmarks/perturbation_generator.py` | Image transformation pipeline |
| `evaluation/benchmarks/thresholds.json` | Locked calibration threshold values (committed to repo) |
