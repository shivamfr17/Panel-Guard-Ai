"""Train the reviewed component subset without overwriting the installed model."""
import argparse
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
import json
from pathlib import Path
import random
import re
import shutil

from PIL import Image, ImageOps
import yaml

from desktop.services.component_catalog import COMPONENT_CLASSES
from desktop.services.component_detector import validate_model_class_map
from scripts.fetch_cable_pilot import fetch, MIRRORS, MODEL, MODEL_HASH, ROOT

DATA = "sriom1/electrical-panels-dataset"
REV = "879cb5726bdb10b8ab6351f55c94dcba3de1d74b"
SPLITS = ("train", "val", "test")
ADDITIONS = ROOT/"examples/breaker_training.json"
RCBO_TRAINING = ROOT/"examples/rcbo_training.json"
BREAKER_CHECK = ROOT/"examples/breaker_check.json"
BREAKER_CHECK_HASH = "017ad84c443ce17e4f1d2475e9f57aa2802cf64a1df9648b466a51158a4baed4"


def breaker_cases(records):
    """Keep the 16 previously scored photos out of all pilot splits."""
    data = BREAKER_CHECK.read_text(encoding="utf-8").encode()
    if sha256(data).hexdigest() != BREAKER_CHECK_HASH:
        raise ValueError("Unexpected breaker evaluation manifest")
    cases = json.loads(data)
    for field in ("source", "sha256"):
        seen = {row[field] for row in cases}
        if len(seen) != len(cases) or seen.intersection(row[field] for row in records):
            raise ValueError(f"Overlap with reserved breaker photos by {field}")
    return cases


def load_records():
    root = Path(__file__).resolve().parents[1] / "examples"
    return [row for name in ("component_pilot.json", "component_expansion.json")
            for row in json.loads((root / name).read_text())]


def boxes(row):
    if row["label"] is None:
        return []
    return [row["box"], *row.get("extra_boxes", [])]


def add_breaker_training(records, additions):
    """Append only training rows. Never reuse the cable pilot or its controls."""
    reserved = {field for line in (ROOT/"examples/cable_pilot.sha256").read_text().splitlines()
                for field in line.split()}
    for row in additions:
        if row["split"] != "train" or row["label"] not in {"mcb", "rcbo", "mccb", "rcd", None}:
            raise ValueError("Expected a training-only breaker or cable background")
        if not re.fullmatch("[0-9a-f]{64}", row["sha256"]):
            raise ValueError("Invalid training digest")
        if row["source"] in reserved or row["sha256"] in reserved:
            raise ValueError("Overlap with reserved cable data")
    combined = records + additions
    validate(combined)
    return combined


def validate(records):
    breaker_cases(records)
    groups = {key: Counter() for key in SPLITS}
    digests, paths = set(), set()
    for row in records:
        path = row["source"]
        if ".." in path or path in paths:
            raise ValueError(f"Unexpected or repeated input path {path}")
        if row["sha256"] in digests:
            raise ValueError(f"Repeated input {path}")
        digests.add(row["sha256"])
        paths.add(path)
        label = row["label"]
        if label is None:
            if (row["split"] != "train" or "box" in row or "extra_boxes" in row
                    or not re.fullmatch(r"cable/train/good/[0-9]+\.png", path)):
                raise ValueError("Invalid training background")
            continue
        if not path.startswith("images/train/"):
            raise ValueError(f"Unexpected component source {path}")
        if label not in COMPONENT_CLASSES:
            raise ValueError(f"Unknown component {label}")
        for x, y, right, bottom in boxes(row):
            if not (0 <= x < right <= 1 and 0 <= y < bottom <= 1):
                raise ValueError(f"Invalid bounds for {path}")
        groups[row["split"]][label] += 1
    if not groups["train"] or any(set(g) != set(groups["train"]) for g in groups.values()):
        raise ValueError("Each component must have independent train, validation and test photos")
    return groups


def box_line(label, box):
    x, y, r, b = box
    coords = ((x+r)/2, (y+b)/2, r-x, b-y)
    return str(COMPONENT_CLASSES.index(label))+" "+" ".join(f"{v:.8f}" for v in coords)


