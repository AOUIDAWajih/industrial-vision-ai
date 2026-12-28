# Architecture

This document describes the target architecture of Industrial Vision AI and records the
main technical decisions, with their trade-offs. Sections marked *planned* describe
components that are not implemented yet (see [development-progress.md](development-progress.md)).

## 1. Overview

```mermaid
flowchart LR
    U[Browser<br/>React + TypeScript] -- REST / JSON --> API[FastAPI backend]
    API --> V[Image validation<br/>type, size, dimensions]
    V --> INF[Inference<br/>ONNX Runtime + NumPy]
    INF --> CV[CV post-processing<br/>gate, regions, measurements]
    CV --> QR[Quality rules]
    API --> DB[(PostgreSQL)]
    API --> OS[(Image storage<br/>local folder, or Vercel Blob when deployed)]
    API --> PDF[PDF report, on demand]

    subgraph Offline [ml/ - offline, not deployed]
        DS[MVTec AD metal_nut] --> TR[Fit<br/>PyTorch PatchCore / PaDiM]
        TR --> EV[Evaluation<br/>AUROC, AUPRO, decisions]
        EV --> EX[Export<br/>ONNX + memory bank + thresholds]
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
| `backend/` | FastAPI service: `api` (HTTP) → `services` (workflow) → `repositories` (SQL), plus `reports` |
| `ml/` | Offline research and fitting pipeline |
| `ml/anomaly/` | Inference and post-processing package without PyTorch, shared with the API image |
| `docs/` | Architecture, [API](api.md), [model](model.md), [calibration](calibration.md), progress |
| `.github/workflows/` | CI pipeline |

**Deviation from the initial plan:** each Dockerfile lives next to the code it builds
(`backend/Dockerfile`, `frontend/Dockerfile`) instead of `infrastructure/docker/`.
`infrastructure/` will be created in the deployment phase for host-specific configuration only.
The backend image is built from the repository root because it needs `ml/anomaly/`;
`backend/Dockerfile.dockerignore` lists the few files allowed in the context (54 kB), so neither
the dataset nor the model can enter the image.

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
* **Decision.** Anomaly detection. PatchCore and PaDiM were benchmarked with a light and
  a heavier backbone, using our own PyTorch implementation rather than Anomalib (reasons
  in [model.md](model.md)). Selected on validation with a rule fixed in advance:
  **PatchCore, ResNet-18, 10 % coreset** (results in [model.md](model.md), sections 7-9).
* **Consequence.** The model localises *anomalies*; it does not name defect types.
  The UI shows "surface anomaly" with an anomaly score, never a fake "confidence %".

### D2 - PyTorch for training only, ONNX Runtime in production

The API image must stay small enough for low-memory CPU hosting. Fitting and evaluation
happen in `ml/` with PyTorch (2.45 GB image); the backend loads an exported ONNX feature
extractor plus the PatchCore memory bank and scores in NumPy on CPU. Measured in phase 3
with the selected model: about 200 MB of RAM for the inference process, in a 659 MB image
without PyTorch, with outputs identical to PyTorch on validation images.

### D3 - Honest decision statuses

The API returns one of: `CONFORMING`, `NON_CONFORMING`, `REVIEW_REQUIRED`, or
`UNSUPPORTED_IMAGE`.

* Two thresholds on the anomaly score define a review band, instead of a single cut-off.
* Thresholds are chosen on a validation half of the MVTec test split (stratified by
  defect type); metrics are reported on the other, untouched half. Using the test split
  for both would be data leakage.
* A support gate refuses images that do not resemble the capture conditions (MVTec uses a
  fixed camera, background and nut model). It checks framing, background and silhouette
  before the model runs, and returns the reasons. It does not check exposure or sharpness
  (limits in [model.md](model.md), section 10).
* "No anomaly detected" never means "the part is perfect".
* Some anomalies are *logical* rather than local: a `flip` (part upside down) is annotated
  as the whole part. Rules therefore combine the image-level score with region
  measurements, and never rely on defect area alone.

The data split and threshold protocol are specified in [model.md](model.md).

### D4 - Measurement policy

Measurements are computed from the binarised anomaly mask (contours, bounding boxes,
areas) independently of the model. They are reported in pixels by default, as the area of the
*anomalous region*: it differs from the annotated defect area by a factor of up to 7
on test images. Millimetres are shown only when the user provides a calibration,
either a scale or a photo of a defect-free reference part of known outer diameter taken with
the same set-up, and are always labelled as estimates. The inspected part is never used as its
own reference: a bent tab enlarges its enclosing circle by up to 10 %. MVTec images contain
no reference object, so calibrated measurements cannot be validated on them.

### D5 - Local development ports

The development machine already runs another project on ports 3000, 8000 and 5432.

| Service | Host port |
|---|---|
| Frontend (Vite) | 5173 |
| Backend (FastAPI) | 8100 |
| PostgreSQL | 5433 (this computer only) |

The compose project is named `industrial-vision-ai`.

### D6 - Persistence and hosting

* Local development and CI use PostgreSQL 17 in Docker; the tests build their database with the
  Alembic migrations.
* Images are behind a small storage class (save, load, delete) with two implementations: a local
  folder, and a private Vercel Blob store for the deployed API, whose own disk is erased at each
  restart. The presence of `BLOB_READ_WRITE_TOKEN` selects the second one.
* **Database: Neon. Images: Vercel Blob.** Both are free without a payment card, which excluded
  Cloudflare R2; the Supabase account had no free project left. The Blob free plan counts writes,
  so the four images of an inspection are saved as one archive.
* **Backend hosting: free tier (Render Free: 0.1 CPU, 512 MB, sleeps after 15 minutes
  without traffic), chosen by the user in phase 3** from measured figures: the selected
  model fits in memory and analyses an image in about 5 to 7 s at 0.1 CPU (about 0.7 s at
  0.5 CPU). Through the complete API, a request takes 8 to 9 s and a cold start about one minute
  ([api.md](api.md)). Limits will be re-checked and latency re-measured on the real service at
  deployment. Details in [model.md](model.md), section 9.

### D7 - The API runs the same code as the evaluation

The backend imports `ml/anomaly/` instead of copying it: the figures of [model.md](model.md) were
produced by the code that serves requests. `ml/scripts/check_api.py` proves it on a running API:
on the 56 validation images, the decisions, regions and areas are identical to the published
report, and scores differ by 5e-06 at most.

The model files are mounted, never included in the image. Their checksums and the
post-processing parameters are verified once, at startup.

### D8 - Private workspaces instead of accounts

A public demo where every visitor sees and deletes the photos of the others is not acceptable, and
accounts would add a sign-up in front of a portfolio project. Each browser generates a random key;
all data belongs to it ([api.md](api.md)). An administrator token was considered: it protects
deletion, but leaves the history of all visitors public.

### D9 - Quality rules are tolerances

Rules can only soften a detected anomaly to "a person must confirm", never accept it. Region
sizes are too approximate to accept a defective part automatically, and a review costs less than a
missed defect. The rules never see or change the anomaly score.

### D10 - Synchronous analysis, one at a time

With 0.1 CPU, two parallel analyses would each take twice as long and could exceed the memory. A
job queue would add a worker, polling and a second service for no gain at this scale. The limits
and measurements are in [api.md](api.md).

## 4. Deviations from the initial specification

The project owner accepts better alternatives, provided they are explained.

| Specification | Done instead | Reason |
|---|---|---|
| Object detection or segmentation (YOLO) listed first | Anomaly detection | No labelled defect is available for training (D1) |
| PyTorch in the backend | ONNX Runtime + NumPy | Same results, fits in 512 MB (D2) |
| "Confidence scores" | Anomaly score shown with its thresholds | The score is a distance, not a probability. A percentage would be invented |
| Configurable minimum confidence | Fixed thresholds, chosen on validation data | Moving them would void the published error rates. Tolerances stay configurable |
| Defect labels (scratch, crack...) | "Surface anomaly" | The model was never taught defect types (D1) |
| Maximum scratch length | Maximum length of any region, in mm | Same reason |
| Three statuses | A fourth one, `UNSUPPORTED_IMAGE` | A wrong photo is not a part to review (D3) |
| Optional `User` entity | `Workspace` | D8 |
| `QualityRule`: one row per rule | One row of three tolerances per workspace | A fixed set of rules needs no rule engine |
| Phases 5 and 7 separate | Merged | History and reports need the database |
| Image storage in the cloud in phase 7 | Local folder, cloud adapter in phase 9 | The provider is not chosen yet (D6) |
| `app/cv/`, `app/ml/` in the backend | Shared package `ml/anomaly/` | One implementation (D7) |
| Dashboard statistics | Phase 6 | Their shape depends on the screens |
| Hosting that does not sleep | Render Free | Chosen by the project owner for its cost (D6) |

## 5. Licensing

| Component | License | Impact |
|---|---|---|
| MVTec AD dataset | CC BY-NC-SA 4.0 | Non-commercial use only; attribution required; dataset never committed |
| PyTorch (fitting only, not deployed) | BSD-3-Clause, wheel bundles components under Apache-2.0, BSD, BSL-1.0, ISC, MIT, Zlib | Permissive |
| torchvision (fitting only) | BSD-3-Clause | Permissive |
| torchvision ImageNet weights (ResNet-18) | torchvision notes that pre-trained weights may carry terms from their training data (ImageNet) | Consistent with the non-commercial scope set by MVTec AD |
| ONNX Runtime, onnxscript | MIT | Permissive |
| ONNX, OpenCV | Apache-2.0 | Permissive |
| NumPy, scikit-learn | BSD-3-Clause | Permissive |
| Pillow | MIT-CMU | Permissive |
| Anomalib (not used) | Apache-2.0 | Replaced by our own implementation |
| FastAPI, Pydantic, SQLAlchemy, Alembic, React, Vite, Tailwind | MIT | Permissive |
| python-multipart | Apache-2.0 | Permissive |
| ReportLab (open-source toolkit) | BSD-3-Clause | Permissive |
| psycopg 3 | LGPL-3.0 | Used unmodified as a separate package: no effect on the licence of this code |
| PostgreSQL | PostgreSQL License | Permissive |
| Ultralytics YOLO (not used) | AGPL-3.0 | Not adopted |

A model fitted on MVTec AD inherits its non-commercial restriction. A commercial version
would require re-fitting on the operator's own images (PatchCore only needs defect-free
samples, which makes this realistic).
