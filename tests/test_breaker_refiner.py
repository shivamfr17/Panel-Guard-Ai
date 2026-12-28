from collections import Counter

import numpy as np
import pytest

from desktop.services.open_vocabulary_detector import OpenVocabularyProposal
from scripts import train_breaker_refiner as refiner


def box(label, x=0):
    return OpenVocabularyProposal(label, label, label, 0.8, x, 0, x+100, 100)


def test_refiner_uses_only_training_boxes_and_disjoint_checks(tmp_path):
    train, val, held = refiner.partitions()
    assert len(train) == 130
    assert {r["split"] for r in train} == {"train"}
    assert Counter(r["label"] for r in train for _ in refiner.boxes(r)) == {
        "mcb": 29, "mccb": 26, "rcbo": 51, "rcd": 28}
    assert len(val) == 46 and {r["split"] for r in val} == {"val"}
    assert {k: len(v) for k, v in held.items()} == {"test": 46, "breakers": 16, "controls": 48}
    rows = train + val + sum(held.values(), [])
    for key in ("source", "sha256"):
        assert len({r[key] for r in rows}) == len(rows)
    with pytest.raises(ValueError, match="training-only"):
        next(refiner.training_crops([dict(train[0], split="test")], tmp_path))


def test_balanced_fit_preserves_class_order_and_rejects_missing_classes():
    labels = list(refiner.LABELS) + ["rcbo"] * 4
    x = np.eye(4)[[refiner.LABELS.index(k) for k in labels]]
    model = refiner.fit(x, labels)
    predictions = refiner.classify(model, np.eye(4))
    assert [k for k, _ in predictions] == list(refiner.LABELS)
    assert all(gap > 0 for _, gap in predictions)
    with pytest.raises(ValueError, match="four breaker types"):
        refiner.fit(x[1:], labels[1:])


def test_conflicts_and_other_component_types_are_skipped():
    detections = [box("rcd"), box("rcbo", 5), box("fuse", 100), box("mccb", 200)]
    assert refiner.crop_candidates(detections) == [3]


def test_pair_rule_keeps_detector_scores_and_other_breakers_intact():
    raw = [box("rcbo")]
    data = [("a", [box("mcb")], raw, {0: ("mcb", 0.02)}),
            ("b", [box("rcd")], [box("rcd")], {0: ("mcb", 0.4)})]
    chosen, _ = refiner.select(data)
    assert chosen == (0.0, True)
    result = refiner.measure(data, *chosen)
    assert result["counts"] == {"tp": 2, "fp": 0, "fn": 0}
    assert [event["sha256"] for event in result["changes"]] == ["a"]
    assert raw[0].class_name == "rcbo" and raw[0].confidence == 0.8
    assert refiner.measure(data)["counts"] == {"tp": 1, "fp": 1, "fn": 1}


def test_ties_keep_baseline_and_do_not_hide_negative_alerts():
    controls = [("c", [], [box("mcb")], {0: ("rcbo", 0.5)}), ("d", [], [], {})]
    assert refiner.select(controls)[0] == (None, False)
    for rule in [(None, False), (0.0, True)]:
        result = refiner.measure(controls, *rule)
        assert result["counts"]["fp"] == result["controls_with_alerts"] == 1


def test_miss_diagnostics_separate_missing_boxes_from_classification():
    samples = [
        ("a", [box("mccb")], [], {}),
        ("b", [box("rcbo")], [box("mcb", 80)], {}),
        ("c", [box("rcbo")], [box("rcd"), box("mcb")], {}),
        ("d", [box("mcb")], [box("mcb")], {}),
        ("e", [], [box("rcbo")], {}),
    ]
    assert refiner.diagnose_misses(samples) == {
        "mccb": {"no_prediction": 1}, "rcbo": {"poor_overlap": 1, "rcd": 1}}
    assert refiner.measure(samples)["counts"]["fn"] == 3


def test_recorded_refinement_report_matches_partitions():
    import json

    train, validation, held = refiner.partitions()
    report = json.loads((refiner.ROOT/"docs/breaker_refinement.json").read_text())
    assert report["checkpoint"] == refiner.BASELINE
    assert report["train_photos"] == len(train)
    assert all(r["photos"] == len(validation) for r in report["validation"])
    selected = max(report["validation"], key=lambda r: r["counts"]["tp"])
    assert report["selected"] == {k: selected[k] for k in ("margin", "pair_only")}
    assert set(report["evaluation"]) == set(held)
    for split, pair in report["evaluation"].items():
        assert pair["baseline"]["photos"] == pair["candidate"]["photos"] == len(held[split])
        misses = pair["baseline_missed_targets"]
        assert sum(sum(row.values()) for row in misses.values()) == pair["baseline"]["counts"]["fn"]
        assert all(change["sha256"] in {r["sha256"] for r in held[split]}
                   for change in pair["candidate"]["changes"])
