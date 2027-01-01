import pytest
from PIL import Image

from desktop.services import component_pipeline


def test_component_scan_uses_grounding_and_writes_overlay(tmp_path, monkeypatch):
    image = tmp_path / "panel.jpg"
    Image.new("RGB", (160, 160)).save(image)

    def infer(name, request):
        assert name == "grounding"
        assert request["path"] == str(image)
        assert "wire" in request["prompt"].lower()
        return [["cut wire", 0.86, [2, 3, 80, 90]]]

    monkeypatch.setattr(component_pipeline, "run_model", infer)
    rows, overlay, detector = component_pipeline.scan_components(image, tmp_path / "results")
    assert detector == "Grounding DINO"
    assert overlay.is_file()
    assert rows[0].class_name == "cut_wire"
    assert rows[0].review_required


def test_component_scan_rejects_missing_photo(tmp_path):
    with pytest.raises(FileNotFoundError, match="Image not found"):
        component_pipeline.scan_components(tmp_path / "missing.jpg", tmp_path / "results")


def test_wire_pass_is_requested_separately(tmp_path, monkeypatch):
    image = tmp_path / "photo.png"
    Image.new("RGB", (160, 160)).save(image)

    def infer(name, request):
        assert name == "grounding"
        assert "burn mark" not in request["prompt"].lower()
        for term in ("burn mark", "cut wire", "damaged wire insulation", "exposed conductor"):
            assert term in request["wire_prompt"]
        return [["burn mark", 0.5, [10, 10, 20, 20]]]

    monkeypatch.setattr(component_pipeline, "run_model", infer)
    rows, _, _ = component_pipeline.scan_components(image, tmp_path)
    assert rows[0].class_name == "burn_mark"
    assert rows[0].review_required


def test_yolo_wire_review_is_explicitly_unavailable(tmp_path, monkeypatch):
    image = tmp_path / "photo.png"
    Image.new("RGB", (160, 160)).save(image)
    weights = tmp_path / "trained.pt"
    weights.touch()
    monkeypatch.setenv("PANEL_GUARD_YOLO_MODEL", str(weights))

    with pytest.raises(RuntimeError, match="Defect detection is unavailable"):
        component_pipeline.scan_components(
            image, tmp_path, engine="yolo", wire_review=True
        )


def test_yolo_never_silently_substitutes_another_engine(tmp_path, monkeypatch):
    image = tmp_path / "panel.png"
    Image.new("RGB", (160, 160)).save(image)
    weights = tmp_path / "trained.pt"
    monkeypatch.setenv("PANEL_GUARD_YOLO_MODEL", str(weights))

    def infer(name, request):
        assert name == "yolo"
        assert request["weights"] == str(weights.resolve())
        assert request["path"] == str(image.resolve())
        assert request["confidence_threshold"] == 0.35
        assert request["image_size"] == 352
        return [["mcb", 0.7, [5, 5, 60, 60]]]

    monkeypatch.setattr(component_pipeline, "run_model", infer)
    with pytest.raises(FileNotFoundError, match="weights missing"):
        component_pipeline.scan_components(image, tmp_path, engine="yolo")
    weights.touch()
    rows, overlay, detector = component_pipeline.scan_components(image, tmp_path, engine="yolo")
    assert detector == "Panel YOLO"
    assert rows[0].class_name == "mcb" and rows[0].review_required
    assert overlay.is_file()


def test_yolo_proposals_are_filtered_to_trained_classes(tmp_path, monkeypatch):
    image = tmp_path / "panel.png"
    Image.new("RGB", (160, 160)).save(image)
    weights = tmp_path / "trained.pt"
    weights.touch()
    provenance = tmp_path / "panel_components.provenance.json"
    provenance.write_text(
        '{"trained_classes":["fuse"]}',
        encoding="utf-8",
    )
    monkeypatch.setenv("PANEL_GUARD_YOLO_MODEL", str(weights))
    monkeypatch.setattr(
        component_pipeline,
        "run_model",
        lambda *_: [
            ["fuse", 0.91, [5, 5, 60, 60]],
            ["mcb", 0.88, [70, 5, 120, 60]],
            ["fuse", 0.84, [8, 8, 58, 58]],
        ],
    )

    rows, _, _ = component_pipeline.scan_components(
        image, tmp_path, engine="yolo", confidence_threshold=0.35
    )

    assert [row.class_name for row in rows] == ["fuse"]


def test_defect_scan_reports_missing_checkpoint(tmp_path, monkeypatch):
    image = tmp_path / "photo.png"
    Image.new("RGB", (160, 160)).save(image)
    missing = tmp_path / "missing-defect.pt"
    monkeypatch.setenv("PANEL_GUARD_DEFECT_MODEL", str(missing))

    with pytest.raises(FileNotFoundError, match="Defect detection is unavailable"):
        component_pipeline.scan_defects(image, tmp_path)


