"""Load an exported model (ONNX extractor + scoring arrays + manifest) - no PyTorch.

Shared by the offline scripts and the API, so both run exactly the same artifact.
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import onnxruntime as ort

from anomaly.inference import EmbedFn, Scorer
from anomaly.scoring import PadimScorer, PatchCoreScorer


class ArtifactError(RuntimeError):
    """The artifact is missing, incomplete or does not match its manifest."""


@dataclass(frozen=True)
class Artifact:
    manifest: dict
    embed: EmbedFn
    scorer: Scorer


def sha256(path: Path) -> str:
    with path.open("rb") as handle:
        return hashlib.file_digest(handle, "sha256").hexdigest()


def read_manifest(directory: Path) -> dict:
    """Read the manifest and check that the model files are the ones it describes."""
    try:
        manifest = json.loads((directory / "manifest.json").read_text(encoding="utf-8"))
        for name, recorded in manifest["files"].items():
            if sha256(directory / name) != recorded["sha256"]:
                raise ArtifactError(f"{name} does not match the checksum of its manifest")
    except FileNotFoundError as error:
        raise ArtifactError(f"missing model file: {Path(error.filename).name}") from error
    return manifest


def load_artifact(directory: Path, threads: int) -> Artifact:
    manifest = read_manifest(directory)
    options = ort.SessionOptions()
    options.intra_op_num_threads = threads
    options.inter_op_num_threads = 1
    session = ort.InferenceSession(
        str(directory / "embedder.onnx"), options, providers=["CPUExecutionProvider"]
    )
    input_name = session.get_inputs()[0].name

    def embed(batch: np.ndarray) -> np.ndarray:
        return session.run(None, {input_name: batch})[0]

    with np.load(directory / "model.npz") as arrays:
        if manifest["method"] == "patchcore":
            scorer = PatchCoreScorer(arrays["memory_bank"])
        else:
            scorer = PadimScorer(arrays["mean"], arrays["inv_covariance"])
    return Artifact(manifest, embed, scorer)
