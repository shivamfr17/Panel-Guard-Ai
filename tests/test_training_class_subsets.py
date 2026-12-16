from __future__ import annotations

import pytest

from scripts.train_component_detector import validate_dataset_config
from desktop.services.component_detector import validate_model_class_map


def _config(names: list[str]) -> dict:
    return {"path": ".", "train": "images/train", "val": "images/val", "nc": len(names), "names": names}


def test_dataset_accepts_supported_class_subset(tmp_path):
    (tmp_path / "images" / "train").mkdir(parents=True)
    (tmp_path / "images" / "val").mkdir(parents=True)
    result = validate_dataset_config(
        _config(["mcb", "contactor", "damaged_wire"]),
        tmp_path / "dataset.yaml",
    )
    assert result["class_count"] == 3


def test_dataset_rejects_unknown_class(tmp_path):
    (tmp_path / "images" / "train").mkdir(parents=True)
    (tmp_path / "images" / "val").mkdir(parents=True)
    with pytest.raises(ValueError, match="not supported"):
        validate_dataset_config(
            _config(["mcb", "unknown_electrical_part"]),
            tmp_path / "dataset.yaml",
        )


def test_dataset_rejects_duplicate_class_names(tmp_path):
    (tmp_path / "images" / "train").mkdir(parents=True)
    (tmp_path / "images" / "val").mkdir(parents=True)
    with pytest.raises(ValueError, match="unique"):
        validate_dataset_config(
            _config(["mcb", "mcb"]),
            tmp_path / "dataset.yaml",
        )


def test_model_accepts_known_class_subset_in_checkpoint_order():
    validate_model_class_map({0: "contactor", 1: "mcb"})


def test_model_rejects_unknown_class():
    with pytest.raises(RuntimeError, match="unsupported"):
        validate_model_class_map({0: "invented_component"})
