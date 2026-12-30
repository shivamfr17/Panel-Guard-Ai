"""Compare full views and a fixed tile grid on evaluation-only cabinet photos."""
import argparse
from collections import Counter
from dataclasses import replace
from hashlib import sha256
import json
from pathlib import Path
import re

from PIL import Image, ImageOps

from desktop.services.component_detector import validate_model_class_map
from desktop.services.component_pipeline import _deduplicate_proposals, _intersection_over_union
from desktop.services.open_vocabulary_detector import OpenVocabularyProposal
from scripts.component_pilot import ADDITIONS, BREAKER_CHECK, RCBO_TRAINING, ROOT, load_records
from scripts.evaluate_cable_desktop import score
from scripts.evaluate_component_review import check_model
from scripts.evaluate_empty_retry import BASE_SIZE, MIN_SCORE, predict
from scripts.fetch_cable_pilot import fetch
from scripts.train_breaker_refiner import BASELINE

MANIFEST = ROOT / "examples/cabinet_holdout.json"
MANIFEST_HASH = "ef1a70612766c22946c3874c9aa3f67c20a8ca52a12be6c74897094972ec8f51"
TARGETS = ("mcb", "mccb", "rcbo")


def existing_digests():
    rows = load_records()
    for manifest in (ADDITIONS, RCBO_TRAINING, BREAKER_CHECK):
        rows.extend(json.loads(manifest.read_text(encoding="utf-8")))
    lines = (ROOT / "examples/cable_pilot.sha256").read_text().splitlines()
    return {row["sha256"] for row in rows} | {line.split()[0] for line in lines if line.strip()}


def inside(box, outer):
    x, y, right, bottom = box
    return (all(type(value) is int for value in box)
            and outer[0] <= x < right <= outer[2] and outer[1] <= y < bottom <= outer[3])


def validate(photos, reserved, *, labels=TARGETS):
    seen = set(reserved)
    urls, names = set(), set()
    for photo in photos:
        digest = photo["sha256"]
        if not re.fullmatch("[0-9a-f]{64}", digest) or digest in seen or photo["url"] in urls:
            raise ValueError("Repeated, reserved or invalid cabinet photo")
        if not (photo["author"] and photo["license"].startswith("https://creativecommons.org/")
                and photo["page"].startswith("https://commons.wikimedia.org/wiki/File:")
                and photo["url"].startswith("https://upload.wikimedia.org/wikipedia/commons/")):
            raise ValueError("Missing or unexpected photo attribution")
        seen.add(digest)
        urls.add(photo["url"])
        regions = []
        for view in photo["views"]:
            region = view["region"]
            if view["name"] in names or not inside(region, [0, 0, *photo["size"]]):
                raise ValueError("Repeated name or invalid view")
            names.add(view["name"])
            for x, y, right, bottom in regions:
                if max(region[0], x) < min(region[2], right) and max(region[1], y) < min(region[3], bottom):
                    raise ValueError("Overlapping views would reuse evaluation pixels")
            regions.append(region)
            for label, *box in view["boxes"]:
                if label not in labels or not inside(box, region):
                    raise ValueError("Unknown label or invalid target coordinates")


def load_holdout():
    data = MANIFEST.read_text(encoding="utf-8").encode()
    if sha256(data).hexdigest() != MANIFEST_HASH:
        raise ValueError("The reserved cabinet annotations have changed")
    photos = json.loads(data)
    validate(photos, existing_digests())
    return photos


def load_image(photo, directory, download=False):
    path = directory / photo["sha256"]
    if not path.is_file() and not download:
        raise FileNotFoundError("Missing cabinet photo. Use --fetch once to cache the originals.")
    fetch(path, photo["sha256"], [photo["url"]])
    with Image.open(path) as raw:
        image = ImageOps.exif_transpose(raw).convert("RGB")
    if list(image.size) != photo["size"]:
        raise ValueError("Unexpected oriented image dimensions")
    return image


def targets(view):
    left, top, _, _ = view["region"]
    return [OpenVocabularyProposal(label, label, label, 1.0, x-left, y-top, right-left, bottom-top)
            for label, x, y, right, bottom in view["boxes"]]


