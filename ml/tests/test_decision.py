import pytest

from anomaly.decision import (
    CONFORMING,
    NON_CONFORMING,
    REVIEW_REQUIRED,
    Thresholds,
    decide,
    decision_summary,
    select_thresholds,
)


def test_separated_scores_put_the_margin_in_review():
    thresholds = select_thresholds(normal_scores=[1.0, 2.0, 3.0], anomalous_scores=[5.0, 6.0])

    assert thresholds == Thresholds(lower=3.0, upper=5.0)
    assert decide(2.9, thresholds) == CONFORMING
    assert decide(4.0, thresholds) == REVIEW_REQUIRED
    assert decide(5.1, thresholds) == NON_CONFORMING


def test_overlapping_scores_never_accept_a_calibration_defect_nor_reject_a_good_part():
    normal, anomalous = [1.0, 2.0, 4.5], [3.0, 6.0, 7.0]
    thresholds = select_thresholds(normal, anomalous)

    assert thresholds == Thresholds(lower=3.0, upper=4.5)
    assert all(decide(s, thresholds) != CONFORMING for s in anomalous)
    assert all(decide(s, thresholds) != NON_CONFORMING for s in normal)


def test_boundaries_belong_to_the_review_band():
    thresholds = Thresholds(lower=3.0, upper=5.0)

    assert decide(3.0, thresholds) == REVIEW_REQUIRED
    assert decide(5.0, thresholds) == REVIEW_REQUIRED


def test_selection_requires_both_kinds_of_scores():
    with pytest.raises(ValueError):
        select_thresholds([], [1.0])


def test_summary_reports_production_rates():
    thresholds = Thresholds(lower=3.0, upper=5.0)
    categories = ["good", "good", "good", "scratch", "scratch", "bent"]
    scores = [1.0, 4.0, 6.0, 2.0, 6.0, 4.0]

    summary = decision_summary(categories, scores, thresholds)

    assert summary["per_category"]["good"] == {CONFORMING: 1, REVIEW_REQUIRED: 1, NON_CONFORMING: 1}
    assert summary["defect_escape_rate"] == round(1 / 3, 4)
    assert summary["false_reject_rate"] == round(1 / 3, 4)
    assert summary["review_rate"] == round(2 / 6, 4)
    assert summary["defects_flagged_rate"] == round(2 / 3, 4)


@pytest.mark.parametrize("deviation", [-1e-6, 0.0, 1e-6])
def test_rounding_differences_never_decide_for_an_image_sitting_on_a_threshold(deviation):
    """Thresholds are scores of calibration images: another runtime rounds them differently."""
    thresholds = Thresholds(lower=1.8544477224349976, upper=2.064654588699341)

    assert decide(thresholds.lower * (1 + deviation), thresholds) == REVIEW_REQUIRED
    assert decide(thresholds.upper * (1 + deviation), thresholds) == REVIEW_REQUIRED
