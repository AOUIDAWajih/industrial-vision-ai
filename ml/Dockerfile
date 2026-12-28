# syntax=docker/dockerfile:1
# Offline ML environment (dataset inspection, fitting, evaluation, export). CPU only.
FROM python:3.12-slim
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    MPLBACKEND=Agg
WORKDIR /workspace/ml
COPY requirements.txt requirements-dev.txt ./
RUN pip install --root-user-action=ignore -r requirements-dev.txt
