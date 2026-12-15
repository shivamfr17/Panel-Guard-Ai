from __future__ import annotations

import json
import os
import shutil
import sys
from datetime import datetime, timezone
from pathlib import Path

from PIL import Image, ImageDraw, ImageOps
import pytesseract
from pytesseract import Output


def _candidate_tesseract_paths() -> list[str]:
    """Find Tesseract from an explicit setting, PATH, or common install locations."""
    candidates: list[str] = []
    configured = os.environ.get("TESSERACT_CMD", "").strip().strip('"')
    if configured:
        resolved = shutil.which(configured) or configured
        candidates.append(resolved)

    path_candidate = shutil.which("tesseract")
    if path_candidate:
        candidates.append(path_candidate)

    if os.name == "nt":
        # When packaged with PyInstaller, optional OCR binaries can live beside
        # the frozen application inside the bundle's private runtime directory.
        # PyInstaller onedir places the executable beside its bundle folder;
        # _MEIPASS may point to an internal subdirectory depending on PyInstaller version.
        executable_root = Path(sys.executable).resolve().parent if getattr(sys, "frozen", False) else None
        bundle_root = Path(getattr(sys, "_MEIPASS")) if getattr(sys, "_MEIPASS", None) else None
        for root in (executable_root, bundle_root):
            if root:
                candidates.append(str(root / "tesseract" / "tesseract.exe"))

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


def run_tesseract_ocr(image_path: str | Path, output_dir: str | Path) -> dict:
    """Extract visible text and word boxes; never alter the supplied original image."""
    source = Path(image_path)
    if not source.is_file():
        raise ValueError("The selected image no longer exists.")

    engine = configure_tesseract()
    output = Path(output_dir)
    output.mkdir(parents=True, exist_ok=True)

    try:
        with Image.open(source) as opened:
            # Respect camera orientation metadata while keeping the source file untouched.
            original = ImageOps.exif_transpose(opened).convert("RGB")
            data = pytesseract.image_to_data(
                original, lang="eng", config="--oem 3 --psm 6", output_type=Output.DICT
            )
    except pytesseract.TesseractNotFoundError as exc:
        raise RuntimeError(
            "Tesseract was found earlier but could not be started. Check antivirus "
            "quarantine, installation permissions and TESSERACT_CMD."
        ) from exc
    except pytesseract.TesseractError as exc:
        raise RuntimeError(f"Tesseract could not process this image: {exc}") from exc
    except (OSError, ValueError) as exc:
        raise ValueError(f"Could not open or decode the selected image: {exc}") from exc

    words = []
    for index, raw_text in enumerate(data.get("text", [])):
        text = str(raw_text).strip()
        try:
            confidence = float(data["conf"][index])
            left, top = int(data["left"][index]), int(data["top"][index])
            width, height = int(data["width"][index]), int(data["height"][index])
            block = int(data.get("block_num", [0] * len(data["text"]))[index])
            paragraph = int(data.get("par_num", [0] * len(data["text"]))[index])
            line = int(data.get("line_num", [0] * len(data["text"]))[index])
        except (KeyError, ValueError, TypeError, IndexError):
            continue
        if not text or confidence < 0 or width <= 0 or height <= 0:
            continue
        words.append({
            "text": text,
            "confidence": round(confidence, 2),
            "box": {"x": left, "y": top, "width": width, "height": height},
            "block": block,
            "paragraph": paragraph,
            "line": line,
        })

    annotated = original.copy()
    draw = ImageDraw.Draw(annotated)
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
        "engine_version": engine["version"],
        "engine_path": engine["path"],
        "language": engine["language"],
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
    return {
        "text": extracted_text,
        "word_count": len(words),
        "words": words,
        "json_path": json_path,
        "annotated_path": annotated_path,
        "engine_path": engine["path"],
        "engine_version": engine["version"],
    }
