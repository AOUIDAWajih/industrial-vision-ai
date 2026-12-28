"""Prepare the sample photos offered by the web app, and the figures of its model page.

Photos come from the `validation` split only. The last sample is a photo cropped on purpose, to
show what happens with a badly framed part. The figures are the views returned by a running API,
not drawings. Results are printed, so that the labels of the web app can be checked.

Usage:
    docker compose run --rm -v ./frontend/public:/public ml \\
        python scripts/make_samples.py --url http://backend:8000 --out /public
"""

from __future__ import annotations

import argparse
import io
import urllib.request
import uuid
from pathlib import Path

from PIL import Image

from anomaly.data import load_split
from check_api import call, multipart

SAMPLES = {
    "sound": "test/good/008.png",
    "scratched": "test/scratch/006.png",
    "stained": "test/color/014.png",
    "faint-scratch": "test/scratch/022.png",
    "bent": "test/bent/013.png",
    "upside-down": "test/flip/000.png",
}
BADLY_FRAMED = ("badly-framed", "test/good/014.png", (210, 0, 700, 700))
FIGURE = "scratched"
THUMBNAIL, FIGURE_SIDE = 240, 560


def view(url: str, key: str) -> Image.Image:
    request = urllib.request.Request(url, headers={"X-Workspace-Key": key})  # noqa: S310
    with urllib.request.urlopen(request, timeout=60) as response:  # noqa: S310
        return Image.open(io.BytesIO(response.read())).convert("RGBA")


def main() -> int:
    parser = argparse.ArgumentParser(description="Prepare the sample photos of the web app.")
    parser.add_argument("--url", required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--root", type=Path, default=Path("datasets/mvtec_ad/metal_nut"))
    parser.add_argument("--split-file", type=Path, default=Path("splits/metal_nut_v1.json"))
    args = parser.parse_args()

    allowed = {sample.path for sample in load_split(args.split_file)["validation"]}
    if not {*SAMPLES.values(), BADLY_FRAMED[1]} <= allowed:
        raise SystemExit("samples must come from the validation split")

    samples = {name: (args.root / path).read_bytes() for name, path in SAMPLES.items()}
    name, path, box = BADLY_FRAMED
    buffer = io.BytesIO()
    Image.open(args.root / path).convert("RGB").crop(box).save(buffer, "PNG", optimize=True)
    samples[name] = buffer.getvalue()

    folder, figures = args.out / "samples", args.out / "model"
    folder.mkdir(parents=True, exist_ok=True)
    figures.mkdir(parents=True, exist_ok=True)
    endpoint, key = f"{args.url.rstrip('/')}/api/v1/inspections", str(uuid.uuid4())

    for name, data in samples.items():
        (folder / f"{name}.png").write_bytes(data)
        thumbnail = Image.open(io.BytesIO(data)).convert("RGB")
        thumbnail.thumbnail((THUMBNAIL, THUMBNAIL))
        thumbnail.save(folder / f"{name}-thumb.webp", quality=82)

        body, boundary = multipart(f"{name}.png", data)
        result = call(endpoint, key, "POST", body, boundary)
        print(name, result["status"], result["score"], result["unsupported_reasons"])
        if name == FIGURE:
            base = args.url.rstrip("/")
            photo, heat, regions = (
                view(base + result["images"][v], key) for v in ("original", "heatmap", "annotated")
            )
            heat = Image.alpha_composite(photo, heat.resize(photo.size, Image.Resampling.BILINEAR))
            for label, image in (("photo", photo), ("heatmap", heat), ("regions", regions)):
                image = image.convert("RGB").resize((FIGURE_SIDE, FIGURE_SIDE))
                image.save(figures / f"{label}.webp", quality=84)
        call(f"{endpoint}/{result['id']}", key, "DELETE")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
