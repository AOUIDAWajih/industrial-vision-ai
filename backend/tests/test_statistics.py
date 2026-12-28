"""Overview figures: only recorded inspections of the workspace, in the visitor's time zone."""

from datetime import UTC, datetime, timedelta
from uuid import UUID

import pytest
from sqlalchemy import create_engine, text

from tests.factories import LOWER, UPPER, file_bytes, grid, new_key, nut

INSPECTIONS, STATISTICS = "/api/v1/inspections", "/api/v1/statistics"


@pytest.fixture
def move(clean_database):
    """Change the date of an inspection."""
    engine = create_engine(clean_database)

    def _move(inspection_id: str, moment: datetime) -> None:
        with engine.begin() as connection:
            connection.execute(
                text("UPDATE inspections SET created_at = :moment WHERE id = :id"),
                {"moment": moment, "id": UUID(inspection_id)},
            )

    yield _move
    engine.dispose()


def analyse(client, image=None):
    files = {"file": ("nut.png", file_bytes(image or nut()))}
    return client.post(INSPECTIONS, files=files).json()


def test_empty_workspace_has_no_invented_figures(client):
    body = client.get(STATISTICS, params={"days": 7}).json()

    assert (body["total"], body["scores"], body["score_scale"]) == (0, [], None)
    assert len(body["days"]) == 7
    assert sum(day["CONFORMING"] for day in body["days"]) == 0


def test_figures_follow_the_recorded_inspections(client, inspector):
    analyse(client)
    inspector.scores = grid(3.0)
    defect = analyse(client)
    analyse(client, nut(shift=0.2))

    body = client.get(STATISTICS).json()

    counts = {
        "CONFORMING": 1,
        "REVIEW_REQUIRED": 0,
        "NON_CONFORMING": 1,
        "UNSUPPORTED_IMAGE": 1,
    }
    assert (body["total"], body["by_status"]) == (3, counts)
    assert len(body["days"]) == 30
    assert {k: v for k, v in body["days"][-1].items() if k != "day"} == counts
    assert body["scores"][0] == {
        "id": defect["id"],
        "reference": "INS-0002",
        "status": "NON_CONFORMING",
        "score": defect["score"],
    }
    assert len(body["scores"]) == 2  # an unsupported photo has no score
    assert body["score_scale"]["lower_threshold"] == LOWER
    assert body["score_scale"]["upper_threshold"] == UPPER
    assert client.get(STATISTICS, headers=new_key()).json()["total"] == 0


def test_days_start_at_midnight_for_the_visitor(client, move):
    """20:00 UTC is already the next day in Tokyo."""
    moment = (datetime.now(UTC) - timedelta(days=3)).replace(hour=20, minute=0)
    move(analyse(client)["id"], moment)

    def day_of(timezone):
        days = client.get(STATISTICS, params={"timezone": timezone}).json()["days"]
        return next(day["day"] for day in days if day["CONFORMING"])

    def found(timezone, day):
        params = {"timezone": timezone, "date_from": day, "date_to": day}
        return client.get(INSPECTIONS, params=params).json()["total"]

    utc_day, tokyo_day = moment.date(), moment.date() + timedelta(days=1)
    assert (day_of("UTC"), day_of("Asia/Tokyo")) == (str(utc_day), str(tokyo_day))
    assert (found("UTC", utc_day), found("UTC", tokyo_day)) == (1, 0)
    assert (found("Asia/Tokyo", utc_day), found("Asia/Tokyo", tokyo_day)) == (0, 1)


def test_unknown_time_zone_is_refused(client):
    assert client.get(STATISTICS, params={"timezone": "Mars/Olympus"}).status_code == 422
