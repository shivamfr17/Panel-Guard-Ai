"""Offline breaker specialist experiment. All generated files stay outside models/."""
import argparse
from collections import Counter, defaultdict
from hashlib import sha256
import json
from pathlib import Path
import random

from PIL import Image, ImageDraw, ImageEnhance
import yaml

from desktop.services.component_catalog import COMPONENT_CLASSES
from desktop.services.component_detector import validate_model_class_map
from scripts.component_pilot import ADDITIONS, ROOT, boxes, box_line, load_records
from scripts.evaluate_cabinet_holdout import load_holdout
from scripts.evaluate_component_review import check_model, prepare_inputs
from scripts.train_breaker_refiner import BASELINE, LABELS, load_photo, partitions, training_crops

SEED = 4429
LAYOUTS = 96
EPOCHS = 10


def splits(with_components=False):
    # Also verify that none of the cabinet source files have entered a pilot split.
    load_holdout()
    train, val, _ = partitions()
    backgrounds = [r for r in json.loads(ADDITIONS.read_text()) if r["label"] is None]
    train = train + backgrounds
    if with_components:
        train += [r for r in load_records() if r["split"] == "train" and r["label"] not in LABELS]
    else:
        val = [r for r in val if r["label"] in LABELS]
    if (any(r["split"] != "train" for r in train)
            or any(r["split"] != "val" for r in val)
            or len({r["sha256"] for r in train + val}) != len(train) + len(val)):
        raise ValueError("Unexpected split or duplicate input")
    return train, val


