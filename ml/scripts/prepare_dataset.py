"""Safely extract the MVTec AD category archive (e.g. metal_nut.tar.xz).

The archive is treated as untrusted input: every member is checked before anything is
written (regular files and directories only, no absolute paths, no parent references,
expected extensions, bounded total size), then extraction uses tarfile's "data" filter.

Usage:
    python ml/scripts/prepare_dataset.py --archive ml/datasets/metal_nut.tar.xz \
        --output ml/datasets/mvtec_ad [--list-only]
"""

from __future__ import annotations

import argparse
import sys
import tarfile
from collections import Counter
from pathlib import Path, PurePosixPath

ALLOWED_SUFFIXES = {".png", ".txt"}
MAX_TOTAL_BYTES = 2 * 1024**3  # 2 GiB: far above a single MVTec category


class UnsafeArchiveError(ValueError):
    pass


def validate_members(members: list[tarfile.TarInfo], expected_root: str) -> int:
    """Return the total uncompressed size, or raise if any member looks unsafe."""
    total = 0
    for member in members:
        path = PurePosixPath(member.name)
        if path.is_absolute() or ".." in path.parts:
            raise UnsafeArchiveError(f"unsafe path: {member.name!r}")
        if path.parts and path.parts[0] != expected_root:
            raise UnsafeArchiveError(f"member outside '{expected_root}/': {member.name!r}")
        if not (member.isfile() or member.isdir()):
            raise UnsafeArchiveError(f"not a regular file or directory: {member.name!r}")
        if member.isfile() and path.suffix.lower() not in ALLOWED_SUFFIXES:
            raise UnsafeArchiveError(f"unexpected file type: {member.name!r}")
        total += member.size
    if total > MAX_TOTAL_BYTES:
        raise UnsafeArchiveError(f"archive too large once extracted: {total} bytes")
    return total


def summarize(members: list[tarfile.TarInfo]) -> Counter[str]:
    """Count files per directory (e.g. 'metal_nut/test/scratch')."""
    return Counter(str(PurePosixPath(m.name).parent) for m in members if m.isfile())


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--archive", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--root", default="metal_nut", help="expected top-level folder")
    parser.add_argument("--list-only", action="store_true", help="validate and list, write nothing")
    args = parser.parse_args()

    with tarfile.open(args.archive, mode="r:xz") as archive:
        members = archive.getmembers()
        try:
            total = validate_members(members, args.root)
        except UnsafeArchiveError as error:
            print(f"REFUSED: {error}", file=sys.stderr)
            return 1

        counts = summarize(members)
        print(f"{len(members)} members, {sum(counts.values())} files, {total / 1024**2:.1f} MiB")
        for folder, count in sorted(counts.items()):
            print(f"  {folder}: {count}")

        if args.list_only:
            return 0

        target = args.output / args.root
        if target.exists():
            print(f"REFUSED: {target} already exists (delete it to re-extract)", file=sys.stderr)
            return 1
        args.output.mkdir(parents=True, exist_ok=True)
        archive.extractall(args.output, filter="data")
        print(f"Extracted to {target}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
