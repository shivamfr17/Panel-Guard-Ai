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


def test_result_panels_use_the_light_inspection_workspace_palette():
    from desktop.services.result_presentation import STYLES

    assert "color: #0F172A" in STYLES
    assert "background-color: #FFFFFF" in STYLES
    assert "h2 { color: #0F172A" in STYLES
    assert "th, td { color: #334155" in STYLES
    assert ".muted { color: #64748B" in STYLES
    assert ".good { color: #15803D" in STYLES
    assert ".review { color: #B45309" in STYLES
    assert ".bad { color: #B91C1C" in STYLES

    ocr_html = render_ocr_result_html({
        "text": "K1 13",
        "words": [{"text": "K1", "confidence": 90, "block": 1, "paragraph": 1, "line": 1}],
    })
    comparison_html = render_comparison_result_html({"summary": {}})
    component_html = render_component_result_html([])

    for html in (ocr_html, comparison_html, component_html):
        assert "<style>" in html
        assert "color: #0F172A" in html
        assert "background-color: #FFFFFF" in html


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
