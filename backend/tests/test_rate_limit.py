import pytest

from app.core.rate_limit import HOUR, Quota
from tests.factories import file_bytes, nut

URL = "/api/v1/inspections"


def analyse(client, address="", **headers):
    if address:
        headers["X-Real-Client"] = address
    return client.post(URL, files={"file": ("nut.png", file_bytes(nut(), "PNG"))}, headers=headers)


@pytest.fixture
def limited(make_client):
    """No database behind: an accepted analysis fails later, with another status than 429."""

    def _make(**env):
        return make_client(CLIENT_IP_HEADER="X-Real-Client", **env)

    return _make


def test_quota_is_a_sliding_window():
    quota = Quota(2, HOUR)
    for now in (0, 100):
        assert quota.wait("a", now) == 0
        quota.add("a", now)

    assert quota.wait("a", 200) == HOUR - 200
    assert quota.wait("b", 200) == 0
    assert quota.wait("a", HOUR) == 0  # the first hit has expired, not the second
    quota.add("a", HOUR)
    assert quota.wait("a", HOUR + 1) == 99

    quota.wait("b", 3 * HOUR)
    assert quota.hits == {}  # nothing is kept about past visitors


def test_each_client_has_its_own_limit(limited):
    client = limited(ANALYSES_PER_CLIENT_HOURLY="2", CORS_ORIGINS="https://app.example.com")
    client.headers["Origin"] = "https://app.example.com"

    statuses = [analyse(client, "203.0.113.7").status_code for _ in range(3)]
    refused = analyse(client, "203.0.113.7")

    assert statuses[2] == refused.status_code == 429
    assert 429 not in statuses[:2]
    assert refused.json()["error"]["code"] == "TOO_MANY_REQUESTS"
    assert 0 < int(refused.headers["retry-after"]) <= HOUR
    assert refused.headers["access-control-allow-origin"] == "https://app.example.com"
    assert analyse(client, "203.0.113.8").status_code != 429


def test_calibration_counts_and_reading_does_not(limited):
    client = limited(ANALYSES_PER_CLIENT_HOURLY="1")

    assert client.post("/api/v1/calibration").status_code != 429
    assert analyse(client).status_code == 429
    assert client.get("/health").status_code == 200
    assert client.get(URL).status_code != 429


def test_the_total_protects_the_storage_quota(limited):
    client = limited(ANALYSES_TOTAL_DAILY="2")

    statuses = [analyse(client, f"203.0.113.{i}").status_code for i in range(3)]

    assert statuses[2] == 429
    assert 429 not in statuses[:2]


def test_an_ipv6_subscriber_is_one_client(limited):
    client = limited(ANALYSES_PER_CLIENT_HOURLY="1")
    analyse(client, "2001:db8:1:2::1")

    assert analyse(client, "2001:db8:1:2:ffff::9").status_code == 429
    assert analyse(client, "2001:db8:1:3::1").status_code != 429


def test_a_forwarded_address_is_ignored_unless_configured(make_client):
    client = make_client(ANALYSES_PER_CLIENT_HOURLY="1")
    analyse(client, "203.0.113.7")

    assert analyse(client, "203.0.113.8", **{"X-Forwarded-For": "203.0.113.9"}).status_code == 429


def test_no_limit_by_default(make_client):
    client = make_client()

    assert 429 not in [analyse(client).status_code for _ in range(5)]
