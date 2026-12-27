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
