import pytest
from anomaly.regions import Region

from app.services.quality_rules import EXPLANATIONS, Reason, Tolerances, decide_quality

PART_AREA = 100_000.0


def region(area: float = 1000, length: float = 50) -> Region:
    return Region([0, 0, 1, 1], [], area, length, 10, [0, 0], 3.0)


def decide(decision, regions=(), mm_per_px=None, **limits):
    return decide_quality(decision, list(regions), PART_AREA, mm_per_px, Tolerances(**limits))


@pytest.mark.parametrize(
    "decision", ["CONFORMING", "REVIEW_REQUIRED", "NON_CONFORMING", "UNSUPPORTED_IMAGE"]
)
def test_without_tolerance_the_status_is_the_model_decision(decision):
    regions = [region()] if decision == "NON_CONFORMING" else []

    result = decide(decision, regions)

    assert result.status == decision
    assert result.checks == []
    assert result.reason in EXPLANATIONS


def test_an_anomaly_within_every_limit_goes_to_review_never_to_conforming():
    result = decide("NON_CONFORMING", [region()], max_region_count=1, max_total_area_percent=1.0)

    assert result.status == "REVIEW_REQUIRED"
    assert [(c.rule, c.observed, c.passed) for c in result.checks] == [
        ("max_region_count", 1, True),
        ("max_total_area_percent", 1.0, True),
    ]


@pytest.mark.parametrize(
    "limits",
    [
        {"max_region_count": 1, "max_total_area_percent": 50},
        {"max_region_count": 5, "max_total_area_percent": 1.9},
    ],
)
def test_one_exceeded_limit_is_enough_to_reject(limits):
    result = decide("NON_CONFORMING", [region(), region()], **limits)

    assert result.status == "NON_CONFORMING"
    assert result.reason == Reason.TOLERANCE_EXCEEDED


def test_length_limit_needs_a_calibration():
    without = decide("NON_CONFORMING", [region(length=50)], max_region_length_mm=3)
    short = decide("NON_CONFORMING", [region(length=50)], 0.05, max_region_length_mm=3)
    long = decide("NON_CONFORMING", [region(length=80)], 0.05, max_region_length_mm=3)

    assert without.status == "NON_CONFORMING"
    assert without.checks[0].observed is None
    assert without.reason == Reason.TOLERANCE_NOT_MEASURABLE
    assert (short.status, short.checks[0].observed) == ("REVIEW_REQUIRED", 2.5)
    assert (long.status, long.checks[0].observed) == ("NON_CONFORMING", 4.0)


def test_an_anomaly_that_is_not_located_is_never_tolerated():
    assert decide("NON_CONFORMING", [], max_region_count=10).status == "NON_CONFORMING"


def test_an_uncertain_image_stays_in_review_whatever_the_limits():
    assert decide("REVIEW_REQUIRED", [region()], max_region_count=5).status == "REVIEW_REQUIRED"
    over = decide("REVIEW_REQUIRED", [region(), region()], max_region_count=1)
    assert over.status == "REVIEW_REQUIRED"
    assert not over.checks[0].passed


def test_every_reason_has_an_explanation():
    assert set(EXPLANATIONS) == set(Reason)
