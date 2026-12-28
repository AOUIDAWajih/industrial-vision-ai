"""ONNX export of the embedders (skipped without PyTorch / ONNX tooling). Random weights,
so no download; the comparison is relative to the output magnitude."""

import json

import numpy as np
import pytest

torch = pytest.importorskip("torch")
pytest.importorskip("onnxscript")
ort = pytest.importorskip("onnxruntime")

from anomaly.artifact import ArtifactError, load_artifact, sha256  # noqa: E402 - after importorskip
from anomaly.data import IMAGE_SIZE  # noqa: E402
from anomaly.inference import predict  # noqa: E402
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


def test_exported_artifact_is_loaded_without_pytorch_and_scores_images(tmp_path):
    model = PatchCoreEmbedder("resnet18", pretrained=False)
    export_embedder(model, tmp_path / "embedder.onnx", opset=18)
    image = np.random.default_rng(0).normal(size=(3, IMAGE_SIZE, IMAGE_SIZE)).astype(np.float32)
    embedding = embed(model, image[None]).numpy()[0]
    patches = embedding.reshape(embedding.shape[0], -1).T
    np.savez(tmp_path / "model.npz", memory_bank=patches[:-1])  # all patches but the last
    files = {n: {"sha256": sha256(tmp_path / n)} for n in ("embedder.onnx", "model.npz")}
    (tmp_path / "manifest.json").write_text(json.dumps({"method": "patchcore", "files": files}))

    artifact = load_artifact(tmp_path, threads=1)
    scores = predict(artifact.embed, artifact.scorer, image).anomaly_map

    assert scores.shape == (IMAGE_SIZE, IMAGE_SIZE)
    assert np.unravel_index(scores.argmax(), scores.shape) >= (IMAGE_SIZE - 16, IMAGE_SIZE - 16)

    (tmp_path / "model.npz").unlink()
    with pytest.raises(ArtifactError, match=r"missing model file: model\.npz"):
        load_artifact(tmp_path, threads=1)
