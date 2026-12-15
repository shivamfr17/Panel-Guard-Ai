from __future__ import annotations

import os
import re
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

from desktop.services.ai_device import run_with_device_fallback, select_execution_device
from desktop.services.component_catalog import COMPONENT_CLASSES, DISPLAY_NAMES


DEFAULT_CONFIG = Path("models") / "GroundingDINO_SwinT_OGC.py"
DEFAULT_WEIGHTS = Path("models") / "groundingdino_swint_ogc.pth"


@dataclass
class OpenVocabularyProposal:
    predicted_phrase: str
    class_name: str
    display_name: str
    confidence: float
    x1: float
    y1: float
    x2: float
    y2: float
    review_required: bool = True

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def configured_paths() -> tuple[Path, Path]:
    config = Path(os.environ.get("PANEL_GUARD_GDINO_CONFIG", DEFAULT_CONFIG)).expanduser()
    weights = Path(os.environ.get("PANEL_GUARD_GDINO_WEIGHTS", DEFAULT_WEIGHTS)).expanduser()
    return config, weights


def build_component_prompt() -> str:
    """Build a text prompt from the project's canonical electrical component list."""
    names = [DISPLAY_NAMES[name] for name in COMPONENT_CLASSES if name != "unknown_component"]
    return " . ".join(names) + " ."


def _match_class(phrase: str) -> str:
    # Normalize punctuation and separators, then match whole token sequences.
    # Substring matching is unsafe for short aliases such as "ct" and "spd":
    # they can otherwise match inside unrelated words (for example "unrecognized").
    value = re.sub(r"[^a-z0-9]+", " ", phrase.lower()).strip()
    padded_value = f" {value} "
    aliases = {
        "mcb": ("miniature circuit breaker", "mcb"),
        "mccb": ("moulded case circuit breaker", "molded case circuit breaker", "mccb"),
        "rcbo": ("rcbo", "residual current breaker with overcurrent"),
        "rcd": ("residual current device", "rccb", "rcd"),
        "contactor": ("contactor",),
        "thermal_overload_relay": ("thermal overload relay", "overload relay"),
        "plc": ("programmable logic controller", "plc"),
        "plc_io_module": ("plc i/o module", "plc io module", "i/o module"),
        "terminal_block": ("terminal block",),
        "pe_terminal_block": ("protective earth terminal", "pe terminal"),
        "neutral_terminal_block": ("neutral terminal",),
        "variable_frequency_drive": ("variable frequency drive", "vfd", "frequency inverter"),
        "switch_mode_power_supply": ("switch mode power supply", "power supply"),
        "din_rail": ("din rail",),
        "cable_duct": ("cable duct", "wiring duct", "cable trunking"),
        "push_button": ("push button",),
        "emergency_stop": ("emergency stop", "e-stop"),
        "pilot_indicator_lamp": ("indicator lamp", "pilot lamp", "pilot light"),
        "panel_meter": ("panel meter", "digital panel meter"),
        "current_transformer": ("current transformer", "ct"),
        "fuse_holder": ("fuse holder",),
        "isolator": ("isolator", "disconnector"),
        "surge_protection_device": ("surge protection", "spd"),
        "motor_protection_breaker": ("motor protection circuit breaker",),
        "control_relay": ("control relay",),
        "interface_relay": ("interface relay",),
        "timer_relay": ("timer relay",),
        "safety_relay": ("safety relay",),
        "soft_starter": ("soft starter",),
        "hmi": ("human machine interface", "hmi"),
        "control_transformer": ("control transformer",),
        "distribution_block": ("distribution block",),
        "busbar": ("busbar", "bus bar"),
        "wire": ("electrical wire", "electrical conductor"),
        "cut_wire": ("cut wire", "severed wire", "broken wire", "disconnected cut wire"),
        "damaged_wire": ("damaged wire", "wire with damaged insulation", "frayed wire", "cracked wire insulation"),
        "exposed_conductor": ("exposed conductor", "bare copper conductor", "exposed wire core"),
        "burn_mark": ("burn mark", "burnt wire insulation", "heat damaged wire", "scorched insulation"),
        "wire_marker": ("wire marker", "cable marker", "ferrule"),
        "cable_gland": ("cable gland",),
        "cable_connector": ("cable connector",),
        "earth_bar": ("earth bar", "ground bar"),
        "selector_switch": ("selector switch",),
        "cabinet_fan": ("cabinet fan", "panel fan"),
        "cabinet_thermostat": ("thermostat",),
        "cabinet_heater": ("cabinet heater", "panel heater"),
        "door_interlock": ("door interlock",),
        "changeover_switch": ("changeover switch",),
    }
    for class_name, candidates in aliases.items():
        if any(
            f" {re.sub(r'[^a-z0-9]+', ' ', candidate.lower()).strip()} " in padded_value
            for candidate in candidates
        ):
            return class_name
    return "unknown_component"


