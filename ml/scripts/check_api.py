"""Send the validation images to a running API and compare with the validation report.

Checks the deployed chain (upload, decoding, model, decision) against the offline evaluation.
Uses the `validation` split only. The inspections are created in a temporary workspace and
deleted at the end.

Usage (API started with `docker compose up -d backend`):
    docker compose run --rm ml python scripts/check_api.py --url http://backend:8000
"""

from __future__ import annotations

import argparse
import json
import statistics
import time
import urllib.request
import uuid
from pathlib import Path

from anomaly.data import load_split


def call(url: str, key: str, method: str = "GET", body: bytes | None = None, boundary: str = ""):
    if not url.startswith(("http://", "https://")):
        raise SystemExit("--url must be an http(s) address")
    request = urllib.request.Request(url, data=body, method=method)  # noqa: S310 - checked above
    request.add_header("X-Workspace-Key", key)
    if body is not None:
        request.add_header("Content-Type", f"multipart/form-data; boundary={boundary}")
    with urllib.request.urlopen(request, timeout=180) as response:  # noqa: S310
        content = response.read()
    return json.loads(content) if content else None


def multipart(name: str, data: bytes) -> tuple[bytes, str]:
    boundary = uuid.uuid4().hex
    head = f'--{boundary}\r\nContent-Disposition: form-data; name="file"; filename="{name}"\r\n\r\n'
    return head.encode() + data + f"\r\n--{boundary}--\r\n".encode(), boundary


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Compare a running API with the validation report."
    )
    parser.add_argument("--url", required=True)
    parser.add_argument("--candidate", default="patchcore-resnet18-10pct")
    parser.add_argument("--root", type=Path, default=Path("datasets/mvtec_ad/metal_nut"))
    parser.add_argument("--split-file", type=Path, default=Path("splits/metal_nut_v1.json"))
    parser.add_argument("--reports", type=Path, default=Path("experiments/reports"))
    args = parser.parse_args()

    report_path = args.reports / args.candidate / "postprocessing_validation.json"
    report = json.loads(report_path.read_text(encoding="utf-8"))
    expected = {row["path"]: row for row in report["per_image"]}
    endpoint, key = f"{args.url.rstrip('/')}/api/v1/inspections", str(uuid.uuid4())

    different, worst, durations, created = [], 0.0, [], []
    try:
        for sample in load_split(args.split_file)["validation"]:
            body, boundary = multipart(
                sample.path.replace("/", "_"), (args.root / sample.path).read_bytes()
            )
            start = time.perf_counter()
            result = call(endpoint, key, "POST", body, boundary)
            durations.append(time.perf_counter() - start)
            created.append(result["id"])
            row = expected[sample.path]
            worst = max(worst, abs(result["score"] - row["score"]))
            area = round(sum(region["area_px"] for region in result["regions"]))
            actual = (result["model_decision"], len(result["regions"]), area)
            if actual != (row["status"], row["regions"], row["region_area_px"]):
                different.append({"path": sample.path, "api": actual, "report": row})
    finally:
        for inspection_id in created:
            call(f"{endpoint}/{inspection_id}", key, "DELETE")

    print(
        json.dumps(
            {
                "images": len(created),
                "different_results": different,
                "largest_score_difference": round(worst, 6),
                "seconds_per_request": {
                    "median": round(statistics.median(durations), 2),
                    "max": round(max(durations), 2),
                },
            },
            indent=2,
        )
    )
    return 1 if different else 0


if __name__ == "__main__":
    raise SystemExit(main())
