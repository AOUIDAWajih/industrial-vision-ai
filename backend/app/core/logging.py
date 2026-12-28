import logging


def configure_logging(level: str) -> None:
    """Configure the root logger once, with a format readable in container logs."""
    logging.basicConfig(
        level=level,
        format="%(asctime)s %(levelname)s [%(name)s] %(message)s",
    )
