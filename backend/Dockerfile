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
    && mkdir -p /models/current /data/images && chown appuser /data/images
# The trained model, published with its own licence (CC BY-NC-SA 4.0): ml/models/README.md.
ADD --chmod=644 --checksum=sha256:1764b92cb9e80fed66a040034f9eb789c7acdfc7ba2f50b41b94ef3ea4dcaab6 \
    https://github.com/AOUIDAWajih/industrial-vision-ai/releases/download/model-v1/embedder.onnx /models/current/
ADD --chmod=644 --checksum=sha256:ed0f8a30a5b24feed63037a64f4ddb8bd8a291b9b14362844a07f4fa9dde3bee \
    https://github.com/AOUIDAWajih/industrial-vision-ai/releases/download/model-v1/model.npz /models/current/
ADD --chmod=644 --checksum=sha256:4e65c850059649072d4847ca245764189aa5b0fae6717c35d7536451d44bcb22 \
    https://github.com/AOUIDAWajih/industrial-vision-ai/releases/download/model-v1/manifest.json /models/current/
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

# ---- prod: runtime dependencies only ----------------------------------------
FROM base AS prod
COPY ml/anomaly /ml/anomaly
COPY backend/alembic.ini ./
COPY backend/migrations ./migrations
COPY backend/app ./app
COPY backend/serve.py ./
# The official image ships the standard library without its bytecode, and the container cannot
# write it: without this step, Python recompiles all of it at each cold start.
RUN python -m compileall -q -j 0 /usr/local/lib/python3.12 /app /ml
USER appuser
EXPOSE 8000
CMD ["python", "serve.py"]
