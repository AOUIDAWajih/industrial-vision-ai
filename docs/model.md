# Model methodology

Status: **phase 3 complete.** Five candidates fitted and evaluated on `validation`, one
selected (section 7) and evaluated once on `test` (section 8), exported to ONNX and
measured under hosting-like limits (section 9). Every figure in this document comes from a
run whose report is in [`ml/experiments/`](../ml/experiments/).

## 1. Dataset - measured facts

Source: MVTec AD, category `metal_nut` (CC BY-NC-SA 4.0). All figures below come from
[`ml/scripts/inspect_dataset.py`](../ml/scripts/inspect_dataset.py); the full report is
[`ml/experiments/dataset_report_metal_nut.json`](../ml/experiments/dataset_report_metal_nut.json).

| Split | good | bent | color | flip | scratch | Total |
|---|---:|---:|---:|---:|---:|---:|
| train | 220 | - | - | - | - | 220 |
| test | 22 | 25 | 22 | 23 | 23 | 115 |

* Every image is 700 × 700 RGB.
* Each of the 93 defective test images has one binary mask (8-bit, values 0/255, same size
  as the image). No mask is missing, none is orphaned; defect-free images have no mask.
* No exact (byte-identical) duplicate exists between train and test.
* Annotations are **pixel masks only**: no bounding boxes and no instance labels.

Ground-truth mask statistics (fraction of the image covered, connected components):

| Defect | Mean area | Min - max area | Components (mean, max) | Largest box (median w × h, px) |
|---|---:|---:|---:|---:|
| bent | 2.0 % | 0.7 - 4.7 % | 1.4, 4 | 116 × 123 |
| color | 2.4 % | 0.4 - 6.6 % | 1.4, 7 | 133 × 129 |
| flip | 48.2 % | 47.9 - 48.7 % | 1.0, 1 | 621 × 623 |
| scratch | 5.9 % | 1.9 - 12.3 % | 1.9, 4 | 260 × 204 |

![Samples](images/metal_nut_samples.jpg)

*Images: MVTec AD (metal_nut), © MVTec Software GmbH, CC BY-NC-SA 4.0.*

### Observations and their consequences

| Observation | Consequence for the system |
|---|---|
| Training data contains only defect-free parts | Supervised detection cannot be trained without using test images: unsupervised anomaly detection is the appropriate family |
| Nuts appear at arbitrary rotations, always centred on the same dark background with the same scale | The model must learn normal appearance across orientations (the 220 training images cover them); photos taken in other conditions are out of distribution |
| The nut fills up to ~90 % of the frame (flip boxes reach 629 px of 700) | The usual "resize 256 → centre-crop 224" preprocessing would cut off the tips, where `bent` defects are: **resize the full image, no crop** |
| `flip` (part upside down) is a *logical* anomaly: its mask is the whole part | Area or size rules are meaningless for it; the image-level score is what matters. Quality rules must not depend on mask area alone |
| `scratch` in this dataset means large surface damage, often split into 2 regions | "Number of defects" must count connected regions after thresholding, not images |
| `color` defects are small coloured stains with little texture change | A useful probe of whether features capture colour, not only structure |

## 2. Candidate approaches

| Approach | Needs defect labels | Localisation | CPU cost | Fit for this data |
|---|---|---|---|---|
| Supervised detection / segmentation (YOLO-seg, U-Net) | Yes, many | Boxes / masks | Low-medium | Poor: defects only in test; AGPL for Ultralytics |
| PaDiM (Gaussian per patch position) | No | Heatmap | Low | Assumes aligned parts; rotations weaken position-wise statistics |
| **PatchCore** (nearest-neighbour patch memory) | No | Heatmap | Medium (memory bank search) | Position-independent memory suits rotated parts; strong published results on MVTec |
| Reconstruction (autoencoders) | No | Heatmap | Medium | Generally weaker localisation, needs training |
| Student-teacher / EfficientAD | No | Heatmap | Training needs a GPU to be practical | Out of scope on this CPU-only machine |

