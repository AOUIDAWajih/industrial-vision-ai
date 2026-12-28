import os
from collections.abc import Callable, Iterator
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, make_url, text

from app.core.config import get_settings
from app.main import create_app
from tests.factories import FakeInspector, new_key

BACKEND = Path(__file__).parents[1]


@pytest.fixture
def make_client(monkeypatch: pytest.MonkeyPatch) -> Iterator[Callable[..., TestClient]]:
    """Build a fresh app with the given environment variables applied. The database and the
    model are only opened when the client is used as a context manager."""

    def _make(**env: str) -> TestClient:
        for name, value in env.items():
            monkeypatch.setenv(name, value)
        get_settings.cache_clear()
        return TestClient(create_app())

    yield _make
    get_settings.cache_clear()


@pytest.fixture(scope="session")
def alembic_config() -> Config:
    return Config(BACKEND / "alembic.ini")


@pytest.fixture(scope="session")
def database_url(alembic_config: Config) -> Iterator[str]:
    """A real PostgreSQL database, created if needed and built by the migrations."""
    url = os.environ.get("TEST_DATABASE_URL")
    if not url:
        pytest.fail("TEST_DATABASE_URL is not set: run the tests with docker compose")
    name = make_url(url).database or ""
    if not name.endswith("_test") or not name.isidentifier():
        pytest.fail("the tests erase their database: its name must end with _test")

    server = create_engine(make_url(url).set(database="postgres"), isolation_level="AUTOCOMMIT")
    with server.connect() as connection:
        connection.execute(text(f'DROP DATABASE IF EXISTS "{name}" WITH (FORCE)'))
        connection.execute(text(f'CREATE DATABASE "{name}"'))
    server.dispose()

    with pytest.MonkeyPatch.context() as patch:
        patch.setenv("DATABASE_URL", url)
        get_settings.cache_clear()
        command.upgrade(alembic_config, "head")
    get_settings.cache_clear()
    yield url


@pytest.fixture
def clean_database(database_url: str) -> Iterator[str]:
    yield database_url
    engine = create_engine(database_url)
    with engine.begin() as connection:
        connection.execute(text("TRUNCATE workspaces, model_versions CASCADE"))
    engine.dispose()


@pytest.fixture
def inspector() -> FakeInspector:
    return FakeInspector()


@pytest.fixture
def client(make_client, clean_database, tmp_path, inspector) -> Iterator[TestClient]:
    """The complete application on a real database, with a scripted model and its own key."""
    with make_client(
        APP_ENV="test",
        DATABASE_URL=clean_database,
        STORAGE_DIR=str(tmp_path / "images"),
        MODEL_DIR=str(tmp_path / "no-model"),
    ) as test_client:
        test_client.app.state.inspector = inspector
        test_client.headers.update(new_key())
        yield test_client
