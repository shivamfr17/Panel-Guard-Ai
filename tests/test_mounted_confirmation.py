from collections import Counter
import json

from PIL import Image
import pytest

from desktop.services.open_vocabulary_detector import OpenVocabularyProposal
from scripts import evaluate_mounted_confirmation as check


def box(label="mcb", score=0.9, x=0, end=100):
    return OpenVocabularyProposal(label, label, label, score, x, 0, end, 100)


def test_same_class_support_is_one_to_one_and_does_not_change_the_detection():
    left = box(score=0.8)
    right = box(score=0.95, x=20, end=120)
    checked = check.pair([left, right], [box("rcbo"), box(score=0.4, x=10, end=110)])
    assert [p.confirmed for p in checked] == [True, False]
    assert checked[0].x1 == right.x1 and checked[0].confidence == right.confidence
    assert checked[0].support_iou == pytest.approx(90 / 110)
    assert check.pair([], [left]) == []


def test_overlap_boundary_and_failed_support_do_not_consume_other_matches():
    checked = check.pair([box(score=0.95, end=54), box(score=0.9, end=55)], [box()])
    assert [p.confirmed for p in checked] == [False, True]
    assert not check.pair([box()], [box("rcbo")])[0].confirmed


def test_second_inference_only_runs_on_nonempty_images():
    calls = Counter()
    frame = Image.new("RGB", (80, 110))
    sizes = []

    def infer(image, size):
        assert image is frame
        sizes.append(size)
        return [] if len(sizes) == 1 else [box()]

    assert check.check(frame, infer, calls) == []
    assert check.check(frame, infer, calls)[0].confirmed
    assert sizes == [352, 352, 448]
    assert calls == {"primary": 2, "secondary": 1}


def test_suppression_precedes_confirmation_and_tile_offsets_survive(monkeypatch):
    # A lower-confidence overlapping tile must not reappear after rejection.
    monkeypatch.setattr(check.cabinet, "grid", lambda w, h: [(5, 0, 180, 100)])
    frame = Image.new("RGB", (200, 100))
    full = check.pair([box(x=15, end=115)], [])
    def detect(crop):
        return check.pair([box(score=0.8, x=10, end=110)], [box(x=10, end=110)])
    tile, = check.cabinet.scan_tiles(frame, detect)
    assert tile.confirmed and tile.x1 == 15 and tile.x2 == 115
    kept = check._deduplicate_proposals([*full, tile])
    assert kept == full
    report = check.compare([("frame", [box(x=15, end=115)], kept, {})])
    assert report["original"]["counts"]["tp"] == 1
    assert report["confirmed"]["counts"]["fn"] == 1


def test_mismatched_weights_and_reference_counts_stop_the_comparison(tmp_path):
    bad = tmp_path / "wrong.pt"
    bad.write_bytes(b"not the recorded checkpoint")
    with pytest.raises(ValueError, match="checkpoint"):
        check.run(bad, tmp_path, tmp_path)
    with pytest.raises(ValueError, match="First pass"):
        check.compare([], {"counts": {}})


def test_replay_rejects_changed_cabinet_predictions(monkeypatch):
    view = dict(name="sample", region=[0, 0, 100, 100], boxes=[])
    monkeypatch.setattr(check.cabinet, "load_image", lambda *args: Image.new("RGB", (100, 100)))
    monkeypatch.setattr(check.cabinet, "grid", lambda w, h: [])
    prior = {"sample": {"single": {"predictions": []}}}
    with pytest.raises(ValueError, match="sample"):
        check.cabinet_set([{"views": [view]}], None, lambda image, size: [box()], prior)


