# Evaluation & Performance Metrics Specification

**Project:** Image Similarity — AI-Powered Image Similarity and Cross-Platform Fraud Detection System for E-Commerce Security  
**Author:** Emmanuel Kibet (P01/0339/2023)  
**Document Version:** 2.0  

---

## 1. Purpose

This document defines the quantitative evaluation framework for the Image Similarity fraud detection system. It specifies the target performance metrics, mathematical formulations, latency measurement methodology, experimental dataset design, perturbation test matrix, and evaluation protocols for each major AI pipeline component.

**Important disclaimer:** All target figures in this document are design goals, not measured results. No benchmark has been run at the time of writing. Claims about system performance must cite actual experimental results from the evaluation scripts in `evaluation/benchmarks/`.

---

## 2. Target Performance Metrics

### 2.1 Detection Accuracy Targets

| Metric | Target | Measurement Scope |
|---|---|---|
| **Exact Duplicate Precision** | ≥ 99.0% | pHash Hamming distance ≤ 5 on uncompressed identical copies |
| **Near-Duplicate Recall (Transformed)** | ≥ 88.0% | Combined pHash + FAISS on cropped, rotated, and compressed variants |
| **Image-Text Consistency F1-Score** | ≥ 82.0% | CLIP cross-modal cosine similarity on deliberately mismatched listings |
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
| **Background AI Processing Latency** | End-to-end Celery worker time from task pickup to `AnalysisJob.status=COMPLETED`, covering all five AI modules and database writes. Measured per listing (1 image). | < 60 s per listing |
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

Where `popcount` counts the number of set bits in the XOR of two 64-bit hashes. A distance of 0 means the images are perceptually identical. The initial near-duplicate threshold is τ = 10. Threshold calibration must be performed on the held-out dataset to balance precision and recall.

### 3.5 Cosine Similarity for Embedding Search

$$\text{cosine}(u, v) = \frac{u \cdot v}{\|u\|_2 \cdot \|v\|_2}$$

Because all stored vectors are L2-normalised to unit length before insertion into FAISS (`||v||₂ = 1`), cosine similarity equals the inner product:

$$\text{cosine}(u, v) = u \cdot v \quad \text{(when } \|u\|_2 = \|v\|_2 = 1\text{)}$$

This is why `IndexFlatIP` (inner product) produces cosine similarity results without additional normalisation at search time.

### 3.6 Risk Aggregation Formula

$$S_{\text{raw}} = 0.35 \cdot s_{\text{visual}} + 0.25 \cdot s_{\text{intel}} + 0.15 \cdot s_{\text{behaviour}} + 0.15 \cdot s_{\text{text}} + 0.10 \cdot s_{\text{forensics}}$$

$$\text{risk\_score} = \text{round}(S_{\text{raw}} \times 100,\ 2) \in [0.00,\ 100.00]$$

Where each signal $s_i \in [0.0, 1.0]$ and the weights sum to 1.0. The formula produces a risk indicator, not a fraud probability.

---

## 4. Dataset Design

### 4.1 Dataset Partitioning

The evaluation dataset must be constructed before any model calibration is performed. The dataset is split as follows:

| Split | Size | Purpose |
|---|---|---|
| **Calibration / Training** | 700 listings (70%) | Threshold calibration for pHash τ, CLIP τ_text, risk tier boundaries. Parameter tuning. |
| **Held-Out Test** | 300 listings (30%) | Final evaluation. Must not be examined or used during calibration. |

**Critical rule:** Calibration thresholds and risk weights must be tuned using only the calibration split. Final metrics reported in the academic paper must be computed exclusively on the held-out test split. Reporting test-set performance as if it were validation performance inflates results.

### 4.2 Class Distribution

| Class | Target Proportion | Description |
|---|---|---|
| **Legitimate (Negative)** | 70% | Real product listings with matching images, accurate titles, and normal pricing |
| **Fraudulent (Positive)** | 30% | Synthetic and real examples of stolen images, mismatched descriptions, extreme pricing |

The 30% fraud prevalence is higher than real-world rates but is set intentionally to provide sufficient positive examples for statistical analysis at this dataset size.

### 4.3 Fraud Sub-Categories in Dataset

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

---

## 5. Image Perturbation Test Matrix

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

### 6.1 Perceptual Hashing (pHash / dHash)

**Protocol:**
1. Generate 200 perturbed variants from 50 base images (4 perturbation categories, varied intensities).
2. For each variant, compute Hamming distance to the base image's stored pHash.
3. Classify as "detected" if distance ≤ τ.
4. Sweep τ from 0 to 20 and plot precision-recall curve.
5. Report the τ value that achieves ≥ 99% precision at the highest recall.

**Metrics:** Precision, Recall, F1 at selected τ. Precision must meet ≥ 99% at τ = 5 for exact duplicates.

---

### 6.2 Deep Embedding Similarity (ResNet-50 / FAISS)

**Protocol:**
1. Build a FAISS index from 1,000 base listing images.
2. For each of 500 perturbed variants, run `index.search(v, k=10)`.
3. Mark as "detected" if the cosine similarity to any returned result ≥ θ (sweep θ from 0.6 to 0.99).
4. Report precision and recall at each θ value.
5. Compare ResNet-50 and CLIP retrieval performance separately.

**Metrics:** Precision, Recall, F1 at the selected θ. Near-duplicate recall ≥ 88% at the operational θ.

---

### 6.3 Image-Text Consistency (CLIP)

**Protocol:**
1. Collect 200 legitimate listing pairs (image + correct description) and 100 deliberately mismatched pairs.
2. Compute CLIP cosine similarity for all 300 pairs.
3. Sweep the mismatch threshold τ_text across the calibration set.
4. Report F1 on the held-out test set at the calibrated τ_text.

**Metrics:** F1-Score ≥ 82%, Precision, Recall. Report the distribution of CLIP scores for legitimate versus mismatched pairs to visualise separation quality.

**Language note:** Report separately on English-language descriptions and Swahili-language descriptions if the dataset includes both. The gap between languages indicates whether additional calibration is needed.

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
2. Run the perturbation generator (`evaluation/benchmarks/perturbation_generator.py`) to produce transformed variants.
3. Run the synthetic data generator to pair images with matching and mismatched descriptions.
4. Assign fraud/legitimate labels; record labels in a manifest CSV (`evaluation/datasets/labels.csv`).
5. Perform train/test split (70/30) and lock the test set. Do not examine test-set labels during calibration.

### Phase 2 — Calibration (calibration split only)
1. Run each AI module independently on the calibration split.
2. Sweep decision thresholds and plot precision-recall curves.
3. Select operational thresholds (τ for pHash, θ for FAISS cosine, τ_text for CLIP, τ_risk for overall risk score).
4. Record all selected thresholds in `evaluation/benchmarks/thresholds.json`.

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
| Resize | 75% | TBD | TBD | TBD |
| Resize | 50% | TBD | TBD | TBD |
| Rotation | ±5° | TBD | TBD | TBD |
| Rotation | ±15° | TBD | TBD | TBD |
| JPEG Q=70 | — | TBD | TBD | TBD |
| JPEG Q=50 | — | TBD | TBD | TBD |
| JPEG Q=30 | — | TBD | TBD | TBD |
| Watermark overlay | — | TBD | TBD | TBD |
| Colour shift | Brightness ±30% | TBD | TBD | TBD |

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
