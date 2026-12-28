"""ONNX export of the embedders (skipped without PyTorch / ONNX tooling). Random weights,
so no download; the comparison is relative to the output magnitude."""

import numpy as np
import pytest

torch = pytest.importorskip("torch")
pytest.importorskip("onnxscript")
ort = pytest.importorskip("onnxruntime")

from anomaly.data import IMAGE_SIZE  # noqa: E402 - after importorskip on purpose
from anomaly.models import PadimEmbedder, PatchCoreEmbedder, embed  # noqa: E402
from export_onnx import export_embedder  # noqa: E402


@pytest.mark.parametrize(
    "embedder",
    [
        lambda: PatchCoreEmbedder("resnet18", pretrained=False),
        lambda: PadimEmbedder("resnet18", channels=20, seed=0, pretrained=False),
    ],
    ids=["patchcore", "padim"],
)
def test_exported_embedder_matches_pytorch_for_any_batch_size(tmp_path, embedder):
    model = embedder()
    path = tmp_path / "embedder.onnx"
    export_embedder(model, path, opset=18)
    session = ort.InferenceSession(str(path), providers=["CPUExecutionProvider"])

    for batch_size in (1, 3):
        batch = (
            np.random.default_rng(batch_size)
            .normal(size=(batch_size, 3, IMAGE_SIZE, IMAGE_SIZE))
            .astype(np.float32)
        )
        expected = embed(model, batch).numpy()
        actual = session.run(None, {"images": batch})[0]

        assert actual.shape == expected.shape
        scale = np.abs(expected).max()
        assert np.abs(actual - expected).max() <= 1e-4 * scale
