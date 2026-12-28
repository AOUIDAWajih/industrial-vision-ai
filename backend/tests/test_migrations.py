from alembic import command
from sqlalchemy import create_engine, text

from app.core.config import get_settings
from tests.factories import file_bytes, grid, nut


def test_migrations_match_the_models_and_can_be_reverted(
    clean_database, alembic_config, monkeypatch
):
    monkeypatch.setenv("DATABASE_URL", clean_database)
    get_settings.cache_clear()

    command.check(alembic_config)  # fails when a model change has no migration
    command.downgrade(alembic_config, "base")
    command.upgrade(alembic_config, "head")


def test_existing_explanations_become_reason_codes_and_back(
    client, inspector, clean_database, alembic_config
):
    inspector.scores = grid(3.0)
    files = {"file": ("nut.png", file_bytes(nut()))}
    client.post("/api/v1/inspections", files=files)
    engine = create_engine(clean_database)

    def read(column: str) -> str:
        with engine.connect() as connection:
            return connection.scalar(text(f"SELECT {column} FROM inspections"))  # noqa: S608

    try:
        command.downgrade(alembic_config, "9580cab8ecb0")
        assert read("explanation") == "An anomaly was detected and no tolerance is configured."
    finally:
        command.upgrade(alembic_config, "head")
    assert read("reason") == "NO_TOLERANCE"
    engine.dispose()