def prepare(records, root):
    validate(records)
    root.mkdir(parents=True, exist_ok=False)
    for split in SPLITS:
        for sub in ("images", "labels"):
            (root/split/sub).mkdir(parents=True)

    def load(row):
        name = row["sha256"]
        tmp = root/"inputs"/name
        if row["label"] is None:
            urls = [base + row["source"] for base in MIRRORS]
        else:
            urls = [f"https://huggingface.co/datasets/{DATA}/resolve/{rev}/{row['source']}"
                    for rev in (REV, "main")]
        fetch(tmp, name, urls)
        with Image.open(tmp) as im:
            im = ImageOps.exif_transpose(im).convert("RGBA")
            rgb = Image.new("RGB", im.size, "white")
            rgb.paste(im, mask=im.getchannel("A"))
        rgb.thumbnail((896, 896))
        folder = root/row["split"]
        rgb.save(folder/"images"/(name+".jpg"), quality=95)
        lines = [box_line(row["label"], box) for box in boxes(row)]
        (folder/"labels"/(name+".txt")).write_text("".join(line+"\n" for line in lines))
        return sha256(rgb.tobytes()).hexdigest()

    with ThreadPoolExecutor(max_workers=5) as pool:
        fingerprints = list(pool.map(load, records))
    if len(fingerprints) != len(set(fingerprints)):
        raise ValueError("Duplicate decoded photos")
    config = {"path": str(root.resolve()), "names": COMPONENT_CLASSES,
              **{s: f"{s}/images" for s in SPLITS}}
    (root/"data.yaml").write_text(yaml.safe_dump(config))
    return root/"data.yaml"


def augment_training(root, records, count=48):
    """Generate extra layouts strictly from train crops. Never score these as real data."""
    rng = random.Random(520)
    train = root/"train"
    by_label = {}
    for row in records:
        if row["split"] == "train":
            for box in boxes(row):
                by_label.setdefault(row["label"], []).append((row["sha256"], box))
    crop_counts = Counter()
    stored_counts = Counter()
    for index in range(count):
        canvas = Image.new("RGB", (640, 640), (rng.randint(210, 254),)*3)
        marks = []
        for slot in range(4):
            label = rng.choice(sorted(by_label))
            digest, box = rng.choice(by_label[label])
            crop_counts[label] += 1
            with Image.open(train/"images"/(digest+".jpg")) as im:
                crop = im.crop(tuple(round(t*d) for t,d in zip(box, im.size*2)))
            side = rng.randint(175, 302)
            crop = ImageOps.contain(crop, (side, side))
            x = slot%2*320 + rng.randint(0, 320-crop.width)
            y = slot//2*320 + rng.randint(0, 320-crop.height)
            canvas.paste(crop, (x, y))
            marks.append(box_line(label, (x/640, y/640, (x+crop.width)/640, (y+crop.height)/640)))
        canvas.save(train/"images"/f"layout{index}.jpg", quality=93)
        target = train/"labels"/f"layout{index}.txt"
        target.write_text("\n".join(marks)+"\n")
        stored_counts.update(COMPONENT_CLASSES[int(line.split()[0])]
                             for line in target.read_text().splitlines())
    if stored_counts != crop_counts or sum(stored_counts.values()) != count * 4:
        raise ValueError("Layout labels disagree with the sampled training crops")
    return stored_counts


def desktop_counts(root, weights, trained):
    from desktop.services.component_detector import detect_components
    from desktop.services.component_pipeline import _deduplicate_proposals
    from scripts.evaluate_cable_desktop import score
    from desktop.services.open_vocabulary_detector import OpenVocabularyProposal
    tally = {label: dict(tp=0, fp=0, fn=0) for label in trained}
    for image in sorted((root/"test/images").glob("*.jpg")):
        with Image.open(image) as im:
            w, h = im.size
        labels = []
        for row in (root/"test/labels"/(image.stem+".txt")).read_text().splitlines():
            cls, x, y, bw, bh = map(float, row.split())
            name = COMPONENT_CLASSES[int(cls)]
            labels.append(OpenVocabularyProposal(name, name, name, 1,
                (x-bw/2)*w, (y-bh/2)*h, (x+bw/2)*w, (y+bh/2)*h))
        boxes = detect_components(image, weights, confidence_threshold=0.35, image_size=352)
        predictions = _deduplicate_proposals([b for b in boxes if b.class_name in tally])
        for label, key in score(predictions, labels):
            tally[label][key] += 1
    return tally


