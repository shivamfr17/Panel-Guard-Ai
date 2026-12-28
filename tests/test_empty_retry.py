from PIL import Image

from desktop.services.open_vocabulary_detector import OpenVocabularyProposal
from scripts import evaluate_empty_retry as retry


def box(label="mccb", confidence=0.8, bounds=(0, 0, 80, 80)):
    return OpenVocabularyProposal(label, label, label, confidence, *bounds)


def test_nonempty_first_pass_never_calls_retry(monkeypatch, tmp_path):
    monkeypatch.setattr(retry, "load_photo", lambda *_: Image.new("RGB", (80, 80)))
    monkeypatch.setattr(retry, "predict", lambda *_: [box()])
    monkeypatch.setattr(retry, "retry", lambda *_: raise_retry_error())
    row = dict(sha256="example", label="rcbo", box=[0, 0, 1, 1])
    samples = retry.collect(None, {"mccb"}, [row], tmp_path, retry.VIEWS)
    assert retry.measure(samples) == retry.measure(samples, "448")
    assert retry.measure(samples)["counts"] == {"tp": 0, "fp": 1, "fn": 1}


def raise_retry_error():
    raise AssertionError("A wrong label is still a nonempty scan")


def test_padded_boxes_fully_outside_image_are_dropped_and_edges_clipped(monkeypatch):
    def infer(_, padded, active, size):
        assert size == 352 and padded.size == (100, 200)
        return [box(bounds=(0, 0, 9, 180)), box(bounds=(6, 32, 99, 192))]
    monkeypatch.setattr(retry, "predict", infer)
    original = Image.new("RGB", (80, 160))
    result = retry.retry(None, original, {"mccb"}, "padded")
    assert result == [box(bounds=(0, 12, 80, 160))]


def test_selection_favors_fewer_errors_and_keeps_baseline_on_ties():
    no_hits = {v: [] for v in retry.VIEWS}
    blank = ("a", [box()], [], no_hits)
    assert retry.select([blank])[0] == (None, retry.MIN_SCORE)
    recovered = ("a", [box()], [], {**no_hits, "448": [box()]})
    extra = ("b", [box()], [], {**no_hits, "448": [box("mcb", 0.4)]})
    rule, _ = retry.select([recovered, extra])
    assert rule == ("448", 0.55)
    assert retry.measure([recovered, extra], *rule)["counts"] == {"tp": 1, "fp": 0, "fn": 1}


def test_retry_counts_control_alerts_and_wrong_class_and_never_uses_truth_to_choose():
    predictions = {"320": [box("rcbo", 0.9), box("mccb", 0.8)]}
    data = [("a", [box()], [], predictions), ("b", [], [], predictions)]
    baseline = retry.measure(data)
    after = retry.measure(data, "320")
    assert baseline["empty_targets"] == 1 and baseline["controls_with_alerts"] == 0
    assert after["counts"] == {"tp": 0, "fp": 2, "fn": 1}
    assert after["controls_with_alerts"] == 1 and after["empty_targets"] == 0
    assert after["additions"][0]["miss_reason"] == "rcbo"
    assert after["additions"][1]["target"] is None


def test_preview_compares_two_independent_panels_without_changing_input():
    image = Image.new("RGB", (200, 160), "white")
    target = box("mcb", bounds=(10, 40, 100, 140))
    result = box("rcbo", bounds=(20, 40, 120, 140))
    marked = retry.comparison_preview(image, [target], result)
    assert marked.size == (404, 160)
    assert marked.getpixel((10, 90)) == retry.EXPECTED
    assert marked.getpixel((224, 90)) == retry.BREAKER_REVIEW
    assert marked.getpixel((20, 90)) == image.getpixel((10, 90)) == (255, 255, 255)


def test_locked_rule_replays_only_the_selected_view_on_empty_photos(monkeypatch, tmp_path):
    calls = []
    monkeypatch.setattr(retry, "load_photo", lambda *_: Image.new("RGB", (80, 80)))
    monkeypatch.setattr(retry, "predict", lambda *_: [])

    def infer(_detector, _image, _active, view):
        calls.append(view)
        return [box()]

    monkeypatch.setattr(retry, "retry", infer)
    rows = [dict(sha256="a", label="mccb", box=[0, 0, 1, 1]), dict(sha256="b", label=None)]
    samples = retry.collect(None, {"mccb"}, rows, tmp_path, ["448"])
    marked = []
    result = retry.measure(samples, "448", on_addition=lambda digest, *_: marked.append(digest))
    assert calls == ["448", "448"] and marked == ["a", "b"]
    assert result["counts"] == {"tp": 1, "fp": 1, "fn": 0}
    assert result["controls_with_alerts"] == 1


def test_recorded_evaluation_used_validation_choice_and_reserved_cases():
    import json
    from pathlib import Path

    path = Path(__file__).resolve().parents[1]/"docs/empty_retry.json"
    report = json.loads(path.read_text())
    assert report["checkpoint"] == retry.BASELINE
    best = max(report["validation"], key=lambda row: (row["f1"], -row["counts"]["fp"]))
    assert report["selected"] == {k: best[k] for k in ("view", "threshold")}
    _, _, held = retry.partitions()
    assert set(held) == set(report["evaluation"])
    for split, rows in held.items():
        pair = report["evaluation"][split]
        before, after = pair["baseline"], pair["candidate"]
        assert before["photos"] == after["photos"] == len(rows)
        assert after["retries"] == (len(rows) if split == "controls" else before["empty_targets"])
        additions = after["additions"]
        found = sum(a["matched"] for a in additions)
        assert after["counts"]["tp"] == before["counts"]["tp"] + found
        assert after["counts"]["fp"] == before["counts"]["fp"] + len(additions) - found
        assert after["counts"]["fn"] == before["counts"]["fn"] - found
        assert len({a["sha256"] for a in additions}) == len(additions)
        targets = {r["sha256"]: r["label"] for r in rows}
        assert all(a["target"] == targets[a["sha256"]] for a in additions)
