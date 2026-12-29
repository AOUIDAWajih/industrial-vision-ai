# API

Interactive documentation: `http://localhost:8100/docs` (Swagger) and `/openapi.json`. This page
explains the behaviour that a schema does not show.

## Endpoints

| Method and path | Purpose |
|---|---|
| `GET /health` | The process is alive. Never touches the database or the model |
| `GET /ready` | Whether the database answers and the model is loaded |
| `POST /api/v1/inspections` | Analyse a photo (multipart field `file`) and store the result |
| `GET /api/v1/inspections` | History, newest first. Filters: `status` (repeatable), `search`, `date_from`, `date_to`, `timezone`; `page`, `page_size` |
| `GET /api/v1/inspections/{id}` | One inspection with its regions, checks and image links |
| `DELETE /api/v1/inspections/{id}` | Delete the result and its images |
| `GET /api/v1/inspections/{id}/images/{view}` | `original`, `annotated`, `heatmap` (transparent layer) or `mask` |
| `GET /api/v1/inspections/{id}/report` | PDF report, built on demand |
| `GET`, `PUT /api/v1/quality-rules` | Tolerances applied to the next inspections |
| `GET`, `POST`, `DELETE /api/v1/calibration` | Pixel size, from a reference part ([calibration.md](calibration.md)) |
| `GET /api/v1/statistics` | Counts per status and per day, and latest scores, over `days` (30 by default) |
| `GET /api/v1/model` | Model version, thresholds, validation and test metrics, supported conditions |

```bash
KEY=$(python -c "import uuid; print(uuid.uuid4())")   # keep it: it opens your history
curl -H "X-Workspace-Key: $KEY" -F "file=@nut.png" http://localhost:8100/api/v1/inspections
```

## Private workspaces without accounts

Every endpoint about inspections, rules or calibration needs the header `X-Workspace-Key`: 32 to
128 letters, digits, `-` or `_`, generated at random by the client. The key is the only link to
the data. The server stores its SHA-256, never the key, and answers `404` for an inspection of
another workspace. Whoever holds the key can read and delete the workspace; a lost key cannot be
recovered.

## Statuses

`model_decision` is what the model concluded. `status` is the final result, after the quality
rules. Both are stored, with a copy of the tolerances, calibration and model version used, so a
later change of settings never rewrites a past result.

| Model decision | Tolerances | Final status |
|---|---|---|
| `CONFORMING` | any | `CONFORMING` |
| `REVIEW_REQUIRED` | any | `REVIEW_REQUIRED` |
| `NON_CONFORMING` | none configured | `NON_CONFORMING` |
| `NON_CONFORMING` | at least one exceeded, or not measurable | `NON_CONFORMING` |
| `NON_CONFORMING` | all respected | `REVIEW_REQUIRED`: a person confirms |
| `NON_CONFORMING`, anomaly not located | any | `NON_CONFORMING` |
| `UNSUPPORTED_IMAGE` | any | `UNSUPPORTED_IMAGE`, with `unsupported_reasons` |

