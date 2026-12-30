from __future__ import annotations

import json
import re
from datetime import datetime, timezone
from html import escape
from pathlib import Path
from typing import Any

from PIL import Image
from PySide6.QtCore import QMarginsF, QSizeF
from PySide6.QtGui import QFont, QPageLayout, QPageSize, QPdfWriter, QTextDocument

from desktop.services.sqlite_store import (
    list_inspections,
    list_inspection_photos,
    list_qc_finding_reviews,
    list_vision_observation_reviews,
)
from desktop.services.qc_review import apply_qc_review_decisions
from desktop.services.vision_review import apply_vision_review_decisions
from desktop.services.reference_document import load_reference_document


REPORT_LIMITATIONS = [
    "This report is a record of visible observations and software output, not electrical safety certification.",
    "OCR can misread small, blurred, angled or low-contrast labels. OCR confidence is not the probability that a reading is correct.",
    "A label not found by OCR is a review prompt. It does not prove a wire or component is missing.",
    "Component proposals are unconfirmed model suggestions and require human verification.",
    "Deterministic QC findings are review prompts, not confirmed defects. No prompts do not prove electrical safety.",
    "Photographs and software results cannot establish electrical continuity, terminal torque, live/dead state or safe wiring.",
]


def safe_report_stem(title: str) -> str:
    cleaned = re.sub(r"[^A-Za-z0-9._-]+", "_", str(title).strip()).strip("._")
    return (cleaned or "inspection")[:80]


def _read_json(path: Path, warnings: list[str], result_name: str) -> dict[str, Any] | None:
    if not path.is_file():
        return None
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        warnings.append(f"{result_name} for {path.stem} could not be read: {exc}")
        return None
    if not isinstance(payload, dict):
        warnings.append(f"{result_name} for {path.stem} has an unexpected format.")
        return None
    return payload


def _public_ocr_payload(payload: dict[str, Any] | None) -> dict[str, Any] | None:
    if payload is None:
        return None
    allowed = (
        "schema_version", "engine", "engine_version", "language",
        "source_image", "image_size", "created_at_utc", "word_count", "text", "words", "limitations",
    )
    return {key: payload[key] for key in allowed if key in payload}


def save_component_suggestions(
    image_path: str | Path,
    proposals: list[Any],
    output_dir: str | Path,
    overlay_path: str | Path | None = None,
    *,
    detector_name: str = "Unknown",
) -> Path:
    """Persist unconfirmed component proposals so reports can include them after restart."""
    source = Path(image_path)
    serialized = []
    for proposal in proposals:
        if isinstance(proposal, dict):
            serialized.append(dict(proposal))
        elif callable(getattr(proposal, "to_dict", None)):
            serialized.append(proposal.to_dict())
        else:
            serialized.append({
                key: getattr(proposal, key)
                for key in (
                    "predicted_phrase", "class_name", "display_name", "confidence",
                    "x1", "y1", "x2", "y2", "review_required",
                )
                if hasattr(proposal, key)
            })

    destination = Path(output_dir)
    destination.mkdir(parents=True, exist_ok=True)
    output_path = destination / f"{source.stem}_component_suggestions.json"
    payload = {
        "schema_version": 1,
        "source_image": source.name,
        "created_at_utc": datetime.now(timezone.utc).isoformat(),
        "proposal_count": len(serialized),
        "detector": str(detector_name).strip() or "Unknown",
        "proposals": serialized,
        "overlay_image": Path(overlay_path).name if overlay_path else None,
        "review_required": True,
        "limitations": [
            "These are candidate regions, not confirmed component detections.",
            "Model scores are not probabilities of correctness.",
            "Verify every suggestion against the original photograph.",
        ],
    }
    temporary = output_path.with_suffix(output_path.suffix + ".tmp")
    temporary.write_text(
        json.dumps(payload, indent=2, ensure_ascii=False, allow_nan=False),
        encoding="utf-8",
    )
    temporary.replace(output_path)
    return output_path


