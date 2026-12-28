# syntax=docker/dockerfile:1
# Build from the repository root, because the API runs the inference package of ml/:
#   docker build -f backend/Dockerfile --target prod .
# /app/../ml resolves to /ml, the same relative path as in the repository.

# ---- base: shared runtime settings ------------------------------------------
FROM python:3.12-slim AS base
# One BLAS thread: must be set before NumPy is imported. The host gives a fraction of a CPU,
# where more threads only add throttling.
# The two MALLOC settings make freed images return to the system. Without them, eight
# simultaneous uploads exceeded 512 MB and the process was killed (measured, docs/api.md).
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    PYTHONPATH=/app:/ml \
    OPENBLAS_NUM_THREADS=1 \
    MODEL_DIR=/models/current \
    STORAGE_DIR=/data/images \
    MALLOC_ARENA_MAX=1 \
    MALLOC_MMAP_THRESHOLD_=1048576
WORKDIR /app
RUN useradd --create-home --uid 1000 appuser \
    && mkdir -p /data/images && chown appuser /data/images
COPY ml/requirements-infer.txt /ml/
COPY backend/requirements.txt ./
RUN pip install --root-user-action=ignore -r requirements.txt

# ---- dev: hot reload + test/lint tools (source is bind-mounted by compose) ---
FROM base AS dev
COPY backend/requirements-dev.txt ./
RUN pip install --root-user-action=ignore -r requirements-dev.txt
COPY ml/anomaly /ml/anomaly
COPY backend/ .
USER appuser
EXPOSE 8000
CMD ["sh", "-c", "alembic upgrade head && exec uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload --reload-dir app --reload-dir /ml/anomaly"]

# ---- prod: runtime dependencies only. The model is not in the image: mount or fetch it. ---
FROM base AS prod
COPY ml/anomaly /ml/anomaly
COPY backend/alembic.ini ./
COPY backend/migrations ./migrations
COPY backend/app ./app
USER appuser
EXPOSE 8000
# Most hosts inject PORT; default to 8000 locally. One worker: each one loads the model.
CMD ["sh", "-c", "alembic upgrade head && exec uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-8000} --workers 1"]
