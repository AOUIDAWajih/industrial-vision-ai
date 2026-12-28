"""Where inspection images live. Only a local directory for now; an object storage (S3 API)
implementation comes with the choice of a cloud provider, behind the same interface."""

import logging
import shutil
from pathlib import Path
from typing import Protocol
from uuid import UUID

logger = logging.getLogger(__name__)


class StoredImageMissingError(Exception):
    pass


class ImageStorage(Protocol):
    def save(self, inspection_id: UUID, name: str, data: bytes) -> None: ...
    def load(self, inspection_id: UUID, name: str) -> bytes: ...
    def delete(self, inspection_id: UUID) -> None: ...


class LocalImageStorage:
    """One folder per inspection. Paths are built from server-generated values only."""

    def __init__(self, root: Path) -> None:
        self.root = root

    def save(self, inspection_id: UUID, name: str, data: bytes) -> None:
        folder = self.root / str(inspection_id)
        folder.mkdir(parents=True, exist_ok=True)
        (folder / name).write_bytes(data)

    def load(self, inspection_id: UUID, name: str) -> bytes:
        try:
            return (self.root / str(inspection_id) / name).read_bytes()
        except FileNotFoundError as error:
            raise StoredImageMissingError(f"{inspection_id}/{name}") from error

    def delete(self, inspection_id: UUID) -> None:
        try:
            shutil.rmtree(self.root / str(inspection_id))
        except FileNotFoundError:
            pass  # unsupported images are never stored
        except OSError:
            # The database row is already gone: the images are unreachable, but still on disk.
            logger.exception("Could not delete the images of inspection %s", inspection_id)
