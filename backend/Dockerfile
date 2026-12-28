# syntax=docker/dockerfile:1

# ---- base: shared runtime settings ------------------------------------------
FROM python:3.12-slim AS base
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1
WORKDIR /app
RUN useradd --create-home --uid 1000 appuser

# ---- dev: hot reload + test/lint tools (source is bind-mounted by compose) ---
FROM base AS dev
COPY requirements.txt requirements-dev.txt ./
RUN pip install --root-user-action=ignore -r requirements-dev.txt
COPY . .
USER appuser
EXPOSE 8000
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000", "--reload"]

# ---- prod: runtime dependencies only ----------------------------------------
FROM base AS prod
COPY requirements.txt ./
RUN pip install --root-user-action=ignore -r requirements.txt
COPY app ./app
USER appuser
EXPOSE 8000
# Most hosts inject PORT; default to 8000 locally.
CMD ["sh", "-c", "exec uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-8000}"]
