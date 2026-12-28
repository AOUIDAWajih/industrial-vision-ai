"""Select the model to deploy from validation reports only (never from test results).

Rule, fixed before evaluation:
1. highest validation image AUROC;
2. candidates within AUROC_TOLERANCE of the best are considered equivalent; among them,
   highest validation AUPRO;
3. remaining ties: smallest deployed model - embedder weights + scoring arrays, in MB
   (`model_size_mb`, computed by evaluate.py; cheaper to host and faster to load).

Usage (from ml/):
    python scripts/select_model.py
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

AUROC_TOLERANCE = 0.005
AUPRO_TOLERANCE = 0.005


def select(reports: list[dict]) -> tuple[dict, str]:
    if not reports:
        raise ValueError("no validation report found")
    best_auroc = max(r["metrics"]["image_auroc"] for r in reports)
    pool = [r for r in reports if r["metrics"]["image_auroc"] >= best_auroc - AUROC_TOLERANCE]
    best_aupro = max(r["metrics"]["aupro_0.3"] for r in pool)
    pool = [r for r in pool if r["metrics"]["aupro_0.3"] >= best_aupro - AUPRO_TOLERANCE]
    chosen = min(pool, key=lambda r: r["model_size_mb"])
    reason = (
        f"image AUROC {chosen['metrics']['image_auroc']} (best {best_auroc}, tolerance "
        f"{AUROC_TOLERANCE}); AUPRO {chosen['metrics']['aupro_0.3']} (best in pool {best_aupro}); "
        f"{len(pool)} candidate(s) equivalent, smallest model kept"
    )
    return chosen, reason


def require_selected(reports_dir: Path, candidate: str) -> None:
    """Refuse to evaluate anything on `test` but the candidate selected on validation."""
    selection_path = reports_dir / "selection.json"
    if not selection_path.exists():
        raise SystemExit("no selection.json: run select_model.py before the test stage")
    selected = json.loads(selection_path.read_text(encoding="utf-8"))["selected"]
    if candidate != selected:
        raise SystemExit(f"only the selected candidate ({selected}) may be evaluated on test")


def main() -> int:
    parser = argparse.ArgumentParser(description="Select the deployed candidate.")
    parser.add_argument("--reports", type=Path, default=Path("experiments/reports"))
    args = parser.parse_args()

    reports = [
        json.loads(path.read_text(encoding="utf-8"))
        for path in sorted(args.reports.glob("*/validation.json"))
    ]
    chosen, reason = select(reports)
    table = [
        {
            "candidate": r["candidate"],
            "image_auroc": r["metrics"]["image_auroc"],
            "aupro_0.3": r["metrics"]["aupro_0.3"],
            "pixel_auroc": r["metrics"]["pixel_auroc"],
            "memory_bank_size": r.get("memory_bank_size"),
            "model_size_mb": r["model_size_mb"],
            "latency_ms_p50": r["latency_ms_pytorch_local"]["p50"],
        }
        for r in reports
    ]
    selection = {"selected": chosen["candidate"], "reason": reason, "validation_results": table}
    (args.reports / "selection.json").write_text(json.dumps(selection, indent=2) + "\n")
    print(json.dumps(selection, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
