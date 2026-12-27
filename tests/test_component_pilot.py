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
