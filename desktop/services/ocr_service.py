from __future__ import annotations

import json
import shutil
from datetime import datetime, timezone
from pathlib import Path

from PIL import Image, ImageDraw
import pytesseract
from pytesseract import Output


def run_tesseract_ocr(image_path: str | Path, output_dir: str | Path) -> dict:
    """Extract visible text and word boxes; never alter the supplied original image."""
    source = Path(image_path)
    if not source.is_file():
        raise ValueError("The selected image no longer exists.")
    executable = shutil.which("tesseract")
    if not executable:
        raise RuntimeError(
            "Tesseract OCR is not installed or is not on PATH. Install the Windows "
            "Tesseract application, then restart Panel Guard AI."
        )
    pytesseract.pytesseract.tesseract_cmd = executable
    output = Path(output_dir)
    output.mkdir(parents=True, exist_ok=True)

    try:
        with Image.open(source) as opened:
            original = opened.convert("RGB")
            data = pytesseract.image_to_data(
                original, lang="eng", config="--oem 3 --psm 6", output_type=Output.DICT
            )
    except pytesseract.TesseractNotFoundError as exc:
        raise RuntimeError("Tesseract executable was not found. Check its Windows installation and PATH.") from exc
    except pytesseract.TesseractError as exc:
        raise RuntimeError(f"Tesseract could not process this image: {exc}") from exc
    except OSError as exc:
        raise ValueError(f"Could not open the selected image: {exc}") from exc

    words = []
    for index, raw_text in enumerate(data.get("text", [])):
        text = str(raw_text).strip()
        try:
            confidence = float(data["conf"][index])
            left, top = int(data["left"][index]), int(data["top"][index])
            width, height = int(data["width"][index]), int(data["height"][index])
        except (KeyError, ValueError, TypeError, IndexError):
            continue
        if not text or confidence < 0 or width <= 0 or height <= 0:
            continue
        words.append({
            "text": text,
            "confidence": round(confidence, 2),
            "box": {"x": left, "y": top, "width": width, "height": height},
            "block": int(data["block_num"][index]),
            "paragraph": int(data["par_num"][index]),
            "line": int(data["line_num"][index]),
        })

    annotated = original.copy()
    draw = ImageDraw.Draw(annotated)
    for word in words:
        box = word["box"]
        draw.rectangle(
            (box["x"], box["y"], box["x"] + box["width"], box["y"] + box["height"]),
            outline=(20, 105, 75), width=max(2, original.width // 700)
        )
    annotated_path = output / f"{source.stem}_ocr_annotated.png"
    json_path = output / f"{source.stem}_ocr.json"
    annotated.save(annotated_path, format="PNG")

    lines = []
    previous_key = None
    for word in words:
        key = (word["block"], word["paragraph"], word["line"])
        if key != previous_key:
            lines.append([])
            previous_key = key
        lines[-1].append(word["text"])
    extracted_text = "\n".join(" ".join(parts) for parts in lines)
    payload = {
        "schema_version": 1,
        "engine": "Tesseract",
        "language": "eng",
        "source_image": source.name,
        "created_at_utc": datetime.now(timezone.utc).isoformat(),
        "word_count": len(words),
        "words": words,
        "text": extracted_text,
        "limitations": [
            "OCR may misread characters, especially small, blurred or angled labels.",
            "OCR confidence is not the probability that a reading is correct.",
            "Text extraction does not verify wire connectivity, continuity or electrical safety.",
        ],
    }
    json_path.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")
    return {"text": extracted_text, "word_count": len(words), "json_path": json_path, "annotated_path": annotated_path}
