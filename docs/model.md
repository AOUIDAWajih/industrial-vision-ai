# Model methodology

Status: **phase 2 complete (dataset study and protocol). No model has been fitted or
evaluated yet; this document contains no performance figure.** Results will be added in
phase 3 from actual evaluation runs.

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

**Baseline: PatchCore**, with PaDiM as a comparison. Two backbones will be benchmarked
(a light ResNet-18 and the commonly used Wide-ResNet-50-2) to measure the trade-off
between accuracy, memory-bank size, RAM and CPU latency. The final choice is made on
validation results and on deployment constraints, then reported on the test split.

PatchCore outputs an anomaly score per image and an anomaly map per pixel. It does **not**
classify defect types; the UI therefore reports "surface anomaly".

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
| Image | Precision, recall, F1 at the chosen thresholds; confusion per defect type | What the user actually experiences |
| Pixel | AUROC | Standard localisation metric |
| Region | AUPRO (per-region overlap) | Pixel AUROC is dominated by large defects (`flip`); AUPRO weighs small regions fairly |
| System | CPU latency per image (p50 / p95), peak RAM, artifact size | Deployment feasibility |

## 5. From score to decision

* The raw score is normalised with the `normal_holdout` score distribution, so the UI can
  show a comparable anomaly score instead of an arbitrary distance.
* Two thresholds are selected on `validation`: below the lower one the image is
  considered free of detected anomalies, above the upper one it is anomalous, and in
  between it requires manual review. The exact selection criterion (target recall on
  defects, tolerated false alarms on good parts) is fixed in phase 3 before looking at
  `test`.
* An out-of-distribution gate, calibrated on `normal_holdout`, flags images that do not
  resemble the training conditions as **unsupported** instead of scoring them.

## 6. Next steps (phase 3)

1. Add the training stack (PyTorch CPU, Anomalib) to the ML image, after checking versions
   and licences.
2. Fit PatchCore and PaDiM on `fit`, both backbones, full-image resize without cropping.
3. Evaluate on `validation`, select configuration and thresholds, then run `test` once.
4. Export the selected model to ONNX + memory bank; standalone inference script; measure
   latency and RAM.
