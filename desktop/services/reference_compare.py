from __future__ import annotations

import csv
import hashlib
import json
import re
from pathlib import Path
from zipfile import BadZipFile
from typing import Iterable

LABEL_COLUMNS = ("expected_label", "wire_label", "label", "wire number", "wire_number")


def normalize_label(value: object) -> str:
    """Conservative normalization: case/spacing only; never guess O/0 or I/1."""
    text = "" if value is None else str(value)
    return re.sub(r"\s+", "", text).upper()


def _find_label_column(headers: Iterable[object]) -> str:
    normalized = {str(header).strip().lower(): str(header) for header in headers if header is not None}
    for candidate in LABEL_COLUMNS:
        if candidate in normalized:
            return normalized[candidate]
    raise ValueError(
        "Reference file needs a column named expected_label, wire_label, label, "
        "wire number or wire_number."
    )


def _reference_row(row, column):
    fields = {str(k).strip().lower(): v for k, v in row.items()}
    values = [fields.get(key) for key in ("left_pct", "top_pct", "right_pct", "bottom_pct")]
    if all(v is None or str(v).strip() == "" for v in values):
        return row.get(column), None
    try:
        x, y, right, bottom = map(float, values)
        if 0 <= x < right <= 100 and 0 <= y < bottom <= 100:
            return row.get(column), [x, y, right, bottom]
    except (ValueError, TypeError):
        pass
    raise ValueError(f"Invalid expected location for {row.get(column)}. Supply all four box edges as percentages from 0 to 100.")


def load_reference_labels(path: str | Path) -> list[dict]:
    """Load expected labels from CSV or XLSX. First worksheet is used for XLSX."""
    source = Path(path)
    if not source.is_file():
        raise ValueError("The reference file does not exist.")
    suffix = source.suffix.lower()
    if suffix == ".csv":
        with source.open("r", encoding="utf-8-sig", newline="") as handle:
            reader = csv.DictReader(handle)
            if not reader.fieldnames:
                raise ValueError("The CSV file is empty or has no header row.")
            column = _find_label_column(reader.fieldnames)
            values = [_reference_row(row, column) for row in reader]
    elif suffix == ".xlsx":
        try:
            from openpyxl import load_workbook
            from openpyxl.utils.exceptions import InvalidFileException
        except ImportError as exc:
            raise RuntimeError("Excel support is missing. Install project requirements again.") from exc
        try:
            workbook = load_workbook(source, read_only=True, data_only=True)
        except (OSError, ValueError, KeyError, BadZipFile, InvalidFileException) as exc:
            raise ValueError(f"Could not read the XLSX reference file: {exc}") from exc
        try:
            sheet = workbook.active
            rows = sheet.iter_rows(values_only=True)
            headers = next(rows, None)
            if not headers:
                raise ValueError("The Excel worksheet is empty.")
            column = _find_label_column(headers)
            values = [_reference_row(dict(zip(headers, row)), column) for row in rows]
        finally:
            workbook.close()
    else:
        raise ValueError("Use a .csv or .xlsx reference file.")

    labels = []
    seen = {}
    for raw, region in values:
        display = "" if raw is None else str(raw).strip()
        key = normalize_label(display)
        if not key:
            continue
        if key in seen:
            if seen[key] != region:
                raise ValueError(f"Conflicting expected locations for {display}. Use one region per identifier.")
            continue
        seen[key] = region
        entry = {"label": display, "normalized": key}
        if region:
            entry["expected_region_pct"] = region
        labels.append(entry)
    if not labels:
        raise ValueError("No expected labels were found in the selected reference file.")
    return labels


