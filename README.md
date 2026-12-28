# Industrial Vision AI

AI-powered visual quality inspection of industrial parts. Upload a photo of a metal nut;
the system localises surface anomalies, measures them, applies configurable quality rules
and returns a conformity decision with an explanation and a PDF report.

> **Status: early development (phase 1 of 9 complete).** The foundation (API, web app,
> Docker, CI) is in place; the AI engine is not integrated yet. Progress is tracked in
> [docs/development-progress.md](docs/development-progress.md).
>
> This is a visual inspection prototype, **not a certified metrology system**. Physical
> dimensions are only shown when a valid calibration exists, and always as estimates.

## Problem

Manual visual inspection is slow and inconsistent, and supervised defect detectors need
large labelled datasets of defects that rarely exist on a production line. This project
uses **unsupervised anomaly detection**: the model learns what a good part looks like from
defect-free images only, then flags and localises anything that deviates from it.

## Features

| Feature | Status |
|---|---|
| REST API with OpenAPI docs, health check | ✅ |
| Web app shell with live API status | ✅ |
| Image upload with server-side validation | ⏳ phase 5 |
| Anomaly detection and localisation (heatmap, mask, boxes) | ⏳ phase 3 |
| Pixel measurements, optional calibration to millimetres | ⏳ phase 4 |
| Configurable quality rules → CONFORMING / NON-CONFORMING / REVIEW REQUIRED | ⏳ phase 5 |
| "Unsupported image" detection for out-of-distribution photos | ⏳ phase 3 |
| Inspection history and PDF reports | ⏳ phases 5-6 |
| Public deployment | ⏳ phase 9 |

## Architecture

```mermaid
flowchart LR
    U[React app] -- REST --> API[FastAPI]
    API --> INF[ONNX Runtime inference]
    INF --> CV[Mask, contours, measurements]
    CV --> QR[Quality rules]
    API --> DB[(PostgreSQL)]
    API --> OS[(Object storage)]
    ML[ml/ offline training<br/>PyTorch + Anomalib] -. exported model .-> INF
```

Details and design decisions (why anomaly detection, why ONNX in production, how
thresholds are chosen without data leakage): [docs/architecture.md](docs/architecture.md).

## Tech stack

* **Frontend:** React 19, TypeScript, Vite, Tailwind CSS, TanStack Query, React Router
* **Backend:** Python 3.12, FastAPI, Pydantic
* **AI / CV (planned):** PyTorch and Anomalib for training, ONNX Runtime for inference, OpenCV, NumPy
* **Data (planned):** PostgreSQL, SQLAlchemy, Alembic, object storage
* **Quality:** pytest, ruff, Vitest, Testing Library, oxlint, GitHub Actions

## Getting started

Prerequisites: [Docker Desktop](https://www.docker.com/products/docker-desktop/) and Git.
Node.js and Python do not need to be installed on the host.

```bash
git clone https://github.com/AOUIDAWajih/industrial-vision-ai.git
cd industrial-vision-ai
cp .env.example .env        # PowerShell: Copy-Item .env.example .env (optional, defaults work)
docker compose up --build
```

| Service | URL |
|---|---|
| Web app | http://localhost:5173 |
| API | http://localhost:8100 |
| API docs (Swagger) | http://localhost:8100/docs |

Both services hot-reload on file changes.

## Tests and linting

```bash
# Backend
docker compose run --rm --no-deps backend ruff check .
docker compose run --rm --no-deps backend pytest

# Frontend
docker compose run --rm --no-deps frontend npm run lint
docker compose run --rm --no-deps frontend npm test
docker compose run --rm --no-deps frontend npm run build
```

The same checks run in CI on every push.

## Dataset

The initial model targets the `metal_nut` category of
[MVTec AD](https://www.mvtec.com/company/research/datasets/mvtec-ad), licensed
**CC BY-NC-SA 4.0** (non-commercial). The dataset is not included in this repository;
see [ml/datasets/README.md](ml/datasets/README.md) to obtain it.

## Model and evaluation methodology

Planned approach (phase 2-3, documented in `docs/model.md` once measured):

* PatchCore / PaDiM benchmark on CPU, with a light and a heavier backbone.
* Image-level and pixel-level AUROC, precision, recall, F1 and inference latency.
* Decision thresholds selected on a validation half of the test split, metrics reported
  on the untouched other half.

No performance figure is published before it has been measured.

## Known limitations

* The model is fitted on MVTec images (fixed camera, background and nut model). Photos
  taken in other conditions are expected to be flagged as unsupported rather than judged.
* Anomaly detection localises deviations; it does not name defect types.
* Measurements in millimetres require a calibration and remain estimates.

## Roadmap

See [docs/development-progress.md](docs/development-progress.md). Future ideas: fitting a
model on the user's own defect-free parts, other components (screws), marker-based
calibration with perspective correction.

## Licensing

The MVTec AD dataset and any model fitted on it are restricted to non-commercial use
(CC BY-NC-SA 4.0). The licence of this repository's source code is not chosen yet.
