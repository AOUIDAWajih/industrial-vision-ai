"""Quality rules, calibration, model information, readiness."""

import pytest
from PIL import Image

from tests.factories import file_bytes, grid, new_key, nut

INSPECTIONS, RULES, CALIBRATION = (
    "/api/v1/inspections",
    "/api/v1/quality-rules",
    "/api/v1/calibration",
)
NO_LIMIT = {
    "max_region_count": None,
    "max_total_area_percent": None,
    "max_region_length_mm": None,
}


def analyse(client, image=None):
    files = {"file": ("nut.png", file_bytes(image or nut()))}
    return client.post(INSPECTIONS, files=files).json()


def calibrate(client, image=None, diameter=30.0):
    files = {"file": ("reference.png", file_bytes(image or nut()))}
    return client.post(CALIBRATION, files=files, data={"outer_diameter_mm": diameter})


def test_rules_apply_to_new_inspections_only(client, inspector):
    inspector.scores = grid(3.0)
    assert client.get(RULES).json() == NO_LIMIT
    before = analyse(client)

    limits = {**NO_LIMIT, "max_region_count": 2}
    assert client.put(RULES, json=limits).json() == limits
    after = analyse(client)

    assert client.get(RULES).json() == limits
    assert client.get(RULES, headers=new_key()).json() == NO_LIMIT
    assert (after["model_decision"], after["status"]) == ("NON_CONFORMING", "REVIEW_REQUIRED")
    assert after["rule_checks"] == [
        {"rule": "max_region_count", "limit": 2, "observed": 1, "passed": True}
    ]
    assert client.get(f"{INSPECTIONS}/{before['id']}").json() == before

    assert client.put(RULES, json={}).json() == NO_LIMIT
    assert client.get(f"{INSPECTIONS}/{after['id']}").json() == after


@pytest.mark.parametrize(
    "rules",
    [{"max_region_count": 0}, {"max_total_area_percent": -1}, {"max_score": 5}],
)
def test_invalid_rules_are_refused(client, rules):
    assert client.put(RULES, json=rules).status_code == 422
    assert client.get(RULES).json() == NO_LIMIT


def test_calibration_gives_estimates_in_millimetres(client, inspector):
    assert client.get(CALIBRATION).json() is None
    response = calibrate(client)
    assert response.status_code == 201
    scale = response.json()["mm_per_px"]
    assert scale * response.json()["reference_diameter_px"] == pytest.approx(30.0)

    inspector.scores = grid(3.0)
    body = analyse(client)
    region = body["regions"][0]
    assert body["calibration"]["status"] == "APPLIED"
    assert region["length_mm"] == pytest.approx(region["length_px"] * scale)
    assert region["area_mm2"] == pytest.approx(region["area_px"] * scale**2)

    assert client.delete(CALIBRATION).status_code == 204
    assert client.get(CALIBRATION).json() is None
    assert client.get(f"{INSPECTIONS}/{body['id']}").json() == body  # past results are kept
    assert client.delete(CALIBRATION).status_code == 204


def test_calibration_is_not_applied_to_another_image_size(client, inspector):
    calibrate(client)
    inspector.scores = grid(3.0)

    body = analyse(client, nut(900))

    assert body["calibration"] == {
        "status": "IMAGE_SIZE_MISMATCH",
        "mm_per_px": None,
        "outer_diameter_mm": None,
    }
    assert body["regions"][0]["length_mm"] is None


def test_calibration_replaces_the_previous_one(client):
    first, second = calibrate(client).json(), calibrate(client, diameter=60).json()

    assert second["mm_per_px"] == pytest.approx(2 * first["mm_per_px"])
    assert client.get(CALIBRATION).json() == second


@pytest.mark.parametrize("score", [1.8, 3.0])
def test_a_doubtful_part_is_not_a_reference(client, inspector, score):
    inspector.scores = grid(score)

    response = calibrate(client)

    assert response.status_code == 422
    assert response.json()["error"]["code"] == "REFERENCE_NOT_CONFORMING"
    assert client.get(CALIBRATION).json() is None


def test_unsupported_reference_photo_explains_why(client):
    response = calibrate(client, Image.new("RGB", (700, 700)))

    assert response.json()["error"]["code"] == "REFERENCE_UNSUPPORTED"
    assert "PART_NOT_FOUND" in response.json()["error"]["message"]


@pytest.mark.parametrize("diameter", ["0", "-3", "nan", "inf", "wide"])
def test_impossible_diameter_is_refused(client, diameter):
    assert calibrate(client, diameter=diameter).status_code == 422


def test_model_description(client):
    body = client.get("/api/v1/model").json()

    assert body["name"] == "fake-model"
    assert body["heatmap_min"] < body["lower_threshold"] < body["heatmap_max"]


def test_ready(client):
    response = client.get("/ready")

    assert response.status_code == 200
    assert response.json() == {"ready": True, "database": True, "model": True}


def test_unreachable_database(make_client, tmp_path):
    env = {
        "DATABASE_URL": "postgresql://nobody:secret-password@127.0.0.1:1/none",
        "STORAGE_DIR": str(tmp_path),
        "MODEL_DIR": str(tmp_path),
    }
    with make_client(**env) as client:
        assert client.get("/health").status_code == 200
        ready = client.get("/ready")
        history = client.get(INSPECTIONS, headers=new_key())

    assert (ready.status_code, ready.json()["database"]) == (503, False)
    assert history.status_code == 503
    assert history.json()["error"]["code"] == "DATABASE_UNAVAILABLE"
    assert "secret-password" not in history.text


def test_calibration_tells_apart_large_photos_reduced_to_the_same_size(client):
    photo = {"file": ("reference.png", file_bytes(nut(2000)))}
    calibration = client.post(CALIBRATION, files=photo, data={"outer_diameter_mm": 30}).json()

    assert (calibration["upload_width"], calibration["image_width"]) == (2000, 1600)
    assert analyse(client, nut(2000))["calibration"]["status"] == "APPLIED"
    assert analyse(client, nut(2400))["calibration"]["status"] == "IMAGE_SIZE_MISMATCH"
