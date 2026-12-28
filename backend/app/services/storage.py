"""Where inspection images live: a local folder, or a private Vercel Blob store when the API is
deployed on a host whose disk is erased at each restart."""

import io
import logging
import shutil
import zipfile
from collections.abc import Iterable, Mapping
from itertools import batched
from pathlib import Path
from typing import Protocol
from uuid import UUID

from app.core.config import Settings
from app.core.errors import ApiError

logger = logging.getLogger(__name__)


class StoredImageMissingError(Exception):
    pass


class StorageUnavailableError(ApiError):
    def __init__(self) -> None:
        logger.exception("Image storage unavailable")  # with the error being handled
        super().__init__(
            503, "STORAGE_UNAVAILABLE", "The image storage is unavailable. Please try again."
        )


class ImageStorage(Protocol):
    def save(self, inspection_id: UUID, images: Mapping[str, bytes]) -> None: ...
    def load(self, inspection_id: UUID, name: str) -> bytes: ...
    def delete(self, inspection_ids: Iterable[UUID]) -> None:
        """Never fails: the database rows are already gone, so the images are unreachable."""


def make_storage(settings: Settings) -> ImageStorage:
    if settings.blob_read_write_token:
        logger.info("Images are stored in Vercel Blob")
        return VercelBlobStorage()
    logger.info("Images are stored in %s", settings.storage_dir)
    return LocalImageStorage(settings.storage_dir)


class LocalImageStorage:
    """One folder per inspection. Paths are built from server-generated values only."""

    def __init__(self, root: Path) -> None:
        self.root = root

    def save(self, inspection_id: UUID, images: Mapping[str, bytes]) -> None:
        folder = self.root / str(inspection_id)
        try:
            folder.mkdir(parents=True)
            for name, data in images.items():
                (folder / name).write_bytes(data)
        except OSError as error:
            raise StorageUnavailableError from error

    def load(self, inspection_id: UUID, name: str) -> bytes:
        try:
            return (self.root / str(inspection_id) / name).read_bytes()
        except FileNotFoundError as error:
            raise StoredImageMissingError(f"{inspection_id}/{name}") from error
        except OSError as error:
            raise StorageUnavailableError from error

    def delete(self, inspection_ids: Iterable[UUID]) -> None:
        for inspection_id in inspection_ids:
            try:
                shutil.rmtree(self.root / str(inspection_id))
            except FileNotFoundError:
                pass  # unsupported images are never stored
            except OSError:
                logger.exception("Could not delete the images of inspection %s", inspection_id)


class VercelBlobStorage:
    """One private archive per inspection, not one object per image: the free plan counts the
    writes, and a single request is also faster and cannot be half done.

    The SDK reads the BLOB_READ_WRITE_TOKEN environment variable itself.
    """

    def __init__(self) -> None:
        # Imported here because only a deployed API needs it, and imports slow a cold start.
        from vercel.blob import sync as blob

        self._blob = blob
        # The images of an inspection are requested one after the other, right after the analysis.
        self._latest: tuple[UUID | None, bytes] = (None, b"")

    def save(self, inspection_id: UUID, images: Mapping[str, bytes]) -> None:
        archive = io.BytesIO()
        with zipfile.ZipFile(archive, "w", zipfile.ZIP_STORED) as pack:  # already compressed
            for name, data in images.items():
                pack.writestr(name, data)
        try:
            self._blob.put_blob(
                _pack_path(inspection_id),
                archive.getvalue(),
                access="private",
                content_type="application/zip",
            )
        except self._blob.BlobError as error:
            raise StorageUnavailableError from error
        self._latest = (inspection_id, archive.getvalue())

    def load(self, inspection_id: UUID, name: str) -> bytes:
        latest_id, pack = self._latest
        if latest_id != inspection_id:
            try:
                pack = self._blob.get_blob(_pack_path(inspection_id), access="private").body
            except self._blob.BlobNotFoundError as error:
                raise StoredImageMissingError(f"{inspection_id}/{name}") from error
            except self._blob.BlobError as error:
                raise StorageUnavailableError from error
            self._latest = (inspection_id, pack)
        try:
            with zipfile.ZipFile(io.BytesIO(pack)) as archive:
                return archive.read(name)
        except KeyError as error:
            raise StoredImageMissingError(f"{inspection_id}/{name}") from error

    def delete(self, inspection_ids: Iterable[UUID]) -> None:
        for batch in batched(inspection_ids, 100):
            if self._latest[0] in batch:
                self._latest = (None, b"")
            try:
                self._blob.delete_blob([_pack_path(inspection_id) for inspection_id in batch])
            except self._blob.BlobError:
                logger.exception("Could not delete the images of %d inspections", len(batch))


def _pack_path(inspection_id: UUID) -> str:
    return f"inspections/{inspection_id}.zip"
