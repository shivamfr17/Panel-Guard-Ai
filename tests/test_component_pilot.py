import json
from pathlib import Path

import pytest

from scripts.component_pilot import box_line, validate


def sample():
    path = Path(__file__).resolve().parents[1]/"examples/component_pilot.json"
    return json.loads(path.read_text())


def test_manifest_and_id_mapping():
    counts = validate(sample())
    assert set(counts["train"]) >= {"mcb", "control_relay", "thermal_overload_relay", "contactor", "push_button"}
    assert box_line("mcb", [0, 0, 1, 1]).split()[0] == "0"
    assert box_line("contactor", [0, 0, 1, 1]).split()[0] == "10"
    assert min(counts["test"].values()) >= 2


def test_duplicate_photo_bad_box_and_empty_split_are_rejected():
    records = sample()
    with pytest.raises(ValueError):
        validate(records + [dict(records[0], split="test")])
    with pytest.raises(ValueError):
        validate([row for row in records if row['split'] != 'val'])
    records[0]["box"] = [0.6, 0, 0.4, 1]
    with pytest.raises(ValueError):
        validate(records)


def test_expansion_keeps_prior_split_and_independent_photos():
    from scripts.component_pilot import boxes, load_records

    original = sample()
    records = load_records()
    assert records[:len(original)] == original
    groups = validate(records)
    assert set(groups["train"]) >= {
        "mccb", "rcbo", "rcd", "terminal_block", "current_transformer", "busbar",
        "plc", "hmi", "variable_frequency_drive", "switch_mode_power_supply",
        "cabinet_fan", "cable_gland", "cable_connector", "selector_switch", "fuse",
    }
    assert all(min(groups[s].values()) >= 2 for s in ("val", "test"))
    assert min(groups["train"].values()) >= 3
    assert all(len(boxes(r)) == 1 for r in records if r["split"] != "train")
    multi = next(r for r in records if len(boxes(r)) > 1)
    multi["extra_boxes"].append([0.5, 0, 0.4, 1])
    with pytest.raises(ValueError, match="Invalid bounds"):
        validate(records)


def test_multiple_objects_share_one_source_photo(tmp_path, monkeypatch):
    from PIL import Image
    from scripts import component_pilot as pilot

    records = [dict(source=f"images/train/example_{i}.jpg", split=s, sha256=str(i),
                    box=[0, 0, 0.5, 1], label="current_transformer")
               for i, s in enumerate(pilot.SPLITS)]
    records[0]["extra_boxes"] = [[0.5, 0, 1, 1]]

    def mock_fetch(path, digest, urls):
        path.parent.mkdir(exist_ok=True, parents=True)
        Image.new("RGB", (40, 40), (int(digest)*50, 42, 42)).save(path, format="PNG")

    monkeypatch.setattr(pilot, "fetch", mock_fetch)
    root = tmp_path/"data"
    pilot.prepare(records, root)
    assert len((root/"train/labels/0.txt").read_text().splitlines()) == 2
    pilot.augment_training(root, records, count=1)
    assert len((root/"train/labels/layout0.txt").read_text().splitlines()) == 4
    assert len(list((root/"test/images").iterdir())) == 1


def test_layout_labels_follow_the_actual_crop_pixels(tmp_path):
    from PIL import Image
    from scripts import component_pilot as pilot

    # The last record is deliberately an unrelated held-out class.
    records = []
    train = tmp_path/"train"
    (train/"images").mkdir(parents=True)
    (train/"labels").mkdir()
    colors = {"mcb": 40, "contactor": 140}
    for label, value in colors.items():
        Image.new("RGB", (64, 80), (value,)*3).save(train/"images"/f"{label}.jpg")
        records.append(dict(label=label, split="train", sha256=label, box=[0, 0, 1, 1]))
    records.append(dict(label="fuse", split="test", sha256="heldout", box=[0, 0, 1, 1]))

    pilot.augment_training(tmp_path, records, count=4)
    observed = set()
    for n in range(4):
        lines = (train/"labels"/f"layout{n}.txt").read_text().splitlines()
        assert len(lines) == 4
        with Image.open(train/"images"/f"layout{n}.jpg") as picture:
            for line in lines:
                cls, x, y, _, _ = line.split()
                label = pilot.COMPONENT_CLASSES[int(cls)]
                assert label in colors
                observed.add(label)
                point = round(float(x)*picture.width), round(float(y)*picture.height)
                assert abs(picture.getpixel(point)[0] - colors[label]) <= 2
    assert observed == set(colors)