def test_damage_and_wire_boxes_preserve_photo(tmp_path, monkeypatch):
    from desktop.services.marked_image import COMPONENT, WIRE, DAMAGE

    path = tmp_path / "photo.png"
    Image.new("RGB", (640, 480), "white").save(path)
    original = path.read_bytes()
    monkeypatch.setattr(component_pipeline, "run_model", lambda *_: [
        ["fuse", 0.9, [15, 75, 95, 145]],
        ["wire", 0.9, [125, 75, 215, 145]],
        ["damaged wire", 0.8, [245, 75, 320, 145]],
        ["burn mark", 0.6, [350, 75, 420, 145]],
    ])
    rows, result, _ = component_pipeline.scan_components(path, tmp_path)
    assert [item.class_name for item in rows] == ["fuse", "wire", "damaged_wire", "burn_mark"]
    assert path.read_bytes() == original
    with Image.open(result) as marked:
        assert marked.size == (640, 480)
        assert [marked.getpixel((x, 110)) for x in [15, 125, 245, 350]] == [
            COMPONENT, WIRE, DAMAGE, DAMAGE,
        ]


def test_yolo_reads_provenance_once_per_scan(tmp_path, monkeypatch):
    image = tmp_path / "panel.png"
    Image.new("RGB", (160, 160)).save(image)
    weights = tmp_path / "trained.pt"
    weights.touch()
    monkeypatch.setenv("PANEL_GUARD_YOLO_MODEL", str(weights))
    calls = []

    def trained_classes(path):
        calls.append(path)
        return {"fuse"}

    monkeypatch.setattr(component_pipeline, "_trained_yolo_classes", trained_classes)
    monkeypatch.setattr(component_pipeline, "run_model", lambda *_: [
        ["fuse", 0.91, [5, 5, 40, 40]],
        ["fuse", 0.89, [60, 60, 100, 100]],
        ["mcb", 0.95, [110, 110, 150, 150]],
    ])
    rows, overlay, _ = component_pipeline.scan_components(image, tmp_path, engine="yolo")
    assert calls == [weights.resolve()]
    assert [row.class_name for row in rows] == ["fuse", "fuse"]
    assert overlay.is_file()


def test_cable_review_shows_eight_labels_and_marks_damage(tmp_path, monkeypatch):
    from desktop.services.cable_defect_detector import DEFECT_CLASSES
    from desktop.services.marked_image import DAMAGE

    photo = tmp_path / "closeup.png"
    Image.new("RGB", (1000, 400), "white").save(photo)
    weights = tmp_path / "cable_pilot.pt"
    weights.touch()
    monkeypatch.setenv("PANEL_GUARD_DEFECT_MODEL", str(weights))

    def infer(name, request):
        assert name == "defects"
        assert request["weights"] == str(weights)
        assert request["image_size"] == 640
        assert request["confidence_threshold"] == 0.35
        return [[label, 0.8, [10+i*120, 90, 100+i*120, 250]]
                for i, label in enumerate(DEFECT_CLASSES)]

    monkeypatch.setattr(component_pipeline, "run_model", infer)
    rows, output, title = component_pipeline.scan_defects(photo, tmp_path)
    assert "experimental" in title
    assert [row.class_name for row in rows] == DEFECT_CLASSES
    for item in rows:
        assert any(word in item.display_name.lower() for word in ("wire", "cable", "insulation"))
        assert item.review_required
    with Image.open(output) as overlay:
        for i in range(8):
            assert overlay.getpixel((10+i*120, 150)) == DAMAGE


