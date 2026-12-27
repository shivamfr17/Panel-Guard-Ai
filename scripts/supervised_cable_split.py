"""Repartition an exported MVTec cable dataset for a supervised pilot.

The source anomaly benchmark is read-only. These results must not be
compared with the official unsupervised benchmark.
"""
from collections import defaultdict
from pathlib import Path
import hashlib
import json
import random
import shutil
import yaml
from PIL import Image

CLASSES = ["bent_wire", "cable_swap", "combined", "cut_inner_insulation",
           "cut_outer_insulation", "missing_cable", "missing_wire", "poke_insulation"]
SPLITS = ("train", "val", "test")


def records(root):
    seen = set()
    for split in SPLITS:
        images = root / split / "images"
        if not images.is_dir():
            raise ValueError(f"Missing {images}")
        for image in sorted(images.iterdir()):
            if image.suffix.lower() not in {".jpg", ".jpeg", ".png"}:
                continue
            label = root / split / "labels" / (image.stem + ".txt")
            classes = set()
            for row in label.read_text().splitlines():
                if not row.strip():
                    continue
                idx, *values = row.split()
                cls = int(idx)
                x, y, w, h = map(float, values)
                if not (0 <= cls < len(CLASSES) and w > 0 and h > 0 and
                        0 <= x <= 1 and 0 <= y <= 1 and
                        w / 2 <= min(x, 1 - x) + 1e-6 and
                        h / 2 <= min(y, 1 - y) + 1e-6):
                    raise ValueError(f"Invalid box in {label}")
                classes.add(cls)
            if len(classes) > 1:
                raise ValueError(f"Expected one defect category per MVTec image: {label}")
            with Image.open(image) as source:
                digest = hashlib.sha256(source.convert("RGB").tobytes()).hexdigest()
            if digest in seen:
                raise ValueError(f"Duplicate photo: {image}")
            seen.add(digest)
            yield split, next(iter(classes), -1), image, label, digest


def verify(root):
    counts = {split: [0] * (len(CLASSES) + 1) for split in SPLITS}
    for split, category, *_ in records(root):
        counts[split][category] += 1
    for split, totals in counts.items():
        missing = [name for name, n in zip(CLASSES + ["good"], totals) if not n]
        if missing:
            raise ValueError(f"{split} lacks {missing}. Run supervised_cable_split.py before training.")
    return counts


def build(source, target, seed=2026, max_normal=None):
    source, target = Path(source).resolve(), Path(target).resolve()
    if target.exists():
        raise FileExistsError(f"Choose a new output folder: {target}")
    config = next(p for p in (source / "data.yaml", source / "cable_defects.yaml") if p.is_file())
    names = yaml.safe_load(config.read_text())["names"]
    if isinstance(names, dict):
        names = [names[k] for k in range(len(names))]
    if names != CLASSES:
        raise ValueError("Unexpected cable class order")
    groups = defaultdict(list)
    for split, category, image, label, digest in records(source):
        groups[category].append((image, label, digest))
    rng = random.Random(seed)
    allocations = []
    for category in range(-1, len(CLASSES)):
        group = groups[category]
        rng.shuffle(group)
        if category == -1 and max_normal is not None:
            group = group[:max_normal]
        if len(group) < 3:
            raise ValueError(f"Need at least three distinct images for category {category}")
        n = max(1, round(0.15 * len(group)))
        for i, (image, label, digest) in enumerate(group):
            split = "test" if i < n else "val" if i < 2*n else "train"
            allocations.append((split, image, label, digest))
    target.mkdir(parents=True)
    manifest = []
    for split, image, label, digest in allocations:
        for kind, src in (("images", image), ("labels", label)):
            dst = target / split / kind / (digest + src.suffix.lower())
            dst.parent.mkdir(exist_ok=True, parents=True)
            shutil.copyfile(src, dst)
        manifest.append(dict(source=image.relative_to(source).as_posix(), split=split, rgb_sha256=digest))
    config = {"path": str(target), "nc": len(CLASSES), "names": CLASSES,
              **{s: f"{s}/images" for s in SPLITS}}
    (target / "data.yaml").write_text(yaml.safe_dump(config, sort_keys=False))
    counts = verify(target)
    (target / "split.json").write_text(json.dumps({
        "protocol": "supervised pilot, not the MVTec benchmark", "seed": seed,
        "counts": counts, "categories": CLASSES + ["good"], "files": manifest,
    }, indent=2))
    return counts


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("target", type=Path)
    parser.add_argument("--seed", type=int, default=2026)
    parser.add_argument("--max-normal", type=int)
    args = parser.parse_args()
    print(build(args.source, args.target, args.seed, args.max_normal))