def test_training_supplement_preserves_evaluation_and_controls():
    from scripts import component_pilot as pilot

    base = pilot.load_records()
    additions = json.loads(pilot.ADDITIONS.read_text())
    combined = pilot.add_breaker_training(base, additions)
    assert [r for r in combined if r["split"] != "train"] == [
        r for r in base if r["split"] != "train"]
    counts = validate(combined)
    assert sum(counts["train"].values()) == 268
    assert len([r for r in combined if r["label"] is None]) == 24
    assert all(None not in c for c in counts.values())
    assert [sum(counts[s].values()) for s in ("val", "test")] == [46, 46]
    control = next(line for line in (pilot.ROOT/"examples/cable_pilot.sha256").read_text().splitlines()
                   if "cable/train/good/" in line)
    digest, source = control.split()
    background = next(r for r in additions if r["label"] is None)
    for change in ({"sha256": digest}, {"source": source}, {"split": "test"},
                   {"box": [0, 0, 1, 1]}, {"source": "cable/train/damaged/000.png"}):
        with pytest.raises(ValueError):
            pilot.add_breaker_training(base, [dict(background, **change)])


def test_cable_background_has_empty_label_and_never_becomes_a_crop(tmp_path, monkeypatch):
    from PIL import Image
    from scripts import component_pilot as pilot

    records = [dict(source=f"images/train/test_{i}.jpg", split=s, sha256=str(i),
                    box=[0, 0, 1, 1], label="mcb") for i, s in enumerate(pilot.SPLITS)]
    records.append(dict(source="cable/train/good/001.png", split="train", sha256="3", label=None))

    def stub(path, digest, urls):
        assert ("mvtec-ad-cable" in urls[0]) == (digest == "3")
        path.parent.mkdir(exist_ok=True, parents=True)
        Image.new("RGB", (32, 32), (int(digest)*60, 0, 0)).save(path, format="PNG")

    monkeypatch.setattr(pilot, "fetch", stub)
    root = tmp_path/"data"
    pilot.prepare(records, root)
    assert (root/"train/labels/3.txt").read_bytes() == b""
    assert pilot.augment_training(root, records, count=1) == {"mcb": 4}


def test_rcbo_supplement_preserves_prior_splits_and_breaker_checks():
    from collections import Counter
    from scripts import component_pilot as pilot

    prior = pilot.add_breaker_training(pilot.load_records(), json.loads(pilot.ADDITIONS.read_text()))
    additions = json.loads(pilot.RCBO_TRAINING.read_text())
    assert Counter((r["label"], r["split"]) for r in additions) == {("rcbo", "train"): 24}
    combined = pilot.add_breaker_training(prior, additions)
    assert combined[:len(prior)] == prior
    assert [sum(c.values()) for c in validate(combined).values()] == [292, 46, 46]
    cases = pilot.breaker_cases(combined)
    assert Counter(r["label"] for r in cases) == {"mcb": 4, "mccb": 4, "rcbo": 4, "rcd": 4}
    for key in ("source", "sha256"):
        changed = dict(additions[0], **{key: cases[0][key]})
        with pytest.raises(ValueError, match="reserved breaker photos by "+key):
            pilot.add_breaker_training(prior, [changed])
