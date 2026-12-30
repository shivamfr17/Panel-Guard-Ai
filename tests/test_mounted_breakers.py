from collections import Counter
import json
import random

from PIL import Image
import pytest

from scripts import evaluate_breaker_rows as evaluation
from scripts import mounted_breakers as mounted
from scripts import train_breaker_rows as rows


def test_new_cabinets_are_separate_from_each_other_and_prior_splits():
    parts = mounted.load()
    train, test = parts["train"], parts["test"]
    assert len(train) == 5 and len(test) == 3
    assert {p["cabinet"] for p in train}.isdisjoint(p["cabinet"] for p in test)
    for group, counts, negatives in ((train, dict(mcb=35, mccb=3, rcd=1), 1),
                                     (test, dict(mcb=4), 2)):
        views = [v for p in group for v in p["views"]]
        assert Counter(b[0] for v in views for b in v["boxes"]) == counts
        assert sum(not v["boxes"] for v in views) == negatives
    prior = mounted.cabinet.load_holdout()
    for changed in (dict(page=prior[0]["page"]), dict(url=prior[0]["url"]),
                    dict(sha256=prior[0]["sha256"]),
                    dict(sha256=next(iter(mounted.ALTERNATE_VIEWS.values())))):
        with pytest.raises(ValueError, match="reserved"):
            mounted.partition([dict(train[0], **changed), *test])


def test_rejects_cross_split_angles_duplicate_boxes_and_invalid_targets():
    data = mounted.load()
    source = data["train"][0]
    target = data["test"][0]
    with pytest.raises(ValueError, match="one split"):
        mounted.partition([source, dict(target, cabinet=source["cabinet"])])
    with pytest.raises(ValueError, match="one split"):
        mounted.partition([source, dict(target, split="val")])
    boxes = target["views"][0]["boxes"]
    boxes[0][0] = "rcd"
    with pytest.raises(ValueError, match="evaluation label"):
        mounted.partition([source, target])
    boxes[0] = boxes[1]
    with pytest.raises(ValueError, match="Repeated device"):
        mounted.partition([source, target])


def test_context_crops_rebase_every_box_and_keep_neighbours_intact():
    frame = Image.new("RGB", (280, 150), "#999999")
    view = dict(region=[70, 10, 270, 110], boxes=[
        ["mcb", 100, 30, 134, 95], ["rcd", 134, 30, 210, 100]])
    first = list(mounted.variants(frame, view, random.Random(5)))
    second = list(mounted.variants(frame, view, random.Random(5)))
    assert len(first) == mounted.VARIANTS
    assert first[0][0].size == (200, 100)
    assert first[0][1][0] == ("mcb", (0.15, 0.2, 0.32, 0.85))
    for (im, labels), (again, expected) in zip(first, second):
        assert im.tobytes() == again.tobytes() and labels == expected
        assert labels[0][1][2] == labels[1][1][0]
        for (_, (x, y, r, b)), (_, left, top, right, bottom) in zip(labels, view["boxes"]):
            assert 0 <= x < r <= 1 and 0 <= y < b <= 1
            assert (r-x)*im.width == pytest.approx(right-left)
            assert (b-y)*im.height == pytest.approx(bottom-top)


def test_training_reads_only_training_photos_and_keeps_negative_examples(monkeypatch, tmp_path):
    parts = mounted.load()
    fetched, written = [], []

    def load_image(photo, directory, download):
        assert directory == tmp_path and not download
        fetched.append(photo["sha256"])
        return Image.new("RGB", (1, 1))

    monkeypatch.setattr(mounted.cabinet, "load_image", load_image)
    # Substitute small regions so the test needs no third-party imagery.
    for photo in parts["train"]:
        for view in photo["views"]:
            view["region"] = [0, 0, 80, 100]
            view["boxes"] = [["mcb", 10, 5, 60, 95]] if view["boxes"] else []
    monkeypatch.setattr(mounted, "load", lambda: parts)
    report = mounted.export(tmp_path, False, lambda name, im, marks: written.append((name, marks)), 1)
    assert fetched == [p["sha256"] for p in parts["train"]]
    assert report["training_images"] == len({name for name, _ in written}) == 56
    assert sum(not marks for _, marks in written) == mounted.VARIANTS
    assert report["unique_boxes"] == {"mcb": 6}


def test_experiment_options_and_reference_cannot_mix_incompatible_runs(tmp_path, monkeypatch):
    with pytest.raises(ValueError, match="four breaker"):
        rows.run(None, tmp_path, tmp_path / "unsafe", mounted=True, with_components=True)
    assert evaluation.comparison_set({}, None) == ([], None)
    with pytest.raises(ValueError, match="mounted trial"):
        evaluation.comparison_set({}, tmp_path)
    with pytest.raises(ValueError, match="Incompatible"):
        evaluation.comparison_set({"mounted": {"manifest": "different"}}, None)
    reference = json.loads((rows.ROOT / "docs/breaker_rows_results.json").read_text())["training"]
    trial = dict(reference, mounted={"manifest": mounted.DIGEST})
    monkeypatch.setattr(evaluation, "verify_training", lambda folder: (folder, reference))
    cases, prior = evaluation.comparison_set(trial, tmp_path)
    assert prior == (tmp_path, reference["checkpoint_sha256"])
    assert cases == mounted.load()["test"]
    with pytest.raises(ValueError, match="Incompatible row"):
        evaluation.comparison_set(dict(trial, seed=0), tmp_path)
    with pytest.raises(ValueError, match="exclude mounted"):
        reference["mounted"] = trial["mounted"]
        evaluation.comparison_set(trial, tmp_path)


def test_report_keeps_fresh_cabinets_separate_from_the_original_benchmark():
    def read(name):
        return json.loads((rows.ROOT / "docs" / name).read_text(encoding="utf-8"))

    first = read("breaker_rows_results.json")
    report = read("mounted_breaker_results.json")
    assert report["baseline"] == first["baseline"]
    assert report["cabinet_manifest"] == mounted.cabinet.MANIFEST_HASH
    training = report["training"]
    assert training["mounted"]["manifest"] == mounted.DIGEST
    assert training["mounted"]["training_images"] == 7 * mounted.VARIANTS
    assert training["synthetic_boxes"] == first["training"]["synthetic_boxes"]
    assert len(training["validation_history"]) == rows.EPOCHS
    assert report["reference_sha256"] == first["training"]["checkpoint_sha256"]
    assert set(report["additional_test"]) == {"baseline", "reference", "specialist"}
    test_names = {v["name"] for p in mounted.load()["test"] for v in p["views"]}
    for result in report["additional_test"].values():
        assert set(result["views"]) == test_names
        assert test_names.isdisjoint(report["specialist_views"])
        for mode in ("single", "combined"):
            summary = mounted.cabinet.summarize(result["views"], mode)
            assert result["summary"][mode] == summary
            assert summary["negative_views"] == 2
            assert summary["counts"]["tp"] + summary["counts"]["fn"] == 4
    for mode in ("single", "combined"):
        summary = mounted.cabinet.summarize(report["specialist_views"], mode)
        assert report["specialist"]["cabinet"][mode] == summary
        assert summary["counts"]["tp"] + summary["counts"]["fn"] == 38
