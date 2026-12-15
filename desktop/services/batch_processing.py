from __future__ import annotations

from pathlib import Path
from typing import Callable, Iterable

from desktop.services.ocr_service import run_tesseract_ocr


def run_batch_ocr(
    image_paths: Iterable[str | Path],
    output_dir: str | Path,
    *,
    ocr_runner: Callable[[str | Path, str | Path], dict] | None = None,
) -> dict:
    """Run OCR for every supplied image, continuing after individual failures.

    Each successful result is written by the existing OCR service. Originals are
    never modified. Errors are returned per image so one damaged photo cannot
    stop the rest of an inspection batch.
    """
    runner = ocr_runner or run_tesseract_ocr
    destination = Path(output_dir)
    paths = [Path(item) for item in image_paths]
    if not paths:
        raise ValueError("Add at least one photograph before running batch OCR.")

    results: list[dict] = []
    errors: list[dict[str, str]] = []
    for image_path in paths:
        try:
            result = runner(image_path, destination)
            results.append({
                "image_path": str(image_path),
                "result": result,
            })
        except Exception as exc:
            errors.append({
                "image_path": str(image_path),
                "error": f"{type(exc).__name__}: {exc}",
            })

    return {
        "total": len(paths),
        "success_count": len(results),
        "failure_count": len(errors),
        "results": results,
        "errors": errors,
    }