def build_inspection_report(inspection_id: str) -> dict[str, Any]:
    """Collect a stable report snapshot from the local workspace and its saved results."""
    inspections = list_inspections(limit=500)
    inspection = next(
        (row for row in inspections if str(row.get("id")) == str(inspection_id)),
        None,
    )
    if inspection is None:
        raise ValueError("The selected inspection no longer exists.")

    photo_rows = list_inspection_photos(inspection_id)
    warnings: list[str] = []
    photos: list[dict[str, Any]] = []
    total_words = 0
    total_expected = 0
    total_matched = 0
    total_review = 0
    total_suggestions = 0
    ocr_completed = 0
    reference_completed = 0
    component_scans_completed = 0
    vision_reviews_completed = 0
    qc_photos_reviewed = 0
    total_qc_findings = 0
    total_qc_reviewed = 0
    total_qc_open = 0
    qc_findings_by_code: dict[str, int] = {}
    total_vision_observations = 0
    total_vision_confirmed = 0
    total_vision_dismissed = 0
    total_vision_open = 0

    folder = Path(str(inspection["folder_path"]))
    results_dir = folder / "results"
    reference_document_data = None
    try:
        saved_reference = load_reference_document(folder)
        if saved_reference is not None:
            _reference_path, reference_document_data = saved_reference
    except (OSError, ValueError) as exc:
        warnings.append(f"Saved reference document could not be verified: {exc}")
    batch_manifest = _read_json(
        results_dir / "batch_inspection_summary.json", warnings, "Batch inspection summary"
    )
    batch_photo_status: dict[str, dict[str, Any]] = {}
    if batch_manifest:
        for batch_photo in batch_manifest.get("photos", []):
            if not isinstance(batch_photo, dict):
                continue
            if batch_photo.get("previous_scan_kept"):
                warnings.append(
                    f"{batch_photo.get('image_name')}: the last batch scan failed. "
                    "An earlier scan was retained. Verify the scan before using these findings."
                )
            stage_errors = batch_photo.get("stage_errors") or []
            batch_photo_status[str(batch_photo.get("image_name") or "")] = {
                "ocr_completed": bool(batch_photo.get("ocr_completed")),
                "reference_completed": bool(batch_photo.get("reference_completed")),
                "qc_completed": bool(batch_photo.get("qc_completed")),
                "issue_stages": sorted({
                    str(error.get("stage"))
                    for error in stage_errors if isinstance(error, dict) and error.get("stage")
                }),
            }

    for row in photo_rows:
        original_path = Path(str(row["original_path"]))
        stem = original_path.stem
        ocr_payload = _read_json(results_dir / f"{stem}_ocr.json", warnings, "OCR result")
        reference_payload = _read_json(
            results_dir / f"{stem}_ocr_reference_comparison.json", warnings, "Reference comparison"
        )
        component_payload = _read_json(
            results_dir / f"{stem}_component_suggestions.json", warnings, "Component suggestions"
        )
        qc_payload = _read_json(
            results_dir / f"{stem}_qc_review.json", warnings, "QC review"
        )
        vision_payload = _read_json(
            results_dir / f"{stem}_vision_review.json", warnings, "Qwen3-VL visual review"
        )

        dimensions = None
        file_size = None
        if original_path.is_file():
            try:
                file_size = original_path.stat().st_size
                with Image.open(original_path) as image:
                    dimensions = {"width": int(image.width), "height": int(image.height)}
            except (OSError, ValueError):
                warnings.append(f"Image metadata could not be read for {original_path.name}.")
        else:
            warnings.append(f"Original photograph is missing: {original_path.name}")

        ocr_data = _public_ocr_payload(ocr_payload)
        if ocr_data is not None:
            ocr_completed += 1
            total_words += int(ocr_data.get("word_count", 0) or 0)

        reference_data = reference_payload
        if reference_data is not None:
            reference_completed += 1
            summary = reference_data.get("summary") or {}
            total_expected += int(summary.get("expected_count", 0) or 0)
            total_matched += int(summary.get("matched_count", 0) or 0)
            total_review += int(summary.get("review_count", 0) or 0)

        component_data = component_payload
        if component_data is not None:
            component_scans_completed += 1
            total_suggestions += int(
                component_data.get("proposal_count", len(component_data.get("proposals") or [])) or 0
            )

        if vision_payload is not None:
            vision_reviews_completed += 1
            vision_decisions = list_vision_observation_reviews(
                inspection_id, original_path.name
            )
            vision_payload = apply_vision_review_decisions(vision_payload, vision_decisions)
            vision_summary = vision_payload.get("human_review_summary") or {}
            total_vision_observations += int(vision_summary.get("total", 0) or 0)
            total_vision_confirmed += int(vision_summary.get("confirmed", 0) or 0)
            total_vision_dismissed += int(vision_summary.get("dismissed", 0) or 0)
            total_vision_open += int(vision_summary.get("open", 0) or 0)

        qc_data = qc_payload
        if qc_data is not None:
            decisions = list_qc_finding_reviews(inspection_id, original_path.name)
            qc_data = apply_qc_review_decisions(qc_data, decisions)
            qc_photos_reviewed += 1
            qc_summary = qc_data.get("summary") or {}
            total_qc_findings += int(qc_summary.get("finding_count", 0) or 0)
            total_qc_reviewed += int(qc_summary.get("reviewed_count", 0) or 0)
            total_qc_open += int(qc_summary.get("open_count", 0) or 0)
            for code, count in (qc_summary.get("by_code") or {}).items():
                key = str(code)
                qc_findings_by_code[key] = qc_findings_by_code.get(key, 0) + int(count or 0)

        overlay_name = (
            component_data.get("overlay_image") if component_data else None
        ) or f"{stem}_groundingdino_review.png"
        overlay_path = results_dir / Path(str(overlay_name)).name if overlay_name else None
        annotated_path = results_dir / f"{stem}_ocr_annotated.png"
        comparison_overlay_path = results_dir / f"{stem}_comparison_overlay.png"

        photos.append({
            "filename": original_path.name,
            "imported_at": row.get("imported_at"),
            "dimensions": dimensions,
            "file_size_bytes": file_size,
            "ocr": ocr_data,
            "reference_check": reference_data,
            "component_suggestions": component_data,
            "qc_review": qc_data,
            "vision_review": vision_payload,
            "batch_processing": batch_photo_status.get(original_path.name),
            "ocr_annotated_image": annotated_path.name if annotated_path.is_file() else None,
            "component_overlay_image": overlay_path.name if overlay_path and overlay_path.is_file() else None,
            "comparison_overlay_image": comparison_overlay_path.name if comparison_overlay_path.is_file() else None,
            "_source_path": str(original_path),
            "_ocr_annotated_path": str(annotated_path) if annotated_path.is_file() else None,
            "_component_overlay_path": str(overlay_path) if overlay_path and overlay_path.is_file() else None,
            "_comparison_overlay_path": str(comparison_overlay_path) if comparison_overlay_path.is_file() else None,
        })

    return {
        "schema_version": 1,
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "application": "Panel Guard AI",
        "inspection": {
            "title": str(inspection.get("title") or "Untitled inspection"),
            "status": str(inspection.get("status") or "UNKNOWN"),
            "created_at": inspection.get("created_at"),
            "updated_at": inspection.get("updated_at"),
        },
        "summary": {
            "photograph_count": len(photos),
            "ocr_completed_count": ocr_completed,
            "total_words_read": total_words,
            "reference_checks_completed": reference_completed,
            "expected_labels": total_expected,
            "labels_found_in_ocr": total_matched,
            "labels_to_review": total_review,
            "component_scans_completed": component_scans_completed,
            "component_suggestions": total_suggestions,
            "vision_reviews_completed": vision_reviews_completed,
            "vision_observations": total_vision_observations,
            "vision_observations_confirmed": total_vision_confirmed,
            "vision_observations_dismissed": total_vision_dismissed,
            "vision_observations_open": total_vision_open,
            "vision_review_completion_percent": (
                round((total_vision_confirmed + total_vision_dismissed) * 100 / total_vision_observations)
                if total_vision_observations else 100
            ),
            "qc_photos_reviewed": qc_photos_reviewed,
            "qc_review_findings": total_qc_findings,
            "qc_reviewed_findings": total_qc_reviewed,
            "qc_open_findings": total_qc_open,
            "qc_review_completion_percent": (
                round(total_qc_reviewed * 100 / total_qc_findings)
                if total_qc_findings else 100
            ),
            "qc_findings_by_code": dict(sorted(qc_findings_by_code.items())),
        },
        "reference_document": reference_document_data,
        "batch_processing": (
            {
                "summary": {
                    key: batch_manifest.get("summary", {}).get(key)
                    for key in (
                        "total", "ocr_success_count", "ocr_failure_count",
                        "comparison_success_count", "comparison_attempted_count", "comparison_skipped_count",
                        "qc_success_count", "photo_with_stage_errors_count",
                        "reference_name", "reference_sha256",
                    )
                    if key in (batch_manifest.get("summary") or {})
                },
                "photos": batch_photo_status,
            }
            if batch_manifest else None
        ),
        "photos": photos,
        "warnings": warnings,
        "limitations": REPORT_LIMITATIONS,
    }


