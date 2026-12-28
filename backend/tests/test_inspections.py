"""The inspection workflow through HTTP, on a real database."""

import io
import threading
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
from uuid import uuid4

import numpy as np
import pytest
from PIL import Image
from sqlalchemy import create_engine, text
from sqlalchemy.exc import OperationalError
from sqlalchemy.orm import sessionmaker

from app.services.inspections import purge_expired
from app.services.storage import LocalImageStorage
from tests.factories import LOWER, UPPER, file_bytes, grid, new_key, nut

URL = "/api/v1/inspections"


def analyse(client, image=None, name="nut.png", file_format="PNG", **kwargs):
    data = file_bytes(image or nut(), file_format)
    return client.post(URL, files={"file": (name, data)}, **kwargs)


def stored_files(client) -> list[str]:
    root = client.app.state.storage.root
    return sorted(str(p.relative_to(root)) for p in root.rglob("*") if p.is_file())


def test_conforming_part(client):
    response = analyse(client)

    assert response.status_code == 201
    body = response.json()
    assert response.headers["location"] == f"{URL}/{body['id']}"
    assert body["reference"] == "INS-0001"
    assert body["status"] == body["model_decision"] == "CONFORMING"
    assert body["score"] == pytest.approx(1.0)
    assert body["score_scale"] == {
        "normal_median": 1.2,
        "lower_threshold": LOWER,
        "upper_threshold": UPPER,
    }
    assert body["regions"] == []
    assert body["reason"] == "NO_ANOMALY"
    assert "does not prove" in body["explanation"]
    assert client.get(body["images"]["original"]).status_code == 200


def test_defect_is_located_measured_and_stored(client, inspector):
    inspector.scores = grid(3.0)
    created = analyse(client).json()

    body = client.get(f"{URL}/{created['id']}").json()

    assert body == created
    assert body["status"] == "NON_CONFORMING"
    (region,) = body["regions"]
    centre = region["bbox"]["x"] + region["bbox"]["width"] / 2
    assert centre == pytest.approx(7 / 32 * 700, abs=3)
    assert region["area_percent_of_part"] == pytest.approx(
        100 * region["area_px"] / body["part_area_px"]
    )
    assert region["area_mm2"] is None
    assert body["calibration"]["status"] == "NOT_CALIBRATED"


def test_views_are_aligned_with_the_photo(client, inspector):
    inspector.scores = grid(3.0)
    images = analyse(client).json()["images"]

    def view(name):
        return Image.open(io.BytesIO(client.get(images[name]).content))

    assert set(images) == {"original", "annotated", "heatmap", "mask"}
    assert np.array_equal(np.asarray(view("original")), np.asarray(nut()))  # PNG: lossless
    mask, heatmap = np.asarray(view("mask")), np.asarray(view("heatmap"))
    assert mask[104, 56] == 255
    assert mask[200, 200] == 0
    assert heatmap[104, 56, 3] > 0
    assert heatmap[200, 200, 3] == 0  # normal areas stay transparent
    assert view("annotated").size == (700, 700)


def test_heatmap_does_not_exaggerate_a_good_part(client, inspector):
    inspector.scores = grid(1.1)  # least normal spot of a part far below the threshold
    images = analyse(client).json()["images"]

    heatmap = Image.open(io.BytesIO(client.get(images["heatmap"]).content))

    assert np.asarray(heatmap)[..., 3].max() == 0


def test_suspicious_image_without_region_gives_a_place_to_look(client, inspector):
    inspector.scores = grid(1.8, rows=slice(10, 11), cols=slice(4, 5))
    body = analyse(client).json()

    assert body["status"] == "REVIEW_REQUIRED"
    assert body["regions"] == []
    assert body["unlocalised_peak"]["x"] == pytest.approx(4.5 / 32 * 700, abs=6)


def test_unsupported_photo_is_recorded_but_not_kept(client):
    response = analyse(client, Image.new("RGB", (700, 700), "white"))

    body = response.json()
    assert response.status_code == 201
    assert body["status"] == "UNSUPPORTED_IMAGE"
    assert "PART_NOT_FOUND" in body["unsupported_reasons"]
    assert (body["score"], body["images"]) == (None, {})
    assert stored_files(client) == []
    assert client.get(f"{URL}/{body['id']}/images/original").status_code == 404
    assert client.get(f"{URL}/{body['id']}/report").status_code == 200


