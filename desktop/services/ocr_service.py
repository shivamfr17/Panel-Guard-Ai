from __future__ import annotations

import json
import os
import re
import shutil
import sys
import tempfile
from datetime import datetime, timezone
from pathlib import Path

from PIL import Image, ImageDraw, ImageOps

from desktop.services.image_store import detail_windows, inside_window, load_oriented_rgb


def _candidate_tesseract_paths() -> list[str]:
    """Find Tesseract from an explicit setting, PATH, or common install locations."""
    if getattr(sys, "frozen", False):
        return [str(Path(sys.executable).resolve().parent / "tesseract" / "tesseract.exe")]
    candidates: list[str] = []
    configured = os.environ.get("TESSERACT_CMD", "").strip().strip('"')
    if configured:
        resolved = shutil.which(configured) or configured
        candidates.append(resolved)

    path_candidate = shutil.which("tesseract")
    if path_candidate:
        candidates.append(path_candidate)

    if os.name == "nt":
        program_files = os.environ.get("ProgramFiles", r"C:\Program Files")
        program_files_x86 = os.environ.get("ProgramFiles(x86)", r"C:\Program Files (x86)")
        local_app_data = os.environ.get("LOCALAPPDATA", "")
        candidates.extend([
            str(Path(program_files) / "Tesseract-OCR" / "tesseract.exe"),
            str(Path(program_files_x86) / "Tesseract-OCR" / "tesseract.exe"),
            str(Path(local_app_data) / "Programs" / "Tesseract-OCR" / "tesseract.exe"),
            r"C:\ProgramData\chocolatey\bin\tesseract.exe",
            r"C:\tools\Tesseract-OCR\tesseract.exe",
        ])
    else:
        candidates.extend([
            "/usr/bin/tesseract",
            "/usr/local/bin/tesseract",
            "/opt/homebrew/bin/tesseract",
            "/opt/local/bin/tesseract",
            "/snap/bin/tesseract",
        ])

    unique: list[str] = []
    seen: set[str] = set()
    for candidate in candidates:
        key = os.path.normcase(os.path.abspath(os.path.expandvars(candidate)))
        if key not in seen:
            seen.add(key)
            unique.append(os.path.expandvars(candidate))
    return unique


def configure_tesseract() -> dict[str, str]:
    """Locate and verify the OCR engine and English language data at runtime.

    TESSERACT_CMD can point to a custom executable. The app does not rely only
    on the PATH inherited when it was launched.
    """
    # Import the OCR stack during its worker check, after the UI can paint.
    try:
        import pytesseract
    except ImportError as exc:
        raise RuntimeError(f"Could not load the OCR library: {exc}") from exc

    failures: list[str] = []
    for candidate in _candidate_tesseract_paths():
        executable = Path(candidate).expanduser()
        if not executable.is_file():
            continue
        if os.name != "nt" and not os.access(executable, os.X_OK):
            continue

        pytesseract.pytesseract.tesseract_cmd = str(executable)
        # A relocated Tesseract bundle must use its own adjacent language data,
        # rather than the absolute installation prefix from the build machine.
        if os.name == "nt" and executable.parent.name.lower() == "tesseract":
            bundled_tessdata = executable.parent / "tessdata"
            if (bundled_tessdata / "eng.traineddata").is_file():
                os.environ["TESSDATA_PREFIX"] = str(bundled_tessdata)
        try:
            version = str(pytesseract.get_tesseract_version()).strip()
            languages = [str(item).lower() for item in pytesseract.get_languages(config="")]
        except Exception as exc:
            failures.append(f"{executable}: {type(exc).__name__}: {exc}")
            continue

        if "eng" not in languages:
            failures.append(
                f"{executable}: English language data (eng.traineddata) is missing."
            )
            continue
        return {
            "path": str(executable),
            "version": version,
            "language": "eng",
        }

    detail = ""
    if failures:
        detail = "\n\nTesseract checks:\n- " + "\n- ".join(failures[:4])
    raise RuntimeError(
        "Tesseract OCR could not be located or initialized. The desktop app can "
        "still open, but OCR needs the Tesseract application and its English "
        "language data. Install Tesseract, restart the app, or set the "
        "TESSERACT_CMD environment variable to the full path of tesseract.exe."
        + detail
    )