def load_groundingdino_model(config_path, weights_path, loader, torch_module=None):
    """Load Grounding DINO on a verified device; keep this helper easy to test."""
    execution = select_execution_device(
        "auto", torch_module=torch_module, minimum_free_memory_mb=1536
    )
    model = loader(str(config_path), str(weights_path), device=execution.device)
    return model, execution


def detect_open_vocabulary_components(
    image_path: str | Path,
    config_path: str | Path | None = None,
    weights_path: str | Path | None = None,
    box_threshold: float = 0.30,
    text_threshold: float = 0.25,
) -> list[OpenVocabularyProposal]:
    """Propose cabinet components with local Grounding DINO open-vocabulary detection.

    This is an independent proposal model, not a trained electrical-panel classifier.
    All results require review. No weights are downloaded automatically.
    """
    image_file = Path(image_path)
    if not image_file.is_file():
        raise FileNotFoundError(f"Image not found: {image_file}")
    default_config, default_weights = configured_paths()
    config = Path(config_path) if config_path else default_config
    weights = Path(weights_path) if weights_path else default_weights
    if not config.is_file():
        raise FileNotFoundError(f"Grounding DINO config not found: {config}")
    if not weights.is_file():
        raise FileNotFoundError(f"Grounding DINO weights not found: {weights}")
    if not 0.0 < box_threshold < 1.0 or not 0.0 < text_threshold < 1.0:
        raise ValueError("Detection thresholds must be between 0 and 1.")

    try:
        import cv2
        from groundingdino.util.inference import load_image, load_model, predict
    except ImportError as exc:
        raise RuntimeError(
            "Grounding DINO dependencies are not installed. See docs/THIRD_AI_LAYER.md."
        ) from exc

    image_source = cv2.imread(str(image_file))
    if image_source is None:
        raise ValueError(f"Could not decode image: {image_file}")
    height, width = image_source.shape[:2]
    import torch

    execution = select_execution_device(
        "auto", torch_module=torch, minimum_free_memory_mb=1536
    )
    _, transformed_image = load_image(str(image_file))

    def infer_on(device: str):
        model = load_model(str(config), str(weights), device=device)
        return predict(
            model=model,
            image=transformed_image,
            caption=build_component_prompt(),
            box_threshold=box_threshold,
            text_threshold=text_threshold,
        )

    (boxes, logits, phrases), _actual_execution = run_with_device_fallback(
        infer_on, execution, torch_module=torch
    )

    proposals: list[OpenVocabularyProposal] = []
    for box, score, phrase in zip(boxes, logits, phrases):
        cx, cy, box_width, box_height = [float(value) for value in box.tolist()]
        x1 = max(0.0, (cx - box_width / 2) * width)
        y1 = max(0.0, (cy - box_height / 2) * height)
        x2 = min(float(width), (cx + box_width / 2) * width)
        y2 = min(float(height), (cy + box_height / 2) * height)
        predicted_phrase = str(phrase).strip()
        class_name = _match_class(predicted_phrase)
        proposals.append(
            OpenVocabularyProposal(
                predicted_phrase=predicted_phrase,
                class_name=class_name,
                display_name=DISPLAY_NAMES.get(class_name, predicted_phrase or "Unknown component"),
                confidence=float(score.item() if hasattr(score, "item") else score),
                x1=x1, y1=y1, x2=x2, y2=y2,
                review_required=True,
            )
        )
    return proposals


def save_proposal_overlay(
    image_path: str | Path,
    proposals: list[Any],
    output_dir: str | Path,
    *,
    filename_suffix: str = "groundingdino_review",
) -> Path:
    """Save a review overlay separately; never modify the original photograph."""
    try:
        import cv2
    except ImportError as exc:
        raise RuntimeError("OpenCV is required to save the component proposal overlay.") from exc

    source = cv2.imread(str(image_path))
    if source is None:
        raise ValueError(f"Could not decode image: {image_path}")
    for item in proposals:
        start = (int(item.x1), int(item.y1))
        end = (int(item.x2), int(item.y2))
        cv2.rectangle(source, start, end, (35, 110, 210), 2)
        label = f"{item.display_name} {item.confidence:.2f}"
        y = max(20, start[1] - 8)
        cv2.putText(
            source, label, (start[0], y),
            cv2.FONT_HERSHEY_SIMPLEX, 0.48, (35, 110, 210), 1, cv2.LINE_AA,
        )
    destination = Path(output_dir)
    destination.mkdir(parents=True, exist_ok=True)
    safe_suffix = re.sub(r"[^a-z0-9_]+", "_", str(filename_suffix).lower()).strip("_")
    if not safe_suffix:
        raise ValueError("Overlay filename suffix must contain letters, numbers or underscores.")
    output_path = destination / f"{Path(image_path).stem}_{safe_suffix}.png"
    if not cv2.imwrite(str(output_path), source):
        raise OSError(f"Could not save annotated image: {output_path}")
    return output_path
