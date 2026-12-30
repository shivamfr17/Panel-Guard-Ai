from __future__ import annotations

import hashlib
import json
import math
from collections import Counter, defaultdict
from datetime import datetime, timezone
from html import escape
from pathlib import Path
from typing import Any

from desktop.services.reference_compare import normalize_label


DEFAULT_LOW_CONFIDENCE_THRESHOLD = 60.0

QC_LIMITATIONS = [
    "QC findings are deterministic prompts for human review, not confirmed defects.",
    "OCR confidence is an engine score, not the probability that text is correct.",
    "Repeated labels may be intentional; duplicates are flagged for checking, not treated as errors.",
    "A label not found by OCR does not prove that a wire or component is missing.",
    "No generated QC prompts does not prove that the photograph, installation or electrical system is correct or safe.",
]


def _read_payload(path: str | Path, label: str) -> dict[str, Any]:
    source = Path(path)
    if not source.is_file():
        raise ValueError(f"{label} JSON was not found: {source.name}")
    try:
        payload = json.loads(source.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise ValueError(f"Could not read {label} JSON: {exc}") from exc
    if not isinstance(payload, dict):
        raise ValueError(f"{label} JSON has an unexpected structure.")
    return payload


def _ocr_lines(payload: dict[str, Any]) -> list[str]:
    words = payload.get("words")
    if isinstance(words, list):
        grouped: dict[tuple[int, int, int], list[str]] = defaultdict(list)
        order: list[tuple[int, int, int]] = []
        for word in words:
            if not isinstance(word, dict):
                continue
            text = str(word.get("text", "")).strip()
            if not text:
                continue
            try:
                key = (
                    int(word.get("block", 0)),
                    int(word.get("paragraph", 0)),
                    int(word.get("line", 0)),
                )
            except (TypeError, ValueError):
                key = (0, 0, 0)
            if key not in grouped:
                order.append(key)
            grouped[key].append(text)
        if order:
            return [" ".join(grouped[key]) for key in order]

    raw_text = str(payload.get("text") or "")
    return [line.strip() for line in raw_text.splitlines() if line.strip()]


def build_qc_review(
    ocr_json_path: str | Path,
    comparison_json_path: str | Path | None = None,
    *,
    low_confidence_threshold: float = DEFAULT_LOW_CONFIDENCE_THRESHOLD,
) -> dict[str, Any]:
    """Build conservative, repeatable QC review prompts from saved local analysis JSON."""
    try:
        threshold = float(low_confidence_threshold)
    except (TypeError, ValueError) as exc:
        raise ValueError("Low-confidence threshold must be a number from 0 to 100.") from exc
    if not math.isfinite(threshold) or not 0 <= threshold <= 100:
        raise ValueError("Low-confidence threshold must be from 0 to 100.")

    ocr_path = Path(ocr_json_path)
    ocr = _read_payload(ocr_path, "OCR result")
    comparison = None
    comparison_path = Path(comparison_json_path) if comparison_json_path else None
    if comparison_path is not None:
        comparison = _read_payload(comparison_path, "Reference comparison")

    findings: list[dict[str, Any]] = []

    def add_finding(
        code: str,
        title: str,
        evidence: str,
        guidance: str,
        *,
        source: str,
        details: dict[str, Any] | None = None,
    ) -> None:
        fingerprint_payload = {"code": code, "evidence": evidence, "details": details or {}}
        fingerprint = hashlib.sha256(
            json.dumps(
                fingerprint_payload, sort_keys=True, ensure_ascii=False,
                separators=(",", ":"), allow_nan=False,
            ).encode("utf-8")
        ).hexdigest()
        finding = {
            "id": f"QC-{len(findings) + 1:04d}",
            "fingerprint": fingerprint,
            "code": code,
            "status": "REVIEW_REQUIRED",
            "review_status": "OPEN",
            "reviewer": "",
            "review_note": "",
            "reviewed_at": None,
            "severity": "REVIEW",
            "title": title,
            "source": source,
            "evidence": evidence,
            "guidance": guidance,
        }
        if details:
            finding["details"] = details
        findings.append(finding)

    words = ocr.get("words") if isinstance(ocr.get("words"), list) else []
    low_confidence_words = []
    for word in words:
        if not isinstance(word, dict):
            continue
        try:
            confidence = float(word.get("confidence"))
        except (TypeError, ValueError):
            continue
        if not math.isfinite(confidence) or confidence < 0 or confidence >= threshold:
            continue
        text = str(word.get("text") or "").strip()
        if not text:
            continue
        low_confidence_words.append({"text": text, "confidence": round(confidence, 2)})
        add_finding(
            "LOW_OCR_CONFIDENCE",
            "Low OCR reading score",
            f'Text "{text}" has an OCR engine score of {confidence:.2f}, below the configured threshold of {threshold:.2f}.',
            "Zoom in on the original photograph and confirm the characters manually. Do not treat the score as a probability.",
            source="OCR",
            details={"text": text, "confidence": round(confidence, 2), "threshold": threshold},
        )

    lines = _ocr_lines(ocr)
    grouped_lines: dict[str, list[str]] = defaultdict(list)
    for line in lines:
        key = normalize_label(line)
        if key:
            grouped_lines[key].append(line)
    duplicate_groups = [
        values for values in grouped_lines.values() if len(values) > 1
    ]
    for values in duplicate_groups:
        add_finding(
            "DUPLICATE_OCR_LINE",
            "Repeated OCR line",
            f'The normalized OCR line "{values[0]}" appears {len(values)} times.',
            "Check each occurrence on the photograph. Repeated labels may be intentional in a panel.",
            source="OCR",
            details={"lines": values, "occurrence_count": len(values)},
        )

    if not lines:
        add_finding(
            "NO_OCR_TEXT",
            "No readable OCR text",
            "The saved OCR result contains no recognized text lines.",
            "Check image focus, lighting, orientation and label visibility; try another photograph if needed.",
            source="OCR",
        )

    reference_missing = 0
    unmatched_lines = 0
    if comparison is not None:
        comparison_results = comparison.get("results")
        if not isinstance(comparison_results, list):
            comparison_results = []
        for row in comparison_results:
            if not isinstance(row, dict):
                continue
            label = str(row.get("expected_label") or "").strip()
            if row.get("status") == "POSITION_REVIEW":
                add_finding(
                    "REFERENCE_POSITION_REVIEW",
                    "Check label position",
                    f'{label} — {row.get("note", "Verify label position.")}',
                    "Compare the image framing with the reference. Rescan if the location is unavailable.",
                    source="REFERENCE",
                    details={"expected_label": label, "position": row.get("position"),
                             "expected_region_pct": row.get("expected_region_pct"),
                             "observed": row.get("ocr_line_details", [])},
                )
                continue
            if row.get("status") != "NOT_FOUND_IN_OCR_REVIEW":
                continue
            reference_missing += 1
            add_finding(
                "REFERENCE_LABEL_NOT_FOUND",
                "Expected reference label not found in OCR",
                f'Expected label "{label}" was not found as an exact normalized OCR line.',
                "Inspect the original photograph and check whether OCR missed the label or the reference list needs correction. This is not proof of a missing wire or component.",
                source="REFERENCE",
                details={"expected_label": label},
            )

        unmatched_values = comparison.get("unmatched_ocr_lines")
        if not isinstance(unmatched_values, list):
            unmatched_values = []
        for line in unmatched_values:
            value = str(line).strip()
            if not value:
                continue
            unmatched_lines += 1
            add_finding(
                "UNMATCHED_OCR_LINE",
                "OCR line not present in reference list",
                f'OCR extracted "{value}", which was not matched to an expected reference label.',
                "Check whether this is a valid label omitted from the reference list, unrelated printed text, or an OCR error.",
                source="REFERENCE",
                details={"ocr_line": value},
            )

    counts = Counter(item["code"] for item in findings)
    return {
        "schema_version": 1,
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "source_image": Path(str(ocr.get("source_image") or ocr_path.stem.removesuffix("_ocr")).replace("\\", "/")).name,
        "ocr_source": ocr_path.name,
        "reference_source": (
            Path(str(comparison.get("reference_source") or comparison_path.name).replace("\\", "/")).name
            if comparison is not None and comparison_path is not None else None
        ),
        "method": "deterministic rule checks over saved OCR and optional saved reference-comparison results",
        "thresholds": {"low_ocr_confidence_below": threshold},
        "summary": {
            "finding_count": len(findings),
            "reviewed_count": 0,
            "open_count": len(findings),
            "review_completion_percent": 100 if not findings else 0,
            "low_confidence_word_count": len(low_confidence_words),
            "duplicate_line_group_count": len(duplicate_groups),
            "reference_labels_not_found": reference_missing,
            "unmatched_ocr_line_count": unmatched_lines,
            "by_code": dict(sorted(counts.items())),
        },
        "findings": findings,
        "limitations": list(QC_LIMITATIONS),
    }


def apply_qc_review_decisions(
    review: dict[str, Any],
    decisions: list[dict[str, Any]],
) -> dict[str, Any]:
    """Overlay saved reviewer decisions only when their evidence fingerprint still matches."""
    by_finding = {
        str(item.get("finding_id")): item
        for item in decisions
        if isinstance(item, dict)
    }
    findings = review.get("findings") or []
    reviewed = 0
    for finding in findings:
        if not isinstance(finding, dict):
            continue
        saved = by_finding.get(str(finding.get("id")))
        if saved and saved.get("finding_fingerprint") == finding.get("fingerprint"):
            status = str(saved.get("status") or "OPEN").upper()
            if status == "REVIEWED":
                reviewed += 1
            finding["review_status"] = status if status in {"OPEN", "REVIEWED"} else "OPEN"
            finding["reviewer"] = str(saved.get("reviewer") or "")
            finding["review_note"] = str(saved.get("note") or "")
            finding["reviewed_at"] = saved.get("reviewed_at")
        else:
            finding["review_status"] = "OPEN"
            finding["reviewer"] = ""
            finding["review_note"] = ""
            finding["reviewed_at"] = None

    summary = review.setdefault("summary", {})
    summary["reviewed_count"] = reviewed
    summary["open_count"] = max(0, len(findings) - reviewed)
    summary["review_completion_percent"] = round(reviewed * 100 / len(findings)) if findings else 100
    return review


def qc_review_file_path(image_path: str | Path, output_dir: str | Path) -> Path:
    """Return the stable per-photo location used for persisted QC review JSON."""
    return Path(output_dir) / f"{Path(image_path).stem}_qc_review.json"


def save_qc_review(review: dict[str, Any], destination: str | Path) -> Path:
    output_path = Path(destination)
    if output_path.suffix.lower() != ".json":
        output_path = output_path.with_suffix(".json")
    output_path.parent.mkdir(parents=True, exist_ok=True)
    temporary = output_path.with_suffix(output_path.suffix + ".tmp")
    temporary.write_text(
        json.dumps(review, indent=2, ensure_ascii=False, allow_nan=False),
        encoding="utf-8",
    )
    temporary.replace(output_path)
    return output_path


def load_qc_review(source: str | Path) -> dict[str, Any] | None:
    path = Path(source)
    if not path.is_file():
        return None
    return _read_payload(path, "QC review")


def render_qc_review_html(review: dict[str, Any] | None) -> str:
    if review is None:
        return (
            "<html><body><h3>QC review not run</h3>"
            "<p>Read text (OCR) first, then choose Run QC review.</p></body></html>"
        )

    summary = review.get("summary") or {}
    findings = review.get("findings") or []
    html = [
        "<html><head><style>",
        "body{font-family:Segoe UI,Arial,sans-serif;color:#DCE2E5;font-size:10pt;}",
        "h3{color:#A9D76A;}table{border-collapse:collapse;width:100%;}",
        "th,td{border-bottom:1px solid #394247;padding:7px;text-align:left;vertical-align:top;}",
        "th{color:#A9D76A;} .muted{color:#9BA5AB;} .code{color:#E6CB87;font-weight:bold;}",
        "</style></head><body>",
        "<h3>Deterministic QC review</h3>",
        "<p class='muted'>Source photograph: " + escape(Path(str(review.get("source_image") or "").replace("\\", "/")).name) + "</p>",
        "<p><b>" + str(int(summary.get("finding_count", len(findings)) or 0)) +
        "</b> review prompt(s) generated · " +
        str(int(summary.get("reviewed_count", 0) or 0)) + " reviewed · " +
        str(int(summary.get("open_count", len(findings)) or 0)) + " open. These are not confirmed defects.</p>",
    ]
    if findings:
        html.append("<table><tr><th>Rule / review status</th><th>Evidence</th><th>What to check / reviewer note</th></tr>")
        for item in findings:
            if not isinstance(item, dict):
                continue
            html.append(
                "<tr><td><span class='code'>" + escape(str(item.get("code") or "")) +
                "</span><br>" + escape(str(item.get("title") or "")) +
                "<br><b>" + escape(str(item.get("review_status") or "OPEN")) + "</b></td><td>" +
                escape(str(item.get("evidence") or "")) + "</td><td>" +
                escape(str(item.get("guidance") or "")) +
                (("<br><i>Reviewer note: " + escape(str(item.get("review_note"))) + "</i>")
                 if item.get("review_note") else "") + "</td></tr>"
            )
        html.append("</table>")
    else:
        html.append(
            "<p>No prompts were generated by the configured rules. This is not proof "
            "that the photograph, installation or electrical system is correct or safe.</p>"
        )
    html.append("<p class='muted'>Threshold: OCR scores below " +
                escape(str((review.get("thresholds") or {}).get("low_ocr_confidence_below", 60))) +
                ". OCR scores are not probabilities. Verify all important results against the original photograph.</p>")
    html.append("</body></html>")
    return "".join(html)
