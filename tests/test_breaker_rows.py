from hashlib import sha256
import json
import random

import pytest
from PIL import Image

from desktop.services.open_vocabulary_detector import OpenVocabularyProposal
from scripts import evaluate_breaker_rows as evaluation
from scripts import train_breaker_rows as rows


def test_specialist_split_does_not_include_held_out_photos():
    train, val = rows.splits()
    _, _, held = rows.partitions()
    reserved = {p["sha256"] for p in rows.load_holdout()}
    reserved.update(p["sha256"] for group in held.values() for p in group)
    assert len(train) == 154 and len(val) == 10
    assert sum(p["label"] is None for p in train) == 24
    assert all(p["split"] == "train" for p in train)
    assert all(p["split"] == "val" and p["label"] in rows.LABELS for p in val)
    assert not reserved.intersection(p["sha256"] for p in train + val)


def test_layout_reproducible_with_separate_boxes_for_neighbours():
    pool = {label: [Image.new("RGB", (30 + i * 7, 95), "#999999")] for i, label in enumerate(rows.LABELS)}
    rng = random.Random(rows.SEED)
    for _ in range(10):
        copy = random.Random()
        copy.setstate(rng.getstate())
        image, marks = rows.render_layout(pool, rng)
        other, labels = rows.render_layout(pool, copy)
        assert image.tobytes() == other.tobytes() and marks == labels
        assert len(marks) > 1
        for i, (label, (x, y, r, b)) in enumerate(marks):
            assert label in rows.LABELS
            assert 0 <= x < r <= 1 and 0 <= y < b <= 1
            for _, (x2, y2, r2, b2) in marks[:i]:
                assert r <= x2 or b <= y2 or r2 <= x or b2 <= y


def test_preparation_only_composes_training_images(tmp_path, monkeypatch):
    cache = tmp_path / "cache"
    cache.mkdir()
    train, val = [], []
    for i, name in enumerate([*rows.LABELS, None, "mcb"]):
        image = Image.new("RGB", (80, 128), (20*i, 0, 0))
        src = cache / "sample.png"
        image.save(src)
        digest = sha256(src.read_bytes()).hexdigest()
        src.rename(cache / digest)
        split = "train" if i < 5 else "val"
        record = dict(label=name, split=split, sha256=digest, source=f"{i}.png")
        if name:
            record["box"] = [0.1, 0.1, 0.85, 0.9]
        (train if split == "train" else val).append(record)
    monkeypatch.setattr(rows, "splits", lambda with_components: (train, val))
    monkeypatch.setattr(rows, "LAYOUTS", 2)
    config, counts = rows.prepare(cache, tmp_path / "trial")
    assert counts["layouts"] == 2 and counts["backgrounds"] == 1
    assert len(list((config.parent / "train/images").glob("*.jpg"))) == 7
    assert [p.stem for p in (config.parent / "val/images").glob("*")] == [val[0]["sha256"]]
    blank = config.parent / "train/labels" / (train[-1]["sha256"] + ".txt")
    assert blank.read_bytes() == b""
    with pytest.raises(FileExistsError):
        rows.prepare(cache, tmp_path / "trial")


def test_reporting_counts_other_equipment_as_breaker_negatives():
    def box(name):
        return OpenVocabularyProposal(name, name, name, 0.8, 0, 0, 20, 100)
    report = evaluation.summarize([
        ("one", [box("mcb")], [box("rcbo")], {}),
        ("two", [box("mccb")], [box("mccb")], {}),
        ("three", [box("plc")], [box("plc"), box("mcb")], {}),
        ("four", [], [], {}),
    ])
    assert report["targets"] == 2 and report["negatives"] == 2
    assert report["negatives_with_alerts"] == 1
    assert report["counts"] == dict(tp=1, fp=2, fn=1)
    assert report["by_label"]["mcb"] == dict(tp=0, fp=1, fn=1)


def test_specialist_verification_rejects_mismatched_or_changed_weights(tmp_path):
    file = tmp_path / "fit/weights/best.pt"
    file.parent.mkdir(parents=True)
    file.write_bytes(b"example")
    report = dict(base_sha256=rows.BASELINE, labels=rows.LABELS,
                  checkpoint_sha256=sha256(file.read_bytes()).hexdigest())
    (tmp_path / "training.json").write_text(json.dumps(report))
    assert evaluation.verify_training(tmp_path)[0] == file
    file.write_bytes(b"changed")
    with pytest.raises(ValueError, match="specialist"):
        evaluation.verify_training(tmp_path)