def _without_private_fields(value: Any) -> Any:
    if isinstance(value, dict):
        return {
            key: _without_private_fields(item)
            for key, item in value.items()
            if not str(key).startswith("_")
        }
    if isinstance(value, list):
        return [_without_private_fields(item) for item in value]
    return value


def export_inspection_json(report: dict[str, Any], destination: str | Path) -> Path:
    output_path = Path(destination)
    if output_path.suffix.lower() != ".json":
        output_path = output_path.with_suffix(".json")
    output_path.parent.mkdir(parents=True, exist_ok=True)
    temporary = output_path.with_suffix(output_path.suffix + ".tmp")
    temporary.write_text(
        json.dumps(
            _without_private_fields(report),
            indent=2,
            ensure_ascii=False,
            allow_nan=False,
        ),
        encoding="utf-8",
    )
    temporary.replace(output_path)
    return output_path


def _photo_section(photo: dict[str, Any], index: int) -> str:
    filename = escape(str(photo.get("filename") or f"Photograph {index}"))
    dimensions = photo.get("dimensions") or {}
    dimension_text = (
        f"{dimensions.get('width')} × {dimensions.get('height')} px"
        if dimensions else "Not available"
    )
    size = photo.get("file_size_bytes")
    size_text = f"{size / (1024 * 1024):.2f} MB" if isinstance(size, (int, float)) else "Not available"
    html = [
        "<section class='photo'>",
        f"<h2>{index}. {filename}</h2>",
        f"<p class='muted'>{escape(dimension_text)} · {escape(size_text)}</p>",
    ]
    source_path = Path(str(photo.get("_source_path") or ""))
    overlay_path = Path(str(photo.get("_comparison_overlay_path") or ""))
    if source_path.is_file():
        html.append("<p><b>Original photograph</b></p>")
        html.append(f"<img class='source-image' src='{escape(source_path.as_uri())}'>")
    if overlay_path.is_file():
        html.append("<p><b>Colour-coded comparison photo</b></p>")
        html.append(f"<img class='overlay-image' src='{escape(overlay_path.as_uri())}'>")
        html.append("<p class='muted'>Green: matched · Red: OCR text not in list · Orange: check reading or position.</p>")

    ocr = photo.get("ocr")
    if ocr:
        html.append("<h3>Text recognition (OCR)</h3>")
        html.append(
            f"<p><b>{int(ocr.get('word_count', 0) or 0)}</b> words read · "
            f"{escape(str(ocr.get('engine') or 'OCR'))} "
            f"{escape(str(ocr.get('engine_version') or ''))}</p>"
        )
        text_value = str(ocr.get("text") or "").strip()
        html.append(
            "<pre>" + (escape(text_value) if text_value else "No readable text was found.") + "</pre>"
        )
    else:
        html.append("<h3>Text recognition (OCR)</h3><p class='muted'>Not run for this photograph.</p>")

    reference = photo.get("reference_check")
    if reference:
        summary = reference.get("summary") or {}
        html.append("<h3>Reference check</h3>")
        html.append(
            f"<p>{int(summary.get('matched_count', 0) or 0)} found · "
            f"{int(summary.get('review_count', 0) or 0)} to review · "
            f"{int(summary.get('expected_count', 0) or 0)} expected</p>"
        )
        html.append("<table><tr><th>Expected label</th><th>Result</th><th>OCR text</th></tr>")
        for item in reference.get("results") or []:
            found = item.get("status") == "MATCHED"
            result_text = "Found in OCR" if found else "Not found — check photograph"
            if item.get("status") == "POSITION_REVIEW":
                result_text = "Check position — " + str(item.get("note", "Verify framing."))
            result_class = "good" if found else "review"
            lines = " / ".join(str(value) for value in (item.get("ocr_lines") or [])) or "—"
            html.append(
                "<tr><td>" + escape(str(item.get("expected_label", ""))) +
                "</td><td class='" + result_class + "'>" + escape(result_text) +
                "</td><td>" + escape(lines) + "</td></tr>"
            )
        html.append("</table>")
    else:
        html.append("<h3>Reference check</h3><p class='muted'>Not run for this photograph.</p>")

    qc_review = photo.get("qc_review")
    if qc_review:
        qc_summary = qc_review.get("summary") or {}
        html.append("<h3>Deterministic QC review — prompts for human review</h3>")
        html.append(
            f"<p>{int(qc_summary.get('finding_count', 0) or 0)} review prompt(s) · "
            f"{int(qc_summary.get('reviewed_count', 0) or 0)} reviewed · "
            f"{int(qc_summary.get('open_count', 0) or 0)} open · "
            f"{int(qc_summary.get('low_confidence_word_count', 0) or 0)} low-score OCR word(s) · "
            f"{int(qc_summary.get('reference_labels_not_found', 0) or 0)} expected label(s) not found</p>"
        )
        qc_findings = qc_review.get("findings") or []
        if qc_findings:
            html.append("<table><tr><th>Rule / status</th><th>Evidence</th><th>Guidance / reviewer note</th></tr>")
            for finding in qc_findings:
                html.append(
                    "<tr><td>" + escape(str(finding.get("code", ""))) +
                    "<br>" + escape(str(finding.get("title", ""))) +
                    "<br><b>" + escape(str(finding.get("review_status", "OPEN"))) +
                    "</b></td><td>" + escape(str(finding.get("evidence", ""))) +
                    "</td><td>" + escape(str(finding.get("guidance", ""))) +
                    (("<br><i>Reviewer: " + escape(str(finding.get("reviewer"))) + "</i>")
                     if finding.get("reviewer") else "") +
                    (("<br><i>Note: " + escape(str(finding.get("review_note"))) + "</i>")
                     if finding.get("review_note") else "") + "</td></tr>"
                )
            html.append("</table>")
        else:
            html.append("<p>No prompts generated by configured rules. This does not prove that the system is correct or safe.</p>")
    else:
        html.append("<h3>Deterministic QC review</h3><p class='muted'>Not run for this photograph.</p>")

    vision = photo.get("vision_review")
    if vision:
        html.append("<h3>Qwen3-VL visual review — human review required</h3>")
        html.append(
            "<p>" + escape(str(vision.get("summary") or "No summary returned.")) + "</p>"
        )
        observations = vision.get("observations") or []
        if observations:
            html.append("<table><tr><th>Observation / visibility</th><th>Visible evidence</th><th>OCR / reference cross-check</th><th>Human decision</th><th>Follow-up / reviewer note</th></tr>")
            for item in observations:
                relations = []
                if item.get("ocr_relation") not in (None, "NOT_APPLICABLE"):
                    relations.append("OCR: " + str(item.get("ocr_relation")))
                if item.get("reference_relation") not in (None, "NOT_APPLICABLE"):
                    relations.append("Reference: " + str(item.get("reference_relation")))
                html.append(
                    "<tr><td><b>" + escape(str(item.get("category", "")).upper()) +
                    "</b><br>" + escape(str(item.get("observation", ""))) +
                    "<br><i>" + escape(str(item.get("visibility", ""))) +
                    "</i></td><td>" + escape(str(item.get("visual_evidence", ""))) +
                    (("<br><b>Visible text:</b> " + escape(str(item.get("visible_text"))))
                     if item.get("visible_text") else "") +
                    "</td><td>" + ("<br>".join(escape(value) for value in relations) or "Not a text label") +
                    "</td><td><b>" + escape(str(item.get("review_status", "OPEN"))) + "</b>" +
                    (("<br><i>Reviewer: " + escape(str(item.get("reviewer"))) + "</i>")
                     if item.get("reviewer") else "") +
                    "</td><td>" + escape(str(item.get("follow_up", ""))) +
                    (("<br><b>Note:</b> " + escape(str(item.get("review_note"))))
                     if item.get("review_note") else "") + "</td></tr>"
                )
            html.append("</table>")
        else:
            html.append("<p>No specific visual observations were returned.</p>")
        html.append(
            "<p class='review'><b>Human verification required:</b> model observations and text cross-checks " 
            "are prompts, not confirmed defects. They cannot establish electrical safety.</p>"
        )
    else:
        html.append("<h3>Qwen3-VL visual review</h3><p class='muted'>Not run for this photograph.</p>")

    components = photo.get("component_suggestions")
    if components:
        proposals = components.get("proposals") or []
        html.append("<h3>Component suggestions — human review required</h3>")
        if proposals:
            html.append("<table><tr><th>Suggested component</th><th>Model phrase</th><th>Score</th></tr>")
            for item in proposals:
                html.append(
                    "<tr><td>" + escape(str(item.get("display_name", "Unknown component"))) +
                    "</td><td>" + escape(str(item.get("predicted_phrase", ""))) +
                    "</td><td>" + escape(str(item.get("confidence", "Not available"))) + "</td></tr>"
                )
            html.append("</table>")
        else:
            html.append("<p>No component regions were suggested. This does not prove absence.</p>")
        overlay = Path(str(photo.get("_component_overlay_path") or ""))
        if overlay.is_file():
            html.append(f"<p class='muted'>Review overlay: {escape(overlay.name)}</p>")
            html.append(f"<img class='overlay-image' src='{escape(overlay.as_uri())}'>")
    else:
        html.append("<h3>Component suggestions</h3><p class='muted'>Not run for this photograph.</p>")

    annotated = Path(str(photo.get("_ocr_annotated_path") or ""))
    if annotated.is_file():
        html.append(f"<p class='muted'>OCR annotation: {escape(annotated.name)}</p>")
    html.append("</section>")
    return "".join(html)


