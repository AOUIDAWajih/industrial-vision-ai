"""The model, loaded once per process, and the single slot that protects memory and CPU."""

import hashlib
import json
import logging
import threading
import time
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

import cv2
from anomaly.artifact import Artifact, load_artifact
from anomaly.pipeline import Inspection as PipelineResult
from anomaly.pipeline import InspectionConfig, inspect_image
from PIL import Image

from app.core.errors import ApiError

logger = logging.getLogger(__name__)


class Inspector:
    def __init__(self, artifact: Artifact) -> None:
        self.manifest = artifact.manifest
        self.config = InspectionConfig.from_manifest(artifact.manifest)
        self._artifact = artifact
        self._slot = threading.Semaphore(1)
        # Same model files, thresholds and post-processing = same version, whenever exported.
        identity = {
            "files": {name: file["sha256"] for name, file in self.manifest["files"].items()},
            "thresholds": self.manifest["thresholds"],
            "postprocessing": self.manifest["postprocessing"],
        }
        self.fingerprint = hashlib.sha256(json.dumps(identity, sort_keys=True).encode()).hexdigest()

    @contextmanager
    def slot(self, timeout: float) -> Iterator[None]:
        """Take it before decoding the image: a decoded photo weighs up to 60 MB."""
        if not self._slot.acquire(timeout=timeout):
            raise ApiError(
                503,
                "BUSY",
                "Another analysis is running. Please try again in a few seconds.",
                {"Retry-After": "10"},
            )
        try:
            yield
        finally:
            self._slot.release()

    def inspect(self, image: Image.Image) -> tuple[PipelineResult, int]:
        """Run the pipeline. Returns its result and the duration in milliseconds."""
        start = time.perf_counter()
        result = inspect_image(image, self._artifact.embed, self._artifact.scorer, self.config)
        return result, round((time.perf_counter() - start) * 1000)


def load_inspector(model_dir: Path) -> Inspector | None:
    """None when the model cannot be loaded: the API still serves the history."""
    cv2.setNumThreads(1)
    try:
        inspector = Inspector(load_artifact(model_dir, threads=1))
    except Exception:  # missing file, bad checksum, parameters that do not match the code...
        logger.exception("Model not loaded: new inspections are disabled")
        return None
    logger.info("Model %s loaded (%s)", inspector.manifest["name"], inspector.fingerprint[:12])
    return inspector
