from __future__ import annotations

import argparse
from collections import Counter
from functools import partial
import csv
import json
import re
import sys
import tempfile
import unicodedata
from pathlib import Path
from typing import Any, Iterable

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from desktop.services.ocr_service import run_tesseract_ocr


def normalize_text(value: str) -> str:
    """Normalize Unicode and whitespace without changing letter/digit identity."""
    value = unicodedata.normalize("NFKC", str(value or "")).casefold()
    return " ".join(value.split())


def edit_distance(reference: Iterable[str], hypothesis: Iterable[str]) -> int:
    """Levenshtein distance with O(min(n, m)) memory."""
    left, right = list(reference), list(hypothesis)
    if len(left) < len(right):
        left, right = right, left
    previous = list(range(len(right) + 1))
    for i, token_left in enumerate(left, start=1):
        current = [i]
        for j, token_right in enumerate(right, start=1):
            current.append(min(
                current[-1] + 1,
                previous[j] + 1,
                previous[j - 1] + (token_left != token_right),
            ))
        previous = current
    return previous[-1]


def text_metrics(reference: str, hypothesis: str) -> dict[str, float | int]:
    ref = normalize_text(reference)
    hyp = normalize_text(hypothesis)
    char_errors = edit_distance(ref, hyp)
    ref_words = ref.split()
    hyp_words = hyp.split()
    word_errors = edit_distance(ref_words, hyp_words)
    return {
        "character_errors": char_errors,
        "character_count": len(ref),
        "cer": char_errors / len(ref) if ref else (0.0 if not hyp else 1.0),
        "word_errors": word_errors,
        "word_count": len(ref_words),
        "wer": word_errors / len(ref_words) if ref_words else (0.0 if not hyp_words else 1.0),
    }


def _read_manifest(manifest_path: Path) -> list[dict[str, Any]]:
    rows = []
    for line_number, raw in enumerate(manifest_path.read_text(encoding="utf-8-sig").splitlines(), start=1):
        if not raw.strip() or raw.lstrip().startswith("#"):
            continue
        try:
            row = json.loads(raw)
        except json.JSONDecodeError as exc:
            raise ValueError(f"Manifest line {line_number} is not valid JSON: {exc}") from exc
        if not isinstance(row, dict):
            raise ValueError(f"Manifest line {line_number} must be a JSON object.")
        image = str(row.get("image") or "").strip()
        expected = row.get("expected_text")
        if not image or not isinstance(expected, str):
            raise ValueError(
                f"Manifest line {line_number} needs 'image' and string 'expected_text' fields."
            )
        labels = row.get("expected_labels", [])
        if not isinstance(labels, list) or any(not isinstance(item, str) or not normalize_text(item) for item in labels):
            raise ValueError(f"Manifest line {line_number} expected_labels must be a list of strings.")
        rows.append({"image": image, "expected_text": expected, "expected_labels": labels})
    if not rows:
        raise ValueError("The OCR benchmark manifest contains no image records.")
    return rows


