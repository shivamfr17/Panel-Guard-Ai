import hashlib
import io
import json
import urllib.error
from pathlib import Path

import pytest
from PIL import Image

from desktop.services.vision_review import (
    OLLAMA_CHAT_URL,
    VISION_MODEL,
    apply_vision_review_decisions,
    load_vision_review,
    render_vision_review_html,
    run_vision_review,
    vision_review_file_path,
)


class _FakeResponse:
    def __init__(self, payload):
        self.payload = payload

    def __enter__(self):
        return self

    def __exit__(self, *_args):
        return False

    def read(self, size=-1):
        payload = json.dumps(self.payload).encode("utf-8")
        return payload if size < 0 else payload[:size]


def _model_response():
    return {
        "message": {
            "content": json.dumps({
                "summary": "A label is visible near the upper-left terminal row.",
                "observations": [
                    {
                        "category": "label",
                        "observation": "A printed identifier is visible.",
                        "visual_evidence": "The characters appear on a small white marker.",
                        "visibility": "CLEAR",
                        "visible_text": "W101",
                        "follow_up": "Confirm the complete marker against the physical panel.",
                    },
                    {
                        "category": "appearance",
                        "observation": "<script>alert('x')</script>",
                        "visual_evidence": "A dark area is visible behind the label.",
                        "visibility": "UNCLEAR",
                        "visible_text": "",
                        "follow_up": "Inspect the original image at full resolution.",
                    },
                ],
            })
        }
    }


def _make_photo(tmp_path: Path) -> Path:
    image_path = tmp_path / "panel.jpg"
    Image.new("RGB", (2400, 1200), "white").save(image_path)
    return image_path


def test_vision_review_sends_only_to_local_ollama_and_reconciles_context(tmp_path):
    photo = _make_photo(tmp_path)
    original_digest = hashlib.sha256(photo.read_bytes()).hexdigest()
    ocr_path = tmp_path / "panel_ocr.json"
    ocr_path.write_text(json.dumps({
        "text": "W101\\nK1",
        "words": [{"text": "W101"}, {"text": "K1"}],
    }), encoding="utf-8")
    comparison_path = tmp_path / "panel_ocr_reference_comparison.json"
    comparison_path.write_text(json.dumps({
        "results": [{"expected_label": "W101"}, {"expected_label": "W102"}],
    }), encoding="utf-8")
    captured = {}

    def opener(request, timeout):
        captured["url"] = request.full_url
        captured["timeout"] = timeout
        captured["body"] = json.loads(request.data.decode("utf-8"))
        return _FakeResponse(_model_response())

    payload, saved = run_vision_review(
        photo, tmp_path / "results", ocr_path, comparison_path, opener=opener
    )

    assert captured["url"] == OLLAMA_CHAT_URL
    assert captured["url"].startswith("http://127.0.0.1:")
    assert captured["body"]["model"] == VISION_MODEL
    assert captured["body"]["stream"] is False
    assert captured["body"]["keep_alive"] == "0"
    assert captured["body"]["format"]["type"] == "object"
    assert captured["body"]["messages"][1]["images"]
    assert len(captured["body"]["messages"][1]["images"][0]) > 100
    assert payload["context"] == {
        "saved_ocr_supplied": True,
        "reference_comparison_supplied": True,
    }
    assert payload["observations"][0]["ocr_relation"] == "EXACT_MATCH"
    assert payload["observations"][0]["reference_relation"] == "EXACT_MATCH"
    assert payload["observations"][1]["ocr_relation"] == "NOT_APPLICABLE"
    assert payload["model_input_sha256"] == hashlib.sha256(
        _jpeg_bytes(photo)
    ).hexdigest()
    assert hashlib.sha256(photo.read_bytes()).hexdigest() == original_digest
    assert saved == vision_review_file_path(photo, tmp_path / "results")
    assert load_vision_review(saved)["model"] == VISION_MODEL


def _jpeg_bytes(path: Path) -> bytes:
    with Image.open(path) as source:
        image = source.convert("RGB")
        image.thumbnail((1600, 1600), Image.Resampling.LANCZOS)
        buffer = io.BytesIO()
        image.save(buffer, format="JPEG", quality=88, optimize=True)
        return buffer.getvalue()


def test_vision_review_html_escapes_model_text_and_shows_limitations():
    payload = {
        "summary": "A <label> may be visible.",
        "observations": [{
            "category": "appearance",
            "observation": "<script>alert(1)</script>",
            "visual_evidence": "A <dark> patch.",
            "visibility": "UNCLEAR",
            "follow_up": "Check & confirm.",
            "ocr_relation": "NOT_APPLICABLE",
            "reference_relation": "NOT_APPLICABLE",
        }],
    }

    html = render_vision_review_html(payload)

    assert "&lt;script&gt;" in html
    assert "&lt;dark&gt;" in html
    assert "<script>" not in html
    assert "cannot establish continuity" in html


