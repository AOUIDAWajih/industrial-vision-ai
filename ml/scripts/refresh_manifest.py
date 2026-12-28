"""Update the decision rule, the post-processing block and the test results of an exported
artifact, without exporting the model again.

The model files must still match the checksums of the manifest, and are not modified.

Usage (from ml/):
    python scripts/refresh_manifest.py --artifact models/patchcore-resnet18-10pct \\
        --test-report experiments/reports/patchcore-resnet18-10pct/test.json
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from anomaly.artifact import read_manifest
from anomaly.decision import DECISION_RULE, Thresholds
from anomaly.pipeline import InspectionConfig


def summarise_test(report: dict) -> dict:
    """The published figures, without the per-image scores."""
    decisions = report["decisions"]["per_category"]
    good, defective = decisions["good"], [d for c, d in decisions.items() if c != "good"]
    return {
        **{k: report["metrics"][k] for k in ("images", "image_auroc", "pixel_auroc", "aupro_0.3")},
        "good_images": sum(good.values()),
        "good_rejected": good["NON_CONFORMING"],
        "defective_images": sum(sum(d.values()) for d in defective),
        "defects_accepted": sum(d["CONFORMING"] for d in defective),
        "sent_to_review": sum(d["REVIEW_REQUIRED"] for d in decisions.values()),
    }


def refresh(directory: Path, test_report: dict | None = None) -> dict:
    manifest = read_manifest(directory)
    config = InspectionConfig(Thresholds(**manifest["thresholds"]))
    manifest["decision_rule"] = DECISION_RULE
    manifest["postprocessing"] = config.postprocessing_manifest()
    if test_report:
        if test_report["thresholds"] != manifest["thresholds"]:
            raise ValueError("the test report was made with other thresholds")
        manifest["test_metrics"] = summarise_test(test_report)
    text = json.dumps(manifest, indent=2) + "\n"
    (directory / "manifest.json").write_text(text, encoding="utf-8")
    return manifest


def main() -> int:
    parser = argparse.ArgumentParser(description="Refresh an artifact's post-processing block.")
    parser.add_argument("--artifact", type=Path, required=True)
    parser.add_argument("--test-report", type=Path)
    args = parser.parse_args()
    report = json.loads(args.test_report.read_text(encoding="utf-8")) if args.test_report else None
    manifest = refresh(args.artifact, report)
    print(json.dumps({k: manifest.get(k) for k in ("postprocessing", "test_metrics")}, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
