"""Update the decision rule and post-processing block of an exported artifact,
without exporting the model again.

The model files must still match the checksums of the manifest, and are not modified.

Usage (from ml/):
    python scripts/refresh_manifest.py --artifact models/patchcore-resnet18-10pct
"""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path

from anomaly.decision import DECISION_RULE, Thresholds
from anomaly.pipeline import InspectionConfig


def sha256(path: Path) -> str:
    with path.open("rb") as handle:
        return hashlib.file_digest(handle, "sha256").hexdigest()


def refresh(directory: Path) -> dict:
    path = directory / "manifest.json"
    manifest = json.loads(path.read_text(encoding="utf-8"))
    for name, recorded in manifest["files"].items():
        if sha256(directory / name) != recorded["sha256"]:
            raise SystemExit(f"{name} does not match the checksum recorded in {path}")
    config = InspectionConfig(Thresholds(**manifest["thresholds"]))
    manifest["decision_rule"] = DECISION_RULE
    manifest["postprocessing"] = config.postprocessing_manifest()
    path.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    return manifest


def main() -> int:
    parser = argparse.ArgumentParser(description="Refresh an artifact's post-processing block.")
    parser.add_argument("--artifact", type=Path, required=True)
    manifest = refresh(parser.parse_args().artifact)
    print(json.dumps(manifest["postprocessing"], indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