def grid(width, height):
    """Use a quarter of the long edge with approximately 50% overlap."""
    side = (max(width, height) + 3) // 4

    def starts(length):
        last = max(0, length - side)
        if not last:
            return [0]
        # Spread the final overlap across the axis so the last two tiles
        # never differ by only a rounding pixel on large odd-sized images.
        steps = min(last, (2 * last + side - 1) // side)
        return [round(i * last / steps) for i in range(steps + 1)]

    for y in starts(height):
        for x in starts(width):
            yield x, y, min(width, x+side), min(height, y+side)


def scan_tiles(image, infer):
    for x, y, right, bottom in grid(*image.size):
        for box in infer(image.crop((x, y, right, bottom))):
            # Ignore fragments cut at internal tile edges. Retain genuine image edges.
            if ((x and box.x1 <= 1) or (y and box.y1 <= 1)
                    or (right < image.width and box.x2 >= right-x-1)
                    or (bottom < image.height and box.y2 >= bottom-y-1)):
                continue
            yield replace(box, x1=box.x1+x, x2=box.x2+x, y1=box.y1+y, y2=box.y2+y)


def prediction_detail(box, truth, region):
    """Return coordinates in the annotation frame. Maximum overlap is diagnostic only."""
    left, top = region[:2]
    corners = [box.x1+left, box.y1+top, box.x2+left, box.y2+top]
    same = [target for target in truth if box.class_name == target.class_name]
    return dict(label=box.class_name, confidence=round(box.confidence, 4),
                xyxy=[round(value, 1) for value in corners],
                best_same_class_iou=round(max((_intersection_over_union(box, t) for t in same), default=0), 4))


def evaluate(photos, load, infer, *, include_tiles=True):
    report = {}
    modes = ("single", "combined") if include_tiles else ("single",)
    for photo in photos:
        original = load(photo)
        for view in photo["views"]:
            image = original.crop(view["region"])
            truth = targets(view)
            first = infer(image)
            passes = {"single": first}
            row = {"targets": len(truth), "tiles": 0}
            if include_tiles:
                passes["combined"] = _deduplicate_proposals([*first, *scan_tiles(image, infer)])
                row["tiles"] = len(list(grid(*image.size)))
            for mode, proposals in passes.items():
                # Only these three classes are exhaustively labeled in the selected regions.
                relevant = [box for box in proposals if box.class_name in TARGETS]
                events = list(score(relevant, truth))
                row[mode] = {
                    "counts": dict(Counter(action for _, action in events)),
                    "by_class": {key: dict(Counter(a for label, a in events if label == key))
                                 for key in TARGETS},
                    "predictions": [prediction_detail(box, truth, view["region"]) for box in relevant],
                    "unscored": dict(Counter(b.class_name for b in proposals if b.class_name not in TARGETS)),
                }
            report[view["name"]] = row
    return {"source_photos": len(photos), "views": report,
            "summary": {mode: summarize(report, mode) for mode in modes}}


def summarize(report, mode):
    counts = Counter(tp=0, fp=0, fn=0)
    by_class = {key: Counter(tp=0, fp=0, fn=0) for key in TARGETS}
    alerts = controls = 0
    for row in report.values():
        counts.update(row[mode]["counts"])
        for key in TARGETS:
            by_class[key].update(row[mode]["by_class"][key])
        if not row["targets"]:
            controls += 1
            alerts += bool(row[mode]["counts"].get("fp"))
    return dict(counts=counts, by_class=by_class, negative_views=controls, negative_views_with_alerts=alerts)


def run(weights, directory, download=False):
    from ultralytics import YOLO

    metadata = check_model(weights, load_records())
    if metadata["sha256"] != BASELINE:
        raise ValueError("Expected the frozen component pilot from run 52230201455")
    photos = load_holdout()
    detector = YOLO(str(weights))
    validate_model_class_map(detector.names)
    active = set(metadata["trained_classes"])
    results = evaluate(photos, lambda p: load_image(p, directory, download),
                       lambda image: predict(detector, image, active, BASE_SIZE))
    return dict(results, checkpoint=BASELINE, manifest=MANIFEST_HASH,
                input_size=BASE_SIZE, confidence=MIN_SCORE, match_iou=0.5)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("weights", type=Path)
    parser.add_argument("--inputs", type=Path, default=Path(".datasets/cabinet-holdout"))
    parser.add_argument("--fetch", action="store_true")
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    if args.out.exists():
        parser.error("Choose a new report path")
    result = run(args.weights, args.inputs, args.fetch)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    with args.out.open("x", encoding="utf-8") as handle:
        json.dump(result, handle, indent=2, sort_keys=True)
        handle.write("\n")
    print(json.dumps(result["summary"], indent=2))