**Baseline: PatchCore**, with PaDiM as a comparison. Two backbones were benchmarked
(a light ResNet-18 and the commonly used Wide-ResNet-50-2) to measure the trade-off
between accuracy, memory-bank size, RAM and CPU latency. The choice was made on
validation results with a rule fixed in advance, checked against deployment constraints,
then reported on the test split (sections 7 to 9).

PatchCore outputs an anomaly score per image and an anomaly map per pixel. It does **not**
classify defect types; the UI therefore reports "surface anomaly".

### Implementation: own PyTorch code instead of Anomalib

The phase 2 plan was to benchmark with Anomalib. Phase 3 implements PatchCore and PaDiM
directly in PyTorch ([`ml/anomaly/`](../ml/anomaly/)) instead:

* **Production without PyTorch.** Only the frozen feature extractor is exported to ONNX;
  the memory bank (PatchCore) or Gaussian parameters (PaDiM) are plain NumPy arrays scored
  in NumPy. Fitting a new part type (planned "train on your own part" feature) then only
  needs the ONNX extractor plus NumPy, which is not possible with Anomalib's
  Lightning-based pipeline.
* **Exact control of the protocol:** the versioned split, full-image resize (Anomalib's
  PatchCore defaults include a centre crop, which this dataset rules out), raw scores
  without built-in normalisation or thresholding.
* **Dependencies:** Anomalib 2.9 pulls Lightning, Kornia, timm, FrEIA, pandas,
  scikit-image and more into an environment that only needs PyTorch and torchvision.

Trade-off: no third-party reference implementation is used. Correctness rests on unit
tests of each component and on the evaluation itself; a cross-check against Anomalib on
the same split remains possible later.

## 3. Data split (no leakage)

Defined once in [`ml/splits/metal_nut_v1.json`](../ml/splits/metal_nut_v1.json) by
[`ml/scripts/make_splits.py`](../ml/scripts/make_splits.py) (seed 42, stratified by category):

| Split | Content | Used for |
|---|---|---|
| `fit` | 200 train/good | Building the PatchCore memory bank |
| `normal_holdout` | 20 train/good | Score normalisation and the "unsupported image" gate - never fitted on |
| `validation` | 56 test images (11 good, 12 bent, 11 color, 11 flip, 11 scratch) | Threshold selection, model and backbone choice |
| `test` | 59 test images (11 good, 13 bent, 11 color, 12 flip, 12 scratch) | Final metrics only |

Rules:

1. No decision (threshold, backbone, hyper-parameter) is ever taken on the `test` split.
2. `test` metrics are computed once per selected configuration and reported as they are.
3. Because the split is small, metrics are reported with bootstrap 95 % confidence
   intervals and per defect type.
4. Results are not directly comparable with papers that fit on all 220 training images
   and evaluate on all 115 test images; this difference is stated with every figure.

## 4. Metrics

| Level | Metric | Why |
|---|---|---|
| Image | AUROC | Threshold-free ranking quality of the anomaly score |
| Image | Decisions per defect type (3 statuses), defect escape rate, false reject rate, review rate | What the user actually experiences |
| Pixel | AUROC | Standard localisation metric |
| Region | AUPRO (per-region overlap) | Pixel AUROC is dominated by large defects (`flip`); AUPRO weighs small regions fairly |
| System | CPU latency per image (p50 / p95), peak RAM, artifact size | Deployment feasibility |

## 5. Protocol frozen before any evaluation

Written before the first validation score was computed. Two later additions, both made in
phase 3 and marked *(added in phase 3)*, concern how the last tie-break is measured and
how the single use of the test split is enforced. A third, *(added in phase 4)*, is a
numerical tolerance on the thresholds that changes no published decision.

**Preprocessing.** Full image resized to 256 × 256 (bilinear), ImageNet normalisation,
no crop. Pixel metrics are computed at 256 × 256 (masks resized with nearest neighbour).

**Candidates** ([`ml/anomaly/candidates.py`](../ml/anomaly/candidates.py)), backbones with
torchvision `IMAGENET1K_V1` weights, seed 0:

