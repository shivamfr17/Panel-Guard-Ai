"""Audit the full local source cache across ancestor pilots, DIN training and evaluation."""
import argparse
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path

from PIL import Image, ImageOps

from scripts import evaluate_cabinet_holdout as cabinet
from scripts import mounted_breakers as mounted
from scripts import train_din_transfer as din
from scripts.component_pilot import ADDITIONS, RCBO_TRAINING, load_records
from scripts.train_breaker_refiner import partitions


def sources(inputs, cabinets):
    rows = load_records()
    for manifest in ADDITIONS, RCBO_TRAINING:
        rows.extend(json.loads(manifest.read_text(encoding="utf-8")))
    for row in rows:
        yield row["split"], inputs / row["sha256"]
    _, _, held = partitions()
    # held["test"] is the same set of files already counted in load_records.
    for key in ("breakers", "controls"):
        for row in held[key]:
            yield "test", inputs / row["sha256"]
    for split_map in (mounted.load(), din.load()):
        for split, photos in split_map.items():
            for photo in photos:
                yield split, inputs / photo["sha256"]
    for photo in cabinet.load_holdout():
        yield "test", cabinets / photo["sha256"]


def fingerprint(path):
    if sha256(path.read_bytes()).hexdigest() != path.name:
        raise ValueError(f"Unexpected source digest for {path.name}")
    with Image.open(path) as raw:
        rgb = ImageOps.exif_transpose(raw)
        if "A" in rgb.getbands() or "transparency" in rgb.info:
            rgba = rgb.convert("RGBA")
            rgb = Image.new("RGB", rgba.size, "white")
            rgb.paste(rgba, mask=rgba.getchannel("A"))
        else:
            rgb = rgb.convert("RGB")
        rgb.thumbnail((896, 896))
        digest = sha256(f"{rgb.width}x{rgb.height}:".encode())
        digest.update(rgb.tobytes())
        return digest.hexdigest()


def audit(records):
    seen = {}
    counts = Counter()
    for split, path in records:
        key = fingerprint(path)
        if key in seen:
            prior_split, prior = seen[key]
            raise ValueError(f"Repeated pixels in {prior_split} and {split}: {prior} and {path.name}")
        seen[key] = (split, path.name)
        counts[split] += 1
    if set(counts) != {"train", "val", "test"}:
        raise ValueError("Expected training, validation and test sources")
    return dict(source_files_by_split=counts, distinct_normalized_images=len(seen))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--inputs", type=Path, default=Path(".datasets/component-review/inputs"))
    parser.add_argument("--cabinets", type=Path, default=Path(".datasets/cabinet-holdout"))
    args = parser.parse_args()
    print(json.dumps(audit(sources(args.inputs, args.cabinets)), indent=2, sort_keys=True))
