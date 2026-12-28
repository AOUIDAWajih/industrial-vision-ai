"""From anomaly score to inspection decision (pure Python / NumPy).

Criterion, fixed before any validation score was computed:

* g_max = highest score among defect-free calibration images (validation/good + normal_holdout);
* d_min = lowest score among defective validation images;
* lower = min(g_max, d_min), upper = max(g_max, d_min);
* score < lower  -> CONFORMING        (no detected anomaly, never "the part is perfect");
* score > upper  -> NON_CONFORMING;
* otherwise      -> REVIEW_REQUIRED   (the band where calibration images of both kinds overlap,
                                       or the margin between them when they are separated).

With this rule no calibration defect is accepted and no calibration good part is rejected;
the review band absorbs the uncertainty. Both thresholds come from small samples, so they
are re-evaluated on the untouched test split.

Each threshold is by construction the exact score of one calibration image, so rounding
differences between runtimes (PyTorch, ONNX Runtime, another CPU) could push that image to the
wrong side. `decide` therefore widens the review band by SCORE_RTOL on both sides. Found in
phase 4: the ONNX artifact scored `test/color/004.png` 2.4e-7 below `lower` and accepted it.
"""

from __future__ import annotations

from collections import Counter
from collections.abc import Sequence
from dataclasses import asdict, dataclass

CONFORMING = "CONFORMING"
REVIEW_REQUIRED = "REVIEW_REQUIRED"
NON_CONFORMING = "NON_CONFORMING"
DECISIONS = (CONFORMING, REVIEW_REQUIRED, NON_CONFORMING)

SCORE_RTOL = 1e-4  # relative score difference tolerated between runtimes (checked at export)
DECISION_RULE = (
    f"score < lower * (1 - {SCORE_RTOL}): CONFORMING; "
    f"score > upper * (1 + {SCORE_RTOL}): NON_CONFORMING; otherwise REVIEW_REQUIRED"
)


@dataclass(frozen=True)
class Thresholds:
    lower: float
    upper: float

    def to_dict(self) -> dict[str, float]:
        return asdict(self)


def select_thresholds(
    normal_scores: Sequence[float], anomalous_scores: Sequence[float]
) -> Thresholds:
    if not normal_scores or not anomalous_scores:
        raise ValueError("both normal and anomalous calibration scores are required")
    g_max, d_min = max(normal_scores), min(anomalous_scores)
    return Thresholds(lower=float(min(g_max, d_min)), upper=float(max(g_max, d_min)))


def decide(score: float, thresholds: Thresholds) -> str:
    if score < thresholds.lower * (1 - SCORE_RTOL):
        return CONFORMING
    if score > thresholds.upper * (1 + SCORE_RTOL):
        return NON_CONFORMING
    return REVIEW_REQUIRED


def decision_summary(
    categories: Sequence[str], scores: Sequence[float], thresholds: Thresholds
) -> dict:
    """Per-category decision counts plus the rates that matter on a production line."""
    table: dict[str, Counter[str]] = {}
    for category, score in zip(categories, scores, strict=True):
        table.setdefault(category, Counter())[decide(score, thresholds)] += 1

    good = table.get("good", Counter())
    defects: Counter[str] = Counter()
    for category, counts in table.items():
        if category != "good":
            defects.update(counts)
    n_good, n_defects = sum(good.values()), sum(defects.values())
    total = n_good + n_defects

    def rate(numerator: int, denominator: int) -> float | None:
        return round(numerator / denominator, 4) if denominator else None

    return {
        "per_category": {
            c: {d: counts[d] for d in DECISIONS} for c, counts in sorted(table.items())
        },
        "defect_escape_rate": rate(defects[CONFORMING], n_defects),
        "false_reject_rate": rate(good[NON_CONFORMING], n_good),
        "review_rate": rate(good[REVIEW_REQUIRED] + defects[REVIEW_REQUIRED], total),
        "defects_flagged_rate": rate(defects[REVIEW_REQUIRED] + defects[NON_CONFORMING], n_defects),
    }