@pytest.mark.parametrize(
    ("data", "status", "code"),
    [
        (b"not an image", 415, "UNSUPPORTED_FILE_TYPE"),
        (b"", 422, "EMPTY_FILE"),
        (b"\x89PNG" + b"0" * (11 * 2**20), 413, "FILE_TOO_LARGE"),
    ],
)
def test_bad_file_is_refused_and_leaves_no_trace(client, data, status, code):
    response = client.post(URL, files={"file": ("nut.png", data)})

    assert response.status_code == status
    assert response.json()["error"]["code"] == code
    assert client.get(URL).json()["total"] == 0


def test_oversized_upload_without_declared_length_is_cut_off(client):
    boundary = "x"
    sent = 0

    def body():
        nonlocal sent
        disposition = 'Content-Disposition: form-data; name="file"; filename="a"'
        yield f"--{boundary}\r\n{disposition}\r\n\r\n".encode()
        for _ in range(100):
            sent += 1
            yield b"0" * 2**20

    response = client.post(
        URL,
        content=body(),
        headers={
            "Content-Type": f"multipart/form-data; boundary={boundary}",
            "Origin": "http://localhost:5173",
        },
    )

    assert response.status_code == 413
    assert response.json()["error"]["code"] == "FILE_TOO_LARGE"
    assert response.headers["access-control-allow-origin"] == "http://localhost:5173"


def test_missing_file_is_a_validation_error(client):
    response = client.post(URL)

    assert response.status_code == 422
    assert response.json()["error"] == {
        "code": "INVALID_REQUEST",
        "message": "file: Field required",
    }


@pytest.mark.parametrize("key", [None, "short", "x" * 129, "é" * 40])
def test_workspace_key_is_required(client, key):
    del client.headers["X-Workspace-Key"]
    headers = {} if key is None else {"X-Workspace-Key": key.encode()}

    for response in (client.get(URL, headers=headers), analyse(client, headers=headers)):
        assert response.status_code == 401
        assert response.json()["error"]["code"] == "WORKSPACE_KEY_REQUIRED"


def test_workspaces_are_isolated(client):
    mine = analyse(client).json()
    other = new_key()
    urls = [f"{URL}/{mine['id']}{suffix}" for suffix in ("", "/images/original", "/report")]

    assert client.get(URL, headers=other).json()["total"] == 0
    assert [client.get(url, headers=other).status_code for url in urls] == [404] * 3
    assert client.delete(urls[0], headers=other).status_code == 404
    assert [client.get(url).status_code for url in urls] == [200] * 3
    assert analyse(client, headers=other).json()["reference"] == "INS-0001"  # own numbering


def test_history_filters_and_pages(client, inspector):
    analyse(client, name="first_nut.png")
    inspector.scores = grid(3.0)
    analyse(client, name="scratched 100%.png")
    analyse(client, name="third.png")
    today = datetime.now(UTC).date()

    def references(**params):
        body = client.get(URL, params=params).json()
        return [item["reference"] for item in body["items"]], body["total"]

    assert references() == (["INS-0003", "INS-0002", "INS-0001"], 3)
    assert references(page=2, page_size=2) == (["INS-0001"], 3)
    assert references(status="CONFORMING") == (["INS-0001"], 1)
    assert references(status=["CONFORMING", "NON_CONFORMING"])[1] == 3
    assert references(search="NUT") == (["INS-0001"], 1)
    assert references(search="0%") == (["INS-0002"], 1)  # % is a character, not a wildcard
    assert references(search="ins-0003") == (["INS-0003"], 1)
    assert references(date_from=today - timedelta(days=1), date_to=today)[1] == 3
    assert references(date_from=today + timedelta(days=2)) == ([], 0)
    newest = client.get(URL).json()["items"][0]
    assert newest["region_count"] == 1
    assert newest["score_scale"]["upper_threshold"] == UPPER
    assert client.get(URL, params={"status": "PERFECT"}).status_code == 422


def test_delete_removes_the_result_and_its_files(client):
    inspection_id = analyse(client).json()["id"]
    assert len(stored_files(client)) == 4

    assert client.delete(f"{URL}/{inspection_id}").status_code == 204

    assert stored_files(client) == []
    assert client.get(f"{URL}/{inspection_id}").status_code == 404
    assert client.delete(f"{URL}/{inspection_id}").status_code == 404
    assert analyse(client).json()["reference"] == "INS-0002"  # numbers are never reused


