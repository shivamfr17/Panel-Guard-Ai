from types import SimpleNamespace
import sys

from PIL import Image

from desktop.services import component_pipeline as cp, ocr_service
from desktop.services import cable_defect_detector as cable
from desktop.services.open_vocabulary_detector import OpenVocabularyProposal


def test_extra_readings_are_mapped_without_fragments_noise_or_duplicates(monkeypatch):
    def word(label, x, y, score=95):
        return dict(text=label, confidence=score, block=1, paragraph=1, line=1,
                    box=dict(x=x, y=y, width=40, height=20))
    passes = iter([[word("K1", 850, 460)], [], [], [],
                   [word("K1", 50, 60), word("W32", 220, 100),
                    word("N7", 0, 110), word("R1", 200, 250, 71)]])
    monkeypatch.setattr(ocr_service, "_read_view", lambda image: next(passes))
    rows = ocr_service._scan_label_words(Image.new("L", (2000, 1000)))
    assert [row["text"] for row in rows] == ["K1", "W32"]
    assert rows[1]["box"]["x"] == 1020 and rows[1]["box"]["y"] == 500


def test_mirror_only_compares_same_location_without_replacing_scores():
    def fuse(x, score):
        return OpenVocabularyProposal("fuse", "fuse", "Fuse", score, x, 0, x+100, 200)
    rows = [fuse(0, .92), fuse(105, .45)]
    cp._compare_mirrors(rows, [fuse(105, .9), fuse(2, .93)])
    assert [row.confidence for row in rows] == [.92, .45]
    assert "93%" in rows[0].predicted_phrase and "View-sensitive" not in rows[0].predicted_phrase
    assert "90%" in rows[1].predicted_phrase and "View-sensitive" in rows[1].predicted_phrase


def test_grounding_honors_threshold(tmp_path, monkeypatch):
    def worker(model, request):
        assert request["confidence_threshold"] == .7
        return [["wire", .6, [0, 0, 10, 10]]]
    monkeypatch.setattr(cp, "run_model", worker)
    path = tmp_path / "test.png"
    Image.new("RGB", (200, 200)).save(path)
    assert not cp.scan_components(path, tmp_path, confidence_threshold=.7)[0]


def test_damage_visible_only_in_crop_returns_original_coordinates(tmp_path, monkeypatch):
    photo = tmp_path / "test.jpg"
    Image.new("RGB", (1200, 1000)).save(photo)
    weights = tmp_path / "test.pt"
    weights.touch()
    sizes = []
    def predict(source, **options):
        sizes.append(source.size)
        if len(sizes) != 5:
            return []
        box = SimpleNamespace(cls=[SimpleNamespace(item=lambda: 3)],
                              conf=[SimpleNamespace(item=lambda: .86)],
                              xyxy=[SimpleNamespace(tolist=lambda: [20, 30, 150, 100])])
        return [SimpleNamespace(boxes=[box])]
    model = SimpleNamespace(names=cable.DEFECT_CLASSES, predict=predict)
    monkeypatch.setitem(sys.modules, "ultralytics", SimpleNamespace(YOLO=lambda _: model))
    monkeypatch.setitem(sys.modules, "torch", SimpleNamespace())
    rows = cable.detect_cable_defects(photo, weights, detail=True)
    assert sizes == [(1200, 1000)] + [(720, 600)] * 4
    assert len(rows) == 1
    assert (rows[0].x1, rows[0].y1, rows[0].x2, rows[0].y2) == (500, 430, 630, 500)


def test_sideways_labels_preserve_upright_boxes_and_filter_noise(monkeypatch):
    def tag(text, x, y, score=95):
        return dict(text=text, confidence=score, block=1, paragraph=1, line=1,
                    box=dict(x=x, y=y, width=70, height=20))
    words = [tag("K1", 100, 100)]
    words[0]["box"].update(width=20, height=70)
    views = iter([[tag("W101", 30, 60), tag("123", 200, 240), tag("A1", 110, 675)],
                  [tag("MCB24", 50, 200), tag("W10I", 400, 720, 89), tag("R1", 300, 400, 80)]])
    monkeypatch.setattr(ocr_service, "_read_view", lambda image: next(views))
    ocr_service._add_sideways_labels(Image.new("L", (800, 500)), words)
    assert [w["text"] for w in words] == ["K1", "W101", "MCB24"]
    assert words[1]["box"] == dict(x=720, y=30, width=20, height=70)
    assert words[2]["box"] == dict(x=200, y=380, width=20, height=70)
    assert len({w["block"] for w in words}) == 3


def test_center_damage_spanning_corner_crop_edges(tmp_path, monkeypatch):
    photo = tmp_path / "panel.jpg"
    Image.new("RGB", (2000, 1500)).save(photo)
    weights = tmp_path / "pilot.pt"
    weights.touch()
    views = []

    def predict(source, **options):
        views.append(source.size)
        if len(views) == 1:
            return []
        # Original damage extends from x=650 to x=1350. Both corner views
        # truncate it. Only the centre view contains the complete region.
        coords = ([250, 400, 950, 500] if len(views) == 6 else
                  [650, 700, 1200, 800] if len(views) % 2 == 0 else [0, 700, 550, 800])
        box = SimpleNamespace(cls=[SimpleNamespace(item=lambda: 3)],
                              conf=[SimpleNamespace(item=lambda: .86)],
                              xyxy=[SimpleNamespace(tolist=lambda: coords)])
        return [SimpleNamespace(boxes=[box])]

    model = SimpleNamespace(names=cable.DEFECT_CLASSES, predict=predict)
    monkeypatch.setitem(sys.modules, "ultralytics", SimpleNamespace(YOLO=lambda _: model))
    monkeypatch.setitem(sys.modules, "torch", SimpleNamespace())
    rows = cable.detect_cable_defects(photo, weights, detail=True)
    assert views == [(2000, 1500)] + [(1200, 900)] * 5
    assert [(r.x1, r.y1, r.x2, r.y2) for r in rows] == [(650, 700, 1350, 800)]
