from desktop.services.result_presentation import (
    render_component_result_html,
    render_comparison_result_html,
    render_ocr_result_html,
)


def test_ocr_result_is_grouped_into_readable_lines_and_flags_low_scores():
    result = {
        "text": "K1 13\nW101",
        "word_count": 3,
        "engine_version": "5.4.0",
        "words": [
            {"text": "K1", "confidence": 91, "block": 1, "paragraph": 1, "line": 1},
            {"text": "13", "confidence": 88, "block": 1, "paragraph": 1, "line": 1},
            {"text": "W101", "confidence": 43, "block": 1, "paragraph": 1, "line": 2},
        ],
    }

    html = render_ocr_result_html(result)

    assert "TEXT LINES" in html
    assert "K1 13" in html
    assert "W101" in html
    assert "Check carefully" in html
    assert "not the probability" in html


def test_ocr_result_escapes_text_from_image():
    html = render_ocr_result_html({
        "text": "<script>alert(1)</script>",
        "word_count": 0,
        "words": [],
    })

    assert "&lt;script&gt;" in html
    assert "<script>" not in html


def test_reference_result_uses_plain_language_not_internal_status_codes():
    html = render_comparison_result_html({
        "summary": {
            "expected_count": 2,
            "matched_count": 1,
            "review_count": 1,
            "unmatched_ocr_line_count": 1,
        },
        "results": [
            {"expected_label": "W101", "status": "MATCHED", "ocr_lines": ["W101"]},
            {"expected_label": "W102", "status": "NOT_FOUND_IN_OCR_REVIEW", "ocr_lines": []},
        ],
        "unmatched_ocr_lines": ["K1"],
    })

    assert "MATCHED — found in photo text" in html
    assert "CHECK — not read clearly" in html
    assert "NOT_FOUND_IN_OCR_REVIEW" not in html
    assert "does not prove it is absent" in html


def test_result_panels_use_readable_dark_theme_colours():
    from desktop.services.result_presentation import STYLES

    # The HTML is shown inside dark QTextEdit widgets. Keep all shared result
    # panels on the dark palette so CSS does not force navy text onto charcoal.
    assert "color: #E5EAF0" in STYLES
    assert "background-color: #1C2026" in STYLES
    assert "h2 { color: #F3F6F8" in STYLES
    assert "th, td { color: #DCE2E8" in STYLES
    assert ".muted { color: #A6B0BB" in STYLES
    assert ".good { color: #72D49B" in STYLES
    assert ".review { color: #F0BD5B" in STYLES
    assert ".bad { color: #FF8585" in STYLES

    ocr_html = render_ocr_result_html({
        "text": "K1 13",
        "words": [{"text": "K1", "confidence": 90, "block": 1, "paragraph": 1, "line": 1}],
    })
    comparison_html = render_comparison_result_html({"summary": {}})
    component_html = render_component_result_html([])

    for html in (ocr_html, comparison_html, component_html):
        assert "<style>" in html
        assert "color: #E5EAF0" in html
        assert "background-color: #1C2026" in html


def test_component_result_explains_when_no_suggestions_are_returned():
    html = render_component_result_html([])

    assert "No component regions were suggested" in html
    assert "does not prove that components are absent" in html
    assert "Not a safety test" in html



def test_component_result_names_detection_source_and_uses_yolo_class_label():
    html = render_component_result_html(
        [{"display_name": "Contactor", "class_name": "contactor", "confidence": 0.91}],
        detector_name="YOLO",
    )
    assert "Detection source: YOLO" in html
    assert "Contactor" in html
    assert "contactor" in html
