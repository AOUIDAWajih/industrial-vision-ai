# Architecture

This document describes the target architecture of Industrial Vision AI and records the
main technical decisions, with their trade-offs. Sections marked *planned* describe
components that are not implemented yet (see [development-progress.md](development-progress.md)).

## 1. Overview

```mermaid
flowchart LR
    U[Browser<br/>React + TypeScript] -- REST / JSON --> API[FastAPI backend]
    API --> V[Image validation<br/>type, size, dimensions]
    API --> INF[Inference service<br/>ONNX Runtime - planned]
    INF --> CV[CV post-processing<br/>mask, contours, measurements - planned]
    CV --> QR[Quality rules engine - planned]
    API --> DB[(PostgreSQL - planned)]
    API --> OS[(Object storage<br/>images, reports - planned)]
    API --> PDF[PDF report generator - planned]

    subgraph Offline [ml/ - offline, not deployed]
        DS[MVTec AD metal_nut] --> TR[Fit / train<br/>PyTorch, Anomalib]
        TR --> EV[Evaluation<br/>AUROC, F1, latency]
        TR --> EX[Export<br/>ONNX + memory bank + thresholds]
    end
    EX -. versioned model artifact .-> INF
```

The model output (an anomaly map and a score) is kept separate from the business decision
(conformity status). The quality rules engine turns measurements into a decision and an
explanation; it never changes what the model produced.

## 2. Repository layout

| Path | Content |
|---|---|
| `frontend/` | React + TypeScript + Vite + Tailwind single-page app |
| `backend/` | FastAPI service (API, validation, inference, CV, rules, reports) |
| `ml/` | Offline research and training pipeline (never shipped in the API image) |
| `docs/` | Architecture, progress, and later API / model / calibration docs |
| `.github/workflows/` | CI pipeline |

**Deviation from the initial plan:** each Dockerfile lives next to the code it builds
(`backend/Dockerfile`, `frontend/Dockerfile`) instead of `infrastructure/docker/`.
Hosting platforms build from a service directory, and keeping the build context small
avoids sending the whole repository to Docker. `infrastructure/` will be created in the
deployment phase for host-specific configuration only.

## 3. Technical decisions

### D1 - Unsupervised anomaly detection, not supervised object detection

* **Context.** In MVTec AD, the `metal_nut` training split contains only defect-free parts.
  Defective images exist only in the test split, with pixel masks but no bounding boxes.
* **Options.**
  * Supervised detection / segmentation (e.g. YOLO-seg): needs labelled defects for
    training, so it would have to train on the test split (data leakage) or on a tiny
    re-split; Ultralytics YOLO is also AGPL-3.0, a constraint for any commercial use.
  * Anomaly detection (PatchCore, PaDiM...): learns the appearance of normal parts only,
    and outputs a per-pixel anomaly map and an image score. It matches the data exactly.
* **Decision.** Anomaly detection. PatchCore and PaDiM will be benchmarked (Anomalib,
  Apache-2.0) with a light and a heavier backbone; the final choice balances measured
  accuracy, memory footprint and CPU latency.
* **Consequence.** The model localises *anomalies*; it does not name defect types.
  The UI shows "surface anomaly" with an anomaly score, never a fake "confidence %".

### D2 - PyTorch for training only, ONNX Runtime in production

The API image must stay small enough for low-memory CPU hosting. PyTorch plus a large
backbone exceeds 1 GB of RAM. Training and fitting happen in `ml/`; the backend loads an
exported ONNX feature extractor plus the PatchCore memory bank and runs on CPU.

### D3 - Honest decision statuses

The API returns one of: `CONFORMING`, `NON_CONFORMING`, `REVIEW_REQUIRED`, or
`UNSUPPORTED_IMAGE`.

* Two thresholds on the anomaly score define a review band, instead of a single cut-off.
* Thresholds are chosen on a validation half of the MVTec test split (stratified by
  defect type); metrics are reported on the other, untouched half. Using the test split
  for both would be data leakage.
* An out-of-distribution gate rejects images that do not resemble the training
  conditions (MVTec uses a fixed camera, background and nut model). A phone photo of a
  different nut must not receive a confident verdict.
* "No anomaly detected" never means "the part is perfect".
* Some anomalies are *logical* rather than local: a `flip` (part upside down) is annotated
  as the whole part. Rules therefore combine the image-level score with region
  measurements, and never rely on defect area alone.

The data split and threshold protocol are specified in [model.md](model.md).

### D4 - Measurement policy

Measurements are computed from the binarised anomaly mask (contours, bounding boxes,
areas) independently of the model. They are reported in pixels by default. Millimetres
are shown only when the user provides a calibration (for example the known outer size of
the nut, detected from its contour), and are always labelled as estimates. MVTec images
contain no reference object, so calibrated measurements cannot be validated on them.

### D5 - Local development ports

The development machine already runs another project on ports 3000, 8000 and 5432.

| Service | Host port |
|---|---|
| Frontend (Vite) | 5173 |
| Backend (FastAPI) | 8100 |
| PostgreSQL (planned) | 5433 |

The compose project is named `industrial-vision-ai`.

### D6 - Persistence and hosting (open)

* Local development will use PostgreSQL in Docker.
* Cloud database and object storage are not chosen yet. The existing Supabase account has
  reached its free active-project limit, so alternatives (e.g. Neon + Cloudflare R2) will
  be compared at deployment time.
* Backend hosting must fit a CPU-only, memory-constrained budget; a cold start of a few
  seconds is acceptable. Current provider limits will be verified before choosing.

## 4. Licensing

| Component | License | Impact |
|---|---|---|
| MVTec AD dataset | CC BY-NC-SA 4.0 | Non-commercial use only; attribution required; dataset never committed |
| Anomalib (planned) | Apache-2.0 | Permissive |
| FastAPI, Pydantic, React, Vite, Tailwind | MIT | Permissive |
| Ultralytics YOLO (not used) | AGPL-3.0 | Not adopted |

A model fitted on MVTec AD inherits its non-commercial restriction. A commercial version
would require re-fitting on the operator's own images (PatchCore only needs defect-free
samples, which makes this realistic).