def evaluate_manifest(
    manifest_path: str | Path,
    output_dir: str | Path,
    *,
    runner=run_tesseract_ocr,
) -> dict[str, Any]:
    manifest = Path(manifest_path).expanduser().resolve()
    if not manifest.is_file():
        raise FileNotFoundError(f"OCR benchmark manifest not found: {manifest}")
    records = _read_manifest(manifest)
    results_dir = Path(output_dir).expanduser().resolve()
    results_dir.mkdir(parents=True, exist_ok=True)
    rows = []

    for record in records:
        image = Path(record["image"]).expanduser()
        if not image.is_absolute():
            image = (manifest.parent / image).resolve()
        if not image.is_file():
            raise FileNotFoundError(f"Benchmark image not found: {image}")
        with tempfile.TemporaryDirectory(prefix="panel_guard_ocr_") as temporary:
            result = runner(image, temporary)
        extracted = str(result.get("text") or "")
        metrics = text_metrics(record["expected_text"], extracted)
        normalized_extracted = normalize_text(extracted)
        expected_labels = [normalize_text(label) for label in record["expected_labels"]]
        # Count whole tokens, including punctuation in identifiers like X1:2.
        # Repeated reference tags need separate observations.
        tokens = normalized_extracted.split()
        counts = {}
        found_labels, missing_labels = [], []
        for label in expected_labels:
            length = len(label.split())
            if length not in counts:
                counts[length] = Counter(" ".join(tokens[i:i + length])
                                         for i in range(len(tokens) - length + 1))
            if counts[length][label]:
                counts[length][label] -= 1
                found_labels.append(label)
            else:
                missing_labels.append(label)
        rows.append({
            "image": str(image),
            "engine": "Tesseract",
            "engine_version": str(result.get("engine_version") or ""),
            "expected_text": record["expected_text"],
            "extracted_text": extracted,
            **metrics,
            "expected_label_count": len(expected_labels),
            "found_label_count": len(found_labels),
            "missing_labels": missing_labels,
            "label_recall": len(found_labels) / len(expected_labels) if expected_labels else None,
        })

    total_chars = sum(int(row["character_count"]) for row in rows)
    total_char_errors = sum(int(row["character_errors"]) for row in rows)
    total_words = sum(int(row["word_count"]) for row in rows)
    total_word_errors = sum(int(row["word_errors"]) for row in rows)
    all_expected = sum(int(row["expected_label_count"]) for row in rows)
    all_found = sum(int(row["found_label_count"]) for row in rows)
    summary = {
        "schema_version": 1,
        "engine": "Tesseract",
        "image_count": len(rows),
        "character_count": total_chars,
        "character_errors": total_char_errors,
        "cer": total_char_errors / total_chars if total_chars else None,
        "word_count": total_words,
        "word_errors": total_word_errors,
        "wer": total_word_errors / total_words if total_words else None,
        "expected_label_count": all_expected,
        "found_label_count": all_found,
        "label_recall": all_found / all_expected if all_expected else None,
        "results": rows,
        "limitations": [
            "Metrics apply only to the supplied ground-truth photographs and labels.",
            "This harness does not establish OCR quality on other cabinets, cameras or lighting conditions.",
            "Label recall uses normalized whole-token matching with occurrence counts and is a simple diagnostic, not a calibrated accuracy score.",
        ],
    }
    json_path = results_dir / "ocr_benchmark.json"
    csv_path = results_dir / "ocr_benchmark.csv"
    json_path.write_text(json.dumps(summary, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    fields = [
        "image", "engine", "engine_version", "character_count", "character_errors",
        "cer", "word_count", "word_errors", "wer", "expected_label_count",
        "found_label_count", "label_recall", "missing_labels", "expected_text", "extracted_text",
    ]
    with csv_path.open("w", newline="", encoding="utf-8-sig") as stream:
        writer = csv.DictWriter(stream, fieldnames=fields)
        writer.writeheader()
        for row in rows:
            output_row = dict(row)
            output_row["missing_labels"] = "; ".join(row["missing_labels"])
            writer.writerow(output_row)
    summary["json_path"] = str(json_path)
    summary["csv_path"] = str(csv_path)
    return summary


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Evaluate Tesseract OCR against manually transcribed cabinet photographs."
    )
    parser.add_argument("--manifest", required=True, help="JSONL ground-truth manifest.")
    parser.add_argument("--output", default="ocr_benchmark_results", help="Output directory.")
    parser.add_argument("--sideways", action="store_true", help="Also read vertical tags.")
    args = parser.parse_args()
    summary = evaluate_manifest(args.manifest, args.output,
                                runner=partial(run_tesseract_ocr, sideways=args.sideways))
    print(f"Images evaluated: {summary['image_count']}")
    print(f"Character error rate (CER): {summary['cer']}")
    print(f"Word error rate (WER): {summary['wer']}")
    print(f"Reference-label recall: {summary['label_recall']}")
    print(f"JSON report: {summary['json_path']}")
    print(f"CSV report: {summary['csv_path']}")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except (FileNotFoundError, RuntimeError, ValueError, OSError) as exc:
        print(f"OCR BENCHMARK STOPPED: {exc}", file=sys.stderr)
        raise SystemExit(2)
