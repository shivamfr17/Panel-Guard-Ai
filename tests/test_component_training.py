from pathlib import Path

import pytest

from desktop.services.component_catalog import COMPONENT_CLASSES
from scripts.train_component_detector import validate_dataset_config


def _make_split(root: Path, name: str) -> Path:
    folder = root / name
    folder.mkdir(parents=True)
    return folder


def test_dataset_config_accepts_exact_canonical_taxonomy(tmp_path):
    train = _make_split(tmp_path, "images/train")
    val = _make_split(tmp_path, "images/val")
    names = list(COMPONENT_CLASSES)
    config = {
        "path": ".",
        "train": str(train),
        "val": str(val),
        "nc": len(names),
        "names": names,
    }

    result = validate_dataset_config(config, tmp_path / "dataset.yaml")

    assert result["class_count"] == len(COMPONENT_CLASSES)
    assert Path(result["splits"]["train"][0]) == train.resolve()
    assert Path(result["splits"]["val"][0]) == val.resolve()


def test_dataset_config_rejects_wrong_class_order(tmp_path):
    train = _make_split(tmp_path, "train")
    val = _make_split(tmp_path, "val")
    names = list(COMPONENT_CLASSES)
    names[0], names[1] = names[1], names[0]
    config = {"train": str(train), "val": str(val), "names": names}

    with pytest.raises(ValueError, match="canonical order"):
        validate_dataset_config(config, tmp_path / "dataset.yaml")


def test_dataset_config_rejects_missing_validation_split(tmp_path):
    train = _make_split(tmp_path, "train")

    with pytest.raises(ValueError, match="val"):
        validate_dataset_config(
            {"train": str(train), "names": COMPONENT_CLASSES},
            tmp_path / "dataset.yaml",
        )


def test_dataset_config_rejects_missing_image_directories(tmp_path):
    with pytest.raises(FileNotFoundError, match="train path"):
        validate_dataset_config(
            {"train": "missing/train", "val": "missing/val", "names": COMPONENT_CLASSES},
            tmp_path / "dataset.yaml",
        )
