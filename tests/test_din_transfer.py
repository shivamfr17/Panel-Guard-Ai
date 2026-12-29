from collections import Counter
from hashlib import sha256
from io import BytesIO
import random

from PIL import Image
import pytest

from scripts import evaluate_din_transfer as evaluation
from scripts import fetch_cable_pilot as files
from scripts import train_din_transfer as din


def test_new_groups_and_targets_remain_separate():
    data = din.load()
    assert len(data["train"]) == 7
    assert len(data["test"]) == 2
    for split, expected in (("train", 11), ("test", 13)):
        views = [v for p in data[split] for v in p["views"]]
        assert Counter(box[0] for v in views for box in v["boxes"]) == {"mcb": expected}
        assert sum(not view["boxes"] for view in views) == 1
    assert {p["cabinet"] for p in data["test"]} == {"ge_oblique", "meter_pair"}


def test_refuses_existing_photos_and_cross_split_cabinets():
    data = din.load()
    prior = din.mounted.load()["test"][0]
    train, test = data["train"][0], data["test"][0]
    for key in ("sha256", "page", "url", "cabinet"):
        with pytest.raises(ValueError):
            din.partition([{**train, key: prior[key]}, test])
    with pytest.raises(ValueError, match="one split"):
        din.partition([train, dict(test, cabinet=train["cabinet"])])
    with pytest.raises(ValueError, match="Alternate"):
        din.partition([dict(train, page=train["page"] + "Acti9_series_01.jpg"), test])


def test_no_holdout_image_can_reach_augmentation(tmp_path):
    with pytest.raises(ValueError, match="Training photos"):
        din.extend(din.load()["test"], tmp_path, tmp_path, False)
    assert not list(tmp_path.iterdir())


def test_bank_is_deterministic_and_boxes_stay_visible_and_disjoint():
    sources = [Image.new("RGB", (w, 100), "white") for w in (16, 32)]
    backgrounds = [Image.new("RGB", (100, 200), "black")]
    for seed in range(25):
        image, boxes = din.bank(sources, backgrounds, random.Random(seed))
        assert boxes == din.bank(sources, backgrounds, random.Random(seed))[1]
        assert image.size == (640, 480) and len(boxes) >= 2
        for i, (label, (x, y, r, b)) in enumerate(boxes):
            assert label == "mcb" and 0 <= x < r <= 1 and 0 <= y < b <= 1
            for _, (x2, y2, r2, b2) in boxes[:i]:
                assert r <= x2 or r2 <= x or b <= y2 or b2 <= y


def sample_view(counts):
    total = sum((Counter(v) for v in counts.values()), Counter())
    view = {"counts": total, "by_class": counts}
    return {"targets": total["tp"] + total["fn"], "single": view, "combined": view}


def test_80_percent_requires_both_metrics_for_all_three_types():
    counts = {k: dict(tp=4, fp=1, fn=1) for k in evaluation.cabinet.TARGETS}
    def passes():
        result = evaluation.cabinet_metrics({"result": sample_view(counts)})
        return result["single"]["every_class_at_80_precision_and_recall"]
    assert passes()
    counts["rcbo"] = dict(tp=4, fp=2, fn=0)
    assert not passes()
    counts["rcbo"] = dict(tp=4, fp=0, fn=2)
    assert not passes()
    counts["rcbo"] = {}
    assert not passes()
    counts["rcbo"] = dict(tp=0, fp=0, fn=2)
    assert not passes()
    assert evaluation.metrics(counts["rcbo"])["precision"] is None


def test_pinned_parent_results_reproduce_previous_counts():
    previous = evaluation.load_reference()
    result = evaluation.cabinet_metrics(previous["specialist_views"])["combined"]
    assert (result["matches"], result["extras"], result["misses"]) == (5, 19, 33)
    assert result["negatives_with_alerts"] == 3
    assert result["by_class"]["rcbo"]["recall"] == 0
    assert not result["every_class_at_80_precision_and_recall"]


