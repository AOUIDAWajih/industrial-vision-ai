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

## Phase 3 - AI model implementation ✅

- ✅ Own PyTorch implementation of PatchCore (greedy coreset, two-pass fit) and PaDiM,
  NumPy scorers, metrics (AUROC, AUPRO, bootstrap CI) and two-threshold decision with a
  review band (`ml/anomaly/`).
- ✅ Five candidates fitted and evaluated on validation: PatchCore ResNet-18 and
  Wide-ResNet-50 (10 % and 1 % coresets), PaDiM ResNet-18.
- ✅ Selection by the rule fixed in advance: `patchcore-resnet18-10pct` (40.6 MB). The
  tie-break was corrected before any Wide-ResNet-50 result existed (documented).
- ✅ Test split evaluated once, selected model only (enforced in code): image AUROC 1.000,
  pixel AUROC 0.984, AUPRO 0.950, 0 / 48 defects accepted, 0 / 11 good parts rejected,
  4 / 59 sent to review. Small-sample bounds in `model.md`.
- ✅ ONNX export checked against PyTorch; inference without PyTorch measured under
  512 MB and 0.1 / 0.5 / 1 CPU limits: ~200 MB RAM, 5.4-7.0 s / 0.72-0.78 s /
  0.30-0.36 s per image.
- ✅ Hosting decision (user): free tier, selected model unchanged.
- ✅ Tests: ML 44 (pytest; the PyTorch and ONNX tests now run in CI too).
- ➡️ Out-of-distribution gate moved to phase 4: it needs out-of-distribution examples to be
  validated, and the test split must not be reused to tune it.
- ➡️ Measurement on the real host moved to phase 5/9: it needs the inference API.

## Phase 4 - Image processing and measurements ✅

- ✅ Part outline by distance to the background colour (an Otsu threshold cut dark stains out).
- ✅ Support gate before the model: size, aspect ratio, background, part area, solidity,
  centring; every refusal has a reason code. 0 / 276 calibration images refused.
- ✅ Anomalous regions: contours, boxes, areas in original pixels. The pixel threshold is the
  lower decision threshold, so an accepted image never shows a region.
- ✅ Millimetre conversion module, calibrated on a defect-free reference part (estimates only).
  Unit-tested; used by the API since phase 5.
- ✅ Complete pipeline `ml/anomaly/pipeline.py`, ready to be called by the API; parameters
  recorded in the manifest and checked at load time.
- ✅ Bug found and fixed: the ONNX artifact accepted a validation defect whose score is exactly
  the lower threshold (2.4e-7 rounding difference). A 1e-4 tolerance now sends such images to
  review; no published decision changes.
- ✅ Test split run once with frozen parameters: 0 / 59 refused, same 59 decisions as PyTorch,
  a region on the defect for 48 / 48 defective images; region areas up to 6.9 times the
  annotated area.
- ✅ Full pipeline measured under hosting limits: 6.7-6.9 s at 0.1 CPU, about 220 MB.
- ✅ Tests: ML 77 (pytest).
- ➡️ Known limits: exposure and sharpness are not checked; millimetres cannot be validated on
  MVTec AD.

## Phase 5 - Backend API + database (merged with phase 7) ✅

- ✅ Inspection endpoints: analyse, history with filters, details, views, delete, PDF report
  (`docs/api.md`).
- ✅ The API runs the evaluated code: 56 / 56 validation images give the published decision,
  regions and areas over HTTP (`ml/scripts/check_api.py`).
- ✅ PostgreSQL with SQLAlchemy and one Alembic migration; settings, calibration and model version
  copied into each inspection.
- ✅ Quality rules (tolerances) and calibration from a reference part (`docs/calibration.md`).
- ✅ Private workspaces by random key, no account; unsupported photos not stored, metadata
  removed, retention of 30 days.
- ✅ Production image measured at 0.1 CPU / 512 MB: 8-9 s per complete request, 200-250 MB, cold
  start about one minute. Three faults found by these measurements and fixed (memory with large
  photos, memory allocator, database connections under simultaneous uploads).
- ✅ Tests: backend 95 (pytest, real PostgreSQL), ML 79.
- ➡️ Moved to phase 6: statistics for the dashboard. Moved to phase 9: object storage, request
  rate limit, measurements on the real host.
- ➡️ Deviations from the initial specification are listed in `docs/architecture.md`, section 4.

## Phase 6 - Frontend ✅

- ✅ Inspection bench: sample parts, file or phone camera, drag and drop, progress, wake-up of a
  sleeping server.
- ✅ Result: decision and reasons, score against the thresholds, photo / regions / heat map / mask
  with zoom, measurements, PDF report, deletion.
- ✅ Overview (statistics, trend, latest inspections), history with search and filters, tolerances
  and calibration, model page with test results and limits.
