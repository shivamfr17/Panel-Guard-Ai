from pathlib import Path

import cv2
import numpy as np

from scripts.prepare_mvtec_defect_dataset import DEFECT_CLASSES, mask_to_yolo, prepare


def test_mask_conversion_creates_normalized_yolo_box():
    import tempfile

    with tempfile.TemporaryDirectory() as directory:
        mask = Path(directory) / "001_mask.png"
        image = np.zeros((100, 200), dtype=np.uint8)
        image[20:40, 40:80] = 255
        cv2.imwrite(str(mask), image)

        rows = mask_to_yolo(mask, DEFECT_CLASSES.index("bent_wire"), 20)

        assert len(rows) == 1
        parts = rows[0].split()
        assert int(parts[0]) == 0
        assert abs(float(parts[1]) - 0.30) < 0.001
        assert abs(float(parts[2]) - 0.30) < 0.001
        assert abs(float(parts[3]) - 0.20) < 0.001
        assert abs(float(parts[4]) - 0.20) < 0.001


def test_prepare_makes_independent_test_split(tmp_path):
    source = tmp_path / "mvtec"
    cable = source / "cable"
    (cable / "train" / "good").mkdir(parents=True)
    (cable / "test" / "good").mkdir(parents=True)
    (cable / "test" / "bent_wire").mkdir(parents=True)
    (cable / "ground_truth" / "bent_wire").mkdir(parents=True)

    for index in range(10):
        cv2.imwrite(str(cable / "train" / "good" / f"{index:03d}.png"),
                    np.full((64, 64, 3), 120, dtype=np.uint8))
    cv2.imwrite(str(cable / "test" / "good" / "good_test.png"),
                np.full((64, 64, 3), 100, dtype=np.uint8))
    cv2.imwrite(str(cable / "test" / "bent_wire" / "000.png"),
                np.full((64, 64, 3), 100, dtype=np.uint8))
    cv2.imwrite(str(cable / "ground_truth" / "bent_wire" / "000_mask.png"),
                np.pad(np.ones((20, 20), dtype=np.uint8) * 255, ((10, 34), (10, 34))))

    output = tmp_path / "dataset"
    manifest = prepare(source, output, 2026, 0.20, 20)

    assert len(manifest["train"]) == 8
    assert len(manifest["val"]) == 2
    assert {row["class"] for row in manifest["test"]} >= {"good", "bent_wire"}
    assert (output / "cable_defects.yaml").is_file()
    assert (output / "test" / "labels" / "bent_wire_000.txt").is_file()