| Candidate | Features | Model |
|---|---|---|
| `patchcore-resnet18-10pct` | layer2 + layer3, 3×3 local average, 32 × 32 patches, 384-d | greedy coreset of 10 % of the 204 800 fit patches |
| `patchcore-resnet18-1pct` | same | first 1 % of the same greedy order |
| `patchcore-wide_resnet50_2-10pct` | same layers, 1536-d | 10 % coreset |
| `patchcore-wide_resnet50_2-1pct` | same | 1 % coreset |
| `padim-resnet18` | layer1-3 at 64 × 64, 100 random channels | Gaussian per position, ε = 0.01 |

PaDiM with Wide-ResNet-50 is excluded: its 4 096 covariance matrices of 550 × 550 would need
about 5 GB, more than the Docker memory available on the development machine.

**Scores.** PatchCore: Euclidean distance of each patch to its nearest memory-bank patch.
PaDiM: Mahalanobis distance to the position's Gaussian. Image score = highest patch score.
Anomaly map = patch scores upsampled to 256 × 256 (bilinear) and smoothed (Gaussian, σ = 4).

**Thresholds** ([`ml/anomaly/decision.py`](../ml/anomaly/decision.py)). With
`g_max` = highest score of the 31 defect-free calibration images (`normal_holdout` +
`validation/good`) and `d_min` = lowest score of the 45 defective validation images:
`lower = min(g_max, d_min)`, `upper = max(g_max, d_min)`.

| Score | Decision |
|---|---|
| `score < lower` | CONFORMING (no anomaly detected, not a proof of perfection) |
| `lower ≤ score ≤ upper` | REVIEW_REQUIRED |
| `score > upper` | NON_CONFORMING |

*(Added in phase 4:)* the comparisons carry a relative tolerance of 10⁻⁴ that widens the
review band on both sides (`SCORE_RTOL`). Reason: `lower` is exactly the PyTorch score of one
validation defect (`test/color/004.png`), and the ONNX artifact scored it 2.4 × 10⁻⁷ lower,
so the deployed pipeline accepted a defect that the evaluation had sent to review. The
export check had missed it because it compared 10 images only. The tolerance is the one
already allowed between runtimes at export; no decision published in sections 7 and 8
changes, and the validation stage of section 10 now compares every decision with PyTorch.

On calibration images this accepts no defect and rejects no good part; the review band
absorbs the overlap (or the margin when the two groups are separated). Missing a defect is
treated as worse than asking for a manual review.

**Selection** ([`ml/scripts/select_model.py`](../ml/scripts/select_model.py)), validation
only: highest image AUROC; candidates within 0.005 of the best are equivalent, then highest
AUPRO (same tolerance), then the smallest model. *(Added in phase 3:)* "smallest" is
measured as the deployed size, float32 embedder weights plus scoring arrays, in MB
(`model_size_mb` in each validation report).

*Correction made during phase 3, before any Wide-ResNet-50 validation result existed* (the
ResNet-18 results were already known): the first implementation of this last tie-break
compared the number of memory-bank rows, which does not measure model size across backbones.
The code was fixed to match the rule as written. This correction changes the outcome: with
the row-count tie-break, `patchcore-wide_resnet50_2-1pct` (2 048 rows of 1 536-d, 107.0 MB)
would have been selected over `patchcore-resnet18-10pct` (20 480 rows of 384-d, 40.6 MB).
The ResNet-18 validation reports were regenerated to add `model_size_mb`; their per-image
scores, thresholds, metrics and decisions are identical to the first run.

**Test.** Only the selected candidate is evaluated on `test`, once, with the validation
thresholds unchanged. *(Added in phase 3:)* both are enforced in code: `evaluate.py
--stage test` refuses any candidate other than the one in `selection.json`, and refuses to
overwrite a test report.

**Reported on test:** image AUROC with bootstrap 95 % CI, pixel AUROC, AUPRO (FPR ≤ 0.3),
decisions per category, defect escape rate, false reject rate, review rate.

## 6. From score to decision in the product