- ✅ Every figure comes from the API or from the committed evaluation reports; samples are labelled.
- ✅ English and French, computer and phone; empty, loading and error states.
- ✅ API additions: statistics, reason codes, time zones, test metrics.
- ✅ Tests: frontend 42 (Vitest, Testing Library).

## Phase 8 - Testing and quality ✅

- ✅ Unit, API, image, inference, measurement, rule and PDF tests: backend 117, ML 79.
- ✅ End-to-end: 14 Playwright tests drive a real browser, the API, PostgreSQL and the published
  model: complete inspection, refusals, history, calibration, sleeping server, French phone.
- ✅ Accessibility (axe, WCAG 2.2 AA rules) and horizontal overflow checked on every page, on
  computer and phone.
- ✅ Faults found while writing these tests and fixed: links placed inside an element declared as an
  image, invisible file fields exposed to screen readers without a name, and the router's raw error
  screen when the site is updated behind an open tab.
- ✅ Linting and formatting: ruff (backend, ML), oxlint, Prettier and the TypeScript compiler
  (frontend). All in CI.

## Phase 9 - Deployment and CI/CD 🚧

- ✅ Model published as a GitHub release, under the licence of the dataset; the image checks its
  SHA-256.
- ✅ Image storage in a private Vercel Blob store, request limits per visitor and per day.
- ✅ Start of the production image reduced from 53-72 s to 30 s at 0.1 CPU.
- ✅ Web app deployed on Vercel, updated at each push.
- ✅ Render service created and configured, except its two secrets.
- ✅ CI job that deploys the API once every test has passed ([deployment.md](deployment.md)).
- ✅ Production image started against a PostgreSQL server that requires TLS, with a database address
  in the exact form given by Neon; a malformed address does not reach the logs.
- ⏳ Secrets `DATABASE_URL` and `BLOB_READ_WRITE_TOKEN` in Render, `RENDER_DEPLOY_HOOK` in GitHub:
  only the owner of the accounts can enter them.
- ⏳ Checks on the public address: end-to-end tests, request limits against forged addresses, images
  kept after a restart, wake-up time and speed of the real host.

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

### 2026-12-28 - Phase 3

- Fitting made memory-safe for the 2 GB container: two-pass PatchCore coreset (1 152 →
  718 MB with ResNet-18), in-place PaDiM covariances (2 028 → 988 MB).
- Candidates evaluated on validation; selection rule applied; deployment feasibility
  checked on validation images before the single test run.
- Hosting budget settled: free tier accepted with ~5-7 s per analysis.
- Open questions: cloud database and object storage provider (phase 5/9).

### 2026-12-28 - Phase 4

- Support gate, part outline, regions, calibration and complete pipeline written, frozen on
  validation (commit `0949f7a`), then evaluated once on test.
- The deployed artifact is now compared with PyTorch on all validation images, not only on
  the 10 images of the export check.
- Model artifact: private Hugging Face repository created. It holds the model card and the
  manifest; **the two weight files (41 MB) are not
  uploaded yet** (they need a login on the development machine or a browser upload).
- Open questions: cloud database and object storage provider (phase 5/9).

### 2026-12-28 - Phase 5

- API, database, quality rules, calibration and PDF written and tested, then checked with the real
  model on the validation images. The test split was not used.
- Load tests on the production image changed the design: photos are reduced to 1600 px while being
  decoded, and connections are released before the response is sent.
- Open questions: cloud database and object storage provider (phase 9); upload of the two weight
  files to the private model repository.

### 2026-12-28 - Phases 6, 8 and 9

- Web app designed, built and reviewed on screen in both languages; end-to-end tests added.
- Hosting settled: Neon and Vercel Blob (no payment card), Render Free, Vercel. The model is
  published as a public GitHub release, which replaces the private Hugging Face repository.
- First CI run of the end-to-end tests: 13 of 14 passed. The contrast check had measured a colour in
  the middle of a transition; it now waits for the end of the animations.
- The public API does not run yet: its first deployment stopped, as intended, because no database
  is configured.

**Next session**, in this order:

1. The account owner enters the secrets (steps 1, 2, 3 and 5 of [deployment.md](deployment.md)) and
   chooses *Save, rebuild, and deploy* in Render.
2. Check that the deployed commit is the latest one, and that `/ready` answers.
3. Run the `@smoke` tests on the public site.
4. Send forged `CF-Connecting-IP` and `X-Forwarded-For` headers and check that the limit per visitor
   still counts correctly.
5. Restart the API and check that the images of an earlier inspection are still there.
6. Measure the wake-up, an analysis, a PDF report and the memory. Update [api.md](api.md) and, if
   needed, the waiting times announced by the interface (`analysingNote`, `waking`).
7. Add the demo link to the README, replace its status note, and close phase 9.