def render_inspection_report_html(report: dict[str, Any]) -> str:
    inspection = report.get("inspection") or {}
    summary = report.get("summary") or {}
    title = escape(str(inspection.get("title") or "Inspection report"))
    generated = escape(str(report.get("generated_at_utc") or ""))
    html = [
        "<html><head><meta charset='utf-8'><style>",
        "body{font-family:Arial,sans-serif;color:#263445;font-size:10pt;}",
        "h1{color:#172b45;font-size:23pt;margin-bottom:4px;}",
        "h2{color:#172b45;font-size:15pt;border-bottom:1px solid #d9e1e8;padding-bottom:5px;}",
        "h3{color:#263f58;font-size:11.5pt;margin-bottom:4px;}",
        ".muted{color:#64748b;}",
        ".summary{background:#edf2f6;border:1px solid #d8e0e8;padding:10px;margin:10px 0;}",
        "table{border-collapse:collapse;width:100%;margin:8px 0;}",
        "th{background:#e9eff4;text-align:left;}",
        "th,td{border-bottom:1px solid #dbe2e8;padding:6px;vertical-align:top;}",
        ".good{color:#176b48;font-weight:bold;}.review{color:#98620d;font-weight:bold;}",
        "pre{white-space:pre-wrap;background:#f5f7f9;border:1px solid #e1e6ec;padding:9px;font-size:9pt;}",
        "img.source-image{max-width:100%;max-height:360px;object-fit:contain;}",
        "img.overlay-image{max-width:100%;max-height:300px;object-fit:contain;}",
        ".photo{page-break-before:always;}",
        "</style></head><body>",
        "<h1>Panel Guard AI</h1>",
        "<h2>Inspection report: " + title + "</h2>",
        "<p class='muted'>Generated " + generated + " · Status: " +
        escape(str(inspection.get("status") or "UNKNOWN")) + "</p>",
    ]
    reference_document = report.get("reference_document")
    if reference_document:
        html.append(
            "<p class='muted'><b>Reference document:</b> " +
            escape(str(reference_document.get("original_filename") or reference_document.get("stored_filename") or "Saved reference")) +
            " · " + str(int(reference_document.get("label_count", 0) or 0)) +
            " labels · SHA-256 " + escape(str(reference_document.get("sha256") or "")) +
            "</p>"
        )
    html.extend([
        "<div class='summary'><b>Quick result — read this first</b><br>",
        f"{int(summary.get('labels_found_in_ocr', 0) or 0)} expected labels matched · ",
        f"{int(summary.get('labels_to_review', 0) or 0)} expected labels need checking.<br>",
        "<b>Photo colours:</b> Green = matched text · Red = OCR text not in reference · Orange = check reading or position.",
        "<br><i>These are text-comparison results only, not confirmation of physical wiring.</i></div>",
        "<div class='summary'><b>Technical details</b><br>",
        f"Photographs: {int(summary.get('photograph_count', 0) or 0)} · ",
        f"OCR completed: {int(summary.get('ocr_completed_count', 0) or 0)} · ",
        f"Words read: {int(summary.get('total_words_read', 0) or 0)}<br>",
        f"Reference checks: {int(summary.get('reference_checks_completed', 0) or 0)} · ",
        f"Labels found: {int(summary.get('labels_found_in_ocr', 0) or 0)} · ",
        f"Labels to review: {int(summary.get('labels_to_review', 0) or 0)}<br>",
        f"Component scans: {int(summary.get('component_scans_completed', 0) or 0)} · ",
        f"Suggestions: {int(summary.get('component_suggestions', 0) or 0)} · ",
        f"Visual AI reviews: {int(summary.get('vision_reviews_completed', 0) or 0)}<br>",
        f"QC review photos: {int(summary.get('qc_photos_reviewed', 0) or 0)} · ",
        f"QC prompts: {int(summary.get('qc_review_findings', 0) or 0)} · ",
        f"Reviewed: {int(summary.get('qc_reviewed_findings', 0) or 0)} · ",
        f"Open: {int(summary.get('qc_open_findings', 0) or 0)}",
        "</div>",
    ])

    batch_processing = report.get("batch_processing")
    if batch_processing:
        batch_summary = batch_processing.get("summary") or {}
        total = int(batch_summary.get("total", 0) or 0)
        reference_total = int(batch_summary.get("comparison_attempted_count", 0) or 0)
        html.extend([
            "<div class='summary'><b>Last full-batch processing run</b><br>",
            f"OCR: {int(batch_summary.get('ocr_success_count', 0) or 0)}/{total} · ",
            f"Reference: {int(batch_summary.get('comparison_success_count', 0) or 0)}/{reference_total} · ",
            f"QC: {int(batch_summary.get('qc_success_count', 0) or 0)}/{total} · ",
            f"Photos with issues: {int(batch_summary.get('photo_with_stage_errors_count', 0) or 0)}",
            "</div>",
        ])

    warnings = report.get("warnings") or []
    if warnings:
        html.append("<h3>Report warnings</h3><ul>")
        html.extend("<li>" + escape(str(item)) + "</li>" for item in warnings)
        html.append("</ul>")

    html.append("<h2>Photograph findings</h2>")
    photos = report.get("photos") or []
    if photos:
        html.extend(_photo_section(photo, index) for index, photo in enumerate(photos, start=1))
    else:
        html.append("<p>No photographs are attached to this inspection.</p>")

    html.append("<section class='limitations'><h2>Important limitations</h2><ul>")
    html.extend(
        "<li>" + escape(str(item)) + "</li>"
        for item in (report.get("limitations") or REPORT_LIMITATIONS)
    )
    html.append("</ul><p><b>Human verification is required for every important finding.</b></p></section>")
    html.append("</body></html>")
    return "".join(html)