* The raw score is a distance with no natural scale. The `normal_holdout` score statistics
  are stored with the model so the UI can show a comparable anomaly index (phase 5).
* A support gate flags images that do not resemble the capture conditions as
  **unsupported** instead of scoring them (section 10).

## 7. Results on validation (phase 3)

Machine: Windows 11 host, Docker Desktop VM (CPU only, 8 threads), ML container limited to
2 GB. Reports: `ml/experiments/reports/<candidate>/validation.json`.

### Fitting cost (200 `fit` images)

| Fit | Model | Fit time | Peak RAM (process) | Stored arrays |
|---|---|---:|---:|---:|
| `patchcore-resnet18` | bank 20 480 × 384 (10 % of 204 800 patches) | 189 s | 718 MB | 30.0 MB |
| `patchcore-wide_resnet50_2` | bank 20 480 × 1 536 | 718 s (includes the one-time download of the ImageNet weights) | 865 MB | 120.0 MB |
| `padim-resnet18` | 4 096 positions, 100 channels | 16 s | 988 MB | 157.8 MB |

Two memory fixes were needed to stay within the container limit:
* PatchCore selects the coreset on random projections of all patches (first pass over
  the images), then gathers only the selected full embeddings (second pass). The one-pass
  version peaked at 1 152 MB with ResNet-18; with Wide-ResNet-50 its 204 800 × 1 536
  float32 features alone take 1.2 GB, held twice while being concatenated, so it was not
  run.
* PaDiM accumulates its covariances in place and inverts them in chunks; the first version
  peaked at 2 028 MB, the container limit. A unit test checks the result against
  `numpy.cov` position by position.

### Validation metrics (56 images: 11 good, 45 defective)

| Candidate | Image AUROC [95 % CI] | Pixel AUROC | AUPRO (FPR ≤ 0.3) | Model (MB) | Review band, in-sample |
|---|---:|---:|---:|---:|---:|
| `patchcore-resnet18-10pct` | 0.9960 [0.980, 1.000] | 0.9827 | 0.9313 | 40.6 | 3/56 (5.4 %) |
| `patchcore-resnet18-1pct` | 0.9939 [0.976, 1.000] | 0.9818 | 0.9248 | 13.6 | 4/56 (7.1 %) |
| `patchcore-wide_resnet50_2-10pct` | 0.9960 [0.980, 1.000] | 0.9888 | 0.9345 | 215.0 | 3/56 (5.4 %) |
| `patchcore-wide_resnet50_2-1pct` | 0.9980 [0.988, 1.000] | 0.9885 | 0.9306 | 107.0 | 2/56 (3.6 %) |
| `padim-resnet18` | 0.9253 [0.822, 1.000] | 0.9782 | 0.9201 | 168.4 | 25/56 (44.6 %) |

How to read this table:
* **Escape rate and false reject rate are 0 for every candidate on validation by
  construction**: the thresholds are chosen on these same images so that no defect falls
  below `lower` and no calibration good part above `upper`. Only the size of the review
  band is informative here. Real decision rates come from `test`.
* With 56 images the confidence intervals overlap: the four PatchCore candidates are not
  distinguishable by image AUROC. PaDiM scores lower (0.925, with a wide interval) and its
  review band covers 45 % of the images, which makes it unusable as a decision tool here;
  this is consistent with the concern of section 2 about position-wise statistics on
  rotated parts.
* PyTorch latencies recorded in the reports are indicative only and not used for any
  decision: the same model measured p50 169 ms in one run and 325 ms in another on this
  shared machine. Product latency is measured with ONNX Runtime under fixed CPU limits.

### Selection

Applying the rule of section 5 ([`ml/experiments/reports/selection.json`](../ml/experiments/reports/selection.json)):
best image AUROC 0.998, so the pool at ≥ 0.993 holds the four PatchCore candidates; best
AUPRO in that pool 0.9345, so `patchcore-resnet18-1pct` (0.9248) leaves the pool; among
the three left, the smallest deployed model is **`patchcore-resnet18-10pct` (40.6 MB)**,
against 107.0 and 215.0 MB for the Wide-ResNet-50 candidates.

