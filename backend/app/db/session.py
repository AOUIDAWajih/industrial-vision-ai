from sqlalchemy import Engine, create_engine


def make_engine(database_url: str) -> Engine:
    # A small pool is enough: analyses run one at a time. pre_ping replaces connections closed
    # by a managed database that went to sleep.
    return create_engine(
        database_url,
        pool_size=3,
        max_overflow=2,
        pool_pre_ping=True,
        pool_recycle=300,
        connect_args={"connect_timeout": 10},
    )