def _simple_report_image_tag(
    image_path: Path,
    *,
    max_width: int = 720,
    max_height: int = 380,
) -> str:
    """Return an image tag with explicit dimensions for stable QTextDocument layout."""
    try:
        with Image.open(image_path) as image:
            original_width, original_height = image.size
    except (OSError, ValueError):
        return f"<img src='{escape(image_path.as_uri())}'>"
    if original_width <= 0 or original_height <= 0:
        return f"<img src='{escape(image_path.as_uri())}'>"
    scale = min(
        1.0,
        max_width / original_width,
        max_height / original_height,
    )
    width = max(1, int(round(original_width * scale)))
    height = max(1, int(round(original_height * scale)))
    return (
        f"<img src='{escape(image_path.as_uri())}' "
        f"width='{width}' height='{height}'>"
    )


def render_simple_inspection_report_html(report: dict[str, Any]) -> str:
    """Build a short, plain-language PDF report; detailed audit data stays in JSON."""
    inspection = report.get("inspection") or {}
    summary = report.get("summary") or {}
    title = escape(str(inspection.get("title") or "Inspection"))
    generated = escape(str(report.get("generated_at_utc") or ""))
    expected = int(summary.get("expected_labels", 0) or 0)
    matched = int(summary.get("labels_found_in_ocr", 0) or 0)
    review = int(summary.get("labels_to_review", 0) or 0)
    photos = report.get("photos") or []

    html = [
        "<html><head><meta charset='utf-8'><style>",
        "body{font-family:Arial,sans-serif;color:#243447;font-size:10.5pt;line-height:1.45;}",
        "h1{font-size:24pt;color:#172b45;margin-bottom:4px;}",
        "h2{font-size:16pt;color:#203b55;margin-top:18px;}",
        "h3{font-size:12pt;color:#30465c;margin-bottom:5px;}",
        ".muted{color:#657487;font-size:9pt;}",
        ".summary{background:#f1f5f8;border:1px solid #dce4eb;padding:12px;margin:12px 0;}",
        ".good{color:#176b48;font-weight:bold;}.bad{color:#a33b35;font-weight:bold;}.review{color:#9a6410;font-weight:bold;}",
        ".metrics{width:100%;border-collapse:collapse;table-layout:fixed;margin:8px 0 10px;}",
        ".metric{width:25%;padding:8px 5px;background:#fff;border:1px solid #dce4eb;text-align:center;vertical-align:middle;}",
        ".metric-value{font-size:17pt;font-weight:bold;color:#172b45;}",
        "table{border-collapse:collapse;width:100%;margin:8px 0;}",
        "th{background:#e9eff4;text-align:left;}th,td{border-bottom:1px solid #dbe2e8;padding:7px;vertical-align:top;}",
        "img{max-width:100%;max-height:330px;object-fit:contain;}",
        ".photo{page-break-before:always;}.photo:first-of-type{page-break-before:auto;}",
        ".warning{background:#fff7e8;border-left:4px solid #d69b35;padding:9px;margin:10px 0;}",
        "</style></head><body>",
        "<h1>Panel Guard AI</h1>",
        "<h2>Simple inspection report: " + title + "</h2>",
        "<p class='muted'>Generated " + generated + "</p>",
        "<div class='summary'><b>RESULT AT A GLANCE</b>",
        "<table class='metrics'><tr>",
        f"<td class='metric'><b class='metric-value'>{len(photos)}</b><br>Photographs</td>",
        f"<td class='metric'><b class='metric-value'>{matched}/{expected}</b><br>Expected labels matched</td>",
        f"<td class='metric'><b class='metric-value'>{review}</b><br>Labels to check</td>",
        f"<td class='metric'><b class='metric-value'>{int(summary.get('vision_observations_confirmed', 0) or 0)}/{int(summary.get('vision_observations', 0) or 0)}</b><br>Visual observations confirmed</td>",
        "</tr></table>",
        "<p><b>Photo colours:</b> <span class='good'>Green = matched label</span> · "
        "<span class='bad'>Red = OCR text not in reference</span> · "
        "<span class='review'>Orange = check reading or position</span>.</p>",
        "<p class='muted'>A missing label is a prompt to inspect the photo, not proof that a wire or component is absent.</p></div>",
    ]

    if not expected and not summary.get("reference_checks_completed"):
        html.append("<p class='warning'>No reference comparison was run. Choose an approved CSV/Excel list to compare expected labels.</p>")

    for index, photo in enumerate(photos, start=1):
        filename = escape(str(photo.get("filename") or f"Photograph {index}"))
        html.extend([
            "<section class='photo'>",
            f"<h2>{index}. {filename}</h2>",
        ])
        source_path = Path(str(photo.get("_source_path") or ""))
        overlay_path = Path(str(photo.get("_comparison_overlay_path") or ""))
        component_overlay_path = Path(str(photo.get("_component_overlay_path") or ""))
        if source_path.is_file():
            html.append("<h3>Original photograph</h3>")
            html.append(_simple_report_image_tag(source_path))
        if overlay_path.is_file():
            html.append("<h3>Colour-coded result</h3>")
            html.append(_simple_report_image_tag(
                overlay_path, max_width=640, max_height=320
            ))
        elif photo.get("reference_check"):
            html.append("<p class='muted'>Colour-coded image unavailable for this photograph. Use the original image and the results below.</p>")
        if component_overlay_path.is_file():
            html.append("<h3>Visual suggestion overlay</h3>")
            html.append(_simple_report_image_tag(
                component_overlay_path, max_width=640, max_height=320
            ))

        ocr = photo.get("ocr") or {}
        html.append(f"<p><b>Text read:</b> {int(ocr.get('word_count', 0) or 0)} words.</p>")

        reference = photo.get("reference_check")
        if reference:
            ref_summary = reference.get("summary") or {}
            html.append("<h3>Expected label check</h3>")
            html.append(
                f"<p>{int(ref_summary.get('matched_count', 0) or 0)} matched · "
                f"{int(ref_summary.get('review_count', 0) or 0)} need checking · "
                f"{int(ref_summary.get('expected_count', 0) or 0)} expected.</p>"
            )
            html.append("<table><tr><th>Expected label</th><th>Result</th><th>OCR text and image coordinates</th><th>What to do</th></tr>")
            for item in reference.get("results") or []:
                found = item.get("status") == "MATCHED"
                status = "MATCHED" if found else "CHECK PHOTO"
                css = "good" if found else "review"
                action = "Confirm on original photo." if found else "Look for this label yourself; OCR may have missed it."
                if item.get("status") == "POSITION_REVIEW":
                    status = "CHECK POSITION"
                    action = str(item.get("note", "Verify framing and position."))
                evidence = []
                for detail in item.get("ocr_line_details") or []:
                    if not isinstance(detail, dict):
                        continue
                    box = detail.get("box") or {}
                    try:
                        coordinates = (
                            f"x {int(box['x'])}, y {int(box['y'])}, "
                            f"w {int(box['width'])}, h {int(box['height'])} px"
                        )
                    except (KeyError, TypeError, ValueError):
                        continue
                    evidence.append(
                        escape(str(detail.get("text") or "")) + "<br><span class='muted'>"
                        + escape(coordinates) + "</span>"
                    )
                evidence_html = "<br>".join(evidence) or "<span class='muted'>No OCR box available</span>"
                html.append(
                    "<tr><td><b>" + escape(str(item.get("expected_label", ""))) +
                    "</b></td><td class='" + css + "'>" + status +
                    "</td><td>" + evidence_html + "</td><td>" + escape(action) + "</td></tr>"
                )
            html.append("</table>")
            extras = reference.get("unmatched_ocr_lines") or []
            if extras:
                html.append("<h3>Other text read</h3><table><tr><th>OCR text</th><th>Image coordinates</th></tr>")
                for value in extras[:20]:
                    details = [
                        item for item in reference.get("unmatched_ocr_line_details") or []
                        if isinstance(item, dict)
                        and str(item.get("text", "")).strip().casefold() == str(value).strip().casefold()
                    ]
                    coordinate_values = []
                    for detail in details:
                        box = detail.get("box") or {}
                        try:
                            coordinate_values.append(
                                f"x {int(box['x'])}, y {int(box['y'])}, "
                                f"w {int(box['width'])}, h {int(box['height'])} px"
                            )
                        except (KeyError, TypeError, ValueError):
                            continue
                    coordinate_html = "<br>".join(escape(value) for value in coordinate_values)
                    if not coordinate_html:
                        coordinate_html = "<span class='muted'>No OCR box available</span>"
                    html.append(
                        "<tr><td>" + escape(str(value)) + "</td><td>" + coordinate_html + "</td></tr>"
                    )
                html.append("</table>")
        else:
            html.append("<h3>Expected label check</h3><p class='muted'>Not run for this photograph.</p>")

        component_data = photo.get("component_suggestions") or {}
        proposals = component_data.get("proposals") or []
        if proposals:
            html.append("<h3>Visual suggestions — confirm each on the original photo</h3>")
            html.append("<table><tr><th>ID</th><th>Suggested component</th><th>Model phrase</th><th>Image coordinates (x1, y1, x2, y2)</th><th>Review</th></tr>")
            for proposal_index, proposal in enumerate(proposals, start=1):
                coordinates = [proposal.get(key) for key in ("x1", "y1", "x2", "y2")]
                try:
                    coordinate_text = ", ".join(f"{float(value):.0f}" for value in coordinates)
                except (TypeError, ValueError):
                    coordinate_text = "Not available"
                html.append(
                    "<tr><td>S" + f"{proposal_index:03d}" + "</td><td>"
                    + escape(str(proposal.get("display_name") or "Unknown component"))
                    + "</td><td>" + escape(str(proposal.get("predicted_phrase") or proposal.get("class_name") or "Not available"))
                    + "</td><td>" + escape(coordinate_text)
                    + "</td><td class='review'>Confirm on photo</td></tr>"
                )
            html.append("</table>")

        qc = photo.get("qc_review") or {}
        qc_summary = qc.get("summary") or {}
        if qc:
            html.append(
                "<p><b>Additional review prompts:</b> "
                + str(int(qc_summary.get("finding_count", 0) or 0))
                + " total · " + str(int(qc_summary.get("open_count", 0) or 0))
                + " still open.</p>"
            )

        vision = photo.get("vision_review") or {}
        vision_summary = vision.get("human_review_summary") or {}
        if vision:
            html.append("<h3>Local visual AI observations</h3>")
            html.append(
                "<p>" + escape(str(vision.get("summary") or "No summary returned.")) + "</p>"
                + "<p><b>Human review:</b> "
                + str(int(vision_summary.get("confirmed", 0) or 0)) + " confirmed · "
                + str(int(vision_summary.get("dismissed", 0) or 0)) + " dismissed · "
                + str(int(vision_summary.get("open", 0) or 0)) + " open.</p>"
            )
            observations = vision.get("observations") or []
            if observations:
                html.append("<table><tr><th>Observation</th><th>Visible evidence</th><th>Human decision / note</th></tr>")
                for observation in observations:
                    html.append(
                        "<tr><td><b>" + escape(str(observation.get("category", "")).upper()) + "</b><br>"
                        + escape(str(observation.get("observation", ""))) + "<br>"
                        + "<i>" + escape(str(observation.get("visibility", ""))) + "</i></td><td>"
                        + escape(str(observation.get("visual_evidence", ""))) + "</td><td><b>"
                        + escape(str(observation.get("review_status", "OPEN"))) + "</b>"
                        + (("<br><i>Reviewer: " + escape(str(observation.get("reviewer"))) + "</i>")
                           if observation.get("reviewer") else "")
                        + (("<br>Note: " + escape(str(observation.get("review_note"))))
                           if observation.get("review_note") else "")
                        + "</td></tr>"
                    )
                html.append("</table>")

        html.append("</section>")

    warnings = report.get("warnings") or []
    if warnings:
        html.append("<h2>Items to check</h2><ul>")
        html.extend("<li>" + escape(str(warning)) + "</li>" for warning in warnings)
        html.append("</ul>")
    html.append(
        "<div class='warning'><b>Important:</b> This software compares visible text and highlights "
        "areas for human review. It does not verify physical connections, continuity, terminal torque "
        "or electrical safety. A qualified person must check the original photographs and equipment.</div>"
    )
    html.append("</body></html>")
    return "".join(html)


def export_inspection_pdf(report: dict[str, Any], destination: str | Path) -> Path:
    """Render a printable A4 PDF using the Qt runtime already required by the app."""
    output_path = Path(destination)
    if output_path.suffix.lower() != ".pdf":
        output_path = output_path.with_suffix(".pdf")
    output_path.parent.mkdir(parents=True, exist_ok=True)

    writer = QPdfWriter(str(output_path))
    writer.setResolution(144)
    writer.setPageSize(QPageSize(QPageSize.PageSizeId.A4))
    writer.setPageMargins(QMarginsF(15, 15, 15, 15), QPageLayout.Unit.Millimeter)

    document = QTextDocument()
    document.setDefaultFont(QFont("Arial", 9))
    document.setHtml(render_simple_inspection_report_html(report))
    document.setPageSize(QSizeF(writer.width(), writer.height()))
    document.print_(writer)
    del document
    del writer

    if not output_path.is_file() or output_path.stat().st_size < 100:
        raise OSError("The PDF report could not be generated.")
    return output_path
