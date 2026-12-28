import json

import pytest

from select_model import require_selected, select


def report(name, auroc, aupro, size_mb):
    return {
        "candidate": name,
        "model_size_mb": size_mb,
        "metrics": {"image_auroc": auroc, "aupro_0.3": aupro},
    }


def test_best_auroc_wins_when_clearly_ahead():
    chosen, _ = select([report("a", 0.95, 0.99, 10), report("b", 0.99, 0.80, 1000)])
    assert chosen["candidate"] == "b"


def test_equivalent_auroc_falls_back_to_aupro_then_size():
    reports = [
        report("big", 1.0, 0.950, 20000),
        report("small", 0.997, 0.948, 2000),
        report("weak_localisation", 0.999, 0.90, 100),
    ]
    chosen, reason = select(reports)
    assert chosen["candidate"] == "small"
    assert "smallest model kept" in reason


def test_size_is_the_whole_deployed_model_not_the_bank_row_count():
    # A short bank of wide vectors on a heavy backbone is not the smaller model.
    reports = [
        report("light_backbone_long_bank", 0.996, 0.931, 41.2),
        report("heavy_backbone_short_bank", 0.998, 0.933, 105.0),
    ]
    chosen, _ = select(reports)
    assert chosen["candidate"] == "light_backbone_long_bank"


def test_select_needs_reports():
    with pytest.raises(ValueError):
        select([])


def test_only_the_selected_candidate_may_reach_the_test_stage(tmp_path):
    with pytest.raises(SystemExit, match="run select_model.py"):
        require_selected(tmp_path, "a")
    (tmp_path / "selection.json").write_text(json.dumps({"selected": "a"}))
    require_selected(tmp_path, "a")
    with pytest.raises(SystemExit, match="only the selected candidate"):
        require_selected(tmp_path, "b")
