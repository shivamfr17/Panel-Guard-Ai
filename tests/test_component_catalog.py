from desktop.services.component_catalog import (
    CLASS_ID,
    COMPONENT_CLASSES,
    DISPLAY_NAMES,
    REVIEW_SENSITIVE_CLASSES,
)
from desktop.services.component_detector import configured_model_path


def test_component_catalog_has_unique_stable_ids():
    assert len(COMPONENT_CLASSES) >= 40
    assert len(CLASS_ID) == len(COMPONENT_CLASSES)
    assert len(set(COMPONENT_CLASSES)) == len(COMPONENT_CLASSES)


def test_every_class_has_a_display_name():
    assert set(COMPONENT_CLASSES) == set(DISPLAY_NAMES)


def test_review_sensitive_classes_are_in_catalog():
    assert REVIEW_SENSITIVE_CLASSES.issubset(set(COMPONENT_CLASSES))


def test_default_model_path_is_local():
    model_path = configured_model_path()
    assert model_path.name == "panel_components.pt"
    assert model_path.as_posix().endswith("models/panel_components.pt")