Three tolerances exist, all optional: `max_region_count`, `max_total_area_percent` (share of the
part's silhouette) and `max_region_length_mm` (needs a calibration). A tolerance never turns an
anomaly into `CONFORMING`: a region's area differs from the real defect by a factor of up to 7
([model.md](model.md), section 10), which is too imprecise to accept a part automatically.

`reason` gives the cause of the final status as a stable code, which clients translate:
`NO_ANOMALY`, `MODEL_UNSURE`, `WITHIN_TOLERANCES`, `NO_TOLERANCE`, `NOT_LOCATED`,
`TOLERANCE_EXCEEDED`, `TOLERANCE_NOT_MEASURABLE`, `NOT_ANALYSED`. `explanation` says the same in
English. `score_scale` holds the thresholds of the model that produced the score: scores of two
model versions are not comparable.

`timezone` (an IANA name such as `Europe/Paris`, UTC by default) decides when a day starts, for
the date filters and the daily counts.

An unsupported photo is a normal answer (`201`), not an error. It appears in the history with its
reasons, but the photo is not stored: it can be anything, including a private picture.

## Images

* JPEG and PNG, 8 bits per channel, up to 10 MB and 20 million pixels. The content decides, not
  the file name or the declared type.
* Photos larger than 1600 px are reduced before the analysis. `image_width` and `image_height`
  describe the analysed image, to which all pixel values refer; `upload_width` and
  `upload_height` describe the file sent.
* Stored images are re-encoded from the pixels, so metadata such as GPS positions disappears.
  The SHA-256 of the upload is recorded.
* Inspections and their images are deleted after `RETENTION_DAYS` (30 by default, 0 = never), at
  startup and after each new inspection.

## Errors

One format everywhere: `{"error": {"code": "FILE_TOO_LARGE", "message": "..."}}`.

| HTTP | Codes |
|---|---|
| 401 | `WORKSPACE_KEY_REQUIRED` |
| 404 | `NOT_FOUND` |
| 413 | `FILE_TOO_LARGE` |
| 415 | `UNSUPPORTED_FILE_TYPE` |
| 422 | `INVALID_REQUEST`, `EMPTY_FILE`, `CORRUPTED_IMAGE`, `TOO_MANY_PIXELS`, `TRANSPARENT_IMAGE`, `UNSUPPORTED_BIT_DEPTH`, `REFERENCE_UNSUPPORTED`, `REFERENCE_NOT_CONFORMING` |
| 429 | `TOO_MANY_REQUESTS` (with `Retry-After`) |
| 503 | `BUSY` (with `Retry-After`), `MODEL_UNAVAILABLE`, `DATABASE_UNAVAILABLE`, `STORAGE_UNAVAILABLE` |
| 500 | `INTERNAL_ERROR` |

## Behaviour under load

`POST` is synchronous: the answer is the result. One analysis runs at a time, because the target
server has 0.1 CPU and 512 MB; the others wait up to 30 seconds, then receive `503 BUSY`. Without
a model, the API still starts and serves the history; only new analyses are refused.

The public demonstration also limits the analyses and calibrations, per visitor and in total
(`ANALYSES_PER_CLIENT_HOURLY`, `ANALYSES_TOTAL_DAILY`, 0 = no limit). A refused photo is not even
received. The visitor is identified by the address that the host's proxy writes in
`CLIENT_IP_HEADER`; the counters are in memory and restart with the server.

Measured on the public API (Render Free, Frankfurt) on 2026-12-29 from a home connection, and before
that on the production image with 0.1 CPU and 512 MB on the development computer. One to ten
requests per figure, so these are orders of magnitude; the free host is not constant. The metrics of the host show a limit of
0.15 CPU.

| Operation | Public API | Emulated, 0.1 CPU |
|---|---:|---:|
| Wake-up after 15 idle minutes, until `/ready` answers | 22 s | 30 s |
| Analysis of a 700 px photo, complete request | 4.4-9.4 s, median 5.2 s | 7.7-9.3 s |
| - of which the pipeline (`analysis_ms`) | 2.1-6.2 s | |
| Analysis of a 20-megapixel JPEG | 7.2-9.7 s | 12-18 s |
| Analysis of a 20-megapixel PNG with an alpha channel | not measured | 26-35 s |
| PDF report, 700 px photo | 0.8-1.2 s | 1.9-3.0 s |
| `/health` during an analysis | not measured | 0.05 s |

Also checked on the public API:

* the limit of 30 analyses per hour holds when `X-Forwarded-For`, `X-Real-IP` or `True-Client-IP` are
  forged, a request with a forged `CF-Connecting-IP` is refused by the host's proxy, and a visitor on
  another network is counted apart;
* after a new deployment, the images of an earlier inspection are identical, byte for byte;
* another browser receives 404 for an inspection and its images; deleting removes both.

The host reports 150 to 200 MB of memory, one figure per minute, so short peaks do not show. On the
development computer: 200 to 250 MB in normal use, 386 MB at most for one request (the 20-megapixel
PNG above). Under 32 uploads sent eight at a time (at 1 CPU), the peak was 447 MB, every request
succeeded and the process stayed at 177 MB afterwards.

The measurements on the development computer found three faults, now fixed and covered by tests or
by the image settings:

1. A 20-megapixel photo exceeded 512 MB and the server was killed: Pillow uses 4 bytes per pixel
   and the decoding kept several full-size copies. Photos are now reduced while being decoded.
2. Freed images stayed in the memory allocator. `MALLOC_ARENA_MAX=1` and
   `MALLOC_MMAP_THRESHOLD_=1048576` make them return to the system; with the default settings, the
   same 32 uploads killed the server in the first round.
3. A request kept its database connection while its background purge waited for another one, which
   blocked the API for 30 seconds under simultaneous uploads.

The start first took 53 to 72 s. Two causes, both removed: the official Python image ships its
standard library without bytecode, so Python recompiled it at each start, and the migrations ran in
a second process that imported the same libraries again.
