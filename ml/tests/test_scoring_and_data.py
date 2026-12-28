import numpy as np
import pytest
from PIL import Image

from anomaly.data import IMAGE_SIZE, Sample, preprocess
from anomaly.inference import predict
from anomaly.maps import to_anomaly_map
from anomaly.scoring import PadimScorer, PatchCoreScorer


def test_patchcore_scores_are_exact_nearest_neighbour_distances():
    rng = np.random.default_rng(0)
    bank = rng.normal(size=(50, 6)).astype(np.float32)
    embedding = rng.normal(size=(6, 3, 4)).astype(np.float32)

    scores = PatchCoreScorer(bank, chunk_size=7).patch_scores(embedding)

    queries = embedding.reshape(6, -1).T
    expected = np.linalg.norm(queries[:, None, :] - bank[None, :, :], axis=2).min(axis=1)
    np.testing.assert_allclose(scores.ravel(), expected, rtol=1e-4, atol=1e-4)


def test_patchcore_rejects_mismatched_dimensions():
    scorer = PatchCoreScorer(np.zeros((3, 4), dtype=np.float32))
    with pytest.raises(ValueError):
        scorer.patch_scores(np.zeros((5, 2, 2), dtype=np.float32))


def test_padim_score_is_zero_at_the_mean_and_grows_away_from_it():
    mean = np.zeros((4, 2), dtype=np.float32)
    inverse = np.repeat(np.eye(2, dtype=np.float32)[None], 4, axis=0)
    scorer = PadimScorer(mean, inverse)
    embedding = np.zeros((2, 2, 2), dtype=np.float32)
    embedding[:, 1, 1] = [3.0, 4.0]

    scores = scorer.patch_scores(embedding)

    assert scores[0, 0] == pytest.approx(0.0)
    assert scores[1, 1] == pytest.approx(5.0)


def test_preprocess_resizes_the_full_image_without_cropping():
    image = Image.new("RGB", (700, 500), color=(255, 0, 0))

    array = preprocess(image)

    assert array.shape == (3, IMAGE_SIZE, IMAGE_SIZE)
    assert array.dtype == np.float32
    # A uniformly red image stays uniform: nothing was cropped or padded.
    assert np.allclose(array[0], array[0, 0, 0])


def test_sample_properties():
    sample = Sample("test/scratch/007.png")

    assert sample.category == "scratch"
    assert sample.is_anomalous
    assert sample.mask_path == "ground_truth/scratch/007_mask.png"
    assert not Sample("test/good/001.png").is_anomalous


def test_anomaly_map_has_input_resolution_and_keeps_the_hot_spot():
    patch_scores = np.zeros((8, 8), dtype=np.float32)
    patch_scores[2, 5] = 10.0

    anomaly_map = to_anomaly_map(patch_scores, size=64)

    assert anomaly_map.shape == (64, 64)
    y, x = np.unravel_index(anomaly_map.argmax(), anomaly_map.shape)
    assert (y // 8, x // 8) == (2, 5)


def test_predict_uses_the_highest_patch_score_as_image_score():
    bank = np.zeros((1, 3), dtype=np.float32)

    def embed(batch):
        out = np.zeros((1, 3, 4, 4), dtype=np.float32)
        out[0, :, 1, 2] = [0.0, 3.0, 4.0]
        return out

    prediction = predict(embed, PatchCoreScorer(bank), np.zeros((3, 32, 32), dtype=np.float32))

    assert prediction.score == pytest.approx(5.0)
    assert prediction.anomaly_map.shape == (32, 32)
