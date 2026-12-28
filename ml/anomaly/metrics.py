"""Evaluation metrics (NumPy, scikit-learn, OpenCV)."""

from __future__ import annotations

import cv2
import numpy as np
from sklearn.metrics import roc_auc_score


def image_auroc(labels: np.ndarray, scores: np.ndarray) -> float:
    return float(roc_auc_score(labels.astype(int), scores))


def pixel_auroc(masks: np.ndarray, maps: np.ndarray) -> float:
    return float(roc_auc_score(masks.ravel().astype(int), maps.ravel()))


def aupro(
    masks: np.ndarray, maps: np.ndarray, fpr_limit: float = 0.3, num_thresholds: int = 200
) -> float:
    """Normalised area under the per-region-overlap curve up to `fpr_limit` (MVTec AD metric).

    Every connected ground-truth region weighs the same, so small defects count as much as
    large ones (unlike pixel AUROC). Thresholds are quantiles of the defect-free pixel scores,
    which spreads them evenly over the false-positive-rate axis.
    """
    labels = np.zeros(masks.shape, dtype=np.int32)
    next_id = 0
    for i, mask in enumerate(masks):
        if mask.any():
            count, region_labels = cv2.connectedComponents(mask.astype(np.uint8), connectivity=8)
            region_labels[region_labels > 0] += next_id
            labels[i] = region_labels
            next_id += count - 1
    if next_id == 0:
        raise ValueError("AUPRO needs at least one anomalous region")

    flat_labels = labels.ravel()
    flat_maps = maps.ravel()
    region_sizes = np.bincount(flat_labels, minlength=next_id + 1)[1:]
    normal_scores = flat_maps[flat_labels == 0]
    region_pixels = flat_labels > 0
    region_scores, region_ids = flat_maps[region_pixels], flat_labels[region_pixels]

    targets = np.linspace(0.0, fpr_limit, num_thresholds)
    thresholds = np.quantile(normal_scores, 1.0 - targets)
    fprs, pros = [], []
    for threshold in thresholds:
        fprs.append(float((normal_scores > threshold).mean()))
        hits = np.bincount(region_ids[region_scores > threshold], minlength=next_id + 1)[1:]
        pros.append(float((hits / region_sizes).mean()))

    fprs_arr, pros_arr = np.asarray(fprs), np.asarray(pros)
    order = np.argsort(fprs_arr, kind="stable")
    fprs_arr, pros_arr = fprs_arr[order], pros_arr[order]
    keep = fprs_arr <= fpr_limit
    x = np.append(fprs_arr[keep], fpr_limit)
    y = np.append(pros_arr[keep], np.interp(fpr_limit, fprs_arr, pros_arr))
    return float(np.trapezoid(y, x) / fpr_limit)


def bootstrap_interval(
    labels: np.ndarray,
    scores: np.ndarray,
    n_resamples: int = 2000,
    confidence: float = 0.95,
    seed: int = 0,
) -> tuple[float, float]:
    """Percentile bootstrap confidence interval of the image AUROC (resampling images)."""
    rng = np.random.default_rng(seed)
    values = []
    for _ in range(n_resamples):
        index = rng.integers(0, len(labels), len(labels))
        if labels[index].min() == labels[index].max():
            continue  # a resample with a single class has no AUROC
        values.append(roc_auc_score(labels[index].astype(int), scores[index]))
    alpha = (1.0 - confidence) / 2.0
    return float(np.quantile(values, alpha)), float(np.quantile(values, 1.0 - alpha))