def plausible_label(text: str, confidence: float) -> bool:
    """Conservative panel-label rules. Never substitute lookalike characters."""
    if not 0 <= confidence <= 100 or len(text) > 40:
        return False
    if not re.fullmatch(r"[+-]?[A-Za-z0-9]+(?:[./:_+-][A-Za-z0-9]+)*%?", text):
        return False
    if text in {"L", "N", "R", "S", "T", "U", "V", "W", "A", "B", "C", "Y"}:
        return confidence >= 94
    if text.isalpha():
        if len(set(text.lower())) == 1:
            return False
        return confidence >= 85 and (len(text) >= 3 or text.isupper())
    if text.isdigit():
        return confidence >= 90
    return confidence >= 70 and any(c.isdigit() for c in text)


def _strong_extra_label(item: dict) -> bool:
    text = item["text"]
    return item["confidence"] >= 85 and (
        (any(c.isalpha() for c in text) and any(c.isdigit() for c in text))
        or (text.isupper() and len(text) >= 2 and item["confidence"] >= 90)
    )


def _scan_label_words(original: Image.Image) -> list[dict]:
    words = _read_view(original)
    if max(original.size) < 1400:
        return words
    # Preserve accepted full-photo readings and their line groups. A crop
    # can add a missed label but must not duplicate or overwrite a reading.
    next_block = max((w["block"] for w in words), default=0) + 1
    for window in detail_windows(original.size):
        x, y, right, bottom = window
        with original.crop(window) as crop:
            extra = _read_view(crop)
        groups = {}
        for item in sorted(extra, key=lambda w: -w["confidence"]):
            box = item["box"]
            a, b = box["x"], box["y"]
            c, d = a + box["width"], b + box["height"]
            if not inside_window((a,b,c,d), window, original.size):
                continue
            # A second pass must not multiply isolated numbers or symbols.
            if not _strong_extra_label(item):
                continue
            box["x"] += x
            box["y"] += y
            if any(_same_region(box, prior["box"]) for prior in words):
                continue
            old = item["block"]
            if old not in groups:
                groups[old] = next_block
                next_block += 1
            item["block"] = groups[old]
            words.append(item)
    return sorted(words, key=lambda w: (w["block"], w["paragraph"], w["line"], w["box"]["x"]))


def _same_region(a, b):
    area = 1
    for axis, length in (("x", "width"), ("y", "height")):
        area *= max(0, min(a[axis]+a[length], b[axis]+b[length]) - max(a[axis], b[axis]))
    return area >= 0.5 * min(a["width"]*a["height"], b["width"]*b["height"])


def _read_view(original: Image.Image) -> list[dict]:
    # Panel text is scattered among wires, screws and vents. Sparse mode does
    # not force them into lines of a paragraph. Bound memory on large photos.
    gray = original.convert("L")
    scale = min(2.0, 2600 / max(gray.size))
    size = tuple(max(1, round(n * scale)) for n in gray.size)
    prepared = ImageOps.autocontrast(gray.resize(size, Image.Resampling.LANCZOS))
    del gray
    import pytesseract

    data = pytesseract.image_to_data(
        prepared, lang="eng", config="--oem 3 --psm 11", output_type=pytesseract.Output.DICT, timeout=60
    )
    words = []
    for index, raw in enumerate(data.get("text", [])):
        text = str(raw).strip()
        try:
            confidence = float(data["conf"][index])
            if not plausible_label(text, confidence):
                continue
            left, top, width, height = (int(data[k][index]) for k in ("left", "top", "width", "height"))
            if min(width, height) <= 0:
                continue
            # Persist coordinates in the EXIF-corrected original, never in the scaled copy.
            x1 = max(0, round(left * original.width / prepared.width))
            y1 = max(0, round(top * original.height / prepared.height))
            x2 = min(original.width, round((left + width) * original.width / prepared.width))
            y2 = min(original.height, round((top + height) * original.height / prepared.height))
            if x2 <= x1 or y2 <= y1:
                continue
            block, paragraph, line = (int(data[k][index]) if k in data else 0
                                      for k in ("block_num", "par_num", "line_num"))
        except (KeyError, ValueError, TypeError, IndexError, OverflowError):
            continue
        words.append({
            "text": text, "confidence": round(confidence, 2),
            "box": {"x": x1, "y": y1, "width": x2 - x1, "height": y2 - y1},
            "block": block, "paragraph": paragraph, "line": line,
        })
    return words