Before `test` was used, the selected model was exported and measured under hosting limits
(section 9) to confirm it can be deployed, so that a deployment problem could not force a
second model onto the test split.

## 8. Results on test (selected model, run once)

Report: [`ml/experiments/reports/patchcore-resnet18-10pct/test.json`](../ml/experiments/reports/patchcore-resnet18-10pct/test.json).
Thresholds from validation, unchanged: `lower` = 1.8544, `upper` = 2.0647. 59 images:
11 good and 48 defective (13 bent, 11 color, 12 flip, 12 scratch).

| Metric | Test |
|---|---:|
| Image AUROC | 1.000 (bootstrap 95 % CI degenerate, see below) |
| Pixel AUROC | 0.9836 |
| AUPRO (FPR ≤ 0.3) | 0.9499 |
| Defects accepted as CONFORMING (escape rate) | 0 / 48 |
| Good parts rejected as NON_CONFORMING (false reject rate) | 0 / 11 |
| Sent to manual review (REVIEW_REQUIRED) | 4 / 59 (6.8 %): 3 good, 1 scratch |

| Category | CONFORMING | REVIEW_REQUIRED | NON_CONFORMING |
|---|---:|---:|---:|
| good (11) | 8 | 3 | 0 |
| bent (13) | 0 | 0 | 13 |
| color (11) | 0 | 0 | 11 |
| flip (12) | 0 | 0 | 12 |
| scratch (12) | 0 | 1 | 11 |

What these figures do and do not show:
* Every defective test image scores above every good one (lowest defect 1.997,
  `test/scratch/000.png`; highest good 1.970, `test/good/007.png`), hence an AUROC of 1.
  The bootstrap interval collapses to [1.000, 1.000] whenever the sample is perfectly
  separated: it does **not** mean the true AUROC is 1.
* Zero errors on small samples still allow real error rates well above zero. Exact
  (Clopper-Pearson) two-sided 95 % upper bounds: escape rate ≤ 7.4 % (0 / 48), false
  reject rate ≤ 28.5 % (0 / 11). Eleven good images are too few to measure the false
  reject rate precisely.
* Test results are slightly better than validation ones (validation AUROC 0.996, review
  band 5.4 %). With sets this small, such a difference is expected noise, not an
  improvement.
* The review band did its job: the four images closest to the boundary were sent to a
  person instead of receiving a verdict.
* These metrics were computed with the PyTorch embedder; production uses the ONNX export.
  The largest relative score difference between the two, measured on validation images,
  is 7.5 × 10⁻⁷ (about 1.5 × 10⁻⁶ in score), while the test score closest to a threshold
  is 0.0021 away from it (`test/good/005.png`, just below `lower`). The ONNX artifact was
  therefore expected to take the same decisions on the test images; phase 4 confirmed it on
  all 59 (section 10).
* Figures apply to MVTec conditions (fixed camera, background and nut model) at 256 × 256.
  They are not comparable with papers that use all 115 test images or other
  preprocessing. These metrics were computed without the support gate, added in phase 4;
  it refuses none of these images (section 10).

## 9. Deployment measurements (ONNX Runtime + NumPy, no PyTorch)

**Export** ([`ml/scripts/export_onnx.py`](../ml/scripts/export_onnx.py)): PyTorch's
`torch.export`-based ONNX exporter, opset 18, dynamic batch. The script runs ONNX Runtime
and PyTorch on 10 validation images and fails if they disagree. Measured for the selected
model: largest embedding difference 6.2 × 10⁻⁶ (embedding values up to 2.9), largest
relative score difference 7.5 × 10⁻⁷, identical decisions. Artifact: `embedder.onnx`
10.7 MB + `model.npz` 30.0 MB + `manifest.json` (preprocessing, thresholds, provenance,
checksums, licence). Fitted artifacts are not committed (`ml/models/` is gitignored).

