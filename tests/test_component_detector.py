import pytest

from desktop.services.component_catalog import COMPONENT_CLASSES
from desktop.services.component_detector import validate_model_class_map


def test_yolo_class_map_must_match_the_canonical_taxonomy():
    validate_model_class_map({index: name for index, name in enumerate(COMPONENT_CLASSES)})


def test_yolo_class_map_rejects_reordered_classes():
    names = list(COMPONENT_CLASSES)
    names[0], names[1] = names[1], names[0]
    with pytest.raises(RuntimeError, match="class map does not match"):
        validate_model_class_map({index: name for index, name in enumerate(names)})


def test_yolo_class_map_rejects_non_contiguous_class_ids():
    with pytest.raises(RuntimeError, match="continuous zero-based"):
        validate_model_class_map({1: "mcb", 2: "mccb"})


def test_yolo_class_map_includes_wire_condition_categories():
    for name in ("cut_wire", "damaged_wire", "exposed_conductor", "burn_mark"):
        assert name in COMPONENT_CLASSES


def test_prediction_size_respects_model_scale_and_explicit_override():
    from types import SimpleNamespace
    from desktop.services.component_detector import prediction_size

    model = SimpleNamespace(overrides={"imgsz": 352})
    assert prediction_size(model) == 352
    assert prediction_size(model, 640) == 640
    assert prediction_size(None) == 960
    for value in (0, 4096, "352", [320, 352], None):
        model.overrides["imgsz"] = value
        assert prediction_size(model) == 960
    with pytest.raises(ValueError):
        prediction_size(model, 0)
