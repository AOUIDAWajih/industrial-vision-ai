"""The Vercel Blob storage, with the real SDK errors and a store kept in memory."""

from types import SimpleNamespace
from uuid import uuid4

import pytest
from vercel.blob import sync as blob

from app.core.config import Settings
from app.core.errors import ApiError
from app.services.storage import (
    LocalImageStorage,
    StoredImageMissingError,
    VercelBlobStorage,
    make_storage,
)

IMAGES = {"original.png": b"photo", "mask.png": b"mask"}


class FakeStore:
    def __init__(self) -> None:
        self.objects: dict[str, bytes] = {}
        self.reads = 0
        self.error: Exception | None = None

    def put_blob(self, path, body, *, access, content_type):
        self._check(access)
        self.objects[path] = body

    def get_blob(self, path, *, access):
        self._check(access)
        self.reads += 1
        if path not in self.objects:
            raise blob.BlobNotFoundError
        return SimpleNamespace(body=self.objects[path])

    def delete_blob(self, paths):
        self._check()
        for path in paths:
            self.objects.pop(path, None)

    def _check(self, access="private"):
        assert access == "private"
        if self.error:
            raise self.error


@pytest.fixture
def store(monkeypatch) -> FakeStore:
    fake = FakeStore()
    for name in ("put_blob", "get_blob", "delete_blob"):
        monkeypatch.setattr(blob, name, getattr(fake, name))
    return fake


def test_the_token_selects_the_blob_store(monkeypatch):
    monkeypatch.delenv("BLOB_READ_WRITE_TOKEN", raising=False)
    assert isinstance(make_storage(Settings()), LocalImageStorage)

    monkeypatch.setenv("BLOB_READ_WRITE_TOKEN", "vercel_blob_rw_store_secret")
    settings = Settings()

    assert isinstance(make_storage(settings), VercelBlobStorage)
    assert "secret" not in repr(settings)


def test_the_images_of_an_inspection_are_one_private_object(store):
    storage, inspection_id = VercelBlobStorage(), uuid4()

    storage.save(inspection_id, IMAGES)

    assert list(store.objects) == [f"inspections/{inspection_id}.zip"]
    assert {name: storage.load(inspection_id, name) for name in IMAGES} == IMAGES
    assert store.reads == 0  # still in memory after the analysis


def test_images_are_read_back_after_a_restart(store):
    first, second = uuid4(), uuid4()
    VercelBlobStorage().save(first, IMAGES)
    VercelBlobStorage().save(second, {"original.png": b"other"})
    storage = VercelBlobStorage()

    assert storage.load(first, "original.png") == b"photo"
    assert storage.load(first, "mask.png") == b"mask"
    assert store.reads == 1
    assert storage.load(second, "original.png") == b"other"


def test_missing_images(store):
    storage, inspection_id = VercelBlobStorage(), uuid4()
    with pytest.raises(StoredImageMissingError):
        storage.load(inspection_id, "original.png")

    storage.save(inspection_id, IMAGES)
    with pytest.raises(StoredImageMissingError):
        storage.load(inspection_id, "heatmap.png")


def test_deleted_images_are_gone_from_the_store_and_from_memory(store):
    storage, inspection_ids = VercelBlobStorage(), [uuid4() for _ in range(101)]
    for inspection_id in inspection_ids:
        storage.save(inspection_id, IMAGES)

    storage.delete(inspection_ids)

    assert store.objects == {}
    with pytest.raises(StoredImageMissingError):
        storage.load(inspection_ids[-1], "original.png")


@pytest.mark.parametrize(
    "error",
    [blob.BlobServiceNotAvailable(), blob.BlobAccessError(), blob.BlobUnknownError()],
    ids=["down", "bad token", "network"],
)
def test_an_unavailable_store_is_a_503_and_never_blocks_a_deletion(store, error):
    storage, inspection_id = VercelBlobStorage(), uuid4()
    store.error = error

    with pytest.raises(ApiError) as saving:
        storage.save(inspection_id, IMAGES)
    with pytest.raises(ApiError) as loading:
        storage.load(inspection_id, "original.png")
    storage.delete([inspection_id])

    for raised in (saving.value, loading.value):
        assert (raised.status_code, raised.code) == (503, "STORAGE_UNAVAILABLE")