def test_unknown_identifiers(client):
    assert client.get(f"{URL}/{uuid4()}").status_code == 404
    assert client.get(f"{URL}/not-a-uuid").status_code == 422
    inspection_id = analyse(client).json()["id"]
    assert client.get(f"{URL}/{inspection_id}/images/..%2F..%2Fetc").status_code in (404, 422)


def test_a_second_analysis_waits_then_is_told_to_retry(client, monkeypatch):
    settings = client.app.state.inspector
    monkeypatch.setattr(settings, "slot", lambda _: type(settings).slot(settings, 0.05))
    with type(settings).slot(settings, 1):
        response = analyse(client)

    assert response.status_code == 503
    assert response.json()["error"]["code"] == "BUSY"
    assert response.headers["retry-after"] == "10"
    assert analyse(client).status_code == 201  # the slot was released


def test_concurrent_requests_get_distinct_numbers(client):
    results = []
    threads = [
        threading.Thread(target=lambda: results.append(analyse(client).json()["reference"]))
        for _ in range(4)
    ]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()

    assert sorted(results) == ["INS-0001", "INS-0002", "INS-0003", "INS-0004"]


def test_model_unavailable_keeps_the_history_readable(client):
    inspection_id = analyse(client).json()["id"]
    client.app.state.inspector = None

    response = analyse(client)

    assert response.status_code == 503
    assert response.json()["error"]["code"] == "MODEL_UNAVAILABLE"
    assert client.get(f"{URL}/{inspection_id}").status_code == 200
    assert client.get("/ready").json() == {"ready": False, "database": True, "model": False}


def test_storage_failure_saves_nothing(client, monkeypatch):
    def full_disk(*_):
        raise OSError("No space left on device: /data/images/secret-path")

    monkeypatch.setattr("pathlib.Path.write_bytes", full_disk)
    response = analyse(client)

    assert response.status_code == 503
    assert response.json()["error"]["code"] == "STORAGE_UNAVAILABLE"
    assert "secret-path" not in response.text
    assert client.get(URL).json()["total"] == 0
    assert list(client.app.state.storage.root.iterdir()) == []


def test_database_failure_removes_the_images(client, monkeypatch):
    def broken_commit(_):
        raise OperationalError("INSERT ...", {}, Exception("connection lost"))

    monkeypatch.setattr("sqlalchemy.orm.Session.commit", broken_commit)
    response = analyse(client)

    assert response.status_code == 503
    assert response.json()["error"]["code"] == "DATABASE_UNAVAILABLE"
    assert "INSERT" not in response.text
    assert stored_files(client) == []


def test_lost_image_file_is_a_404_and_the_report_still_works(client):
    body = analyse(client).json()
    for path in client.app.state.storage.root.rglob("*.*"):
        path.unlink()

    assert client.get(body["images"]["original"]).status_code == 404
    assert client.get(f"{URL}/{body['id']}/report").status_code == 200


def test_expired_inspections_are_deleted_with_their_images(client, clean_database):
    old, recent = analyse(client).json()["id"], analyse(client).json()["id"]
    engine = create_engine(clean_database)
    with engine.begin() as connection:
        connection.execute(
            text("UPDATE inspections SET created_at = now() - interval '31 days' WHERE id = :id"),
            {"id": old},
        )
    engine.dispose()
    storage: LocalImageStorage = client.app.state.storage

    with client.app.state.sessions() as session:
        assert purge_expired(session, storage, 0) == 0
        assert purge_expired(session, storage, 30) == 1

    assert client.get(f"{URL}/{old}").status_code == 404
    assert client.get(f"{URL}/{recent}/images/original").status_code == 200
    assert {name.split("/")[0] for name in stored_files(client)} == {recent}


def test_one_database_connection_is_enough_for_an_upload_and_its_purge(client, clean_database):
    """A request that keeps its connection while its background purge asks for another one
    blocks the whole API as soon as a few people upload at the same time."""
    engine = create_engine(clean_database, pool_size=1, max_overflow=0, pool_timeout=1)
    client.app.state.sessions = sessionmaker(engine, expire_on_commit=False)

    assert analyse(client).status_code == 201
    assert client.get(URL).json()["total"] == 1
    engine.dispose()


def test_simultaneous_uploads_all_succeed_with_their_own_number(client):
    with ThreadPoolExecutor(8) as pool:
        responses = list(pool.map(lambda _: analyse(client), range(8)))

    assert [response.status_code for response in responses] == [201] * 8
    assert sorted(r.json()["reference"] for r in responses) == [
        f"INS-{number:04d}" for number in range(1, 9)
    ]