**Benchmark** ([`ml/scripts/infer.py`](../ml/scripts/infer.py)) in the inference image
([`ml/inference.Dockerfile`](../ml/inference.Dockerfile): ONNX Runtime, NumPy, OpenCV,
Pillow; 659 MB, against 2.45 GB for the PyTorch image). Two validation images
(`good/002`, `bent/004`), one thread (ONNX Runtime, OpenBLAS, OpenCV), 512 MB memory
without swap, CPU limited by Docker, 8 runs per image after loading:

```bash
# From the repository root, after export_onnx.py has written ml/models/<candidate>/
docker build -f ml/inference.Dockerfile -t industrial-vision-ai-infer:local ml
docker run --rm --memory=512m --memory-swap=512m --cpus=0.1 \
  -e OPENBLAS_NUM_THREADS=1 -v ./ml:/workspace/ml industrial-vision-ai-infer:local \
  python scripts/infer.py --artifact models/patchcore-resnet18-10pct \
  --image datasets/mvtec_ad/metal_nut/test/good/002.png --repeat 8 --threads 1
```

| Model | CPU limit | Load | Latency p50 | Latency p95 | Process peak RAM |
|---|---:|---:|---:|---:|---:|
| `patchcore-resnet18-10pct` (selected) | 0.1 | 4.3 - 4.6 s | 5.4 - 7.0 s | 9.3 - 9.9 s | 200 MB |
| | 0.5 | 0.4 - 0.8 s | 0.72 - 0.78 s | 0.84 - 0.88 s | 199 MB |
| | 1.0 | 0.2 s | 0.30 - 0.36 s | 0.32 - 0.46 s | 198 MB |
| `patchcore-resnet18-1pct` (not selected, comparison) | 0.1 | 1.8 - 1.9 s | 1.30 - 1.90 s | 2.09 - 2.50 s | 140 MB |
| | 0.5 | 0.2 s | 0.18 - 0.20 s | 0.22 - 0.28 s | 139 MB |
| | 1.0 | 0.1 s | 0.07 - 0.09 s | 0.08 - 0.09 s | 139 MB |

Ranges cover the two images. Reports: `ml/experiments/reports/<model>/inference/`. The
feasibility check before the test run used this same setup, but its output was only
printed (selected model: p50 4.9-7.0 s at 0.1 CPU, 0.69-0.74 s at 0.5 CPU, 0.28-0.29 s at
1 CPU); the stored reports above were recorded right after the test run.
* Memory fits a 512 MB instance: the process stays near 200 MB. The container's cgroup
  peak, which also counts reclaimable page cache, ranged from 186 to 416 MB.
* The nearest-neighbour search dominates the cost (1 024 patches × 20 480 bank entries ×
  384 dimensions ≈ 8 × 10⁹ multiply-adds per image), hence the gap with the 1 % bank.
  At 0.1 CPU, latency grows faster than the CPU share shrinks (quota throttling).
* Docker CPU quotas on this PC only emulate a host: real latency will be measured on the
  deployed service. The API will add image decoding, map rendering and HTTP overhead.

**Hosting decision (user, 2026-12-28).** Presented with these figures, the user chose
the free hosting tier (Render Free: 0.1 CPU, 512 MB, sleeps after 15 minutes without
traffic) with the selected model unchanged, accepting about 5 to 7 s per analysis plus a
wake-up delay after inactivity. The alternatives were the $7/month Starter instance
(0.5 CPU, ~0.7 s per analysis) and the lighter 1 % model on the free tier, which would have
required changing the selection rule. The same artifact runs faster on a larger instance
without any re-validation if the budget changes.

## 10. Steps around the model (phase 4)

Pipeline run by the API ([`ml/anomaly/pipeline.py`](../ml/anomaly/pipeline.py)): support
gate → model → decision → regions. All parameters are recorded in the artifact's manifest, and
loading fails if they differ from the code. Report:
[`postprocessing_validation.json`](../ml/experiments/reports/patchcore-resnet18-10pct/postprocessing_validation.json),
produced with the exported ONNX artifact.

### Protocol, frozen before the test split was used

