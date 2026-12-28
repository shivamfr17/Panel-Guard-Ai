"""Replay the component test split and measure alerts on separate cable controls."""
import argparse
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
from contextlib import redirect_stdout
from hashlib import sha256
import json
from pathlib import Path
import re
import sys
from tempfile import TemporaryDirectory

from PIL import Image, ImageOps

from desktop.services.component_detector import detect_components
from desktop.services.component_pipeline import _deduplicate_proposals, _intersection_over_union
from desktop.services.open_vocabulary_detector import OpenVocabularyProposal
from scripts.component_pilot import DATA, REV, boxes, load_records, validate
from scripts.evaluate_cable_desktop import score
from scripts.fetch_cable_pilot import MIRRORS, ROOT, fetch

# A normal cable cross-section is a negative only for this close-up taxonomy.
CONTROL_CLASSES = {
    "busbar", "cabinet_fan", "cable_connector", "cable_gland", "contactor",
    "control_relay", "current_transformer", "fuse", "hmi", "mcb", "mccb", "plc",
    "push_button", "rcbo", "rcd", "selector_switch", "switch_mode_power_supply",
    "terminal_block", "thermal_overload_relay", "variable_frequency_drive",
}


def review_cases(records, lines):
    validate(records)
    used = {r["sha256"] for r in records}
    cases = [r for r in records if r["split"] == "test"]
    if any(len(boxes(r)) != 1 for r in cases):
        raise ValueError("This diagnostic requires one target per test photo")
    sources = set()
    for line in lines:
        digest, path = line.split()
        if not re.fullmatch(r"cable/(?:test|train)/good/[0-9]+\.png", path):
            continue
        if digest in used or path in sources:
            raise ValueError("Duplicate or overlapping control photo")
        sources.add(path)
        used.add(digest)
        cases.append(dict(sha256=digest, source=path, label=None))
    if not sources or any(not re.fullmatch("[a-f0-9]{64}", r["sha256"]) for r in cases):
        raise ValueError("Missing controls or invalid digest")
    return cases


def check_model(weights, records):
    report = json.loads(weights.with_suffix(".provenance.json").read_text())
    if sha256(weights.read_bytes()).hexdigest() != report["sha256"]:
        raise ValueError("Model and provenance do not match")
    active = set(report["trained_classes"])
    if active != {r["label"] for r in records} or not active <= CONTROL_CLASSES:
        raise ValueError("Model classes incompatible with this control set")
    if report["revision"] != REV or report["dataset"] != DATA:
        raise ValueError("Unexpected component dataset")
    return report


def prepare_inputs(cases, directory, download):
    def acquire(row):
        source, digest = row["source"], row["sha256"]
        path = directory/digest
        if not download and not path.is_file():
            raise FileNotFoundError(f"Missing {digest}. Use --fetch to prepare inputs.")
        if row["label"] is None:
            urls = [base + source for base in MIRRORS]
        else:
            urls = [f"https://huggingface.co/datasets/{DATA}/resolve/{rev}/{source}"
                    for rev in (REV, "main")]
        fetch(path, digest, urls)

    with ThreadPoolExecutor(max_workers=4) as pool:
        list(pool.map(acquire, cases))


def predict(row, directory, scratch, weights):
    source = directory/row["sha256"]
    label = row["label"]
    target = None
    if label is not None:
        # Match the pilot's EXIF orientation, white matte, scale and JPEG quality.
        with Image.open(source) as image:
            rgba = ImageOps.exif_transpose(image).convert("RGBA")
            rgb = Image.new("RGB", rgba.size, "white")
            rgb.paste(rgba, mask=rgba.getchannel("A"))
        rgb.thumbnail((896, 896))
        source = scratch/"test.jpg"
        rgb.save(source, quality=95)
        coords = [u*d for u, d in zip(row["box"], rgb.size*2)]
        target = OpenVocabularyProposal(label, label, label, 1, *coords)
    detections = detect_components(source, weights, confidence_threshold=0.35, image_size=352)
    return target, detections


def miss_reason(target, proposals):
    """Attribute a single-target miss to the first overlapping prediction, if any."""
    return next((b.class_name for b in proposals if _intersection_over_union(b, target) >= 0.50),
                "poor_overlap" if proposals else "no_prediction")


def summarize(samples, active):
    counts = {key: dict(tp=0, fp=0, fn=0) for key in sorted(active)}
    misses = defaultdict(Counter)
    negative_boxes = Counter()
    controls = alarms = positives = 0
    for target, detections in samples:
        proposals = _deduplicate_proposals([b for b in detections if b.class_name in active])
        if target is None:
            controls += 1
            alarms += bool(proposals)
            negative_boxes.update(b.class_name for b in proposals)
            continue
        positives += 1
        for label, event in score(proposals, [target]):
            counts[label][event] += 1
            if event == "fn":
                misses[label][miss_reason(target, proposals)] += 1
    if not controls or not positives:
        raise ValueError("Both test photos and controls are required")
    return dict(
        test_photos=positives, counts=counts, missed_targets=dict(misses),
        cable_controls=dict(photos=controls, photos_with_alerts=alarms,
                            false_boxes_by_class=negative_boxes),
    )


def evaluate(weights, directory, download=False):
    records = load_records()
    report = check_model(weights, records)
    lines = (ROOT/"examples/cable_pilot.sha256").read_text().splitlines()
    cases = review_cases(records, lines)
    prepare_inputs(cases, directory, download)
    with TemporaryDirectory() as tmp:
        samples = (predict(r, directory, Path(tmp), weights) for r in cases)
        result = summarize(samples, report["trained_classes"])
    result.update(sha256=report["sha256"], confidence=0.35, image_size=352, iou=0.50,
                  matches_saved_counts=result["counts"] == report["desktop"]["counts"])
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("weights", type=Path)
    parser.add_argument("--inputs", type=Path, default=ROOT/".datasets/component-review/inputs")
    parser.add_argument("--fetch", action="store_true", help="Download missing verified inputs")
    parser.add_argument("--save", action="store_true",
                        help="Save a matching component_review.json beside the checkpoint")
    args = parser.parse_args()
    # Keep first-run library diagnostics out of the JSON report.
    with redirect_stdout(sys.stderr):
        result = evaluate(args.weights, args.inputs, args.fetch)
    output = json.dumps(result, indent=2, sort_keys=True)
    print(output)
    if not result["matches_saved_counts"]:
        raise SystemExit("Replay differed from the recorded desktop counts")
    if args.save:
        args.weights.with_name("component_review.json").write_text(output + "\n", encoding="utf-8")
