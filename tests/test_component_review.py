import json
from hashlib import sha256

import pytest

from desktop.services.open_vocabulary_detector import OpenVocabularyProposal
from scripts import evaluate_component_review as review


def proposal(label, x=0, confidence=0.90):
    return OpenVocabularyProposal(label, label, label, confidence, x, 0, x+10, 10)


def test_review_uses_only_original_test_and_known_controls():
    records = review.load_records()
    lines = (review.ROOT/"examples/cable_pilot.sha256").read_text().splitlines()
    cases = review.review_cases(records, lines)
    expected = [r for r in records if r["split"] == "test"]
    assert [r for r in cases if r["label"]] == expected
    assert len(expected) == 46
    assert len(cases) == 46 + 48
    assert all("/good/" in r["source"] for r in cases if not r["label"])
    assert len({r["sha256"] for r in cases}) == len(cases)


def test_control_rejects_training_overlap_duplicate_controls_and_bad_paths():
    records = review.load_records()
    training = next(r for r in records if r["split"] == "train")
    with pytest.raises(ValueError, match="overlapping"):
        review.review_cases(records, [training["sha256"] + "  cable/test/good/001.png"])
    control = "d"*64 + "  cable/test/good/001.png"
    with pytest.raises(ValueError, match="Duplicate"):
        review.review_cases(records, [control, control])
    with pytest.raises(ValueError, match="Missing controls"):
        review.review_cases(records, [control.replace("good", "missing_wire"),
                                      control.replace("001", "../test/001")])


def test_false_alert_photos_and_extra_boxes_are_separate():
    mcb, rcbo = proposal("mcb"), proposal("rcbo")
    result = review.summarize([
        (mcb, [mcb, rcbo]), (None, [rcbo, rcbo, mcb]), (None, [proposal("wire")])
    ], {"mcb", "rcbo"})
    assert result["counts"]["mcb"] == {"tp": 1, "fp": 0, "fn": 0}
    assert result["counts"]["rcbo"] == {"tp": 0, "fp": 1, "fn": 0}
    assert result["missed_targets"] == {}
    assert result["cable_controls"] == {
        "photos": 2, "photos_with_alerts": 1, "false_boxes_by_class": {"rcbo": 1, "mcb": 1}
    }


def test_miss_diagnostics_choose_one_overlapping_confusion():
    mcb = proposal("mcb")
    result = review.summarize([
        (mcb, [proposal("rcbo", confidence=0.6), proposal("mccb", confidence=0.8)]),
        (mcb, [proposal("mcb", x=8)]), (mcb, []), (None, [])
    ], {"mcb", "rcbo", "mccb"})
    assert result["missed_targets"]["mcb"] == {"mccb": 1, "poor_overlap": 1, "no_prediction": 1}
    assert result["counts"]["mcb"]["fn"] == 3
    assert result["counts"]["rcbo"]["fp"] == result["counts"]["mccb"]["fp"] == 1
    assert result["cable_controls"]["photos_with_alerts"] == 0


def test_unverified_local_inputs_cannot_silently_change_scores(tmp_path):
    row = dict(source="cable/train/good/001.png", sha256="f"*64, label=None)
    with pytest.raises(FileNotFoundError, match="--fetch"):
        review.prepare_inputs([row], tmp_path, False)
    (tmp_path/row["sha256"]).write_bytes(b"changed")
    with pytest.raises(ValueError, match="Unexpected existing file"):
        review.prepare_inputs([row], tmp_path, False)


def test_checkpoint_must_match_report_and_control_taxonomy(tmp_path):
    weights = tmp_path/"panel_components.pt"
    weights.write_bytes(b"test")
    meta = weights.with_suffix(".provenance.json")
    report = dict(sha256=sha256(b"test").hexdigest(), trained_classes=["wire"],
                  dataset=review.DATA, revision=review.REV)
    meta.write_text(json.dumps(report))
    with pytest.raises(ValueError, match="incompatible"):
        review.check_model(weights, [{"label": "wire"}])
    weights.write_bytes(b"changed")
    with pytest.raises(ValueError, match="provenance"):
        review.check_model(weights, [])


def test_breaker_review_retains_true_and_false_predictions(tmp_path, monkeypatch):
    from scripts import compare_breakers

    monkeypatch.setattr(compare_breakers, "check_model", lambda *_: {
        "sha256": "a"*64, "trained_classes": ["rcbo", "rcd"]})
    monkeypatch.setattr(compare_breakers, "prepare_inputs", lambda *_: None)

    def simulate(row, *_):
        truth = proposal(row["label"])
        raw = [proposal("rcd"), proposal("rcbo", confidence=0.41)] if row["label"] == "rcbo" else []
        return truth, raw

    monkeypatch.setattr(compare_breakers, "predict", simulate)
    result = compare_breakers.evaluate(tmp_path/"model.pt", tmp_path)
    assert result["totals"] == {"tp": 4, "fp": 4, "fn": 12}
    assert result["photos_with_conflicts"] == 4
    for case in result["cases"]:
        if case["target"] == "rcbo":
            assert case["events"] == [("rcd", "fp"), ("rcbo", "tp")]
            assert len(case["breaker_conflicts"]) == 1
        else:
            assert not case["breaker_conflicts"]