def test_published_confirmation_scores_replay_from_saved_cabinet_boxes():
    prior = json.loads(check.REFERENCE.read_text(encoding="utf-8"))
    report = json.loads(check.REFERENCE.with_name("mounted_confirmation.json").read_text(encoding="utf-8"))
    assert report["checkpoint"] == prior["training"]["checkpoint_sha256"]
    assert report["cabinet_manifest"] == check.cabinet.MANIFEST_HASH
    assert report["mounted_manifest"] == check.mounted_breakers.DIGEST
    assert report["confirmation_iou"] == check.OVERLAP
    assert report["second_size"] == check.SECOND_SIZE

    for key in ("validation", "test", "breakers", "controls"):
        result = report[key]
        assert result["original"] == prior["specialist"][key]
        assert result["calls"]["secondary"] <= result["calls"]["primary"]
        for stage in ("original", "confirmed"):
            counts = result[stage]["counts"]
            assert counts["tp"] + counts["fn"] == result["original"]["targets"]
        for metric in ("tp", "fp"):
            assert result["confirmed"]["counts"][metric] <= result["original"]["counts"][metric]

    for group, photos, saved in (
        ("cabinet", check.cabinet.load_holdout(), prior["specialist_views"]),
        ("additional", check.mounted_breakers.load()["test"], prior["additional_test"]["specialist"]["views"]),
    ):
        data = report[group]
        views = {v["name"]: v for photo in photos for v in photo["views"]}
        assert views.keys() == data["decisions"].keys() == saved.keys()
        assert data["calls"]["primary"] == sum(1 + v["tiles"] for v in saved.values())
        for mode in ("single", "combined"):
            rows = []
            for name, view in views.items():
                x, y = view["region"][:2]
                decisions = data["decisions"][name][mode]
                predictions = saved[name][mode]["predictions"]
                assert len(decisions) == len(predictions)
                checked = []
                for p, decision in zip(predictions, decisions):
                    a, b, r, bottom = p["xyxy"]
                    item = check.CheckedBox("", p["label"], "", p["confidence"],
                                            a-x, b-y, r-x, bottom-y,
                                            support_iou=decision["support_iou"])
                    assert item.confirmed == decision["keep"]
                    checked.append(item)
                rows.append((name, check.cabinet.targets(view), checked, {}))
            replay = check.compare(rows)
            for stage in replay.values():
                stage["by_label"].pop("rcd")
            assert replay == data[mode]


def test_review_rebases_a_nonzero_crop_and_separates_rejected_boxes(tmp_path):
    from scripts import review_mounted_confirmation as review
    view = dict(region=[120, 30, 320, 150], boxes=[["mcb", 130, 50, 155, 130]])
    source = Image.new("RGB", (350, 200), "white")
    records = [dict(label="mcb", xyxy=[130, 50, 155, 130]),
               dict(label="rcbo", xyxy=[225, 60, 270, 125])]
    flags = [dict(keep=True), dict(keep=False)]
    review.render(source, view, records, flags, tmp_path / "source.jpg", tmp_path)
    for file, color, x, other in [("reference", review.EXPECTED, 10, 105),
                                  ("supported", review.COMPONENT, 10, 105),
                                  ("rejected", review.BREAKER_REVIEW, 105, 10)]:
        with Image.open(tmp_path / (file + ".png")) as image:
            assert image.size == (200, 120)
            assert image.getpixel((x, 60)) == color
            assert image.getpixel((other, 60)) == (255, 255, 255)
    assert source.getpixel((130, 90)) == (255, 255, 255)
    with pytest.raises(ValueError, match="counts"):
        list(review.review_boxes(view, records, flags[:1]))


def test_review_protects_existing_output_and_input_cache(tmp_path):
    from scripts import review_mounted_confirmation as review
    cache = tmp_path / "inputs"
    with pytest.raises(ValueError, match="outside"):
        review.review(cache, cache, cache / "overlays")
    with pytest.raises(FileExistsError):
        review.review(cache, cache, tmp_path)


def test_reference_cannot_be_reordered_without_invalidating_decisions(monkeypatch, tmp_path):
    path = tmp_path / "changed.json"
    path.write_text("{}")
    monkeypatch.setattr(check, "REFERENCE", path)
    with pytest.raises(ValueError, match="prediction order"):
        check.load_reference()
