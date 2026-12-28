import numpy as np
import pytest

from anomaly.metrics import aupro, bootstrap_interval, image_auroc, pixel_auroc


def masks_and_maps(perfect: bool):
    masks = np.zeros((2, 32, 32), dtype=bool)
    masks[0, 4:8, 4:8] = True  # small region
    masks[1, 10:30, 10:30] = True  # large region
    rng = np.random.default_rng(0)
    maps = rng.random(masks.shape).astype(np.float32) * 0.5
    if perfect:
        maps[masks] += 1.0
    return masks, maps


def test_image_auroc_is_one_for_perfect_ranking():
    assert image_auroc(np.array([0, 0, 1, 1]), np.array([0.1, 0.2, 0.8, 0.9])) == 1.0


def test_pixel_auroc_is_one_for_perfect_maps():
    masks, maps = masks_and_maps(perfect=True)
    assert pixel_auroc(masks, maps) == 1.0


def test_aupro_is_one_for_perfect_maps_and_low_for_random_maps():
    masks, perfect = masks_and_maps(perfect=True)
    _, random_maps = masks_and_maps(perfect=False)

    assert aupro(masks, perfect) == pytest.approx(1.0, abs=1e-6)
    # With random maps PRO tracks FPR, so the normalised area up to FPR=0.3 is about 0.15.
    assert aupro(masks, random_maps) == pytest.approx(0.15, abs=0.05)


def test_aupro_weighs_small_regions_like_large_ones():
    masks, maps = masks_and_maps(perfect=False)
    maps[1][masks[1]] += 1.0  # only the large region is detected

    # Pixel AUROC is dominated by the large region; AUPRO counts each region once.
    assert pixel_auroc(masks, maps) > 0.9
    assert aupro(masks, maps) < 0.65


def test_aupro_requires_an_anomalous_region():
    with pytest.raises(ValueError):
        aupro(np.zeros((1, 8, 8), dtype=bool), np.zeros((1, 8, 8)))


def test_bootstrap_interval_contains_the_point_estimate():
    rng = np.random.default_rng(1)
    labels = np.array([0] * 20 + [1] * 20)
    scores = labels + rng.normal(0, 0.8, size=40)

    low, high = bootstrap_interval(labels, scores, n_resamples=500)

    assert low <= image_auroc(labels, scores) <= high
    assert 0.0 <= low < high <= 1.0
