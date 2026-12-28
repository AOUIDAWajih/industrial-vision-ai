from app import __version__


def test_health_reports_ok(make_client):
    client = make_client(APP_ENV="test")

    response = client.get("/health")

    assert response.status_code == 200
    assert response.json() == {
        "status": "ok",
        "service": "Industrial Vision AI",
        "version": __version__,
        "environment": "test",
    }


def test_openapi_schema_is_published(make_client):
    client = make_client()

    response = client.get("/openapi.json")

    assert response.status_code == 200
    assert "/health" in response.json()["paths"]