def test_yolo_conflict_marks_one_region_and_preserves_candidates(tmp_path, monkeypatch):
    import json
    from desktop.services.marked_image import BREAKER_REVIEW
    from desktop.services.result_presentation import render_component_result_html

    photo = tmp_path / "panel.png"
    Image.new("RGB", (480, 320), "white").save(photo)
    original = photo.read_bytes()
    weights = tmp_path / "model.pt"
    weights.touch()
    monkeypatch.setenv("PANEL_GUARD_YOLO_MODEL", str(weights))
    monkeypatch.setattr(component_pipeline, "run_model", lambda *_: [
        ["rcbo", 0.41, [54, 30, 221, 282]],
        ["rcd", 0.72, [50, 30, 220, 280]],
        ["rcd", 0.48, [51, 30, 223, 282]],
        ["mcb", 0.55, [245, 30, 355, 280]],
    ])
    rows, marked, detector = component_pipeline.scan_components(photo, tmp_path, engine="yolo")
    assert [r.class_name for r in rows] == ["unknown_component", "mcb"]
    conflict = rows[0]
    assert conflict.review_required and conflict.confidence is None
    assert (conflict.x1, conflict.y1, conflict.x2, conflict.y2) == (50, 30, 221, 282)
    assert photo.read_bytes() == original
    with Image.open(marked) as im:
        assert im.getpixel((50, 155)) == BREAKER_REVIEW
        assert im.getpixel((54, 155)) == (255, 255, 255)
    saved = json.loads(json.dumps([row.to_dict() for row in rows]))
    choices = saved[0]["breaker_candidates"]
    assert [(c["class_name"], c["confidence"], c["x1"]) for c in choices] == [
        ("rcd", 0.72, 50), ("rcbo", 0.41, 54)]
    html = render_component_result_html(rows, marked, detector)
    assert render_component_result_html(saved, marked, detector) == html
    assert "Conflicting breaker labels" in html and "RCD 72% / RCBO 41%" in html
    assert "Review required" in html and "Score 55 / 100" in html


def test_breaker_review_requires_pairwise_overlap_and_distinct_types():
    def item(label, left, score):
        return component_pipeline.OpenVocabularyProposal(
            label, label, label, score, left, 0, left + 100, 100)

    # The middle box overlaps both neighbors by 82%, but the outer two
    # overlap by only 67%. Do not form a chain across separate regions.
    raw = [item("mcb", 10, 0.93), item("mccb", 0, 0.8), item("rcbo", 20, 0.7),
           item("fuse", 10, 0.65), item("rcd", 100, 0.6)]
    scored = component_pipeline._deduplicate_proposals(raw)
    grouped = component_pipeline._group_breaker_conflicts(scored)
    assert scored == raw
    assert grouped[0].breaker_candidates == tuple(raw[:2])
    assert grouped[1:] == raw[2:]
    triple = component_pipeline._group_breaker_conflicts(raw[:2] + [item("rcbo", 5, 0.7)])
    assert len(triple) == 1 and len(triple[0].breaker_candidates) == 3


def test_untrained_breaker_cannot_trigger_review(tmp_path, monkeypatch):
    photo = tmp_path / "panel.png"
    Image.new("RGB", (240, 240)).save(photo)
    weights = tmp_path / "model.pt"
    weights.touch()
    monkeypatch.setenv("PANEL_GUARD_YOLO_MODEL", str(weights))
    monkeypatch.setattr(component_pipeline, "_trained_yolo_classes", lambda _: {"rcbo"})
    monkeypatch.setattr(component_pipeline, "run_model", lambda *_: [
        ["rcd", 0.91, [20, 20, 200, 200]], ["rcbo", 0.74, [20, 20, 200, 200]]])
    rows, _, _ = component_pipeline.scan_components(photo, tmp_path, engine="yolo")
    assert [row.class_name for row in rows] == ["rcbo"]


def test_component_override_uses_its_own_class_list(tmp_path, monkeypatch):
    import hashlib
    import json

    weights = tmp_path / "breakers.pt"
    weights.write_bytes(b"test")
    (tmp_path / "panel_components.provenance.json").write_text('{"trained_classes":["fuse"]}')
    weights.with_suffix(".provenance.json").write_text(json.dumps({
        "trained_classes": ["rcbo"], "sha256": hashlib.sha256(b"test").hexdigest()
    }))
    monkeypatch.setenv("PANEL_GUARD_YOLO_MODEL", str(weights))
    photo = tmp_path / "cabinet.jpg"
    Image.new("RGB", (80, 80)).save(photo)
    calls = []

    def predict(*args):
        calls.append(args)
        return [["rcbo", 0.9, [5, 5, 65, 65]], ["fuse", 0.7, [5, 5, 65, 65]]]

    monkeypatch.setattr(component_pipeline, "run_model", predict)
    rows, _, _ = component_pipeline.scan_components(photo, tmp_path, engine="yolo")
    assert [row.class_name for row in rows] == ["rcbo"]
    weights.write_bytes(b"changed")
    with pytest.raises(RuntimeError, match="do not match"):
        component_pipeline.scan_components(photo, tmp_path, engine="yolo")
    assert len(calls) == 1


@pytest.mark.parametrize("report", ["{", "[]", "{}", '{"trained_classes":[]}',
                                    '{"trained_classes":["invalid"]}', '{"trained_classes":[{}]}'])
def test_invalid_metadata_does_not_silently_enable_all_classes(tmp_path, report):
    weights = tmp_path / "panel_components.pt"
    weights.with_suffix(".provenance.json").write_text(report)
    with pytest.raises(RuntimeError, match="metadata"):
        component_pipeline._trained_yolo_classes(weights)
