from desktop.services.inspection_verdict import (
    INCOMPLETE, MATCHED, NEEDS_REVIEW, NO_REFERENCE, build_verdict, verdict_text,
)


def _item(name="a.jpg", ocr=True, expected=None, matched=0, review=0, open_qc=0, errors=()):
    item = {"image_name": name, "ocr": {"json_path": "x"} if ocr else None,
            "comparison": None, "qc": {"review": {"summary": {"open_count": open_qc}}},
            "stage_errors": list(errors)}
    if expected is not None:
        item["comparison"] = {"report": {"summary": {
            "expected_count": expected, "matched_count": matched, "review_count": review}}}
    return item


def test_empty_batch_is_incomplete():
    assert build_verdict({"results": []})["status"] == INCOMPLETE


def test_all_matched():
    v = build_verdict({"results": [_item(expected=3, matched=3)]})
    assert v["status"] == MATCHED


def test_missing_label_needs_review():
    v = build_verdict({"results": [_item(expected=3, matched=2, review=1)]})
    assert v["status"] == NEEDS_REVIEW
    assert "1 expected label" in v["photos"][0]["reason"]


def test_open_qc_prompt_blocks_matched():
    v = build_verdict({"results": [_item(expected=2, matched=2, open_qc=1)]})
    assert v["status"] == NEEDS_REVIEW


def test_no_reference():
    assert build_verdict({"results": [_item()]})["status"] == NO_REFERENCE


def test_ocr_failure_is_worst():
    v = build_verdict({"results": [_item(expected=1, matched=1), _item("b.jpg", ocr=False)]})
    assert v["status"] == INCOMPLETE


def test_text_never_claims_safety():
    text = verdict_text(build_verdict({"results": [_item(expected=1, matched=1)]}))
    assert "not proof" in text


def test_empty_scan_never_claims_text_was_read():
    item = _item()
    item["ocr"]["word_count"] = 0
    assert build_verdict({"results": [item]})["status"] == INCOMPLETE
