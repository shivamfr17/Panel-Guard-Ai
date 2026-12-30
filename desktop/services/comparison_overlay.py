from __future__ import annotations

import json
from pathlib import Path

from PIL import Image, ImageOps

from desktop.services.marked_image import EXPECTED, Markup, save_png

from desktop.services.reference_compare import normalize_label


GREEN = (35, 166, 98)
RED = (220, 72, 72)
ORANGE = (235, 153, 42)


def create_comparison_overlay(
    image_path: str | Path,
    ocr_json_path: str | Path,
    comparison_report: dict,
    output_path: str | Path,
    *,
    uncertain_below: float = 80.0,
) -> Path:
    """Draw green matched, red unmatched OCR, and orange uncertain OCR boxes."""
    source = Path(image_path)
    ocr_path = Path(ocr_json_path)
    destination = Path(output_path)
    if not source.is_file() or not ocr_path.is_file():
        raise ValueError("The source photo or saved OCR result is missing.")

    try:
        payload = json.loads(ocr_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise ValueError(f"Could not read saved OCR data: {exc}") from exc

    words = payload.get("words")
    if not isinstance(words, list):
        raise ValueError("Saved OCR data does not contain word boxes.")

    matched_labels = {
        normalize_label(row.get("expected_label", ""))
        for row in comparison_report.get("results", [])
        if isinstance(row, dict) and row.get("status") == "MATCHED"
    }
    check_positions = {
        normalize_label(row.get("expected_label", ""))
        for row in comparison_report.get("results", [])
        if isinstance(row, dict) and row.get("status") == "POSITION_REVIEW"
    }
    grouped: dict[tuple, list[dict]] = {}
    for word in words:
        if not isinstance(word, dict) or not str(word.get("text", "")).strip():
            continue
        key = (word.get("block", 0), word.get("paragraph", 0), word.get("line", 0))
        grouped.setdefault(key, []).append(word)

    with Image.open(source) as opened:
        image = ImageOps.exif_transpose(opened).convert("RGB")

    marks = Markup(image)
    # A matching label must not turn unrelated neighbouring words green.
    regions = []
    for group in grouped.values():
        whole = normalize_label(" ".join(str(w["text"]) for w in group))
        if whole in matched_labels or whole in check_positions:
            regions.append(group)
        else:
            regions.extend([word] for word in group)
    for line_words in regions:
        line_text = "".join(str(word.get("text", "")).strip() for word in line_words)
        confidence_values = []
        for word in line_words:
            try:
                confidence_values.append(float(word.get("confidence")))
            except (TypeError, ValueError):
                pass
        average = sum(confidence_values) / len(confidence_values) if confidence_values else None
        key = normalize_label(line_text)
        if key in check_positions:
            color, label = ORANGE, "CHECK POSITION"
        elif average is None or average < uncertain_below:
            color, label = ORANGE, "REVIEW"
        elif key in matched_labels:
            color, label = GREEN, "MATCHED"
        else:
            color, label = RED, "NOT IN LIST"

        boxes = []
        for word in line_words:
            box = word.get("box") or {}
            try:
                x, y = int(box["x"]), int(box["y"])
                width, height = int(box["width"]), int(box["height"])
            except (KeyError, TypeError, ValueError):
                continue
            if width > 0 and height > 0:
                boxes.append((x, y, x + width, y + height))
        if not boxes:
            continue
        left = min(box[0] for box in boxes)
        top = min(box[1] for box in boxes)
        right = max(box[2] for box in boxes)
        bottom = max(box[3] for box in boxes)
        marks.box((left, top, right, bottom), color, f"{label} {line_text}")

    for row in comparison_report.get("results", []):
        if not isinstance(row, dict) or row.get("status") not in ("NOT_FOUND_IN_OCR_REVIEW", "POSITION_REVIEW"):
            continue
        region = row.get("expected_region_pct")
        if region:
            coords = [v * limit / 100 for v, limit in zip(region, image.size * 2)]
            marks.box(coords, EXPECTED, f"Expected {row['expected_label']}?")
    return save_png(image, source, destination)
