"""Scoring of embeddings against a fitted model (NumPy only, usable without PyTorch)."""

from __future__ import annotations

import numpy as np


class PatchCoreScorer:
    """Nearest-neighbour distance of every patch embedding to the PatchCore memory bank."""

    def __init__(self, memory_bank: np.ndarray, chunk_size: int = 4096) -> None:
        if memory_bank.ndim != 2 or len(memory_bank) == 0:
            raise ValueError("memory bank must be a non-empty (M, D) array")
        self.memory_bank = np.ascontiguousarray(memory_bank, dtype=np.float32)
        self.bank_sq_norms = (self.memory_bank**2).sum(axis=1)
        self.chunk_size = chunk_size

    def patch_scores(self, embedding: np.ndarray) -> np.ndarray:
        """embedding: (D, h, w) -> (h, w) Euclidean distance to the nearest memory patch."""
        dim, height, width = embedding.shape
        if dim != self.memory_bank.shape[1]:
            raise ValueError(
                f"embedding has {dim} channels, memory bank {self.memory_bank.shape[1]}"
            )
        queries = embedding.reshape(dim, -1).T.astype(np.float32)
        query_sq = (queries**2).sum(axis=1)
        best = np.full(len(queries), np.inf, dtype=np.float32)
        for start in range(0, len(self.memory_bank), self.chunk_size):
            bank = self.memory_bank[start : start + self.chunk_size]
            d2 = (
                query_sq[:, None]
                - 2.0 * queries @ bank.T
                + self.bank_sq_norms[None, start : start + len(bank)]
            )
            np.minimum(best, d2.min(axis=1), out=best)
        return np.sqrt(np.maximum(best, 0.0)).reshape(height, width)


class PadimScorer:
    """Mahalanobis distance of every position embedding to its fitted Gaussian."""

    def __init__(self, mean: np.ndarray, inv_covariance: np.ndarray) -> None:
        # mean: (P, d), inv_covariance: (P, d, d) with P = h * w positions
        self.mean = mean.astype(np.float32)
        self.inv_covariance = inv_covariance.astype(np.float32)

    def patch_scores(self, embedding: np.ndarray) -> np.ndarray:
        dim, height, width = embedding.shape
        diff = embedding.reshape(dim, -1).T - self.mean  # (P, d)
        d2 = np.einsum("pi,pij,pj->p", diff, self.inv_covariance, diff)
        return np.sqrt(np.maximum(d2, 0.0)).reshape(height, width)
