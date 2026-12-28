# syntax=docker/dockerfile:1
# Inference-only image (no PyTorch), used to measure RAM and latency of exported models
# under hosting-like limits, e.g.:
#   docker run --rm --memory=512m --cpus=0.15 -v ./ml:/workspace/ml iva-infer \
#       python scripts/infer.py --artifact models/<name> --image <path>
FROM python:3.12-slim
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    PYTHONPATH=/workspace/ml
WORKDIR /workspace/ml
COPY requirements-infer.txt ./
RUN pip install --root-user-action=ignore -r requirements-infer.txt
