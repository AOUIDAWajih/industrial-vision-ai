"""Rebuild the PyTorch embedder of a fitted model (requires PyTorch)."""

from __future__ import annotations

import numpy as np
import torch

from anomaly.candidates import SEED, FittedModel
from anomaly.inference import EmbedFn
from anomaly.models import PadimEmbedder, PatchCoreEmbedder


def build_embedder(model: FittedModel) -> torch.nn.Module:
    config = model.config
    if config["method"] == "patchcore":
        return PatchCoreEmbedder(config["backbone"])
    embedder = PadimEmbedder(config["backbone"], config["channels"], seed=SEED)
    if not np.array_equal(embedder.channel_index.numpy(), model.arrays["channel_index"]):
        raise RuntimeError("PaDiM channel selection differs from the fitted model")
    return embedder


def torch_embed_fn(embedder: torch.nn.Module) -> EmbedFn:
    def run(batch: np.ndarray) -> np.ndarray:
        with torch.no_grad():
            return embedder(torch.from_numpy(batch)).numpy()

    return run
