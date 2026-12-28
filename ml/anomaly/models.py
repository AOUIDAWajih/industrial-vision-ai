"""PyTorch parts: ImageNet backbones, PatchCore / PaDiM embedders and fitting.

Only the embedders are exported to ONNX. Fitting produces plain NumPy arrays (memory bank,
Gaussian parameters) consumed by `anomaly.scoring`, so inference does not need PyTorch.
"""

from __future__ import annotations

import math
from collections.abc import Callable, Iterable

import numpy as np
import torch
import torch.nn.functional as F  # noqa: N812 - conventional alias
from torch import nn
from torchvision.models import (
    ResNet18_Weights,
    Wide_ResNet50_2_Weights,
    resnet18,
    wide_resnet50_2,
)

BACKBONES = {
    "resnet18": (resnet18, ResNet18_Weights.IMAGENET1K_V1),
    "wide_resnet50_2": (wide_resnet50_2, Wide_ResNet50_2_Weights.IMAGENET1K_V1),
}


class FeatureExtractor(nn.Module):
    """Frozen ImageNet ResNet truncated after layer3; returns layer1..layer3 feature maps."""

    def __init__(self, backbone: str, pretrained: bool = True) -> None:
        super().__init__()
        constructor, weights = BACKBONES[backbone]
        model = constructor(weights=weights if pretrained else None)
        self.stem = nn.Sequential(model.conv1, model.bn1, model.relu, model.maxpool)
        self.layer1, self.layer2, self.layer3 = model.layer1, model.layer2, model.layer3
        self.eval().requires_grad_(False)

    def forward(self, x: torch.Tensor) -> tuple[torch.Tensor, torch.Tensor, torch.Tensor]:
        f1 = self.layer1(self.stem(x))
        f2 = self.layer2(f1)
        f3 = self.layer3(f2)
        return f1, f2, f3


class PatchCoreEmbedder(nn.Module):
    """Locally aggregated layer2 + layer3 features at layer2 resolution (stride 8).

    Output: (B, C2 + C3, H/8, W/8). Each spatial position is one patch embedding.
    """

    def __init__(self, backbone: str, pretrained: bool = True) -> None:
        super().__init__()
        self.extractor = FeatureExtractor(backbone, pretrained)
        self.aggregate = nn.AvgPool2d(kernel_size=3, stride=1, padding=1)
        self.eval()

    def forward(self, x: torch.Tensor) -> torch.Tensor:
        _, f2, f3 = self.extractor(x)
        f2 = self.aggregate(f2)
        f3 = F.interpolate(
            self.aggregate(f3), size=f2.shape[-2:], mode="bilinear", align_corners=False
        )
        return torch.cat([f2, f3], dim=1)


class PadimEmbedder(nn.Module):
    """layer1..layer3 features at layer1 resolution (stride 4), random channel subset."""

    def __init__(self, backbone: str, channels: int, seed: int, pretrained: bool = True) -> None:
        super().__init__()
        self.extractor = FeatureExtractor(backbone, pretrained)
        with torch.no_grad():
            dummy = self.extractor(torch.zeros(1, 3, 64, 64))
        total = sum(f.shape[1] for f in dummy)  # channels of layer1 + layer2 + layer3
        generator = torch.Generator().manual_seed(seed)
        index = torch.randperm(total, generator=generator)[:channels].sort().values
        self.register_buffer("channel_index", index)
        self.eval()

    def forward(self, x: torch.Tensor) -> torch.Tensor:
        f1, f2, f3 = self.extractor(x)
        size = f1.shape[-2:]
        f2 = F.interpolate(f2, size=size, mode="bilinear", align_corners=False)
        f3 = F.interpolate(f3, size=size, mode="bilinear", align_corners=False)
        return torch.index_select(torch.cat([f1, f2, f3], dim=1), 1, self.channel_index)


@torch.no_grad()
def embed(embedder: nn.Module, batch: np.ndarray) -> torch.Tensor:
    return embedder(torch.from_numpy(batch))


