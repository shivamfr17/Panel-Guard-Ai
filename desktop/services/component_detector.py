from __future__ import annotations

import os
import sys
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

from desktop.services.ai_device import run_with_device_fallback, select_execution_device
from desktop.services.component_catalog import (
    COMPONENT_CLASSES, DISPLAY_NAMES, REVIEW_SENSITIVE_CLASSES,
)

DEFAULT_MODEL_PATH = Path("models") / "panel_components.pt"


@dataclass
class ComponentDetection:
    class_name: str
    display_name: str
    confidence: float
    x1: float
    y1: float
    x2: float
    y2: float
    review_required: bool
    mirrored: bool = False

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def configured_model_path() -> Path:
    """Read a local model path. No model is downloaded automatically."""
    configured = os.environ.get("PANEL_GUARD_YOLO_MODEL")
    if configured:
        return Path(configured).expanduser()
    roots = [Path(__file__).resolve().parents[2]]
    if getattr(sys, "frozen", False):
        roots = [
            Path(sys.executable).resolve().parent,
            Path(getattr(sys, "_MEIPASS", roots[0])),
            *roots,
        ]
    for root in roots:
        candidate = root / DEFAULT_MODEL_PATH
        if candidate.is_file():
            return candidate
    return roots[0] / DEFAULT_MODEL_PATH


def validate_model_class_map(names: Any) -> None:
    """Reject weights whose class-ID order does not match the canonical taxonomy."""
    if isinstance(names, dict):
        try:
            ordered = [names[index] for index in range(len(names))]
        except (KeyError, TypeError):
            raise RuntimeError("YOLO model class IDs are not a continuous zero-based sequence.")
    elif isinstance(names, (list, tuple)):
        ordered = list(names)
    else:
        raise RuntimeError("YOLO model does not expose a readable class-name map.")

    normalised = [
        str(value).strip().lower().replace("-", "_").replace(" ", "_")
        for value in ordered
    ]
    if normalised != COMPONENT_CLASSES:
        raise RuntimeError(
            "The YOLO checkpoint class map does not match Panel Guard AI's "
            f"canonical {len(COMPONENT_CLASSES)}-class taxonomy. "
            "Use weights trained with desktop/services/component_catalog.py; "
            "unverified class ordering is not allowed."
        )


def prediction_size(model, override: int | None = None) -> int:
    """Keep the training scale for small CPU models. Preserve legacy fallback."""
    if override is not None:
        if type(override) is not int or not 320 <= override <= 2048:
            raise ValueError("image_size must be between 320 and 2048.")
        return override
    settings = getattr(model, "overrides", None)
    size = settings.get("imgsz") if isinstance(settings, dict) else None
    return size if type(size) is int and 320 <= size <= 2048 else 960


def detect_components(
    image_path: str | Path,
    model_path: str | Path | None = None,
    confidence_threshold: float = 0.35,
    image_size: int | None = None,
    *, mirror: bool = False,
) -> list[ComponentDetection]:
    """Run a locally supplied Ultralytics YOLO model on one cabinet image.

    Weights must be trained for this project's component taxonomy. This adapter
    never downloads weights and does not infer connectivity, ratings or safety.
    """
    image = Path(image_path)
    if not image.is_file():
        raise FileNotFoundError(f"Image not found: {image}")

    weights = Path(model_path) if model_path else configured_model_path()
    if not weights.is_file():
        raise FileNotFoundError(
            f"Trained component model not found: {weights}. "
            "A labelled cabinet-photo dataset and trained weights are required."
        )

    try:
        from ultralytics import YOLO
        import torch
    except ImportError as exc:
        raise RuntimeError(
            "Ultralytics and its PyTorch dependency are not installed. "
            "Install the approved local YOLO runtime first."
        ) from exc

    if not 0.0 < confidence_threshold < 1.0:
        raise ValueError("confidence_threshold must be between 0 and 1.")

    execution = select_execution_device(
        "auto", torch_module=torch, minimum_free_memory_mb=768
    )
    model = YOLO(str(weights))
    validate_model_class_map(getattr(model, "names", None))
    image_size = prediction_size(model, image_size)
    # Use the same oriented pixel coordinates as the preview and saved overlay.
    from desktop.services.image_store import load_oriented_rgb
    source = load_oriented_rgb(image)
    def predict(view):
        predictions, _ = run_with_device_fallback(
            lambda device: model.predict(
                source=view, conf=confidence_threshold, imgsz=image_size,
                verbose=False, device=device,
            ),
            execution,
            torch_module=torch,
        )
        return predictions

    detections = _decode(predict(source))
    if mirror:
        from PIL import ImageOps
        with ImageOps.mirror(source) as flipped:
            for row in _decode(predict(flipped)):
                row.x1, row.x2 = source.width - row.x2, source.width - row.x1
                row.mirrored = True
                detections.append(row)
    return detections


def _decode(predictions):
    detections: list[ComponentDetection] = []
    for result in predictions:
        boxes = getattr(result, "boxes", None)
        if boxes is None:
            continue
        names = getattr(result, "names", {})
        for box in boxes:
            class_id = int(box.cls[0].item())
            raw_name = names.get(class_id, str(class_id))
            class_name = str(raw_name).strip().lower().replace(" ", "_").replace("-", "_")
            confidence = float(box.conf[0].item())
            coords = box.xyxy[0].tolist()
            if len(coords) != 4:
                continue
            detections.append(
                ComponentDetection(
                    class_name=class_name,
                    display_name=DISPLAY_NAMES.get(
                        class_name, class_name.replace("_", " ").title()
                    ),
                    confidence=confidence,
                    x1=float(coords[0]), y1=float(coords[1]),
                    x2=float(coords[2]), y2=float(coords[3]),
                    review_required=(
                        class_name in REVIEW_SENSITIVE_CLASSES or confidence < 0.60
                    ),
                )
            )
    return detections