def render_layout(pool, rng, width=640, height=480):
    """Generate a private training example, preserving individual device boundaries."""
    background = rng.randint(76, 201)
    image = Image.new("RGB", (width, height), (background,) * 3)
    draw = ImageDraw.Draw(image)
    marks = []
    rows = rng.choice((1, 2, 2, 3))
    pitch = height // rows
    for i in range(rows):
        center = round((i + 0.5) * pitch)
        device_height = round(pitch * rng.uniform(0.50, 0.81))
        rail = rng.randint(80, 190)
        draw.rectangle((0, center-14, width, center+14), fill=(rail,)*3, outline="#393d40", width=2)
        left = rng.randint(8, 55)
        while left < width - 40:
            label = rng.choice(LABELS)
            original = rng.choice(pool[label])
            aspect = original.width / original.height
            device_width = max(12, round(device_height * aspect * rng.uniform(0.69, 1.03)))
            # Side-by-side runs can share the same product appearance.
            repeats = rng.randint(1, 2 if label == "mccb" else 6)
            if left + device_width > width - 4:
                break
            for _ in range(repeats):
                if left + device_width > width - 4:
                    break
                top = center - device_height // 2 + rng.randint(-2, 2)
                right, bottom = left + device_width, top + device_height
                for x in (left + device_width // 3, left + device_width * 2 // 3):
                    for y in (center-pitch//2, center+pitch//2):
                        color = rng.choice(("#262632", "#265280", "#623323", "#9c9d99"))
                        draw.line((x+rng.randint(-18, 18), y, x, center), fill=color, width=rng.randint(2, 7))
                device = original.resize((device_width, device_height), Image.Resampling.LANCZOS)
                device = ImageEnhance.Brightness(device).enhance(rng.uniform(0.75, 1.06))
                image.paste(device, (left, top))
                marks.append((label, (left/width, top/height, right/width, bottom/height)))
                left = right + rng.randint(0, 4)
            left += rng.randint(1, 19)
    if not marks:
        raise ValueError("No devices in generated layout")
    return image, marks


def save_pair(folder, stem, image, marks):
    image.save(folder / "images" / (stem + ".jpg"), quality=95)
    lines = [box_line(label, box) for label, box in marks]
    (folder / "labels" / (stem + ".txt")).write_text("".join(line + "\n" for line in lines))


def prepare(inputs, output, download=False, with_components=False, mounted=False):
    if mounted and with_components:
        raise ValueError("Mounted regions are labeled for the four breaker classes only")
    train, val = splits(with_components)
    prepare_inputs(train + val, inputs, download)
    data = output / "dataset"
    for split, rows in [("train", train), ("val", val)]:
        for sub in ("images", "labels"):
            (data / split / sub).mkdir(parents=True, exist_ok=False)
        for row in rows:
            image = load_photo(inputs / row["sha256"], row["label"] is not None)
            marks = [(row["label"], box) for box in boxes(row)]
            save_pair(data / split, row["sha256"], image, marks)
    pool = defaultdict(list)
    positives = [r for r in train if r["label"] is not None]
    # Keep layouts and RNG sequence identical across experiments.
    breaker_rows = [r for r in positives if r["label"] in LABELS]
    for label, crop in training_crops(breaker_rows, inputs):
        pool[label].append(crop)
    rng = random.Random(SEED)
    counts = Counter()
    for index in range(LAYOUTS):
        image, marks = render_layout(pool, rng)
        counts.update(label for label, _ in marks)
        save_pair(data / "train", f"layout_{index:03}", image, marks)
    config = data / "data.yaml"
    config.write_text(yaml.safe_dump(dict(path=str(data.resolve()), names=COMPONENT_CLASSES,
                                         train="train/images", val="val/images")))
    summary = dict(train_photos=len(positives), backgrounds=len(train)-len(positives),
                   val_photos=len(val), layouts=LAYOUTS, synthetic_boxes=counts, seed=SEED)
    if mounted:
        from scripts import mounted_breakers
        summary["mounted"] = mounted_breakers.export(
            inputs, download, lambda *args: save_pair(data / "train", *args), SEED)
    (output / "inputs.json").write_text(json.dumps(summary, indent=2, sort_keys=True))
    return config, summary


def run(weights, inputs, output, download=False, with_components=False, mounted=False):
    if mounted and with_components:
        raise ValueError("Mounted regions are labeled for the four breaker classes only")
    output = output.resolve()
    if (output == ROOT / "models" or ROOT / "models" in output.parents
            or output.is_relative_to(inputs.resolve())):
        raise ValueError("Use a new experiment folder outside the installer and input cache")
    if check_model(weights, load_records())["sha256"] != BASELINE:
        raise ValueError("Use the frozen research checkpoint from run 52230201455")
    import torch
    from ultralytics import YOLO

    output.mkdir(parents=True, exist_ok=False)
    config, summary = prepare(inputs, output, download, with_components, mounted)
    print("Verified training inputs", summary, flush=True)
    model = YOLO(str(weights))
    validate_model_class_map(model.names)
    model.add_callback("on_pretrain_routine_start", lambda trainer: torch.set_num_threads(2))
    model.train(data=str(config), epochs=EPOCHS, device="cpu", imgsz=352, batch=8,
                workers=0, seed=SEED, freeze=10, optimizer="AdamW", lr0=0.0008,
                warmup_epochs=1, translate=0.05, scale=0.18, mosaic=0, degrees=3,
                fliplr=0, plots=False, amp=False, project=str(output), name="fit")
    best = Path(model.trainer.best)
    labels = sorted({r["label"] for r in load_records()}) if with_components else LABELS
    report = dict(summary, base_sha256=BASELINE, epochs=EPOCHS,
                  checkpoint_sha256=sha256(best.read_bytes()).hexdigest(), labels=labels,
                  purpose="Research only. Do not install or redistribute.")
    (output / "training.json").write_text(json.dumps(report, indent=2, sort_keys=True) + "\n")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("weights", type=Path)
    parser.add_argument("--inputs", type=Path, default=Path(".datasets/component-review/inputs"))
    parser.add_argument("--fetch", action="store_true")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--with-components", action="store_true",
                      help="Also train on the other sixteen equipment classes and validate all twenty")
    mode.add_argument("--mounted", action="store_true",
                      help="Add labeled real breaker rows to the specialist training split")
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    run(args.weights, args.inputs, args.out, args.fetch, args.with_components, args.mounted)
