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