def test_validation_curve_excludes_paths_and_incomplete_runs(tmp_path):
    results = tmp_path / "fit/results.csv"
    results.parent.mkdir()
    results.write_text("epoch,metrics/mAP50(B),metrics/mAP50-95(B),private\n1,0.25,0.12,path\n")
    assert evaluation.training_curve(tmp_path, 1) == [{"epoch": 1, "map50": 0.25, "map50_95": 0.12}]
    with pytest.raises(ValueError, match="history"):
        evaluation.training_curve(tmp_path, 2)


def test_mixed_trial_restores_every_other_class_without_reusing_validation():
    breakers, breaker_val = rows.splits()
    train, val = rows.splits(with_components=True)
    assert train[:len(breakers)] == breakers
    assert len(train) == 316 and len(val) == 46
    assert [r for r in val if r["label"] in rows.LABELS] == breaker_val
    assert len({r["label"] for r in train if r["label"] is not None}) == 20
    assert {r["sha256"] for r in train}.isdisjoint(r["sha256"] for r in val)
    assert all(r["label"] not in rows.LABELS for r in train[len(breakers):])


def test_threshold_selection_keeps_true_detections_at_boundary_and_breaks_ties():
    from scripts import calibrate_breaker_rows as calibration
    truth = OpenVocabularyProposal("mcb", "mcb", "MCB", 1, 0, 0, 50, 50)
    correct = OpenVocabularyProposal("mcb", "mcb", "MCB", 0.45, 0, 0, 50, 50)
    wrong = OpenVocabularyProposal("rcbo", "rcbo", "RCBO", 0.40, 0, 0, 50, 50)
    chosen, sweep = calibration.select([([truth], [correct, wrong])])
    assert chosen == 0.45
    assert sweep[0]["counts"] == dict(tp=1, fp=1, fn=0)
    assert sweep[-1]["counts"] == dict(tp=0, fp=0, fn=1)
    assert calibration.select([([truth], [correct])])[0] == calibration.MIN_SCORE
    with pytest.raises(ValueError, match="validation"):
        calibration.select([([], [wrong])])


def test_score_filter_compares_extra_and_missing_boxes_on_separate_cases():
    from scripts import calibrate_breaker_rows as calibration
    box = OpenVocabularyProposal("mcb", "mcb", "MCB", 0.50, 0, 0, 50, 50)
    result = calibration.compare([([], [box]), ([box], [])], 0.55)
    assert result == dict(default=dict(tp=0, fp=1, fn=1), selected=dict(tp=0, fp=0, fn=1))
    assert calibration.f1(result["selected"]) == 0


def test_published_comparisons_reproduce_reference_counts():
    from scripts import calibrate_breaker_rows as calibration
    from scripts import evaluate_cabinet_holdout as cabinet

    def read(name):
        return json.loads((rows.ROOT / "docs" / name).read_text(encoding="utf-8"))

    mixed = read("breaker_mixed_results.json")
    specialist = read("breaker_rows_results.json")
    sweep = read("breaker_thresholds.json")
    assert specialist["baseline"] == mixed["baseline"]
    assert mixed["cabinet_manifest"] == specialist["cabinet_manifest"] == sweep["cabinet_manifest"] == cabinet.MANIFEST_HASH
    assert mixed["training"]["synthetic_boxes"] == specialist["training"]["synthetic_boxes"]
    assert mixed["training"]["checkpoint_sha256"] == sweep["mixed_sha256"]
    assert mixed["training"]["base_sha256"] == sweep["baseline_sha256"] == rows.BASELINE
    for report, name in ((specialist, "specialist"), (mixed, "mixed")):
        assert len(report["training"]["validation_history"]) == rows.EPOCHS
        for mode in ("single", "combined"):
            assert cabinet.summarize(report[name + "_views"], mode) == report[name]["cabinet"][mode]
    for method in ("baseline", "mixed"):
        choices = sweep[method]["validation"]
        assert [record["threshold"] for record in choices] == list(calibration.THRESHOLDS)
        assert choices[0]["counts"] == mixed["all_components"][method]["validation"]["counts"]
        for key, result in sweep[method]["checks"].items():
            expected = (mixed[method]["cabinet"]["single"]["counts"] if key == "cabinet_single"
                        else mixed["all_components"][method][key]["counts"])
            assert result["default"] == expected
            assert result["selected"]["tp"] <= expected["tp"]
            assert result["selected"]["fp"] <= expected["fp"]
