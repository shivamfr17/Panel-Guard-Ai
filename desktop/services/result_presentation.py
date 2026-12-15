from __future__ import annotations

from html import escape
from pathlib import Path
from statistics import mean
from typing import Any


STYLES = """
body { font-family: 'Segoe UI', Arial, sans-serif; color: #26394B; font-size: 10.5pt; line-height: 1.45; margin: 10px; }
h2 { color: #172B45; font-size: 17pt; line-height: 1.25; margin: 4px 0 8px 0; }
h3 { color: #203B55; font-size: 12pt; margin: 12px 0 6px; }
p { margin: 5px 0 10px 0; }
.muted { color: #687789; }
.note { background: #F2F6FA; border-left: 4px solid #5C83A8; padding: 9px 11px; margin: 10px 0; }
.warning { background: #FFF7E8; border-left: 4px solid #D69B35; padding: 9px 11px; margin: 10px 0; }
.metric { background: #F3F6F9; border: 1px solid #E1E6EC; padding: 8px 9px; }
.metric-value { color: #172B45; font-size: 17pt; font-weight: bold; }
.metric-label { color: #687789; font-size: 8.5pt; }
table { border-collapse: collapse; width: 100%; margin-top: 8px; }
th { background: #EAF0F5; color: #30465C; font-weight: bold; text-align: left; }
th, td { border-bottom: 1px solid #E1E6EC; padding: 7px 8px; vertical-align: top; }
td, th, p, li, .note, .warning { word-wrap: break-word; }
.good { color: #176B48; font-weight: bold; }
.review { color: #9A6410; font-weight: bold; }
.bad { color: #A33B35; font-weight: bold; }
.small { color: #687789; font-size: 9pt; }
"""


def _document(title: str, intro: str, content: str) -> str:
    return (
        "<html><head><meta charset='utf-8'><style>" + STYLES
        + "</style></head><body><h2>" + escape(title) + "</h2><p class='muted'>"
        + escape(intro) + "</p>" + content + "</body></html>"
    )


def _metric(value: Any, label: str) -> str:
    return (
        "<td class='metric'><div class='metric-value'>" + escape(str(value))
        + "</div><div class='metric-label'>" + escape(label) + "</div></td>"
    )


def render_ocr_result_html(result: dict) -> str:
    """Turn structured OCR words into a human-readable line review."""
    words = result.get("words") or []
    grouped: dict[tuple, list[dict]] = {}
    order: list[tuple] = []
    for word in words:
        if not isinstance(word, dict):
            continue
        text = str(word.get("text", "")).strip()
        if not text:
            continue
        key = (word.get("block", 0), word.get("paragraph", 0), word.get("line", 0))
        if key not in grouped:
            grouped[key] = []
            order.append(key)
        grouped[key].append(word)

    lines: list[tuple[str, float | None]] = []
    for key in order:
        items = grouped[key]
        text = " ".join(str(item.get("text", "")).strip() for item in items).strip()
        scores = []
        for item in items:
            try:
                score = float(item.get("confidence"))
                if 0 <= score <= 100:
                    scores.append(score)
            except (TypeError, ValueError):
                continue
        lines.append((text, mean(scores) if scores else None))

    if not lines:
        raw_text = str(result.get("text", "")).strip()
        lines = [(line.strip(), None) for line in raw_text.splitlines() if line.strip()]

    low_confidence = sum(score is not None and score < 60 for _, score in lines)
    word_count = int(result.get("word_count", len(words)) or 0)
    body = "<table><tr>"
    body += _metric(len(lines), "TEXT LINES")
    body += _metric(word_count, "WORDS READ")
    body += _metric(low_confidence, "LINES TO CHECK CAREFULLY")
    body += "</tr></table>"

    if not lines:
        body += "<div class='warning'><b>No readable text was found.</b><br>"
        body += "Try a sharper, closer, well-lit photograph with labels facing the camera.</div>"
    else:
        body += "<table><tr><th style='width:7%'>Line</th><th>Text read from photo</th>"
        body += "<th style='width:22%'>OCR engine score</th><th style='width:22%'>Review</th></tr>"
        for index, (text, score) in enumerate(lines, start=1):
            if score is None:
                score_text, review, css = "Not available", "Check against photo", "review"
            else:
                score_text = f"{score:.0f} / 100"
                if score < 60:
                    review, css = "Check carefully", "bad"
                elif score < 80:
                    review, css = "Review on photo", "review"
                else:
                    review, css = "Verify on photo", "good"
            body += (
                "<tr><td>" + str(index) + "</td><td><b>" + escape(text)
                + "</b></td><td>" + escape(score_text) + "</td><td class='"
                + css + "'>" + escape(review) + "</td></tr>"
            )
        body += "</table>"

    body += (
        "<div class='warning'><b>Important:</b> The OCR score is the engine's reading signal, "
        "not the probability that the text is correct. Check every important wire or device label "
        "against the original photograph. OCR does not verify wiring, connectivity or electrical safety.</div>"
    )
    engine = result.get("engine_version")
    if engine:
        body += "<p class='small'>OCR engine: Tesseract " + escape(str(engine)) + "</p>"
    return _document("Text found in this photograph", "Read the extracted lines and verify important labels on the image.", body)