def _ocr_lines(payload: dict) -> list[str]:
    words = payload.get("words")
    if isinstance(words, list):
        grouped: dict[tuple, list[str]] = {}
        order: list[tuple] = []
        for word in words:
            if not isinstance(word, dict):
                continue
            text = str(word.get("text", "")).strip()
            if not text:
                continue
            key = (
                word.get("block", 0),
                word.get("paragraph", 0),
                word.get("line", 0),
            )
            if key not in grouped:
                grouped[key] = []
                order.append(key)
            grouped[key].append(text)
        return [" ".join(grouped[key]) for key in order]
    text = payload.get("text", "")
    return [line.strip() for line in str(text).splitlines() if line.strip()]


def _ocr_line_details(payload: dict, *, individual=False) -> list[dict]:
    """Group OCR words into display lines with image pixel bounds."""
    words = payload.get("words")
    if not isinstance(words, list):
        return []
    grouped: dict[tuple, list[dict]] = {}
    order: list[tuple] = []
    for index, word in enumerate(words):
        if not isinstance(word, dict) or not str(word.get("text", "")).strip():
            continue
        key = (index,) if individual else (word.get("block", 0), word.get("paragraph", 0), word.get("line", 0))
        if key not in grouped:
            grouped[key] = []
            order.append(key)
        grouped[key].append(word)

    details = []
    for key in order:
        line_words = grouped[key]
        text = " ".join(str(word.get("text", "")).strip() for word in line_words).strip()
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
        if not text or len(boxes) != len(line_words):
            continue
        left = min(box[0] for box in boxes)
        top = min(box[1] for box in boxes)
        right = max(box[2] for box in boxes)
        bottom = max(box[3] for box in boxes)
        details.append({
            "text": text,
            "box": {
                "x": left,
                "y": top,
                "width": right - left,
                "height": bottom - top,
            },
        })
    return details


def _position_check(size, region, details, occurrences):
    """Check all text occurrences in the oriented image. Never assume a box for an old scan."""
    if (not isinstance(size, list) or len(size) != 2
            or any(type(n) is not int or n <= 0 for n in size)
            or not details or len(details) != occurrences):
        return "unverified"
    width, height = size
    left, top, right, bottom = region
    outside = False
    for detail in details:
        box = detail["box"]
        x, y, w, h = (box[key] for key in ("x", "y", "width", "height"))
        if x < 0 or y < 0 or x + w > width or y + h > height:
            return "unverified"
        cx = (2 * x + w) * 50 / width
        cy = (2 * y + h) * 50 / height
        if not (left <= cx <= right and top <= cy <= bottom):
            outside = True
    return "outside" if outside else "inside"


