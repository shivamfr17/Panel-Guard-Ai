from desktop.services.component_catalog import COMPONENT_CLASSES
from desktop.services.open_vocabulary_detector import (
    _match_class,
    build_component_prompt,
    configured_paths,
)


def test_prompt_covers_the_component_catalog():
    prompt = build_component_prompt().lower()
    assert "miniature circuit breaker" in prompt
    assert "terminal block" in prompt
    assert "programmable logic controller" in prompt
    assert "unknown_component" not in prompt
    assert len(COMPONENT_CLASSES) >= 40


def test_known_phrases_map_to_canonical_classes():
    assert _match_class("miniature circuit breaker") == "mcb"
    assert _match_class("terminal block") == "terminal_block"
    assert _match_class("variable frequency drive") == "variable_frequency_drive"
    assert _match_class("unrecognized electrical part") == "unknown_component"
    assert _match_class("CT") == "current_transformer"
    assert _match_class("current transformer") == "current_transformer"
    assert _match_class("this is an unknown electrical part") == "unknown_component"


def test_model_paths_are_local():
    config, weights = configured_paths()
    assert config.as_posix() == "models/GroundingDINO_SwinT_OGC.py"
    assert weights.as_posix() == "models/groundingdino_swint_ogc.pth"
