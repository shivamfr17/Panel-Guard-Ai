import hashlib
import json
import tempfile
import unittest
from pathlib import Path

from desktop.services.reference_compare import (
    compare_ocr_to_reference,
    load_reference_labels,
    normalize_label,
    save_comparison_report,
)


class ReferenceCompareTests(unittest.TestCase):
    def test_normalize_only_case_and_whitespace(self):
        self.assertEqual(normalize_label(" w 101 "), "W101")
        self.assertNotEqual(normalize_label("WO1"), normalize_label("W01"))

    def test_comparison_reports_are_separate_per_photo(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            first = save_comparison_report({"ocr_source": "photo_a_ocr.json"}, root)
            second = save_comparison_report({"ocr_source": "photo_b_ocr.json"}, root)
            self.assertNotEqual(first, second)
            self.assertTrue(first.exists())
            self.assertTrue(second.exists())

    def test_csv_load_and_exact_line_comparison(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            reference = root / "reference.csv"
            reference.write_text(
                "expected_label,description\nW101,Supply\nW102,Control\n",
                encoding="utf-8",
            )
            ocr = root / "ocr.json"
            ocr.write_text(json.dumps({
                "text": "W101\nW10Z",
                "words": [
                    {"text": "W101", "block": 1, "paragraph": 1, "line": 1},
                    {"text": "W10Z", "block": 1, "paragraph": 1, "line": 2},
                ],
            }), encoding="utf-8")
            labels = load_reference_labels(reference)
            self.assertEqual(len(labels), 2)
            report = compare_ocr_to_reference(ocr, reference)
            self.assertEqual(report["summary"]["matched_count"], 1)
            self.assertEqual(report["summary"]["review_count"], 1)
            self.assertEqual(
                report["reference_sha256"],
                hashlib.sha256(reference.read_bytes()).hexdigest(),
            )
            self.assertEqual(report["results"][1]["status"], "NOT_FOUND_IN_OCR_REVIEW")
            self.assertIn("does not prove", report["results"][1]["note"])


def test_reference_label_matches_as_complete_token_with_nearby_text(tmp_path):
    with tempfile.TemporaryDirectory() as folder:
        root = Path(folder)
        reference = root / "reference.csv"
        reference.write_text(
            "expected_label\nW101\nW102\nW101A\nW10\n",
            encoding="utf-8",
        )
        ocr = root / "ocr.json"
        ocr.write_text(json.dumps({
            "words": [
                {"text": "W101", "block": 1, "paragraph": 1, "line": 1},
                {"text": "24V", "block": 1, "paragraph": 1, "line": 1},
                {"text": "W101A", "block": 1, "paragraph": 1, "line": 2},
            ],
            "text": "W101 24V\nW101A",
        }), encoding="utf-8")

        report = compare_ocr_to_reference(ocr, reference)
        statuses = {row["expected_label"]: row for row in report["results"]}
        assert statuses["W101"]["status"] == "MATCHED"
        assert statuses["W101"]["ocr_lines"] == ["W101 24V"]
        assert statuses["W102"]["status"] == "NOT_FOUND_IN_OCR_REVIEW"
        assert statuses["W101A"]["status"] == "MATCHED"
        assert statuses["W10"]["status"] == "NOT_FOUND_IN_OCR_REVIEW"
        assert report["unmatched_ocr_lines"] == []


if __name__ == "__main__":
    unittest.main()