**Part outline** ([`part.py`](../ml/anomaly/part.py)). Background colour = median of a thin
frame along the image border; a pixel belongs to the part when a channel differs from it by
more than 12 grey levels (image at 700 px, Gaussian blur σ = 2). A global Otsu threshold was
tried first and rejected: it cut dark blue stains out of the part (measured area down to 32 %
of the image instead of 52 %). The silhouette includes the central hole.

**Support gate** ([`support.py`](../ml/anomaly/support.py)). Framing and background only,
before the model, so a wrong upload is refused without paying for an inference:

| Check | Limit | Range on the 276 `fit`, `normal_holdout`, `validation` images |
|---|---|---|
| Shorter side | ≥ 256 px (model input) | 700 px |
| Aspect ratio | ≤ 1.1 | 1.0 |
| Background brightest channel | ≤ 60 | 28 - 32 |
| Background deviation along the border | ≤ 8 | 0.9 - 2.4 |
| Part area / image area | 0.40 - 0.65 | 0.516 - 0.550 |
| Solidity (area / convex hull) | 0.70 - 0.96 | 0.870 - 0.913 |
| Offset from the image centre | ≤ 0.08 | 0.001 - 0.016 |

The limits are wide margins set by judgement around these ranges. Two signals were
considered and dropped:
* *Patch distances to the memory bank* (planned in phase 3): on `flip` parts the median
  patch score reaches 1.79, against 1.27 to 2.66 on the out-of-domain images tried. A bound
  that spares upside-down parts adds nothing to the geometric checks.
* *Part touching the border, enclosing diameter*: a real `bent` part does both.

**Pixel threshold** = `lower` (1.8544), no new parameter. The anomaly map is a weighted
average of patch scores, so it never exceeds the image score: an image accepted as CONFORMING
cannot show a region. The threshold maximising pixel F1 on validation (0.818 at 1.80) would
break this guarantee for a gain of 0.001 (0.817 at `lower`).

**Regions** ([`regions.py`](../ml/anomaly/regions.py)). Connected components of the map above
the threshold, computed at 256 × 256 then expressed in original pixels: contours (holes
included), bounding box, area without holes, peak. No minimum area: on validation, filters up
to 256 map pixels removed none of the 4 false regions, and one real region from 64 pixels.
When a suspicious image has no region, the pipeline returns the map's highest point, flagged as
not localised, and no box.

**Millimetres** ([`calibration.py`](../ml/anomaly/calibration.py)). Optional, applied by the API
after the pipeline ([calibration.md](calibration.md)). The scale comes
from a defect-free reference part of known diameter photographed with the same set-up, never
from the inspected part: a bent tab enlarges the enclosing circle by up to 10 %. Values are
estimates; MVTec AD has no physical dimension, so their accuracy cannot be validated here.

**Test.** `evaluate_postprocessing.py --stage test` runs once, after these parameters are
committed. It refuses to run if the parameters differ from the validation report or if a
test report exists. The model's own test report (section 8) is left untouched. If the gate
refuses a test image, it is reported and the limits are not adjusted.

### Results on validation

In-sample: the threshold and limits were chosen with these images.

* **Gate:** 0 / 276 images refused.
* **Decisions:** identical to the PyTorch evaluation on the 56 images.
* **Pixels** (76 images: `normal_holdout` + `validation`): F1 0.817, precision 0.807, recall
  0.826. `flip` masks, about half of the image each, dominate these pooled figures; the table
  is more informative.

| Category | Images with a region on the defect | Mean IoU | Region area / annotated area: median (min - max) |
|---|---:|---:|---:|
| bent | 12 / 12 | 0.56 | 1.45 (1.09 - 3.00) |
| color | 10 / 11 | 0.43 | 1.49 (0.00 - 3.43) |
| flip | 11 / 11 | 0.77 | 0.95 (0.88 - 0.99) |
| scratch | 11 / 11 | 0.40 | 1.20 (0.12 - 2.82) |

* 61 of the 63 annotated regions are touched. Of 57 predicted regions on defective
  images, 4 touch no annotation. One of the 31 good images shows a region, and it is in the
  review band.
