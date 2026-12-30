from __future__ import annotations

import json
from html import escape
from pathlib import Path
from statistics import mean
from typing import Any

from desktop.services.reference_compare import normalize_label


STYLES = """
/* Match the light inspection workspace: readable text on white evidence panels. */
body { font-family: 'Segoe UI', Arial, sans-serif; color: #0F172A; background-color: #FFFFFF; font-size: 10.5pt; line-height: 1.5; margin: 10px; }
h2 { color: #0F172A; font-size: 17pt; line-height: 1.3; margin: 4px 0 8px 0; }
h3 { color: #334155; font-size: 12pt; margin: 12px 0 6px; }
p { color: #334155; margin: 5px 0 10px 0; }
.muted { color: #64748B; }
.note { color: #134E4A; background: #F0FDFA; border-left: 4px solid #0D9488; padding: 9px 11px; margin: 10px 0; }
.warning { color: #7C2D12; background: #FFF7ED; border-left: 4px solid #D97706; padding: 9px 11px; margin: 10px 0; }
.metric { color: #0F172A; background: #F8FAFC; border: 1px solid #CBD5E1; padding: 8px 9px; }
.metric-value { color: #0F172A; font-size: 18pt; font-weight: bold; }
.metric-label { color: #64748B; font-size: 9pt; }
table { color: #0F172A; background-color: #FFFFFF; border-collapse: collapse; width: 100%; margin-top: 8px; }
th { background: #F1F5F9; color: #334155; font-weight: bold; text-align: left; }
th, td { color: #334155; border-bottom: 1px solid #E2E8F0; padding: 7px 8px; vertical-align: top; }
td, th, p, li, .note, .warning { word-wrap: break-word; }
.good { color: #15803D; font-weight: bold; }
.review { color: #B45309; font-weight: bold; }
.bad { color: #B91C1C; font-weight: bold; }
.small { color: #64748B; font-size: 9.5pt; }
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
    return _document("Text found in this photograph", "Read the extracted lines and verify important labels on the image.", body)


def _ocr_line_positions(ocr_result_path: str | Path | None) -> dict[str, list[tuple[str, str]]]:
    """Return OCR line text and pixel bounds indexed by normalized line text."""
    if not ocr_result_path:
        return {}
    try:
        payload = json.loads(Path(ocr_result_path).read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError, TypeError):
        return {}
    words = payload.get("words") if isinstance(payload, dict) else None
    if not isinstance(words, list):
        return {}

    grouped: dict[tuple, list[dict]] = {}
    for word in words:
        if not isinstance(word, dict) or not str(word.get("text", "")).strip():
            continue
        key = (word.get("block", 0), word.get("paragraph", 0), word.get("line", 0))
        grouped.setdefault(key, []).append(word)

    positions: dict[str, list[tuple[str, str]]] = {}
    for line_words in grouped.values():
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
        if not text or not boxes:
            continue
        left = min(box[0] for box in boxes)
        top = min(box[1] for box in boxes)
        right = max(box[2] for box in boxes)
        bottom = max(box[3] for box in boxes)
        coordinates = f"x {left}, y {top}, w {right - left}, h {bottom - top} px"
        positions.setdefault(normalize_label(text), []).append((text, coordinates))
    return positions


def render_comparison_result_html(
    report: dict,
    report_path: str | Path | None = None,
    ocr_result_path: str | Path | None = None,
) -> str:
    """Show a short, plain-language result and explain each colour."""
    summary = report.get("summary") or {}
    expected = int(summary.get("expected_count", 0) or 0)
    matched = int(summary.get("matched_count", 0) or 0)
    review_count = int(summary.get("review_count", 0) or 0)
    extra_count = int(summary.get("unmatched_ocr_line_count", 0) or 0)

    body = (
        "<div class='note'><b>Quick result</b><br>"
        + escape(str(matched)) + " of " + escape(str(expected))
        + " expected labels were read and matched. "
        + escape(str(review_count)) + " expected labels need checking."
        + "</div><table><tr>"
    )
    body += _metric(f"{matched}/{expected}", "LABELS MATCHED")
    body += _metric(review_count, "EXPECTED LABELS TO CHECK")
    body += _metric(extra_count, "EXTRA OCR LINES")
    body += "</tr></table>"
    body += (
        "<h3>Colour guide for the photo</h3>"
        "<p><span class='good'>Green</span> = OCR line matched the reference list. "
        "<span class='bad'>Red</span> = OCR read a line that is not in the reference list. "
        "<span class='review'>Orange</span> = check the reading or location.</p>"
    )

    line_positions = _ocr_line_positions(ocr_result_path)
    rows = report.get("results") or []
    if rows:
        body += "<h3>Expected labels</h3><table><tr><th>Label in your file</th><th>Result</th><th>Text and image coordinates</th><th>What to do</th></tr>"
        for row in rows:
            found = str(row.get("status", "")) == "MATCHED"
            label = "MATCHED — found in photo text" if found else "CHECK — not read clearly"
            css = "good" if found else "review"
            matched_positions = []
            for detail in row.get("ocr_line_details") or []:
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
                matched_positions.append((str(detail.get("text") or ""), coordinates))
            if not matched_positions:
                for line in row.get("ocr_lines") or []:
                    matched_positions.extend(line_positions.get(normalize_label(line), []))
            if matched_positions:
                evidence = "<br>".join(
                    escape(text) + "<br><span class='small'>" + escape(coordinates) + "</span>"
                    for text, coordinates in matched_positions
                )
            else:
                evidence = "<span class='muted'>No OCR box available</span>"
            action = (
                "Confirm the printed label on the photograph."
                if found else
                "Look for this label yourself. OCR may have missed it; this does not prove it is absent."
            )
            if row.get("status") == "POSITION_REVIEW":
                label = "CHECK POSITION"
                action = str(row.get("note", "Verify framing and label position."))
            body += (
                "<tr><td><b>" + escape(str(row.get("expected_label", "")))
                + "</b></td><td class='" + css + "'>" + escape(label)
                + "</td><td>" + evidence + "</td><td>" + escape(action) + "</td></tr>"
            )
        body += "</table>"
    else:
        body += "<p>No expected-label comparison rows are available.</p>"

    extras = report.get("unmatched_ocr_lines") or []
    if extras:
        body += "<h3>Text read but not listed in your reference</h3><table><tr><th>Text</th><th>Image coordinates</th></tr>"
        for value in extras:
            positions = [
                detail for detail in report.get("unmatched_ocr_line_details") or []
                if isinstance(detail, dict)
                and normalize_label(detail.get("text")) == normalize_label(value)
            ]
            coordinate_values = []
            for detail in positions:
                box = detail.get("box") or {}
                try:
                    coordinate_values.append(
                        f"x {int(box['x'])}, y {int(box['y'])}, "
                        f"w {int(box['width'])}, h {int(box['height'])} px"
                    )
                except (KeyError, TypeError, ValueError):
                    continue
            if not coordinate_values:
                coordinate_values = [item[1] for item in line_positions.get(normalize_label(value), [])]
            coordinates = "<br>".join(escape(item) for item in coordinate_values)
            if not coordinates:
                coordinates = "<span class='muted'>No OCR box available</span>"
            body += (
                "<tr><td><span class='bad'>" + escape(str(value)) + "</span></td><td>"
                + coordinates + "</td></tr>"
            )
        body += "</table>"
        body += "<p class='muted'>These may be device labels, headings or OCR mistakes. Check the photograph before deciding.</p>"

    body += (
        "<div class='warning'><b>Important:</b> A green box means only that the OCR text matched "
        "a reference label. It does not prove that the physical wire is connected correctly. "
        "A red or orange box is a prompt to inspect the original photo, not proof of a defect.</div>"
    )
    if report_path:
        body += "<p class='small'>Detailed result saved locally: " + escape(Path(report_path).name) + "</p>"
    return _document("Photo comparison result", "A simple check of the text read from your photograph against your CSV or Excel list.", body)

def render_component_result_html(
    proposals: list,
    overlay_path: str | Path | None = None,
    detector_name: str | None = None,
) -> str:
    """Show detector outputs as unconfirmed visual suggestions."""
    body = f"<b>{len(proposals)} suggestions</b> &nbsp; · &nbsp; Not a safety test"
    if detector_name:
        body += " &nbsp; · &nbsp; Detection source: " + escape(str(detector_name))

    if not proposals:
        body += (
            "<div class='note'><b>No component regions were suggested.</b><br>"
            "This does not prove that components are absent. The model may not recognize "
            "small, hidden, blurred or unfamiliar parts in this photograph.</div>"
        )
    else:
        def has_conflict(item):
            return bool(item.get("breaker_candidates") if isinstance(item, dict)
                        else getattr(item, "breaker_candidates", None))

        if any(has_conflict(item) for item in proposals):
            body += (
                "<div class='warning'><b>Conflicting breaker labels</b><br>"
                "Each amber box marks one region with multiple possible types. "
                "Check the product markings on the original photo before choosing a type.</div>"
            )
        body += "<table>"
        for index, item in enumerate(proposals, start=1):
            if isinstance(item, dict):
                name = item.get("display_name", "Unknown component")
                phrase = item.get("predicted_phrase") or item.get("class_name") or detector_name or "—"
                confidence = item.get("confidence")
                coordinates = [item.get(key) for key in ("x1", "y1", "x2", "y2")]
            else:
                name = getattr(item, "display_name", "Unknown component")
                phrase = getattr(item, "predicted_phrase", "") or getattr(item, "class_name", "") or detector_name or "—"
                confidence = getattr(item, "confidence", None)
                coordinates = [getattr(item, key, None) for key in ("x1", "y1", "x2", "y2")]
            try:
                score_text = f"{float(confidence) * 100:.0f} / 100"
            except (TypeError, ValueError):
                score_text = "Not available"
            if all(value is not None for value in coordinates):
                try:
                    coordinate_text = ", ".join(f"{float(value):.0f}" for value in coordinates)
                except (TypeError, ValueError):
                    coordinate_text = "Not available"
            else:
                coordinate_text = "Not available"
            score_cell = ("Review required" if has_conflict(item)
                          else "Score " + escape(score_text))
            body += (
                "<tr><td><b>" + f"{index:02d}" + "</b></td><td><b>" + escape(str(name))
                + "</b></td><td>" + score_cell
                + "</td><td>" + escape(str(phrase)) + "</td><td>Box " + escape(coordinate_text)
                + "</td></tr>"
            )
        body += "</table>"

    body += (
        "<div class='warning'><b>Important:</b> These are model suggestions, not confirmed "
        "component detections. Verify every box on the original photograph. A model score is "
        "not a probability of correctness and cannot establish electrical safety.</div>"
    )
    if overlay_path:
        body += "<p class='small'>Annotated review image saved locally as: " + escape(Path(overlay_path).name) + "</p>"
    return "<html><head><style>" + STYLES + "</style></head><body>" + body + "</body></html>"
