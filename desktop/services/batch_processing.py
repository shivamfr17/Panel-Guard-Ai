from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Callable, Iterable

from desktop.services.ocr_service import run_tesseract_ocr
from desktop.services.comparison_overlay import create_comparison_overlay
from desktop.services.vision_review import vision_review_file_path


def _file_sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def run_batch_ocr(
    image_paths: Iterable[str | Path],
    output_dir: str | Path,
    *,
    ocr_runner: Callable[[str | Path, str | Path], dict] | None = None,
) -> dict:
    """Run OCR for every supplied image, continuing after individual failures."""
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
            results.append({"image_path": str(image_path), "result": result})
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


def run_batch_inspection(
    image_paths: Iterable[str | Path],
    output_dir: str | Path,
    *,
    reference_path: str | Path | None = None,
    ocr_runner: Callable[[str | Path, str | Path], dict] | None = None,
    comparison_runner: Callable[[str | Path, str | Path], dict] | None = None,
    qc_runner: Callable[[str | Path, str | Path | None], dict] | None = None,
    progress_callback: Callable[[str, int, int, str], None] | None = None,
) -> dict:
    """Run OCR, optional reference comparison, and QC for every photo.

    A failure at one image or stage is isolated: successful OCR is retained,
    comparison failures do not prevent QC, and later photographs still run.
    The original photographs are read-only inputs. A compact manifest is saved
    beside the per-photo result files for audit and report workflows.
    """
    from desktop.services.qc_review import (
        build_qc_review,
        qc_review_file_path,
        save_qc_review,
    )
    from desktop.services.reference_compare import (
        compare_ocr_to_reference,
        save_comparison_report,
    )

    paths = [Path(item) for item in image_paths]
    if not paths:
        raise ValueError("Add at least one photograph before running a full inspection.")

    destination = Path(output_dir)
    destination.mkdir(parents=True, exist_ok=True)
    ocr = ocr_runner or run_tesseract_ocr
    compare = comparison_runner or compare_ocr_to_reference
    review_qc = qc_runner or build_qc_review
    reference = Path(reference_path) if reference_path else None
    if reference is not None and not reference.is_file():
        raise ValueError("The selected reference file no longer exists. Choose it again.")
    reference_digest = _file_sha256(reference) if reference is not None else None

    results: list[dict] = []
    errors: list[dict[str, str]] = []
    ocr_count = comparison_count = qc_count = 0

    for index, image_path in enumerate(paths, start=1):
        item = {
            "image_path": str(image_path),
            "image_name": image_path.name,
            "ocr": None,
            "comparison": None,
            "comparison_overlay": None,
            "qc": None,
            "stage_errors": [],
        }
        stem = image_path.stem
        ocr_json_path = destination / f"{stem}_ocr.json"
        ocr_annotated_path = destination / f"{stem}_ocr_annotated.png"
        comparison_path = destination / f"{stem}_ocr_reference_comparison.json"
        overlay_path = destination / f"{stem}_comparison_overlay.png"
        qc_path = qc_review_file_path(image_path, destination)
        vision_path = vision_review_file_path(image_path, destination)
        derived = (comparison_path, overlay_path, qc_path, vision_path)
        previous_scan = ocr_json_path.is_file()
        if progress_callback:
            progress_callback("OCR", index, len(paths), image_path.name)
        try:
            ocr_result = ocr(image_path, destination)
            ocr_json = Path(ocr_result["json_path"])
            if not ocr_json.is_file():
                raise ValueError("OCR completed without creating its JSON result file.")
            item["ocr"] = ocr_result
            ocr_count += 1
        except Exception as exc:
            item["previous_scan_kept"] = previous_scan
            if not previous_scan:
                # Orphaned overlays cannot be attributed to a usable scan.
                for path in (*derived, ocr_annotated_path):
                    path.unlink(missing_ok=True)
            suffix = " Previous scan retained." if previous_scan else ""
            error = {"stage": "OCR", "error": f"{type(exc).__name__}: {exc}{suffix}"}
            item["stage_errors"].append(error)
            errors.append({"image_path": str(image_path), **error})
            results.append(item)
            continue

        for stale_path in derived:
            stale_path.unlink(missing_ok=True)
        if reference is not None:
            try:
                if progress_callback:
                    progress_callback("Reference", index, len(paths), image_path.name)
                report = compare(ocr_json, reference)
                saved_comparison = save_comparison_report(report, destination)
                item["comparison"] = {
                    "report": report,
                    "path": str(saved_comparison),
                }
                if image_path.is_file():
                    try:
                        overlay_path = create_comparison_overlay(
                            image_path, ocr_json, report,
                            destination / f"{stem}_comparison_overlay.png",
                        )
                        item["comparison_overlay"] = str(overlay_path)
                    except (OSError, RuntimeError, ValueError) as exc:
                        error = {"stage": "OVERLAY", "error": f"{type(exc).__name__}: {exc}"}
                        item["stage_errors"].append(error)
                        errors.append({"image_path": str(image_path), **error})
                comparison_count += 1
            except Exception as exc:
                comparison_path.unlink(missing_ok=True)
                error = {"stage": "REFERENCE", "error": f"{type(exc).__name__}: {exc}"}
                item["stage_errors"].append(error)
                errors.append({"image_path": str(image_path), **error})

        usable_comparison = (
            Path(item["comparison"]["path"])
            if item["comparison"] is not None else None
        )
        try:
            if progress_callback:
                progress_callback("QC", index, len(paths), image_path.name)
            review = review_qc(ocr_json, usable_comparison)
            saved_qc = save_qc_review(review, qc_path)
            item["qc"] = {"review": review, "path": str(saved_qc)}
            qc_count += 1
        except Exception as exc:
            error = {"stage": "QC", "error": f"{type(exc).__name__}: {exc}"}
            item["stage_errors"].append(error)
            errors.append({"image_path": str(image_path), **error})
        results.append(item)

    summary = {
        "total": len(paths),
        "ocr_success_count": ocr_count,
        "ocr_failure_count": len(paths) - ocr_count,
        "comparison_success_count": comparison_count,
        "comparison_attempted_count": ocr_count if reference is not None else 0,
        "comparison_skipped_count": ocr_count if reference is None else 0,
        "qc_success_count": qc_count,
        "photo_with_stage_errors_count": sum(bool(row["stage_errors"]) for row in results),
        "reference_name": reference.name if reference else None,
        "reference_sha256": reference_digest,
    }
    manifest = {
        "schema_version": 1,
        "summary": summary,
        "photos": [
            {
                "image_name": row["image_name"],
                "ocr_completed": row["ocr"] is not None,
                "previous_scan_kept": row.get("previous_scan_kept", False),
                "reference_completed": row["comparison"] is not None,
                "qc_completed": row["qc"] is not None,
                "stage_errors": row["stage_errors"],
            }
            for row in results
        ],
        "limitations": [
            "Batch completion does not certify electrical safety or prove that a component is present or absent.",
            "Reference comparison uses exact normalized label matches; review every non-match on the original photograph.",
            "QC results are prompts for qualified human review, not confirmed defects.",
        ],
    }
    manifest_path = destination / "batch_inspection_summary.json"
    temporary_path = manifest_path.with_suffix(".json.tmp")
    temporary_path.write_text(
        json.dumps(manifest, indent=2, ensure_ascii=False), encoding="utf-8"
    )
    temporary_path.replace(manifest_path)

    return {
        "summary": summary,
        "results": results,
        "errors": errors,
        "manifest": manifest,
        "manifest_path": str(manifest_path),
    }
