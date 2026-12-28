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
from enum import StrEnum

from anomaly.decision import CONFORMING, NON_CONFORMING, REVIEW_REQUIRED
from anomaly.pipeline import UNSUPPORTED_IMAGE
from anomaly.regions import Region


class Reason(StrEnum):
    """Why a part got its status. Clients translate the code; EXPLANATIONS has the English text."""

    NOT_ANALYSED = "NOT_ANALYSED"
    NO_ANOMALY = "NO_ANOMALY"
    MODEL_UNSURE = "MODEL_UNSURE"
    WITHIN_TOLERANCES = "WITHIN_TOLERANCES"
    NO_TOLERANCE = "NO_TOLERANCE"
    NOT_LOCATED = "NOT_LOCATED"
    TOLERANCE_EXCEEDED = "TOLERANCE_EXCEEDED"
    TOLERANCE_NOT_MEASURABLE = "TOLERANCE_NOT_MEASURABLE"


EXPLANATIONS = {
    Reason.NOT_ANALYSED: "The photo does not match the conditions the model was built for, so "
    "the part was not analysed.",
    Reason.NO_ANOMALY: "No anomaly was detected. This does not prove that the part is free of "
    "defects.",
    Reason.MODEL_UNSURE: "The anomaly score lies between the two decision thresholds: the model "
    "cannot conclude. A person must check the part.",
    Reason.WITHIN_TOLERANCES: "An anomaly was detected, but it stays within the configured "
    "tolerances. Region sizes are approximate, so a person must confirm that the part is "
    "acceptable.",
    Reason.NO_TOLERANCE: "An anomaly was detected and no tolerance is configured.",
    Reason.NOT_LOCATED: "An anomaly was detected, but it could not be located precisely, so "
    "tolerances do not apply.",
    Reason.TOLERANCE_EXCEEDED: "An anomaly was detected and it exceeds at least one configured "
    "tolerance.",
    Reason.TOLERANCE_NOT_MEASURABLE: "An anomaly was detected and a tolerance in millimetres "
    "cannot be checked without a valid calibration.",
}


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
    reason: Reason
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
        return QualityDecision(UNSUPPORTED_IMAGE, Reason.NOT_ANALYSED, [])
    if model_decision == CONFORMING:
        return QualityDecision(CONFORMING, Reason.NO_ANOMALY, [])

    checks = check_tolerances(regions, part_area_px, mm_per_px, tolerances) if regions else []
    if model_decision == REVIEW_REQUIRED:
        return QualityDecision(REVIEW_REQUIRED, Reason.MODEL_UNSURE, checks)
    if not regions:
        reason = Reason.NOT_LOCATED
    elif not checks:
        reason = Reason.NO_TOLERANCE
    elif all(check.passed for check in checks):
        return QualityDecision(REVIEW_REQUIRED, Reason.WITHIN_TOLERANCES, checks)
    elif any(not check.passed and check.observed is not None for check in checks):
        reason = Reason.TOLERANCE_EXCEEDED
    else:
        reason = Reason.TOLERANCE_NOT_MEASURABLE
    return QualityDecision(NON_CONFORMING, reason, checks)
