"""Continue the mounted research model on individual DIN breakers, never an installed model."""
import argparse
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
import random

from PIL import Image, ImageEnhance, ImageOps

from desktop.services.component_detector import validate_model_class_map
from scripts import mounted_breakers as mounted
from scripts import train_breaker_rows as rows
from scripts.component_pilot import ROOT
from scripts.train_breaker_refiner import BASELINE, LABELS

MANIFEST = ROOT / "examples/din_transfer.json"
DIGEST = "d46e92070d29156ab61f6134362a6a016b078dfa80b984dabf17c942d0c7acf5"
PARENT = "278a136b30bee36b427980f68ec4c49a9d68b19dd41ba48d8504d1e0c5178c55"
SEED = 8039
EPOCHS = 8
BANKS = 72


def partition(extra):
    prior = mounted.load()
    # Run combined duplicate, cabinet grouping and holdout checks before separating the extension.
    earlier = prior["train"] + prior["test"]
    mounted.partition(earlier + extra)
    if {p["cabinet"] for p in extra} & {p["cabinet"] for p in earlier}:
        raise ValueError("New sources require separate cabinet identifiers")
    if {v["name"] for p in extra for v in p["views"]} & {
        v["name"] for p in mounted.cabinet.load_holdout() for v in p["views"]
    }:
        raise ValueError("Reserved view name")
    if any("Acti9_series_01.jpg" in p["page"] for p in extra):
        raise ValueError("Alternate view of an existing pair")
    return mounted.partition(extra)


def load():
    data = MANIFEST.read_text(encoding="utf-8").encode()
    if sha256(data).hexdigest() != DIGEST:
        raise ValueError("Unexpected DIN manifest")
    return partition(json.loads(data))


def bank(pool, backgrounds, rng):
    """Place complete same-width poles side by side at varied scales on training backgrounds."""
    canvas = ImageOps.fit(rng.choice(backgrounds), (640, 480))
    marks = []
    count = rng.randint(1, 3)
    pitch = 480 // count
    for index in range(count):
        device = rng.choice(pool)
        height = round(pitch * rng.uniform(.44, .87))
        width = max(12, round(height * device.width / device.height * rng.uniform(.88, 1.12)))
        spacing = width + rng.randrange(3)
        copies = rng.randint(2, min(15, 616 // spacing))
        left = rng.randint(6, 634 - copies * spacing)
        top = index * pitch + rng.randint(3, pitch - height - 3)
        device = device.resize((width, height), Image.Resampling.LANCZOS)
        for offset in range(copies):
            x = left + offset * spacing
            y = top + rng.randint(-2, 2)
            canvas.paste(ImageEnhance.Brightness(device).enhance(rng.uniform(.72, 1.14)), (x, y))
            marks.append(("mcb", (x / 640, y / 480, (x + width) / 640, (y + height) / 480)))
    return canvas, marks


def extend(train, inputs, folder, download):
    if not train or any(photo["split"] != "train" for photo in train):
        raise ValueError("Training photos only")
    rng = random.Random(SEED)
    poles, backgrounds = [], []
    source_counts, generated = Counter(), Counter()
    for photo in mounted.load()["train"] + train:
        image = mounted.cabinet.load_image(photo, inputs, download)
        for view in photo["views"]:
            if not view["boxes"]:
                negative = image.crop(view["region"])
                negative.thumbnail((1024, 1024))
                backgrounds.append(negative)
            for label, x, y, right, bottom in view["boxes"]:
                # Narrow frontal views only, leaving linked multiple poles intact.
                if label == "mcb" and (right-x)/(bottom-y) <= .32:
                    poles.append(image.crop((x, y, right, bottom)))
            if photo in train:
                source_counts.update(box[0] for box in view["boxes"])
                for n, (frame, marks) in enumerate(mounted.variants(image, view, rng)):
                    rows.save_pair(folder, f'din_{view["name"]}_{n}', frame, marks)
    if not poles or not backgrounds:
        raise ValueError("Missing training poles or negative regions")
    for n in range(BANKS):
        image, marks = bank(poles, backgrounds, rng)
        rows.save_pair(folder, f"bank_{n:03}", image, marks)
        generated.update(label for label, _ in marks)
    return dict(manifest=DIGEST, photos=len(train), boxes=source_counts, pole_crops=len(poles),
                backgrounds=len(backgrounds), layouts=BANKS, synthetic_boxes=generated,
                variants_per_view=mounted.VARIANTS)


def run(parent, inputs, out, download=False):
    if sha256(parent.read_bytes()).hexdigest() != PARENT:
        raise ValueError("Use the previous mounted research checkpoint")
    out = out.resolve()
    if out.is_relative_to(ROOT / "models") or out.is_relative_to(inputs.resolve()):
        raise ValueError("Choose a separate private experiment directory")
    train = load()["train"]
    import torch
    from ultralytics import YOLO

    out.mkdir(parents=True, exist_ok=False)
    config, report = rows.prepare(inputs, out, download, mounted=True)
    report["din"] = extend(train, inputs, config.parent / "train", download)
    report.update(base_sha256=BASELINE, parent_sha256=PARENT, labels=LABELS, epochs=EPOCHS,
                  transfer_seed=SEED, purpose="Private research only. Do not install or redistribute.")
    (out / "inputs.json").write_text(json.dumps(report, indent=2, sort_keys=True))
    print("Verified inputs", report, flush=True)
    model = YOLO(str(parent))
    validate_model_class_map(model.names)
    model.add_callback("on_pretrain_routine_start", lambda trainer: torch.set_num_threads(2))
    model.train(data=str(config), epochs=EPOCHS, device="cpu", imgsz=352, batch=8,
                workers=0, seed=SEED, freeze=10, optimizer="AdamW", lr0=.0005,
                warmup_epochs=1, translate=.06, scale=.28, mosaic=0, degrees=5, shear=4,
                fliplr=0, plots=False, amp=False, project=str(out), name="fit")
    report["checkpoint_sha256"] = sha256(Path(model.trainer.best).read_bytes()).hexdigest()
    (out / "training.json").write_text(json.dumps(report, indent=2, sort_keys=True) + "\n")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("parent", type=Path)
    parser.add_argument("--inputs", type=Path, default=Path(".datasets/component-review/inputs"))
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--fetch", action="store_true")
    args = parser.parse_args()
    run(args.parent, args.inputs, args.out, args.fetch)
