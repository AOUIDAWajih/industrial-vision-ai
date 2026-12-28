"""From the model's decision to the final status (pure functions).

The model's thresholds are not adjustable: they were chosen on validation images, and changing
them would invalidate the measured error rates. What an operator can configure is a tolerance:

* no limit set (default): the status is the model's decision, unchanged;
* limits set: a NON_CONFORMING part whose anomalous regions respect *every* limit becomes
  REVIEW_REQUIRED. It never becomes CONFORMING, because the area of a region is only a rough
  indication of the size of the defect (docs/model.md, section 10);
* a REVIEW_REQUIRED part stays in review whatever the limits: the model is unsure.
"""

from dataclasses import asdict, dataclass

from anomaly.decision import CONFORMING, NON_CONFORMING, REVIEW_REQUIRED
from anomaly.pipeline import UNSUPPORTED_IMAGE
from anomaly.regions import Region


@dataclass(frozen=True)
class Tolerances:
    max_region_count: int | None = None
    max_total_area_percent: float | None = None  # of the part's silhouette
    max_region_length_mm: float | None = None

    def to_dict(self) -> dict:
        return asdict(self)


@dataclass(frozen=True)
class RuleCheck:
    rule: str
    limit: float
    observed: float | None  # None: could not be measured, for lack of a calibration
    passed: bool


@dataclass(frozen=True)
class QualityDecision:
    status: str
    explanation: str
    checks: list[RuleCheck]


def _check(rule: str, limit: float | None, observed: float | None) -> list[RuleCheck]:
    if limit is None:
        return []
    return [RuleCheck(rule, limit, observed, observed is not None and observed <= limit)]


def check_tolerances(
    regions: list[Region], part_area_px: float, mm_per_px: float | None, tolerances: Tolerances
) -> list[RuleCheck]:
    area_percent = 100 * sum(r.area_px for r in regions) / part_area_px
    longest_px = max(r.length_px for r in regions)
    longest_mm = None if mm_per_px is None else longest_px * mm_per_px
    return [
        *_check("max_region_count", tolerances.max_region_count, len(regions)),
        *_check("max_total_area_percent", tolerances.max_total_area_percent, area_percent),
        *_check("max_region_length_mm", tolerances.max_region_length_mm, longest_mm),
    ]


def decide_quality(
    model_decision: str,
    regions: list[Region],
    part_area_px: float | None,
    mm_per_px: float | None,
    tolerances: Tolerances,
) -> QualityDecision:
    if model_decision == UNSUPPORTED_IMAGE:
        return QualityDecision(
            UNSUPPORTED_IMAGE,
            "The photo does not match the conditions the model was built for, so the part "
            "was not analysed.",
            [],
        )
    if model_decision == CONFORMING:
        return QualityDecision(
            CONFORMING,
            "No anomaly was detected. This does not prove that the part is free of defects.",
            [],
        )

    checks = check_tolerances(regions, part_area_px, mm_per_px, tolerances) if regions else []
    if model_decision == REVIEW_REQUIRED:
        return QualityDecision(
            REVIEW_REQUIRED,
            "The anomaly score lies between the two decision thresholds: the model cannot "
            "conclude. A person must check the part.",
            checks,
        )
    if checks and all(check.passed for check in checks):
        return QualityDecision(
            REVIEW_REQUIRED,
            "An anomaly was detected, but it stays within the configured tolerances. Region "
            "sizes are approximate, so a person must confirm that the part is acceptable.",
            checks,
        )
    if not checks:
        reason = (
            "no tolerance is configured."
            if regions
            else "it could not be located precisely, so tolerances do not apply."
        )
    elif any(not check.passed and check.observed is not None for check in checks):
        reason = "it exceeds at least one configured tolerance."
    else:
        reason = "a tolerance in millimetres cannot be checked without a valid calibration."
    return QualityDecision(NON_CONFORMING, f"An anomaly was detected and {reason}", checks)
