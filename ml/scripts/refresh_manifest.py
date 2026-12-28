"""Update the decision rule and post-processing block of an exported artifact,
without exporting the model again.

The model files must still match the checksums of the manifest, and are not modified.

Usage (from ml/):
    python scripts/refresh_manifest.py --artifact models/patchcore-resnet18-10pct
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from anomaly.artifact import read_manifest
from anomaly.decision import DECISION_RULE, Thresholds
from anomaly.pipeline import InspectionConfig


def refresh(directory: Path) -> dict:
    manifest = read_manifest(directory)
    config = InspectionConfig(Thresholds(**manifest["thresholds"]))
    manifest["decision_rule"] = DECISION_RULE
    manifest["postprocessing"] = config.postprocessing_manifest()
    text = json.dumps(manifest, indent=2) + "\n"
    (directory / "manifest.json").write_text(text, encoding="utf-8")
    return manifest


def main() -> int:
    parser = argparse.ArgumentParser(description="Refresh an artifact's post-processing block.")
    parser.add_argument("--artifact", type=Path, required=True)
    manifest = refresh(parser.parse_args().artifact)
    print(json.dumps(manifest["postprocessing"], indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
