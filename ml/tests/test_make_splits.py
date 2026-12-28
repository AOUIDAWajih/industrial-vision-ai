import pytest

from make_splits import build_split


def fake_files() -> dict[str, list[str]]:
    return {
        "train/good": [f"train/good/{i:03d}.png" for i in range(30)],
        "test/good": [f"test/good/{i:03d}.png" for i in range(6)],
        "test/scratch": [f"test/scratch/{i:03d}.png" for i in range(7)],
        "test/bent": [f"test/bent/{i:03d}.png" for i in range(5)],
    }


def test_splits_are_disjoint_and_cover_every_image():
    files = fake_files()
    split = build_split(files, normal_holdout=4, seed=42)

    all_assigned = [path for paths in split.values() for path in paths]
    assert len(all_assigned) == len(set(all_assigned))
    assert set(all_assigned) == {p for paths in files.values() for p in paths}


def test_train_images_never_reach_validation_or_test():
    split = build_split(fake_files(), normal_holdout=4, seed=42)

    assert all(p.startswith("train/") for p in split["fit"] + split["normal_holdout"])
    assert all(p.startswith("test/") for p in split["validation"] + split["test"])
    assert len(split["normal_holdout"]) == 4


def test_test_set_is_stratified_by_category():
    split = build_split(fake_files(), normal_holdout=4, seed=42)

    def count(name: str, category: str) -> int:
        return sum(1 for p in split[name] if p.split("/")[1] == category)

    assert (count("validation", "good"), count("test", "good")) == (3, 3)
    assert (count("validation", "scratch"), count("test", "scratch")) == (3, 4)
    assert (count("validation", "bent"), count("test", "bent")) == (2, 3)


def test_split_is_deterministic_for_a_given_seed():
    assert build_split(fake_files(), 4, seed=7) == build_split(fake_files(), 4, seed=7)
    assert build_split(fake_files(), 4, seed=7) != build_split(fake_files(), 4, seed=8)


def test_holdout_must_leave_images_to_fit():
    with pytest.raises(ValueError):
        build_split(fake_files(), normal_holdout=30, seed=42)
