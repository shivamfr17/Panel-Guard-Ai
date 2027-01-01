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
