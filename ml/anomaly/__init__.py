"""Anomaly detection building blocks: data loading, PatchCore, PaDiM, metrics, decisions.

Modules that need PyTorch (backbone, patchcore embedder, padim embedder) are imported
explicitly by the training scripts; data, scoring, metrics and decision logic are pure
NumPy so the same code can run in production without PyTorch.
"""