def test_vision_review_rejects_unstructured_model_output(tmp_path):
    photo = _make_photo(tmp_path)

    def opener(_request, timeout):
        return _FakeResponse({"message": {"content": "not json"}})

    with pytest.raises(RuntimeError, match="structured JSON"):
        run_vision_review(photo, tmp_path / "results", opener=opener)


def test_vision_review_reports_local_ollama_unavailable(tmp_path):
    photo = _make_photo(tmp_path)

    def opener(_request, timeout):
        raise urllib.error.URLError("connection refused")

    with pytest.raises(RuntimeError, match="local Ollama"):
        run_vision_review(photo, tmp_path / "results", opener=opener)


def test_vision_review_rejects_invalid_timeout_and_image(tmp_path):
    photo = _make_photo(tmp_path)

    with pytest.raises(ValueError, match="timeout"):
        run_vision_review(photo, tmp_path / "results", timeout_seconds=0)

    with pytest.raises(FileNotFoundError):
        run_vision_review(tmp_path / "missing.jpg", tmp_path / "results")


def test_saved_vision_review_rejects_unknown_schema_version(tmp_path):
    path = tmp_path / "bad.json"
    path.write_text(json.dumps({"schema_version": 99}), encoding="utf-8")

    with pytest.raises(ValueError, match="unsupported"):
        load_vision_review(path)



def test_vision_observation_decisions_are_fingerprinted_and_attached():
    from desktop.services.vision_review import vision_observation_identity

    observation = {
        "category": "label",
        "observation": "A wire marker is visible.",
        "visual_evidence": "White marker beside the terminal row.",
        "visibility": "CLEAR",
        "visible_text": "W101",
        "follow_up": "Check marker against drawing.",
        "ocr_relation": "EXACT_MATCH",
        "reference_relation": "EXACT_MATCH",
    }
    observation_id, fingerprint = vision_observation_identity(observation, 0)
    applied = apply_vision_review_decisions(
        {"summary": "Visible marker.", "observations": [observation]},
        [{
            "observation_id": observation_id,
            "observation_fingerprint": fingerprint,
            "status": "CONFIRMED",
            "reviewer": "Shivam",
            "note": "Confirmed on the original image.",
            "reviewed_at": "2026-12-15T12:00:00+00:00",
        }],
    )
    row = applied["observations"][0]
    assert row["review_status"] == "CONFIRMED"
    assert row["reviewer"] == "Shivam"
    assert applied["human_review_summary"] == {
        "total": 1, "confirmed": 1, "dismissed": 0, "open": 0,
        "completion_percent": 100,
    }


def test_changed_visual_evidence_does_not_inherit_old_decision():
    from desktop.services.vision_review import vision_observation_identity

    original = {
        "category": "appearance",
        "observation": "A dark mark is visible.",
        "visual_evidence": "Dark mark near lower edge.",
        "visibility": "UNCLEAR",
        "visible_text": "",
        "follow_up": "Inspect the area.",
    }
    observation_id, fingerprint = vision_observation_identity(original, 0)
    updated = dict(original, visual_evidence="Dark mark near upper edge.")
    result = apply_vision_review_decisions(
        {"observations": [updated]},
        [{
            "observation_id": observation_id,
            "observation_fingerprint": fingerprint,
            "status": "CONFIRMED",
        }],
    )
    assert result["observations"][0]["review_status"] == "OPEN"
    assert result["human_review_summary"]["open"] == 1


def test_vision_review_rejects_oversized_local_model_response(tmp_path, monkeypatch):
    from desktop.services import vision_review

    photo = _make_photo(tmp_path)

    class OversizedResponse(_FakeResponse):
        def read(self, size=-1):
            return b"x" * (size + 1)

    monkeypatch.setattr(vision_review, "MAX_OLLAMA_RESPONSE_BYTES", 128)

    def opener(_request, timeout):
        return OversizedResponse({})

    with pytest.raises(RuntimeError, match="4 MB response limit"):
        run_vision_review(photo, tmp_path / "results", opener=opener)


def test_vision_review_bounds_untrusted_context_values(tmp_path):
    from desktop.services.vision_review import _build_context_prompt

    prompt, _ocr, _reference = _build_context_prompt(
        {"text": "X" * 10000, "words": [{"text": "Y" * 10000}]},
        {"results": [{"expected_label": "Z" * 10000}]},
    )
    assert len(prompt.encode("utf-8")) < 64 * 1024
    assert "X" * 241 not in prompt


def test_default_review_uses_private_model_without_server(tmp_path, monkeypatch):
    from desktop.services import local_ai
    photo = tmp_path / "panel.jpg"
    Image.new("RGB", (140, 140)).save(photo)

    def infer(name, request, timeout):
        assert name == "qwen"
        assert request["image"] and "schema" in request["prompt"]
        return _model_response()["message"]["content"]

    monkeypatch.setattr(local_ai, "run_model", infer)
    payload, path = run_vision_review(photo, tmp_path / "results")
    assert payload["review_required"]
    assert load_vision_review(path) == payload
