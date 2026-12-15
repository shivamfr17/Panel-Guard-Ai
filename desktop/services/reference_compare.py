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
            values = [row.get(column) for row in reader]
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
            index = list(headers).index(column)
            values = [row[index] if index < len(row) else None for row in rows]
        finally:
            workbook.close()
    else:
        raise ValueError("Use a .csv or .xlsx reference file.")

    labels = []
    seen = set()
    for raw in values:
        display = "" if raw is None else str(raw).strip()
        key = normalize_label(display)
        if not key or key in seen:
            continue
        seen.add(key)
        labels.append({"label": display, "normalized": key})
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
    observed = {}
    for line in lines:
        key = normalize_label(line)
        if key:
            observed.setdefault(key, []).append(line)

    results = []
    matched_keys = set()
    for item in expected:
        key = item["normalized"]
        matches = observed.get(key, [])
        if matches:
            matched_keys.add(key)
            status = "MATCHED"
            note = "Exact normalized OCR line match. Verify against the photograph."
        else:
            status = "NOT_FOUND_IN_OCR_REVIEW"
            note = (
                "Expected label was not found as an exact OCR line. This may be an OCR "
                "miss or layout issue; it does not prove the wire/component is missing."
            )
        results.append({
            "expected_label": item["label"],
            "status": status,
            "ocr_lines": matches,
            "note": note,
        })

    unmatched = []
    for key, found_lines in observed.items():
        if key not in matched_keys:
            unmatched.extend(found_lines)
    return {
        "schema_version": 1,
        "comparison_method": "exact normalized full-line match (case and whitespace ignored)",
        "ocr_source": ocr_path.name,
        "reference_source": reference_file.name,
        "reference_sha256": reference_digest,
        "summary": {
            "expected_count": len(expected),
            "matched_count": sum(row["status"] == "MATCHED" for row in results),
            "review_count": sum(row["status"] != "MATCHED" for row in results),
            "unmatched_ocr_line_count": len(unmatched),
        },
        "results": results,
        "unmatched_ocr_lines": unmatched,
        "limitations": [
            "A not-found OCR label is a review prompt, not proof that a wire or component is missing.",
            "Matching OCR text does not prove physical identity, terminal connectivity, continuity or electrical safety.",
            "Only case and whitespace are normalized. O/0 and I/1 are never silently substituted.",
            "This initial version compares complete OCR lines; labels split across lines may need manual review.",
        ],
    }


def save_comparison_report(report: dict, output_dir: str | Path) -> Path:
    destination = Path(output_dir)
    destination.mkdir(parents=True, exist_ok=True)
    source_name = Path(str(report.get("ocr_source", "inspection"))).stem
    safe_stem = re.sub(r"[^A-Za-z0-9._-]+", "_", source_name).strip("._") or "inspection"
    output = destination / f"{safe_stem}_reference_comparison.json"
    output.write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
    return output