def test_only_complete_hash_matched_downloads_are_saved(tmp_path, monkeypatch):
    destination = tmp_path / "photo"
    monkeypatch.setattr(files, "urlopen", lambda *a, **kw: BytesIO(b"whole"))
    monkeypatch.setattr(files.time, "sleep", lambda seconds: None)
    url = ["https://example.org/photo"]
    with pytest.raises(RuntimeError):
        files.fetch(destination, sha256(b"whol").hexdigest(), url, max_bytes=4)
    with pytest.raises(RuntimeError):
        files.fetch(destination, sha256(b"other").hexdigest(), url, max_bytes=5)
    assert not destination.exists()
    files.fetch(destination, sha256(b"whole").hexdigest(), url, max_bytes=5)
    assert destination.read_bytes() == b"whole"


def test_decoded_overlap_fails_even_across_file_formats(tmp_path):
    from scripts.audit_din_sources import audit

    def source(color, fmt):
        buffer = BytesIO()
        Image.new("RGB", (22, 22), color).save(buffer, format=fmt)
        path = tmp_path / sha256(buffer.getvalue()).hexdigest()
        path.write_bytes(buffer.getvalue())
        return path

    groups = [("train", source("white", "PNG")), ("val", source("blue", "BMP")),
              ("test", source("red", "PNG"))]
    assert audit(groups)["distinct_normalized_images"] == 3
    with pytest.raises(ValueError, match="Repeated pixels in train and test"):
        audit(groups + [("test", source("white", "BMP"))])
    with pytest.raises(ValueError, match="training, validation and test"):
        audit(groups[:2])
    groups[0][1].write_bytes(b"changed")
    with pytest.raises(ValueError, match="source digest"):
        audit(groups)


def test_whole_frame_mode_never_runs_a_tile_and_preserves_all_targets():
    example = {"name": "row", "region": [0, 0, 100, 80],
               "boxes": [["mcb", 1, 1, 22, 60]]}
    calls = []

    def infer(image):
        calls.append(image.size)
        return []

    result = evaluation.cabinet.evaluate([{"views": [example]}],
                                          lambda _: Image.new("RGB", (100, 80)),
                                          infer, include_tiles=False)
    assert calls == [(100, 80)]
    assert result["views"]["row"]["tiles"] == 0
    assert set(result["summary"]) == {"single"}
    assert result["summary"]["single"]["counts"]["fn"] == 1


@pytest.mark.parametrize("whole", [False, True])
def test_saved_comparison_replays_every_cabinet_view(whole):
    import json

    parent = evaluation.load_reference()
    name = "din_whole_results.json" if whole else "din_transfer_results.json"
    report = json.loads((din.ROOT / "docs" / name).read_text())
    assert report["training"]["parent_sha256"] == din.PARENT
    assert report["training"]["din"]["manifest"] == din.DIGEST
    assert report["training"]["mounted"]["manifest"] == din.mounted.DIGEST
    assert report["cabinet_manifest"] == evaluation.cabinet.MANIFEST_HASH
    assert report["confidence"] == evaluation.MIN_SCORE and report["match_iou"] == .5
    assert report["input_size"] == (640 if whole else evaluation.BASE_SIZE)
    records = {"original": evaluation.cabinet.load_holdout(),
               "meter_box": din.mounted.load()["test"], "fresh": din.load()["test"]}
    for name in ["parent", "candidate"]:
        case = report[name]
        groups = dict(case["predictions"])
        if name == "parent" and not whole:
            groups.update(original=parent["specialist_views"],
                          meter_box=parent["additional_test"]["specialist"]["views"])
        pooled = {}
        for key, photos in records.items():
            expected = {v["name"]: len(v["boxes"]) for p in photos for v in p["views"]}
            assert {k: v["targets"] for k, v in groups[key].items()} == expected
            assert not pooled.keys() & groups[key].keys()
            pooled.update(groups[key])
            assert evaluation.cabinet_metrics(groups[key], whole=whole) == case["cabinets"][key]
        assert evaluation.cabinet_metrics(pooled, whole=whole) == case["cabinets"]["all_cabinets"]
        modes = ("single",) if whole else ("single", "combined")
        for mode in modes:
            result = case["cabinets"]["all_cabinets"][mode]
            assert result["matches"] + result["misses"] == 55
            assert result["negative_views"] == 7
