from __future__ import annotations

from pathlib import Path

from desktop.services.open_vocabulary_detector import OpenVocabularyProposal


DEFECT_CLASSES = [
    "bent_wire",
    "cable_swap",
    "combined",
    "cut_inner_insulation",
    "cut_outer_insulation",
    "missing_cable",
    "missing_wire",
    "poke_insulation",
]


def defect_display_name(name: str) -> str:
    # The review panel filters suggestions by wire/cable terms.
    if name == "combined":
        return "Combined cable anomalies"
    return name.replace("_", " ").title()


DEFAULT_MODEL_PATH = Path("models") / "cable_defects.pt"


def configured_model_path() -> Path:
    import os
    import sys

    configured = os.environ.get("PANEL_GUARD_DEFECT_MODEL")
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


def detect_cable_defects(
    image_path: str | Path,
    model_path: str | Path | None = None,
    confidence_threshold: float = 0.35,
    image_size: int = 640,
    *, detail: bool = False,
) -> list[OpenVocabularyProposal]:
    image = Path(image_path)
    if not image.is_file():
        raise FileNotFoundError(f"Image not found: {image}")
    weights = Path(model_path) if model_path else configured_model_path()
    if not weights.is_file():
        raise FileNotFoundError(
            f"Cable-defect model not found: {weights}. "
            "Train and independently validate a defect checkpoint before use."
        )
    if not 0.0 < confidence_threshold < 1.0:
        raise ValueError("confidence_threshold must be between 0 and 1.")

    try:
        from ultralytics import YOLO
    except ImportError as exc:
        raise RuntimeError("Ultralytics and PyTorch are required for defect detection.") from exc

    model = YOLO(str(weights))
    names = getattr(model, "names", None)
    if isinstance(names, dict):
        names = [names[index] for index in range(len(names))]
    if list(names or []) != DEFECT_CLASSES:
        raise RuntimeError(
            "Defect checkpoint class map does not match the canonical MVTec cable "
            "8-class order."
        )

    import torch
    from desktop.services.image_store import load_oriented_rgb, detail_windows, inside_window
    from desktop.services.ai_device import run_with_device_fallback, select_execution_device

    execution = select_execution_device(
        "auto", torch_module=torch, minimum_free_memory_mb=768
    )
    source = load_oriented_rgb(image)
    def views():
        yield source, (0, 0, *source.size)
        if detail and max(source.size) > image_size:
            for window in detail_windows(source.size):
                with source.crop(window) as crop:
                    yield crop, window

            # A long central fault can touch every artificial corner-crop edge.
            # Recheck it in one uninterrupted view on high-resolution photos.
            if max(source.size) > 2 * image_size:
                dx, dy = (n // 5 for n in source.size)
                window = (dx, dy, source.width - dx, source.height - dy)
                with source.crop(window) as crop:
                    yield crop, window

    def infer():
        for view, window in views():
            predictions, _ = run_with_device_fallback(
                lambda device: model.predict(source=view, conf=confidence_threshold,
                    imgsz=image_size, verbose=False, device=device),
                execution, torch_module=torch,
            )
            for result in predictions:
                yield result, window

    rows: list[OpenVocabularyProposal] = []
    for result, window in infer():
        boxes = getattr(result, "boxes", None)
        if boxes is None:
            continue
        for box in boxes:
            class_id = int(box.cls[0].item())
            confidence = float(box.conf[0].item())
            x1, y1, x2, y2 = [float(value) for value in box.xyxy[0].tolist()]
            if not inside_window((x1, y1, x2, y2), window, source.size):
                continue
            x1, x2 = x1 + window[0], x2 + window[0]
            y1, y2 = y1 + window[1], y2 + window[1]
            class_name = DEFECT_CLASSES[class_id]
            rows.append(
                OpenVocabularyProposal(
                    predicted_phrase=class_name,
                    class_name=class_name,
                    display_name=defect_display_name(class_name),
                    confidence=confidence,
                    x1=x1,
                    y1=y1,
                    x2=x2,
                    y2=y2,
                    review_required=True,
                )
            )
    return rows