def compare_ocr_to_reference(ocr_json_path: str | Path, reference_path: str | Path) -> dict:
    """Exact normalized line matching; non-matches are review prompts, never defect claims."""
    ocr_path = Path(ocr_json_path)
    if not ocr_path.is_file():
        raise ValueError("OCR result JSON was not found. Run OCR first.")
    try:
        payload = json.loads(ocr_path.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, OSError) as exc:
        raise ValueError(f"Could not read OCR result JSON: {exc}") from exc
    if not isinstance(payload, dict):
        raise ValueError("OCR result JSON has an unexpected structure.")

    reference_file = Path(reference_path)
    expected = load_reference_labels(reference_file)
    reference_digest = hashlib.sha256(reference_file.read_bytes()).hexdigest()
    lines = _ocr_lines(payload)
    line_details = _ocr_line_details(payload)
    observed = [line for line in lines if normalize_label(line)]
    # Index each line once. Punctuation is part of an electrical identifier:
    # e.g. TB-1, TB+1 and TB-10 are distinct, even when printed together.
    by_label: dict[str, list[str]] = {}
    for line in observed:
        keys = {normalize_label(line), *(normalize_label(token) for token in line.split())}
        for key in keys:
            by_label.setdefault(key, []).append(line)

    details_by_label: dict[str, list[dict]] = {}
    for detail in _ocr_line_details(payload, individual=True):
        details_by_label.setdefault(normalize_label(detail["text"]), []).append(detail)
    for detail in line_details:
        if len(detail["text"].split()) > 1:
            details_by_label.setdefault(normalize_label(detail["text"]), []).append(detail)

    results = []
    matched_lines: set[str] = set()
    for item in expected:
        label_key = item["normalized"]
        matches = by_label.get(label_key, [])
        details = details_by_label.get(label_key, [])
        region = item.get("expected_region_pct")
        position = None
        if matches:
            matched_lines.update(matches)
            status = "MATCHED"
            note = "Expected label was found as a complete token in OCR text. Verify against the photograph."
            if region:
                # A repeated label can occur more than once on the same line.
                occurrences = sum(max(1, sum(normalize_label(token) == label_key for token in line.split()))
                                  for line in matches)
                position = _position_check(payload.get("image_size"), region, details, occurrences)
                if position == "inside":
                    note = "Label read in the expected region. Verify against the photograph."
                else:
                    status = "POSITION_REVIEW"
                    note = ("Text read outside the expected region. Check framing and label position."
                            if position == "outside" else
                            "Text read but position unavailable. Rescan the original image to check location.")
        else:
            status = "NOT_FOUND_IN_OCR_REVIEW"
            note = (
                "Expected label was not found as a complete OCR token. This may be an OCR "
                "miss or layout issue; it does not prove the wire/component is missing."
            )
        results.append({
            "expected_label": item["label"],
            **({"expected_region_pct": item["expected_region_pct"]} if "expected_region_pct" in item else {}),
            "status": status,
            "ocr_lines": matches,
            "ocr_line_details": details,
            **({"position": position} if position else {}),
            "note": note,
        })

    matched_keys = {item["normalized"] for item in expected if item["normalized"] in by_label}
    extra_readings = [
        token for line in observed if normalize_label(line) not in matched_keys
        for token in line.split() if normalize_label(token) not in matched_keys
    ]
    unmatched = [line for line in observed if line not in matched_lines]
    unmatched_details = [detail for detail in line_details if detail["text"] not in matched_lines]
    return {
        "schema_version": 1,
        "comparison_method": "complete normalized label token and optional center-in-region check",
        **({"image_size": payload["image_size"]} if "image_size" in payload else {}),
        "ocr_source": ocr_path.name,
        "reference_source": reference_file.name,
        "reference_sha256": reference_digest,
        "summary": {
            "expected_count": len(expected),
            "matched_count": sum(row["status"] == "MATCHED" for row in results),
            "review_count": sum(row["status"] != "MATCHED" for row in results),
            "position_review_count": sum(row["status"] == "POSITION_REVIEW" for row in results),
            "unmatched_ocr_line_count": len(unmatched),
            "extra_reading_count": len(extra_readings),
        },
        "results": results,
        "extra_readings": extra_readings,
        "unmatched_ocr_lines": unmatched,
        "unmatched_ocr_line_details": unmatched_details,
        "limitations": [
            "A not-found OCR label is a review prompt, not proof that a wire or component is missing.",
            "Matching OCR text does not prove physical identity, terminal connectivity, continuity or electrical safety.",
            "Labels are matched as complete tokens, so a label can appear beside other text on the same OCR line. O/0 and I/1 are never silently substituted.",
            "Labels split across multiple OCR lines may need manual review.",
            "Location checks assume the same crop and orientation as the reference. Verify framing manually.",
        ],
    }


def save_comparison_report(report: dict, output_dir: str | Path) -> Path:
    destination = Path(output_dir)
    destination.mkdir(parents=True, exist_ok=True)
    source_name = Path(str(report.get("ocr_source", "inspection"))).stem
    # Preserve the original stem so history and exports locate the same file.
    safe_stem = re.sub(r'[\\/:*?"<>|\x00-\x1f]', "_", source_name) or "inspection"
    output = destination / f"{safe_stem}_reference_comparison.json"
    temporary = output.with_suffix(".json.tmp")
    try:
        temporary.write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
        temporary.replace(output)
    finally:
        temporary.unlink(missing_ok=True)
    return output
