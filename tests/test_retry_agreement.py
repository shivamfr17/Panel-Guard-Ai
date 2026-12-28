import pytest
from PIL import Image

from desktop.services.open_vocabulary_detector import OpenVocabularyProposal
from scripts import evaluate_retry_agreement as check


def box(label="mccb", left=0):
    return OpenVocabularyProposal(label, label, label, 0.85, left, 0, left+60, 90)


def test_requires_matching_top_class_and_location():
    assert check.agrees(box(), [box(left=10)])
    assert not check.agrees(box(), [])
    assert not check.agrees(box(), [box("rcbo"), box()])
    assert not check.agrees(box(), [box(left=30)])
    assert not check.agrees(box(), [box(left=80), box()])


def test_mirrored_predictions_are_returned_to_original_coordinates(monkeypatch):
    photo = Image.new("RGB", (200, 120))
    photo.putpixel((0, 10), (255, 255, 255))

    def infer(_, image, active, view):
        assert view == "448" and image.getpixel((199, 10)) == (255, 255, 255)
        return [box(left=130)]

    monkeypatch.setattr(check, "retry", infer)
    assert check.second_view(None, photo, set(), "mirror") == [box(left=10)]
    assert photo.getpixel((0, 10)) == (255, 255, 255)


def test_only_new_suggestions_get_checked_and_raw_results_survive(tmp_path, monkeypatch):
    seen = []
    monkeypatch.setattr(check, "load_photo", lambda path, _: path.name)

    def confirm(_, image, active, view):
        seen.append((image, view))
        return [box("rcbo")]

    monkeypatch.setattr(check, "second_view", confirm)
    samples = [
        ("original", [box()], [box()], {}),
        ("nothing", [box()], [], {"448": []}),
        ("rejected", [box()], [], {"448": [box()]}),
        ("negative", [], [], {"448": [box("rcbo")]}),
    ]
    revised, evidence = check.confirm(None, set(), tmp_path, samples, ["512"])
    assert seen == [("rejected", "512"), ("negative", "512")]
    assert [r["accepted"] for r in evidence] == [False, True]
    assert check.measure(revised, "512")["counts"] == {"tp": 1, "fp": 1, "fn": 2}
    assert check.measure(revised, "512")["controls_with_alerts"] == 1
    assert check.measure(samples, "448") == check.measure(revised, "448")
    assert "512" not in samples[2][3]


def test_selection_uses_baseline_on_tie_and_favors_fewer_extras():
    empty = {k: [] for k in check.CHECKS}
    assert check.select([("a", [box()], [], empty)])[0] is None
    blank = ("b", [box()], [], {**empty, "416": [box("rcd")]})
    rescued = ("a", [box()], [], {**empty, "416": [box()], "640": [box()]})
    assert check.select([blank, rescued])[0] == "640"


def test_replay_guard_detects_changed_cases_even_with_identical_counts():
    row = ("a", [box()], [], {"448": [box()]})
    result = check.measure([row], "448")
    check.check_replay(result, result)
    with pytest.raises(ValueError, match="additions changed"):
        check.check_replay(check.measure([("b", *row[1:])], "448"), result)
    with pytest.raises(ValueError, match="counts"):
        check.check_replay(check.measure([row]), result)


def test_saved_agreement_uses_locked_view_and_never_adds_new_guesses():
    import json
    from pathlib import Path

    docs = Path(__file__).resolve().parents[1]/"docs"
    prior = json.loads((docs/"empty_retry.json").read_text())
    report = json.loads((docs/"retry_agreement.json").read_text())
    assert report["checkpoint"] == prior["checkpoint"] == check.BASELINE
    best = max(report["validation"], key=lambda r: (r["f1"], -r["counts"]["fp"]))
    assert report["selected"] == best["view"]
    assert set(report["evaluation"]) == set(prior["evaluation"])
    for split, result in report["evaluation"].items():
        old = prior["evaluation"][split]
        assert result["baseline"] == old["baseline"]["counts"]
        assert result["single_retry"] == old["candidate"]["counts"]
        guesses = {a["sha256"]: a for a in old["candidate"]["additions"]}
        assert len(result["evidence"]) == result["confirmations"] == len(guesses)
        assert {e["sha256"] for e in result["evidence"]} == set(guesses)
        assert all(e["view"] == best["view"] for e in result["evidence"])
        accepted = {e["sha256"] for e in result["evidence"] if e["accepted"]}
        assert accepted == {a["sha256"] for a in result["additions"]}
        hits = sum(guesses[d]["matched"] for d in accepted)
        before = result["baseline"]
        assert result["confirmed"] == {
            "tp": before["tp"] + hits, "fp": before["fp"] + len(accepted) - hits,
            "fn": before["fn"] - hits}


def test_original_files_skip_jpeg_conversion_on_every_pass(tmp_path, monkeypatch):
    flags = []

    def load(path, component):
        flags.append((path.name, component))
        return Image.new("RGB", (100, 100))

    def infer(detector, image, active, size):
        return [] if size == 352 else [box()]

    from scripts import evaluate_empty_retry
    monkeypatch.setattr(evaluate_empty_retry, "load_photo", load)
    monkeypatch.setattr(check, "load_photo", load)
    monkeypatch.setattr(evaluate_empty_retry, "predict", infer)
    cases = {name: [dict(sha256=name, label="mccb", box=[0, 0, 0.6, 0.9])]
             for name in ("test", "breakers")}
    results = check.evaluate_originals(None, {"mccb"}, tmp_path, cases, "512")
    assert flags == [("test", False)] * 2 + [("breakers", False)] * 2
    for result in results.values():
        assert result["confirmed"] == {"tp": 1, "fp": 0, "fn": 0}
        assert result["confirmations"] == 1


def test_original_replay_uses_same_photos_and_counts_only_accepted_predictions():
    import json
    from pathlib import Path

    path = Path(__file__).resolve().parents[1]/"docs/retry_agreement.json"
    report = json.loads(path.read_text())
    _, _, held = check.partitions()
    assert set(report["originals"]) == {"test", "breakers"}
    for split, result in report["originals"].items():
        expected = {r["sha256"]: r["label"] for r in held[split]}
        assert result["baseline"]["tp"] + result["baseline"]["fn"] == len(expected)
        evidence = result["evidence"]
        assert len(evidence) == result["confirmations"] == len({e["sha256"] for e in evidence})
        assert all(e["sha256"] in expected and e["view"] == report["selected"] for e in evidence)
        accepted = {e["sha256"]: e for e in evidence if e["accepted"]}
        assert set(accepted) == {a["sha256"] for a in result["additions"]}
        for item in result["additions"]:
            entry = accepted[item["sha256"]]
            assert entry["retry"] == entry["supporting"] == item["prediction"]
            assert entry["overlap"] >= report["overlap"]
            assert item["target"] == expected[item["sha256"]]
        hits = sum(item["matched"] for item in result["additions"])
        before = result["baseline"]
        assert result["confirmed"] == {
            "tp": before["tp"] + hits, "fp": before["fp"] + len(accepted) - hits,
            "fn": before["fn"] - hits}
