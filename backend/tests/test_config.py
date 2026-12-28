import pytest
from pydantic import ValidationError

from app.core.config import Settings


def test_cors_origins_are_split_on_commas(monkeypatch):
    monkeypatch.setenv("CORS_ORIGINS", "http://localhost:5173, https://app.example.com ,")

    settings = Settings()

    assert settings.cors_origins == ["http://localhost:5173", "https://app.example.com"]


def test_unknown_environment_is_rejected(monkeypatch):
    monkeypatch.setenv("APP_ENV", "staging-typo")

    with pytest.raises(ValidationError):
        Settings()


def test_allowed_origin_receives_cors_headers(make_client):
    client = make_client(CORS_ORIGINS="https://app.example.com")

    response = client.options(
        "/health",
        headers={"Origin": "https://app.example.com", "Access-Control-Request-Method": "GET"},
    )

    assert response.status_code == 200
    assert response.headers["access-control-allow-origin"] == "https://app.example.com"


def test_unknown_origin_gets_no_cors_headers(make_client):
    client = make_client(CORS_ORIGINS="https://app.example.com")

    response = client.get("/health", headers={"Origin": "https://evil.example.com"})

    assert "access-control-allow-origin" not in response.headers
