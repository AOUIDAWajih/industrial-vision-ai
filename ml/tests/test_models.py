"""Tests of the PyTorch parts (skipped when PyTorch is not installed). No weight download:
backbones are built with random weights."""

import numpy as np
import pytest

torch = pytest.importorskip("torch")

from anomaly.models import (  # noqa: E402 - after importorskip on purpose
    PadimEmbedder,
    PatchCoreEmbedder,
    embed,
    fit_padim,
    fit_patchcore,
    greedy_coreset_order,
)


def test_coreset_order_is_incremental_and_spreads_points():
    rng = torch.Generator().manual_seed(0)
    cluster_a = torch.randn(100, 8, generator=rng) * 0.01
    cluster_b = torch.randn(100, 8, generator=rng) * 0.01 + 10.0
    features = torch.cat([cluster_a, cluster_b])

    order = greedy_coreset_order(features, count=10, projection_dim=8, seed=0)

    assert len(set(order.tolist())) == 10
    first_two = order[:2].tolist()
    assert (first_two[0] < 100) != (first_two[1] < 100), "the second pick is in the other cluster"
    assert torch.equal(greedy_coreset_order(features, 4, 8, seed=0), order[:4])


def test_patchcore_embedder_output_shape():
    embedder = PatchCoreEmbedder("resnet18", pretrained=False)

    with torch.no_grad():
        out = embedder(torch.zeros(2, 3, 64, 64))

    assert out.shape == (2, 128 + 256, 8, 8)


def test_fit_patchcore_returns_a_coreset_of_the_patches():
    embedder = PatchCoreEmbedder("resnet18", pretrained=False)
    batches = [
        np.random.default_rng(i).normal(size=(2, 3, 64, 64)).astype(np.float32) for i in range(2)
    ]

    bank, total = fit_patchcore(embedder, lambda: iter(batches), coreset_ratio=0.1)

    assert total == 4 * 8 * 8
    assert bank.shape == (int(np.ceil(0.1 * total)), 384)
    # Every bank row is one of the real patch embeddings, gathered in the second pass.
    patches = np.concatenate(
        [embed(embedder, b).permute(0, 2, 3, 1).reshape(-1, 384).numpy() for b in batches]
    )
    nearest = ((bank[:, None, :] - patches[None, :, :]) ** 2).sum(-1).min(axis=1)
    np.testing.assert_allclose(nearest, 0.0, atol=1e-6)
    assert len(np.unique(bank, axis=0)) == len(bank)


def test_fit_padim_produces_symmetric_positive_inverse_covariances():
    embedder = PadimEmbedder("resnet18", channels=10, seed=0, pretrained=False)
    batches = [
        np.random.default_rng(i).normal(size=(3, 3, 64, 64)).astype(np.float32) for i in range(2)
    ]

    mean, inverse = fit_padim(embedder, batches)

    assert mean.shape == (16 * 16, 10)
    assert inverse.shape == (16 * 16, 10, 10)
    np.testing.assert_allclose(inverse, inverse.transpose(0, 2, 1), rtol=1e-3, atol=1e-3)
    assert np.all(np.linalg.eigvalsh(inverse[0].astype(np.float64)) > 0)


def test_fit_padim_matches_a_reference_covariance_per_position():
    embedder = PadimEmbedder("resnet18", channels=6, seed=1, pretrained=False)
    batches = [
        np.random.default_rng(10 + i).normal(size=(4, 3, 32, 32)).astype(np.float32)
        for i in range(3)
    ]

    mean, inverse = fit_padim(embedder, batches, epsilon=0.01)

    x = np.concatenate([embed(embedder, b).flatten(2).double().numpy() for b in batches])
    x = x.transpose(2, 0, 1)  # (P, N, d)
    np.testing.assert_allclose(mean, x.mean(axis=1), rtol=1e-5, atol=1e-6)
    for p in (0, len(x) // 2, len(x) - 1):
        reference = np.cov(x[p], rowvar=False) + 0.01 * np.eye(x.shape[2])
        np.testing.assert_allclose(inverse[p], np.linalg.inv(reference), rtol=1e-3, atol=1e-3)