* **Consequence for the product: a region says where to look, its area is not the size of
  the defect.** On small defects it is typically 1.2 to 1.5 times the annotated area, and
  it can be 3 times larger or 8 times smaller. The interface must call it "anomalous region
  area".

**Out-of-domain sanity cases.** 13 of 16 images are refused: two natural photos, black, grey,
noise, plain disc, and a good part with inverted colours, white background, zoom,
distance, shift, wide frame or thumbnail size. This is **not a detection rate**: most of these
images were looked at when choosing the limits. The three others are a good part made too
bright, too dark (both sent to review) or blurred (declared NON_CONFORMING, score 2.58).
**Known limitation:** the gate does not check exposure or sharpness, so a blurred photo of a
good part is rejected as defective, and another object with a similar silhouette on a dark
background would be scored.

### Results on test (run once, parameters unchanged)

Run after commit `0949f7a`, which froze the parameters. Report:
[`postprocessing_test.json`](../ml/experiments/reports/patchcore-resnet18-10pct/postprocessing_test.json).

* **Gate:** 0 / 59 images refused (exact two-sided 95 % upper bound: 6.1 %).
* **Decisions:** identical to section 8 for the 59 images, now with the deployed ONNX artifact.
* **Pixels:** F1 0.824, precision 0.803, recall 0.845.

| Category | Images with a region on the defect | Mean IoU | Region area / annotated area: median (min - max) |
|---|---:|---:|---:|
| bent | 13 / 13 | 0.52 | 1.93 (0.83 - 2.20) |
| color | 11 / 11 | 0.41 | 2.04 (1.17 - 6.92) |
| flip | 12 / 12 | 0.77 | 0.97 (0.88 - 1.00) |
| scratch | 12 / 12 | 0.48 | 1.10 (0.22 - 2.98) |

* 67 of the 68 annotated regions are touched. Of 64 predicted regions on defective images, 6
  touch no annotation. One of the 11 good images shows a region, and it is in the review band.
* Areas are less faithful than on validation: median ratio about 2 for `bent` and `color`,
  up to 6.9 for one `color` image. This confirms that a region area must not be presented as
  a defect size.
* On test, a minimum area of 128 map pixels would have removed 3 of the 6 false regions and
  no real one, unlike on validation. The setting is **not** changed: doing so would tune it on
  the test split.

### Cost of the complete pipeline

Same conditions as section 9 (1 thread, 512 MB, Docker CPU quotas, 8 runs per image).
Reports: `inference/pipeline-cpu-*.json`.

| CPU limit | Model only (phase 3) p50 | Complete pipeline p50 | Complete pipeline p95 |
|---:|---:|---:|---:|
| 0.1 | 5.4 - 7.0 s | 6.7 - 6.9 s | 7.2 - 7.8 s |
| 0.5 | 0.72 - 0.78 s | 0.60 - 0.61 s | 0.65 - 0.67 s |
| 1.0 | 0.30 - 0.36 s | 0.25 s | 0.26 - 0.28 s |

The pipeline does more work than the model alone, so its lower figures at 0.5 and 1 CPU only
show how much this shared machine varies between sessions. What can be concluded: the added
steps are small next to that variation, and latency stays in the range accepted for the
free tier. Process memory: 205 to 221 MB.

## 11. In the API, and next steps

The API runs this pipeline unchanged (phase 5). On the 56 validation images sent over HTTP, it
gives the published decisions, regions and areas, with scores within 5e-06
([`check_api.py`](../ml/scripts/check_api.py)). One thread is used everywhere, as in section 9:
under a 0.1 CPU quota, more threads only add throttling. Request times and memory are in
[api.md](api.md).

Photos larger than 1600 px are reduced before the pipeline. The published figures come from 700 px
images, which are not affected; no metric was measured on larger photos.

Remaining, in phase 9: deliver the model artifact (41 MB, gitignored like all fitted models) to
the host without committing it, and measure on the real host. A private Hugging Face repository
exists for the artifact; the weight files are not uploaded there yet.