def greedy_coreset_order(
    features: torch.Tensor, count: int, projection_dim: int = 128, seed: int = 0
) -> torch.Tensor:
    """Indices of `count` features chosen by greedy k-center selection (PatchCore).

    Distances are computed on a random projection (Johnson-Lindenstrauss) for speed.
    The order is incremental: the first k indices are the k-point coreset for any k <= count.
    """
    num, dim = features.shape
    count = min(count, num)
    generator = torch.Generator().manual_seed(seed)
    if projection_dim < dim:
        projection = torch.randn(dim, projection_dim, generator=generator) / math.sqrt(
            projection_dim
        )
        reduced = features @ projection
    else:
        reduced = features
    sq_norms = (reduced**2).sum(dim=1)

    selected = torch.empty(count, dtype=torch.long)
    current = int(torch.randint(num, (1,), generator=generator))
    min_d2 = torch.full((num,), float("inf"))
    for i in range(count):
        selected[i] = current
        center = reduced[current]
        d2 = sq_norms - 2.0 * (reduced @ center) + sq_norms[current]
        torch.minimum(min_d2, d2, out=min_d2)
        current = int(torch.argmax(min_d2))
    return selected


def _patches(embedder: nn.Module, batch: np.ndarray) -> torch.Tensor:
    emb = embed(embedder, batch)  # (B, D, h, w)
    return emb.permute(0, 2, 3, 1).reshape(-1, emb.shape[1])  # (B * h * w, D)


def fit_patchcore(
    embedder: PatchCoreEmbedder,
    make_batches: Callable[[], Iterable[np.ndarray]],
    coreset_ratio: float,
    projection_dim: int = 128,
    seed: int = 0,
) -> tuple[np.ndarray, int]:
    """Return (memory bank ordered by greedy selection, total number of patches).

    Two passes over the images keep memory low: the first keeps only a random projection of
    every patch (enough for the coreset selection), the second gathers the full embeddings
    of the selected patches. Peak memory no longer grows with embedding width x patches.
    """
    generator = torch.Generator().manual_seed(seed)
    projection = None
    reduced_chunks = []
    for batch in make_batches():
        patches = _patches(embedder, batch)
        if projection is None:
            projection = torch.randn(patches.shape[1], projection_dim, generator=generator)
            projection /= math.sqrt(projection_dim)
        reduced_chunks.append(
            patches @ projection if projection_dim < patches.shape[1] else patches
        )
    reduced = torch.cat(reduced_chunks)
    del reduced_chunks
    total = len(reduced)
    order = greedy_coreset_order(
        reduced, math.ceil(coreset_ratio * total), projection_dim=reduced.shape[1], seed=seed
    )
    del reduced

    bank: torch.Tensor | None = None
    offset = 0
    for batch in make_batches():
        patches = _patches(embedder, batch)
        if bank is None:
            bank = torch.empty(len(order), patches.shape[1])
        ranks = ((order >= offset) & (order < offset + len(patches))).nonzero().squeeze(1)
        bank[ranks] = patches[order[ranks] - offset]
        offset += len(patches)
    if offset != total or bank is None:
        raise RuntimeError("the second pass did not see the same images as the first")
    return bank.numpy().astype(np.float32), total


def fit_padim(
    embedder: PadimEmbedder, batches: Iterable[np.ndarray], epsilon: float = 0.01
) -> tuple[np.ndarray, np.ndarray]:
    """Return (mean (P, d), inverse covariance (P, d, d)) of position-wise Gaussians.

    One (P, d, d) float64 accumulator is updated in place and turned into the covariance in
    place; the inverse is computed in position chunks straight into float32. With P = 4096 and
    d = 100 each (P, d, d) float64 tensor is ~330 MB, so avoiding temporaries matters.
    """
    count, total, outer = 0, None, None
    for batch in batches:
        x = embed(embedder, batch).double().flatten(2)  # (B, d, P)
        if outer is None:
            _, dim, positions = x.shape
            total = torch.zeros(positions, dim, dtype=torch.float64)
            outer = torch.zeros(positions, dim, dim, dtype=torch.float64)
        total += x.sum(dim=0).T
        xp = x.permute(2, 1, 0)  # (P, d, B)
        outer.baddbmm_(xp, xp.transpose(1, 2))  # += sum over the batch of x x^T
        count += x.shape[0]
    if count < 2 or outer is None or total is None:
        raise ValueError("PaDiM needs at least two images")
    mean = total / count
    covariance = outer  # in place from here on
    covariance.baddbmm_(mean[:, :, None], mean[:, None, :], alpha=-count)
    covariance /= count - 1
    covariance.diagonal(dim1=1, dim2=2).add_(epsilon)
    inverse = torch.empty(covariance.shape, dtype=torch.float32)
    for start in range(0, len(covariance), 256):
        inverse[start : start + 256] = torch.linalg.inv(covariance[start : start + 256])
    return mean.float().numpy(), inverse.numpy()
