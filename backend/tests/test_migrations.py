from alembic import command

from app.core.config import get_settings


def test_migrations_match_the_models_and_can_be_reverted(
    clean_database, alembic_config, monkeypatch
):
    monkeypatch.setenv("DATABASE_URL", clean_database)
    get_settings.cache_clear()

    command.check(alembic_config)  # fails when a model change has no migration
    command.downgrade(alembic_config, "base")
    command.upgrade(alembic_config, "head")
