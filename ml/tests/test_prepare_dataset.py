import io
import tarfile

import pytest

from prepare_dataset import UnsafeArchiveError, validate_members


def member(name: str, kind: bytes = tarfile.REGTYPE, size: int = 10) -> tarfile.TarInfo:
    info = tarfile.TarInfo(name)
    info.type = kind
    info.size = size if kind == tarfile.REGTYPE else 0
    return info


def test_accepts_a_regular_category_layout():
    members = [
        member("metal_nut", tarfile.DIRTYPE),
        member("metal_nut/train/good/000.png"),
        member("metal_nut/readme.txt"),
    ]

    assert validate_members(members, "metal_nut") == 20


@pytest.mark.parametrize(
    "bad",
    [
        member("/etc/passwd.txt"),
        member("metal_nut/../../evil.png"),
        member("other_category/000.png"),
        member("metal_nut/run.sh"),
        member("metal_nut/link.png", tarfile.SYMTYPE),
        member("metal_nut/hard.png", tarfile.LNKTYPE),
    ],
    ids=["absolute", "parent-ref", "outside-root", "bad-extension", "symlink", "hardlink"],
)
def test_rejects_unsafe_members(bad):
    with pytest.raises(UnsafeArchiveError):
        validate_members([bad], "metal_nut")


def test_rejects_oversized_archives():
    with pytest.raises(UnsafeArchiveError, match="too large"):
        validate_members([member("metal_nut/a.png", size=3 * 1024**3)], "metal_nut")


def test_validation_runs_on_a_real_tar_stream():
    buffer = io.BytesIO()
    with tarfile.open(fileobj=buffer, mode="w") as archive:
        data = b"x" * 5
        info = tarfile.TarInfo("metal_nut/test/good/000.png")
        info.size = len(data)
        archive.addfile(info, io.BytesIO(data))
    buffer.seek(0)

    with tarfile.open(fileobj=buffer) as archive:
        assert validate_members(archive.getmembers(), "metal_nut") == 5
