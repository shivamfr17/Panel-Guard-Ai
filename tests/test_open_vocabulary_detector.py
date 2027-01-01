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
    assert _match_class("cut or severed wire") == "cut_wire"
    assert _match_class("damaged wire insulation") == "damaged_wire"
    assert _match_class("exposed conductor") == "exposed_conductor"
    assert _match_class("burnt wire insulation") == "burn_mark"
    assert _match_class("this is an unknown electrical part") == "unknown_component"


def test_model_paths_are_local():
    config, weights = configured_paths()
    assert config.as_posix() == "models/GroundingDINO_SwinT_OGC.py"
    assert weights.as_posix() == "models/groundingdino_swint_ogc.pth"


def test_groundingdino_loader_receives_verified_execution_device():
    from types import SimpleNamespace
    from desktop.services.open_vocabulary_detector import load_groundingdino_model

    fake_torch = SimpleNamespace(
        cuda=SimpleNamespace(
            is_available=lambda: True,
            current_device=lambda: 0,
            get_device_name=lambda index: "Test GPU",
        ),
        empty=lambda shape, device: object(),
    )
    received = {}

    def fake_loader(config, weights, device):
        received.update(config=config, weights=weights, device=device)
        return "loaded-model"

    model, execution = load_groundingdino_model(
        "config.py", "weights.pth", fake_loader, torch_module=fake_torch
    )

    assert model == "loaded-model"
    assert received == {
        "config": "config.py",
        "weights": "weights.pth",
        "device": "cuda:0",
    }
    assert execution.accelerated is True


def test_catalog_labels_round_trip_through_the_detector():
    from desktop.services.component_catalog import DISPLAY_NAMES

    assert {name: _match_class(label) for name, label in DISPLAY_NAMES.items()} == {
        name: name for name in COMPONENT_CLASSES
    }


def test_specific_detector_labels_keep_their_meaning():
    assert _match_class("PLC I/O module on rail") == "plc_io_module"
    assert _match_class("protective earth terminal block") == "pe_terminal_block"
    assert _match_class("green PE terminal block") == "pe_terminal_block"
    assert _match_class("blue neutral terminal block") == "neutral_terminal_block"
    assert _match_class("heat damaged wire") == "burn_mark"
    assert _match_class("wire / conductor") == "wire"
    assert _match_class("wire marker") == "wire_marker"
    assert _match_class("MCB or RCBO") == "unknown_component"
    assert _match_class("electrical contact") == "unknown_component"