def _add_sideways_labels(original: Image.Image, words: list[dict]) -> None:
    """Read both orientations, preserving upright readings and photo coordinates."""
    candidates = []
    # Rotate grayscale only. Process one orientation at a time on large photos.
    with original.convert("L") as gray:
        for angle, operation in ((90, Image.Transpose.ROTATE_90),
                                 (270, Image.Transpose.ROTATE_270)):
            with gray.transpose(operation) as rotated:
                readings = _read_view(rotated)
            for item in readings:
                if not _strong_extra_label(item):
                    continue
                box = item["box"]
                x, y = box["x"], box["y"]
                w, h = box["width"], box["height"]
                if w <= h:
                    continue
                if angle == 90:
                    left, top = original.width - y - h, x
                else:
                    left, top = y, original.height - x - w
                candidates.append(dict(item, rotation_ccw=angle,
                    box=dict(x=left, y=top, width=h, height=w)))

    block = max((word["block"] for word in words), default=0)
    for item in sorted(candidates, key=lambda row: -row["confidence"]):
        if any(_same_region(item["box"], word["box"]) for word in words):
            continue
        # Each tag is independent. Never join unrelated vertical tags into a line.
        block += 1
        item["block"] = block
        words.append(item)


def run_tesseract_ocr(image_path: str | Path, output_dir: str | Path, *,
                      sideways: bool = False) -> dict:
    """Extract visible text and word boxes; never alter the supplied original image."""
    source = Path(image_path)
    if not source.is_file():
        raise ValueError("The selected image no longer exists.")

    engine = configure_tesseract()
    import pytesseract
    output = Path(output_dir)
    output.mkdir(parents=True, exist_ok=True)

    try:
        original = load_oriented_rgb(source)
        words = _scan_label_words(original)
        if sideways:
            _add_sideways_labels(original, words)
    except pytesseract.TesseractNotFoundError as exc:
        raise RuntimeError(
            "Tesseract was found earlier but could not be started. Check antivirus "
            "quarantine, installation permissions and TESSERACT_CMD."
        ) from exc
    except pytesseract.TesseractError as exc:
        raise RuntimeError(f"Tesseract could not process this image: {exc}") from exc
    except (OSError, ValueError) as exc:
        raise ValueError(f"Could not open or decode the selected image: {exc}") from exc

    # Recognition is finished. Only the in-memory pixels receive marks.
    draw = ImageDraw.Draw(original)
    for word in words:
        box = word["box"]
        draw.rectangle(
            (box["x"], box["y"], box["x"] + box["width"], box["y"] + box["height"]),
            outline=(20, 105, 75), width=max(2, original.width // 700)
        )

    # Imported images get unique names, but retain a collision-safe output suffix
    # for images that share a filename or are re-imported into a different workspace.
    output_stem = source.stem
    annotated_path = output / f"{output_stem}_ocr_annotated.png"
    json_path = output / f"{output_stem}_ocr.json"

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
        "scan_mode": "panel-labels-v1",
        "sideways_scan": sideways,
        "engine": "Tesseract",
        "engine_version": engine["version"],
        "engine_path": engine["path"],
        "language": engine["language"],
        "source_image": source.name,
        "image_size": [original.width, original.height],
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
    # Generate both files before replacing a successful scan. Keep the old
    # annotation recoverable until the JSON (the source of truth) is committed.
    with tempfile.TemporaryDirectory(dir=output) as temp:
        staging = Path(temp)
        preview = staging / "preview.png"
        result = staging / "scan.json"
        backup = staging / "previous.png"
        original.save(preview, format="PNG")
        result.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")
        if annotated_path.exists():
            shutil.copyfile(annotated_path, backup)
        preview.replace(annotated_path)
        try:
            result.replace(json_path)
        except OSError:
            if backup.exists():
                backup.replace(annotated_path)
            else:
                annotated_path.unlink(missing_ok=True)
            raise
    return {
        "text": extracted_text,
        "word_count": len(words),
        "words": words,
        "json_path": json_path,
        "annotated_path": annotated_path,
        "engine_path": engine["path"],
        "engine_version": engine["version"],
    }
