import pytest
import yaml
from PIL import Image

from scripts.supervised_cable_split import CLASSES, SPLITS, build, verify


def benchmark(root):
    for split in SPLITS:
        for name in ("images", "labels"):
            (root / split / name).mkdir(parents=True)
    (root / "data.yaml").write_text(yaml.safe_dump({"names": CLASSES}))
    for cls in range(-1, len(CLASSES)):
        for i in range(6):
            split = "test" if cls >= 0 else ("train" if i < 4 else "val")
            name = f"{cls}_{i}"
            Image.new("RGB", (16, 16), (cls+1, i, 17)).save(root / split / "images" / (name + ".png"))
            (root / split / "labels" / (name + ".txt")).write_text(
                "" if cls < 0 else f"{cls} 0.5 0.5 0.25 0.25\n")


def test_stratified_and_reproducible(tmp_path):
    source = tmp_path / "source"
    benchmark(source)
    with pytest.raises(ValueError, match="train lacks"):
        verify(source)
    a, b = tmp_path / "a", tmp_path / "b"
    counts = build(source, a)
    assert counts == {"train": [4]*9, "val": [1]*9, "test": [1]*9}
    build(source, b)
    assert (a / "split.json").read_bytes() == (b / "split.json").read_bytes()
    assert len(list((source / "train/images").glob("*.png"))) == 4
    with pytest.raises(FileExistsError):
        build(source, a)


def test_reject_pixel_duplicates_across_partitions(tmp_path):
    benchmark(tmp_path)
    first = tmp_path / "train/images/-1_0.png"
    (tmp_path / "val/images/-1_5.png").write_bytes(first.read_bytes())
    with pytest.raises(ValueError, match="Duplicate photo"):
        build(tmp_path, tmp_path / "out")
