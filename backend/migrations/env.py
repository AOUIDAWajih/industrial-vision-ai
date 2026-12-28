"""Alembic environment: `alembic upgrade head`, `alembic revision --autogenerate -m "..."`."""

from alembic import context
from sqlalchemy import create_engine, pool

from app.core.config import get_settings
from app.models.tables import Base

if context.is_offline_mode():
    raise SystemExit("Offline migrations are not supported.")

engine = create_engine(get_settings().database_url, poolclass=pool.NullPool)
with engine.connect() as connection:
    context.configure(connection=connection, target_metadata=Base.metadata)
    with context.begin_transaction():
        context.run_migrations()
