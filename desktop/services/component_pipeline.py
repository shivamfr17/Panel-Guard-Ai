from __future__ import annotations

from pathlib import Path
from typing import Any

from desktop.services.component_detector import configured_model_path, detect_components
from desktop.services.open_vocabulary_detector import (
    configured_paths,
    detect_open_vocabulary_components,
    save_proposal_overlay,
)


def scan_components(
    image_path: str | Path,
    output_dir: str | Path,
) -> tuple[list[Any], Path, str]:
    """Run the cabinet-trained YOLO detector first, then optional Grounding DINO.

    Grounding DINO is only a fallback when the trained YOLO runtime/checkpoint
    is unavailable or cannot run. Every result remains a proposal for human review.
    """
    image = Path(image_path)
    if not image.is_file():
        raise FileNotFoundError(f"Image not found: {image}")

    errors: list[str] = []
    yolo_weights = configured_model_path()
    try:
        if not yolo_weights.is_file():
            raise FileNotFoundError(
                f"Trained Panel Guard YOLO weights are missing: {yolo_weights}"
            )
        detections = detect_components(image, yolo_weights)
        overlay = save_proposal_overlay(
            image, detections, output_dir, filename_suffix="component_review"
        )
        return detections, overlay, "YOLO"
    except (FileNotFoundError, RuntimeError, ValueError, OSError, ImportError) as exc:
        errors.append(f"YOLO: {exc}")

    config_path, weights_path = configured_paths()
    try:
        proposals = detect_open_vocabulary_components(image, config_path, weights_path)
        overlay = save_proposal_overlay(
            image, proposals, output_dir, filename_suffix="component_review"
        )
        return proposals, overlay, "Grounding DINO"
    except (FileNotFoundError, RuntimeError, ValueError, OSError, ImportError) as exc:
        errors.append(f"Grounding DINO: {exc}")

    raise RuntimeError(
        "No local component detector is ready. The application and OCR can still be used.\n\n"
        + "\n\n".join(errors)
        + "\n\nFor the primary detector, provide a trained checkpoint at "
        "models/panel_components.pt or set PANEL_GUARD_YOLO_MODEL. The checkpoint "
        "must use the canonical class order in desktop/services/component_catalog.py. "
        "Grounding DINO requires its optional package, config and checkpoint; see "
        "docs/THIRD_AI_LAYER.md."
    )
