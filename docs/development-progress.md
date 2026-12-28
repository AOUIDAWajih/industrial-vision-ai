# Development progress

Status legend: ✅ done and verified · 🚧 in progress · ⏳ not started

## Phase 0 - Repository and environment audit ✅

- ✅ Environment audited: Windows 11, Docker 29, Git, Python 3.14 on host (ML stack pinned to
  3.12 in containers), **no Node.js on host** (frontend runs in Docker), no NVIDIA GPU
  (CPU-only fitting and inference), 16 GB RAM.
- ✅ Port conflicts identified (3000/8000/5432 used by another local project).
- ✅ AI approach chosen: unsupervised anomaly detection (see `architecture.md`, D1).
- ✅ Licences checked: MVTec AD is CC BY-NC-SA 4.0.

## Phase 1 - MVP foundation ✅

- ✅ Monorepo structure (`frontend/`, `backend/`, `ml/`, `docs/`).
- ✅ FastAPI backend: `GET /health`, settings from environment, CORS, logging, OpenAPI at `/docs`.
- ✅ React + TypeScript + Vite + Tailwind frontend: app shell, dashboard with live API status.
- ✅ Frontend ↔ backend communication through `VITE_API_URL` (verified in a headless browser).
- ✅ Docker Compose dev stack with hot reload (polling for Windows bind mounts).
- ✅ Tests: backend 6 (pytest), frontend 5 (Vitest + Testing Library).
- ✅ Lint/format: ruff (backend), oxlint (frontend).
- ✅ CI workflow: backend lint + tests, frontend lint + tests + build, Docker image builds.
- ✅ Docs: README, architecture, this file.

## Phase 2 - Dataset and AI research ✅

- ✅ MVTec AD `metal_nut` downloaded by the user; archive validated member by member and
  extracted with tarfile's `data` filter (`ml/scripts/prepare_dataset.py`).
- ✅ Real structure inspected: 220 train/good; test = 22 good + 93 defective (bent 25,
  color 22, flip 23, scratch 23); 93 binary masks, none missing; no train/test duplicates.
- ✅ Mask statistics per defect type and sample figure (`docs/images/metal_nut_samples.jpg`).
- ✅ Leakage-free split `ml/splits/metal_nut_v1.json` (fit 200 / normal_holdout 20 /
  validation 56 / test 59, stratified, seed 42).
- ✅ Approaches compared, PatchCore baseline chosen, metrics and decision protocol defined
  in `docs/model.md`. No model fitted yet.
- ✅ ML tooling in Docker (`ml` compose profile), 14 tests, ruff, CI job.

## Phase 3 - AI model implementation ⏳

- ⏳ Benchmark PatchCore / PaDiM, light vs heavier backbone (CPU).
- ⏳ Threshold selection on the validation half; metrics on the test half.
- ⏳ Export to ONNX + memory bank; standalone inference script; latency measurement.
- ⏳ Out-of-distribution gate ("unsupported image").
- ⏳ Early deployment of a skeleton API + model to validate RAM/CPU limits of the host.

## Phase 4 - Image processing and measurements ⏳

## Phase 5 - Backend API + database (merged with phase 7) ⏳

PostgreSQL, SQLAlchemy and Alembic arrive with the inspection endpoints, since history and
reports need persistence.

## Phase 6 - Frontend ⏳

## Phase 8 - Testing and quality ⏳

Tests are written alongside each phase; this phase adds end-to-end Playwright coverage.

## Phase 9 - Deployment and CI/CD ⏳

---

## Session log

### 2026-12-28 - Phases 0 and 1

- Audit, architecture decisions, licence checks.
- Phase 1 foundation implemented and verified locally (see checklist above).
- Open questions: hosting budget, cloud database/storage provider.

### 2026-12-28 - Phase 2

- MIT licence added for the source code (dataset and fitted models stay CC BY-NC-SA 4.0).
- Dataset extracted, inspected and split; methodology documented in `docs/model.md`.
- Findings that change the design: no centre-crop (nut fills ~90 % of the frame); `flip`
  masks cover the whole part, so quality rules cannot rely on area alone.