def render_comparison_result_html(report: dict, report_path: str | Path | None = None) -> str:
    """Present reference matches as review outcomes, never as confirmed defects."""
    summary = report.get("summary") or {}
    expected = int(summary.get("expected_count", 0) or 0)
    matched = int(summary.get("matched_count", 0) or 0)
    review_count = int(summary.get("review_count", 0) or 0)
    body = "<table><tr>"
    body += _metric(f"{matched} / {expected}", "EXPECTED LABELS FOUND IN OCR")
    body += _metric(review_count, "LABELS TO REVIEW")
    body += _metric(summary.get("unmatched_ocr_line_count", 0), "OTHER OCR LINES")
    body += "</tr></table>"

    rows = report.get("results") or []
    if rows:
        body += "<table><tr><th>Reference label</th><th>Result</th><th>OCR text found</th></tr>"
        for row in rows:
            found = str(row.get("status", "")) == "MATCHED"
            label = "Found in OCR" if found else "Not found — check photo"
            css = "good" if found else "review"
            ocr_text = " / ".join(str(value) for value in (row.get("ocr_lines") or [])) or "—"
            body += (
                "<tr><td><b>" + escape(str(row.get("expected_label", "")))
                + "</b></td><td class='" + css + "'>" + escape(label)
                + "</td><td>" + escape(ocr_text) + "</td></tr>"
            )
        body += "</table>"
    else:
        body += "<p>No comparison rows are available.</p>"

    extras = report.get("unmatched_ocr_lines") or []
    if extras:
        body += "<h3>Other text read from the photograph</h3><ul>"
        body += "".join("<li>" + escape(str(value)) + "</li>" for value in extras)
        body += "</ul>"

    body += (
        "<div class='warning'><b>How to read this:</b> “Not found” means the OCR text did not "
        "match the reference list exactly. It may be an OCR or photo-quality issue; it does "
        "not mean a wire or component is physically missing. Confirm each result on the image.</div>"
    )
    if report_path:
        body += "<p class='small'>Detailed data saved locally as: " + escape(Path(report_path).name) + "</p>"
    return _document("Reference check", "A side-by-side check of the labels in your reference file and the text read by OCR.", body)


def render_component_result_html(proposals: list, overlay_path: str | Path | None = None) -> str:
    """Show detector outputs as unconfirmed visual suggestions."""
    body = "<table><tr>"
    body += _metric(len(proposals), "SUGGESTIONS")
    body += _metric("Human review", "CONFIRMATION")
    body += _metric("Not a safety test", "SCOPE")
    body += "</tr></table>"

    if not proposals:
        body += (
            "<div class='note'><b>No component regions were suggested.</b><br>"
            "This does not prove that components are absent. The model may not recognize "
            "small, hidden, blurred or unfamiliar parts in this photograph.</div>"
        )
    else:
        body += "<table><tr><th>Suggested component</th><th>Model phrase</th><th>Model score</th><th>Next step</th></tr>"
        for item in proposals:
            if isinstance(item, dict):
                name = item.get("display_name", "Unknown component")
                phrase = item.get("predicted_phrase", "")
                confidence = item.get("confidence")
            else:
                name = getattr(item, "display_name", "Unknown component")
                phrase = getattr(item, "predicted_phrase", "")
                confidence = getattr(item, "confidence", None)
            try:
                score_text = f"{float(confidence) * 100:.0f} / 100"
            except (TypeError, ValueError):
                score_text = "Not available"
            body += (
                "<tr><td><b>" + escape(str(name)) + "</b></td><td>" + escape(str(phrase))
                + "</td><td>" + escape(score_text)
                + "</td><td class='review'>Confirm on photo</td></tr>"
            )
        body += "</table>"

    body += (
        "<div class='warning'><b>Important:</b> These are model suggestions, not confirmed "
        "component detections. Verify every box on the original photograph. A model score is "
        "not a probability of correctness and cannot establish electrical safety.</div>"
    )
    if overlay_path:
        body += "<p class='small'>Annotated review image saved locally as: " + escape(Path(overlay_path).name) + "</p>"
    return _document("Component suggestions", "Possible regions noticed by the optional vision model.", body)