def run(epochs, with_breakers=False, with_rcbo=False):
    from ultralytics import YOLO
    records = load_records()
    supplement = None
    rcbo_supplement = None
    if with_breakers or with_rcbo:
        data = ADDITIONS.read_text(encoding="utf-8").encode()
        additions = json.loads(data)
        records = add_breaker_training(records, additions)
        supplement = dict(manifest=ADDITIONS.name, sha256=sha256(data).hexdigest(),
                          breaker_photos=Counter(r["label"] for r in additions if r["label"]),
                          background_photos=sum(r["label"] is None for r in additions),
                          background_source=MIRRORS[0], use="Noncommercial research only")
        print("Training supplement", supplement, flush=True)
    if with_rcbo:
        data = RCBO_TRAINING.read_text(encoding="utf-8").encode()
        additions = json.loads(data)
        if not additions or any(r["label"] != "rcbo" for r in additions):
            raise ValueError("Expected only RCBO training examples")
        records = add_breaker_training(records, additions)
        rcbo_supplement = dict(manifest=RCBO_TRAINING.name, sha256=sha256(data).hexdigest(),
                               photos=len(additions))
    groups = validate(records)
    print("Source counts", groups, flush=True)
    out = Path("runs/components").resolve()
    root = Path(".datasets/component-pilot").resolve()
    base = Path("yolo11n.pt").resolve()
    fetch(base, MODEL_HASH, [MODEL])
    config = prepare(records, root)
    layout_counts = augment_training(root, records)
    print("Verified layout labels", layout_counts, flush=True)
    model = YOLO(str(base))
    model.train(data=str(config), epochs=epochs, device="cpu", imgsz=352, batch=8, workers=0,
                seed=2026, freeze=10, patience=10, optimizer="AdamW", lr0=0.002,
                warmup_epochs=1, translate=0.08, scale=0.28, mosaic=0.22, close_mosaic=5,
                degrees=6, fliplr=0.35, cache="ram", amp=False, plots=False,
                project=str(out), name="fit", verbose=False)
    folder = Path(model.trainer.save_dir)
    weights = out/"panel_components.pt"
    shutil.copyfile(folder/"weights/best.pt", weights)
    best = YOLO(str(weights))
    validate_model_class_map(best.names)
    result = best.val(data=str(config), split="test", device="cpu", batch=8,
                      imgsz=352, workers=0, plots=False, project=str(out), name="heldout")
    active = sorted(groups["train"])
    report = dict(
        model="Panel Guard component close-up research pilot",
        trained_classes=active, all_model_classes=len(COMPONENT_CLASSES),
        checkpoint=weights.name, sha256=sha256(weights.read_bytes()).hexdigest(),
        base_sha256=MODEL_HASH, dataset=DATA, revision=REV,
        training_supplement=supplement, rcbo_supplement=rcbo_supplement,
        original_photo_counts=groups, additional_training_layouts=48,
        layout_box_counts=layout_counts,
        original_box_counts={s: Counter(r["label"] for r in records if r["split"] == s
                                       for _ in boxes(r)) for s in SPLITS},
        training_epochs=len((folder/"results.csv").read_text().splitlines())-1,
        test_scores={k:float(v) for k,v in result.results_dict.items()},
        per_class_ap50={COMPONENT_CLASSES[int(i)]:float(v)
                        for i,v in zip(result.box.ap_class_index, result.box.ap50)},
        desktop=dict(imgsz=352, confidence=0.35, iou=0.50,
                     counts=desktop_counts(root, weights, active)),
        limitations=["Small, visually screened web photo sample, no site validation.",
                     "Labels are visual estimates. No electrical condition or rating can be inferred.",
                     "No independent negative panel test. Review all predictions.",
                     "Research use only. Review source rights before redistribution."],
    )
    print("PILOT REPORT", json.dumps(report), flush=True)
    (out/"panel_components.provenance.json").write_text(json.dumps(report,indent=2)+"\n")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--epochs", type=int, default=26)
    parser.add_argument("--with-breakers", action="store_true",
                        help="Include the noncommercial training-only breaker and cable set")
    parser.add_argument("--with-rcbo", action="store_true",
                        help="Include the breaker supplement and additional RCBO examples")
    args = parser.parse_args()
    run(args.epochs, args.with_breakers, args.with_rcbo)
