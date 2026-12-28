"""Regions and the complete pipeline, with a synthetic model (no dataset, no PyTorch)."""

import hashlib
import json

import numpy as np
import pytest
from PIL import Image
from test_part_and_support import cross

from anomaly.artifact import ArtifactError
from anomaly.decision import CONFORMING, NON_CONFORMING, REVIEW_REQUIRED, Thresholds
from anomaly.maps import to_anomaly_map
from anomaly.pipeline import UNSUPPORTED_IMAGE, InspectionConfig, inspect_image
from anomaly.regions import extract_regions, peak_location
from refresh_manifest import refresh

CONFIG = InspectionConfig(Thresholds(lower=1.5, upper=2.0))


class FixedScorer:
    def __init__(self, grid):
        self.grid = np.asarray(grid, dtype=np.float32)

    def patch_scores(self, embedding):
        return self.grid


def run(grid, image=None):
    image = Image.fromarray(cross() if image is None else image)
    return inspect_image(image, lambda batch: batch, FixedScorer(grid), CONFIG)


def grid_with(value, rows=slice(10, 16), cols=slice(4, 10)):
    grid = np.ones((32, 32))
    grid[rows, cols] = value
    return grid


def test_regions_are_scaled_separately_along_x_and_y():
    anomaly_map = np.zeros((100, 100), np.float32)
    anomaly_map[20:30, 40:60] = 1.0
    anomaly_map[25, 50] = 3.0

    (region,) = extract_regions(anomaly_map, 0.5, width=400, height=200)

    assert region.bbox == [160.0, 40.0, 80.0, 20.0]
    assert region.area_px == pytest.approx(80 * 20)
    assert (region.length_px, region.width_px) == pytest.approx((80, 20), abs=0.01)
    assert region.peak == [201.5, 50.5]
    assert region.peak_score == 3.0


def test_holes_are_excluded_from_the_area_and_listed_as_contours():
    anomaly_map = np.zeros((100, 100), np.float32)
    anomaly_map[20:60, 20:60] = 1.0
    anomaly_map[30:50, 30:50] = 0.0

    (region,) = extract_regions(anomaly_map, 0.5, 100, 100)

    assert region.area_px == 40 * 40 - 20 * 20
    assert len(region.contours) == 2


def test_length_follows_the_direction_of_a_diagonal_scratch():
    anomaly_map = np.eye(100, dtype=np.float32)[10:90, 10:90]  # 80 pixels along the diagonal

    (region,) = extract_regions(anomaly_map, 0.5, 80, 80)

    assert region.length_px == pytest.approx(80 * 2**0.5, abs=0.1)
    assert region.width_px == pytest.approx(2**0.5, abs=0.1)


def test_regions_are_sorted_by_peak():
    anomaly_map = np.zeros((50, 50), np.float32)
    anomaly_map[5:10, 5:10], anomaly_map[30:35, 30:35] = 1.0, 2.0

    assert [r.peak_score for r in extract_regions(anomaly_map, 0.5, 50, 50)] == [2.0, 1.0]
    assert peak_location(anomaly_map, 50, 50) == [30.0, 30.0]


@pytest.mark.parametrize("seed", range(5))
def test_the_map_never_exceeds_the_image_score(seed):
    """Why an accepted image cannot show a region: both use thresholds.lower."""
    grid = np.random.default_rng(seed).gamma(2.0, size=(32, 32)).astype(np.float32)
    grid[0, 0] = 20.0  # worst case for border handling

    assert to_anomaly_map(grid, 256).max() <= grid.max() * (1 + 1e-6)


def test_conforming_image_has_no_region():
    result = run(grid_with(1.49))

    assert result.status == CONFORMING
    assert result.regions == []
    assert result.unlocalised_peak is None


def test_defect_is_located_in_original_pixels():
    result = run(grid_with(3.0))

    assert result.status == NON_CONFORMING
    (region,) = result.regions
    x, y, w, h = region.bbox
    assert x + w / 2 == pytest.approx(7 / 32 * 700, abs=700 / 256)
    assert y + h / 2 == pytest.approx(13 / 32 * 700, abs=700 / 256)


def test_suspicious_image_without_region_reports_where_to_look_not_a_box():
    result = run(grid_with(1.8, rows=slice(10, 11), cols=slice(4, 5)))  # smoothed below lower

    assert result.status == REVIEW_REQUIRED
    assert result.regions == []
    assert result.unlocalised_peak == pytest.approx([4.5 / 32 * 700, 10.5 / 32 * 700], abs=6)


def test_unsupported_image_is_never_scored():
    def forbidden(batch):
        raise AssertionError("the model must not run")

    image = Image.new("RGB", (700, 700))
    result = inspect_image(image, forbidden, FixedScorer(grid_with(3.0)), CONFIG)

    assert result.status == UNSUPPORTED_IMAGE
    assert result.unsupported_reasons == ["PART_NOT_FOUND"]
    assert result.score is None
    assert result.regions == []


def test_manifest_round_trip_and_mismatch(tmp_path):
    (tmp_path / "model.npz").write_bytes(b"weights")
    checksum = hashlib.sha256(b"weights").hexdigest()
    manifest = {
        "image_size": 256,
        "thresholds": CONFIG.thresholds.to_dict(),
        "files": {"model.npz": {"sha256": checksum}},
    }
    (tmp_path / "manifest.json").write_text(json.dumps(manifest))

    refreshed = refresh(tmp_path)
    assert InspectionConfig.from_manifest(refreshed) == CONFIG
    assert refreshed["files"] == manifest["files"]

    report = {
        "thresholds": manifest["thresholds"],
        "metrics": {"images": 5, "image_auroc": 0.9, "pixel_auroc": 0.8, "aupro_0.3": 0.7},
        "decisions": {
            "per_category": {
                "good": {"CONFORMING": 1, "REVIEW_REQUIRED": 1, "NON_CONFORMING": 0},
                "bent": {"CONFORMING": 1, "REVIEW_REQUIRED": 0, "NON_CONFORMING": 1},
                "flip": {"CONFORMING": 0, "REVIEW_REQUIRED": 1, "NON_CONFORMING": 0},
            }
        },
    }
    assert refresh(tmp_path, report)["test_metrics"] == {
        **report["metrics"],
        "good_images": 2,
        "good_rejected": 0,
        "defective_images": 3,
        "defects_accepted": 1,
        "sent_to_review": 2,
    }
    with pytest.raises(ValueError, match="other thresholds"):
        refresh(tmp_path, {**report, "thresholds": {"lower": 1, "upper": 2}})

    refreshed["postprocessing"]["pixel_threshold"] = 1.2
    with pytest.raises(ValueError, match="do not match"):
        InspectionConfig.from_manifest(refreshed)

    (tmp_path / "model.npz").write_bytes(b"tampered")
    with pytest.raises(ArtifactError, match="checksum"):
        refresh(tmp_path)
