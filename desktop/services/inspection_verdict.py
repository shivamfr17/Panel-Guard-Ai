"""Plain-language overall result for a finished batch inspection.

The verdict only summarises what the local OCR, reference comparison and QC
rules found. It never claims that wiring or electrical safety is correct.
"""
from __future__ import annotations

from typing import Any

MATCHED = "MATCHED"
NEEDS_REVIEW = "NEEDS_REVIEW"
INCOMPLETE = "INCOMPLETE"
NO_REFERENCE = "NO_REFERENCE"

_RANK = {MATCHED: 0, NO_REFERENCE: 1, NEEDS_REVIEW: 2, INCOMPLETE: 3}


def _count(value: Any) -> int:
    try:
        return max(0, int(value or 0))
    except (TypeError, ValueError):
        return 0


def _photo_status(item: dict) -> tuple[str, str]:
    """Return (status, short reason) for one photograph's batch result."""
    if item.get("ocr") is None:
        return INCOMPLETE, "text could not be read"
    if item["ocr"].get("word_count") == 0:
        return INCOMPLETE, "no clear labels found. Try a closer photo"
    comparison = item.get("comparison")
    qc = (item.get("qc") or {}).get("review") or {}
    open_findings = _count((qc.get("summary") or {}).get("open_count"))
    stage_errors = bool(item.get("stage_errors"))
    if comparison is None:
        if stage_errors:
            return INCOMPLETE, "a check did not finish"
        return NO_REFERENCE, "no reference list to compare with"
    summary = (comparison.get("report") or {}).get("summary") or {}
    expected = _count(summary.get("expected_count"))
    matched = _count(summary.get("matched_count"))
    review = _count(summary.get("review_count"))
    if stage_errors:
        return INCOMPLETE, "a check did not finish"
    if expected == 0:
        return NO_REFERENCE, "the reference list has no labels"
    if matched == expected and review == 0 and open_findings == 0:
        return MATCHED, "all expected labels were read"
    parts = []
    if review or matched < expected:
        parts.append(f"{expected - matched} expected label(s) not matched")
    if open_findings:
        parts.append(f"{open_findings} open review prompt(s)")
    return NEEDS_REVIEW, ", ".join(parts) or "needs a person to check"


def build_verdict(batch: dict) -> dict:
    """Combine all photographs into one headline, details and next steps."""
    results = [row for row in (batch.get("results") or []) if isinstance(row, dict)]
    if not results:
        return {
            "status": INCOMPLETE,
            "headline": "Nothing to report yet",
            "details": [],
            "next_steps": ["Import photographs, then run the full inspection."],
            "photos": [],
        }

    photos = []
    for item in results:
        status, reason = _photo_status(item)
        photos.append({
            "name": str(item.get("image_name") or item.get("image_path") or "photo"),
            "status": status,
            "reason": reason,
        })
    overall = max((p["status"] for p in photos), key=lambda s: _RANK[s])
    total = len(photos)
    counts = {s: sum(p["status"] == s for p in photos) for s in _RANK}

    headlines = {
        MATCHED: "All expected labels matched",
        NEEDS_REVIEW: "Needs your review",
        INCOMPLETE: "Inspection incomplete",
        NO_REFERENCE: "Text read, nothing to compare with",
    }
    next_steps = {
        MATCHED: ["Quickly confirm key labels on the original photographs before signing off."],
        NEEDS_REVIEW: [
            "Open the Marked result and check every orange and red label on the photo.",
            "Mark each review prompt as reviewed once you have checked it.",
        ],
        INCOMPLETE: [
            "Check the Tesseract status in Settings, or retake blurry photographs.",
            "Run the full inspection again after fixing the problem.",
        ],
        NO_REFERENCE: ["Select a CSV or XLSX reference list, then run the full inspection again."],
    }
    details = [
        f"{counts[MATCHED]} of {total} photograph(s) fully matched.",
    ]
    for photo in photos:
        if photo["status"] != MATCHED:
            details.append(f"{photo['name']}: {photo['reason']}.")
    return {
        "status": overall,
        "headline": headlines[overall],
        "details": details,
        "next_steps": next_steps[overall],
        "photos": photos,
    }


def verdict_text(verdict: dict) -> str:
    """One short block of text for the status line."""
    steps = " ".join(verdict.get("next_steps") or [])
    return (
        f"{verdict['headline']}. " + " ".join(verdict.get("details", [])[:3])
        + (" Next: " + steps if steps else "")
        + " This is a reading check, not proof of correct wiring or electrical safety."
    )
