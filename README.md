# Industrial Vision AI

AI-powered visual quality inspection of industrial parts. Upload a photo of a metal nut;
the system localises surface anomalies, measures them, applies configurable quality rules
and returns a conformity decision with an explanation and a PDF report.

![Result of an inspection: the scratch is outlined, measured and explained](docs/images/app-result.webp)

**[Try the demo](https://industrial-vision-ai.vercel.app)** · [API](https://industrial-vision-ai-api.onrender.com/docs)
· sample parts are provided, no account is needed. The free server sleeps when nobody uses it: the
first inspection may then take about half a minute.

> This is a visual inspection prototype, **not a certified metrology system**. Physical
> dimensions are only shown when a valid calibration exists, and always as estimates.

## Problem

Manual visual inspection is slow and inconsistent, and supervised defect detectors need
large labelled datasets of defects that rarely exist on a production line. This project
uses **unsupervised anomaly detection**: the model learns what a good part looks like from
defect-free images only, then flags and localises anything that deviates from it.

## Features

* **Inspection of a photo**, taken with a phone or chosen from the computer, or of one of the sample
  parts. The server checks the file and refuses photos the model cannot judge, with advice.
* **Decision** CONFORMING, NON-CONFORMING or REVIEW REQUIRED, with the reasons. What the model found
  and what the quality rules decided are always shown apart.
* **Evidence**: anomaly score against the two thresholds, outlined regions, heat map, mask, zoom.
* **Measurements** in pixels, and in millimetres after a calibration on a reference part.
* **Tolerances** set by the user: number, size and area of the anomalous regions.
* **History** with search and filters, statistics, PDF report, deletion. Each browser has its own
  private workspace, without an account.
* **Model page** with the test results, their uncertainty and the known limits.
* English and French, computer and phone, keyboard and screen reader (WCAG 2.2 AA rules checked by
  axe on every page).

<img src="docs/images/app-phone.webp" width="280" alt="The same result on a phone, in French">

*Photographed parts in the screenshots: MVTec AD (metal_nut), © MVTec Software GmbH, CC BY-NC-SA 4.0.*

## Architecture

```mermaid
flowchart LR
    U[React app<br/>Vercel] -- REST --> API[FastAPI<br/>Render]
    API --> INF[ONNX Runtime inference]
    INF --> CV[Mask, contours, measurements]
    CV --> QR[Quality rules]
    API --> DB[(PostgreSQL<br/>Neon)]
    API --> OS[(Images<br/>Vercel Blob)]
    ML[ml/ offline fitting<br/>PyTorch PatchCore] -. exported model .-> INF
```

Details and design decisions (why anomaly detection, why ONNX in production, how
thresholds are chosen without data leakage): [docs/architecture.md](docs/architecture.md).
API behaviour and measured performance: [docs/api.md](docs/api.md). Millimetres and their limits:
[docs/calibration.md](docs/calibration.md). Hosting: [docs/deployment.md](docs/deployment.md).

## Tech stack

* **Frontend:** React 19, TypeScript, Vite, Tailwind CSS, TanStack Query, React Router, Recharts
* **Backend:** Python 3.12, FastAPI, Pydantic, SQLAlchemy, Alembic, PostgreSQL, ReportLab
* **AI / CV:** PyTorch for fitting (own PatchCore / PaDiM implementation), ONNX Runtime +
  NumPy for inference (no PyTorch in production), OpenCV
* **Quality:** pytest, ruff, Vitest, Testing Library, oxlint, Prettier, Playwright, axe, GitHub Actions
* **Hosting:** Vercel, Render, Neon, all on free plans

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

The model is not in the repository, because its licence is non-commercial and it weighs 41 MB. The
backend image downloads it from the
[`model-v1`](https://github.com/AOUIDAWajih/industrial-vision-ai/releases/tag/model-v1) release and
checks its SHA-256. To rebuild it yourself, prepare the [dataset](#dataset), then fit and export:

```bash
docker compose run --rm ml python scripts/fit.py --config patchcore-resnet18
docker compose run --rm ml python scripts/export_onnx.py --candidate patchcore-resnet18-10pct
```

The result goes to `ml/models/`; a commented line of `docker-compose.yml` makes the API use it.

Both services hot-reload on file changes. After changing `frontend/package.json` or
`backend/requirements*.txt`, rebuild and refresh the dependency volume:

```bash
docker compose up --build --renew-anon-volumes
```

Stop the stack with `docker compose down`.

## Tests and linting

```bash
# Backend
docker compose run --rm --no-deps backend ruff check .
docker compose run --rm backend pytest        # starts PostgreSQL, uses its own database

# Frontend
docker compose run --rm --no-deps frontend npm run lint
docker compose run --rm --no-deps frontend npm run format:check
docker compose run --rm --no-deps frontend npm test
docker compose run --rm --no-deps frontend npm run build
```

```bash
# ML tooling - separate compose profile (CPU PyTorch image)
docker compose run --rm ml ruff check .
docker compose run --rm ml pytest
```

```bash
# End to end: a real browser, the API, the database and the published model
docker compose up -d --wait
docker compose build e2e
docker compose run --rm --no-deps e2e
```

These checks run in CI on every push. The report of the end-to-end tests is written to
`e2e/test-results/report/`.

Reproducing the model selection (needs the dataset, see below; bash, from the repository
root). This regenerates the committed validation reports and `selection.json` in
`ml/experiments/reports/`; the test stage refuses to run again because its report exists.

```bash
for fit in patchcore-resnet18 patchcore-wide_resnet50_2 padim-resnet18; do
  docker compose run --rm ml python scripts/fit.py --config "$fit"
done
for candidate in patchcore-resnet18-10pct patchcore-resnet18-1pct \
    patchcore-wide_resnet50_2-10pct patchcore-wide_resnet50_2-1pct padim-resnet18; do
  docker compose run --rm ml python scripts/evaluate.py --candidate "$candidate" --stage validation
done
docker compose run --rm ml python scripts/select_model.py
docker compose run --rm ml python scripts/export_onnx.py --candidate patchcore-resnet18-10pct
docker compose run --rm ml python scripts/evaluate_postprocessing.py \
  --candidate patchcore-resnet18-10pct --stage validation
```

## Dataset

The initial model targets the `metal_nut` category of
[MVTec AD](https://www.mvtec.com/company/research/datasets/mvtec-ad), licensed
**CC BY-NC-SA 4.0** (non-commercial). The dataset is not included in this repository;
see [ml/datasets/README.md](ml/datasets/README.md) to obtain and prepare it.

| Split | good | bent | color | flip | scratch |
|---|---:|---:|---:|---:|---:|
| train | 220 | - | - | - | - |
| test | 22 | 25 | 22 | 23 | 23 |

Training images are defect-free only; defective images come with pixel masks, no boxes.

![MVTec AD metal_nut samples](docs/images/metal_nut_samples.jpg)

*Images: MVTec AD (metal_nut), © MVTec Software GmbH, CC BY-NC-SA 4.0.*

## Model and results

Full protocol and results in [docs/model.md](docs/model.md).

* **Protocol.** Versioned split with no leakage: fit on 200 defect-free images, 20 held
  out for calibration, MVTec test set split in two - validation (56 images) for
  thresholds and model choice, test (59 images) for final metrics only. Selection rule
  fixed before evaluation, with one documented correction of how its last tie-break was
  implemented (made before any Wide-ResNet-50 result; it changed the outcome). The test
  split was used once for the selected model, then once for the steps around it (phase 4),
  each time with parameters committed beforehand.
* **Candidates.** PatchCore with ResNet-18 and Wide-ResNet-50 (two coreset sizes each)
  and PaDiM with ResNet-18. Selected: **PatchCore, ResNet-18, 10 % coreset** (40.6 MB).
* **Decision.** Two thresholds on the anomaly score define a review band: CONFORMING,
  REVIEW_REQUIRED or NON_CONFORMING. Missing a defect is treated as worse than asking a
  person.

Test results of the selected model (59 images: 11 good, 48 defective):

| Image AUROC | Pixel AUROC | AUPRO (FPR ≤ 0.3) | Defects accepted | Good parts rejected | Manual review |
|---:|---:|---:|---:|---:|---:|
| 1.000 | 0.984 | 0.950 | 0 / 48 | 0 / 11 | 4 / 59 |

These figures come from a small test set: zero errors on 11 good images still allows a
real false-reject rate of up to 28.5 % (exact 95 % bound), and up to 7.4 % of defects
missed for 0 / 48. They hold for MVTec conditions only (fixed camera, background and nut
model).

Complete pipeline on the same test images (support gate, ONNX model, decision, regions): no
image refused, same decisions, and at least one region on the defect for the 48 defective
images. The mean overlap with the annotated masks (IoU) is 0.77 for upside-down parts and
0.41 to 0.52 for the other defects.

CPU cost of that pipeline without PyTorch (1 thread, 512 MB limit): about 220 MB of RAM;
0.25 s per image at 1 CPU, 0.6 s at 0.5 CPU, 6.7-6.9 s at 0.1 CPU. The host of the demo is faster than
this last figure: 2.2 to 2.5 s per sample image ([docs/api.md](docs/api.md)).

## Known limitations

* The model is fitted on MVTec images (fixed camera, background and nut model). Photos
  with a clearly different framing or background are refused as unsupported. Exposure and sharpness are
  not checked: a blurred photo of a good part was declared NON_CONFORMING in our checks.
* The area of an anomalous region is not the size of the defect: on defective test images it
  ranges from 0.2 to 6.9 times the annotated area. It shows where to look.
* Anomaly detection localises deviations; it does not name defect types.
* Measurements in millimetres require a calibration and remain estimates.
* The free hosting is slow: five to ten seconds per inspection, and the API sleeps after 15 minutes
  without a visitor.

## Deployment

The set-up, its limits and the continuous deployment are described in
[docs/deployment.md](docs/deployment.md).

## Roadmap

See [docs/development-progress.md](docs/development-progress.md). Future ideas: fitting a
model on the user's own defect-free parts, other components (screws), marker-based
calibration with perspective correction.

## Licensing

* **Source code:** [MIT](LICENSE).
* **MVTec AD dataset, figures derived from it, and any model fitted on it:**
  CC BY-NC-SA 4.0 (non-commercial, attribution, share-alike). These are not covered by
  the MIT licence.
