import base64
import re
import zlib

import pytest

from tests.factories import file_bytes, grid, nut

URL = "/api/v1/inspections"


def pdf_text(data: bytes) -> str:
    """Text drawn by ReportLab: ASCII85 + deflate streams, octal escapes for accents."""
    text = ""
    for stream in re.findall(rb"stream\r?\n(.*?)endstream", data, re.DOTALL):
        try:
            content = zlib.decompress(base64.a85decode(b"<~" + stream.strip(), adobe=True))
        except (ValueError, zlib.error):
            continue  # a picture
        for chunk in re.findall(rb"\((.*?)(?<!\\)\) Tj", content, re.DOTALL):
            plain = re.sub(rb"\\([0-7]{3})", lambda m: bytes([int(m[1], 8)]), chunk)
            text += re.sub(rb"\\(.)", rb"\1", plain).decode("cp1252") + " "
    return re.sub(r"\s+", " ", text)


def report(client, inspection):
    response = client.get(f"{URL}/{inspection['id']}/report")
    assert response.status_code == 200
    assert response.headers["content-type"] == "application/pdf"
    assert response.content.startswith(b"%PDF-")
    return response, pdf_text(response.content)


def analyse(client, name="nut.png", image=None):
    files = {"file": (name, file_bytes(image or nut()))}
    return client.post(URL, files=files).json()


def test_report_of_a_defect_with_calibration_and_rules(client, inspector):
    client.post(
        "/api/v1/calibration",
        files={"file": ("r.png", file_bytes(nut()))},
        data={"outer_diameter_mm": 30},
    )
    client.put("/api/v1/quality-rules", json={"max_region_count": 1, "max_region_length_mm": 1})
    inspector.scores = grid(3.0)
    inspection = analyse(client)

    response, text = report(client, inspection)

    assert 'filename="INS-0001.pdf"' in response.headers["content-disposition"]
    for expected in (
        "Inspection INS-0001",
        "NON-CONFORMING",
        "Surface anomaly",
        "Longest region",
        "Not met",
        "mm per pixel",
        "fake-model",
        inspection["id"],
        "not a certified",
    ):
        assert expected in text


@pytest.mark.parametrize(
    ("score", "size", "expected"),
    [
        (1.0, None, "No calibration"),
        (1.8, None, "No region stands out"),
    ],
)
def test_report_of_other_results(client, inspector, score, size, expected):
    inspector.scores = grid(score, rows=slice(10, 11), cols=slice(4, 5))

    _, text = report(client, analyse(client))

    assert expected in text


def test_report_of_an_unsupported_photo_lists_the_reasons(client):
    _, text = report(client, analyse(client, image=nut(shift=0.2)))

    assert "UNSUPPORTED IMAGE" in text
    assert "the part is not centred" in text


def test_file_names_cannot_break_the_report(client):
    _, text = report(client, analyse(client, name="<b>écrou & 螺母.png"))

    # The extractor adds a space around each escaped character: compare without spaces.
    assert "<b>écrou&??.png" in text.replace(" ", "")
