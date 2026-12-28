"""Train a research-only breaker classifier on frozen YOLO features."""
import argparse
import copy
from collections import Counter, defaultdict
from dataclasses import replace
from io import BytesIO
import json
from pathlib import Path

import numpy as np
from PIL import Image, ImageOps

from desktop.services.component_detector import validate_model_class_map
from desktop.services.component_pipeline import _deduplicate_proposals, _intersection_over_union
from desktop.services.open_vocabulary_detector import OpenVocabularyProposal
from scripts.component_pilot import (
    ADDITIONS, RCBO_TRAINING, ROOT, add_breaker_training, boxes, breaker_cases, load_records,
)
from scripts.evaluate_cable_desktop import score
from scripts.evaluate_component_review import check_model, miss_reason, prepare_inputs, review_cases

LABELS = ("mcb", "mccb", "rcbo", "rcd")
LAYERS = (4, 6, 8, 10)
SIZE = 288
BASELINE = "9476e7c7f86564ff066f827e2287e7e53275e803419c4e3274997f38b8a760fb"


def partitions():
    original = load_records()
    combined = original
    for manifest in (ADDITIONS, RCBO_TRAINING):
        combined = add_breaker_training(combined, json.loads(manifest.read_text()))
    training = [r for r in combined if r["split"] == "train" and r["label"] in LABELS]
    validation = [r for r in original if r["split"] == "val"]
    lines = (ROOT/"examples/cable_pilot.sha256").read_text().splitlines()
    test = review_cases(original, lines)
    return training, validation, {
        "test": [r for r in test if r["label"]],
        "breakers": breaker_cases(combined),
        "controls": [r for r in test if not r["label"]],
    }


def load_photo(path, component=True):
    with Image.open(path) as source:
        if not component:
            return ImageOps.exif_transpose(source).convert("RGB")
        rgba = ImageOps.exif_transpose(source).convert("RGBA")
        image = Image.new("RGB", rgba.size, "white")
        image.paste(rgba, mask=rgba.getchannel("A"))
    # Match the pilot preprocessing.
    image.thumbnail((896, 896))
    with BytesIO() as buf:
        image.save(buf, "JPEG", quality=95)
        with Image.open(buf) as jpeg:
            return jpeg.convert("RGB")


def pixel_box(image, box):
    return tuple(d * x for d, x in zip(image.size * 2, box))


def training_crops(rows, directory):
    for row in rows:
        if row["split"] != "train" or row["label"] not in LABELS:
            raise ValueError("Expected training-only breaker photos")
        image = load_photo(directory/row["sha256"])
        for box in boxes(row):
            yield row["label"], image.crop(pixel_box(image, box))


def features(net, crops):
    import torch

    vectors = []
    with torch.inference_mode():
        for i in range(0, len(crops), 8):
            batch = [np.asarray(ImageOps.pad(im, (SIZE, SIZE), color=(114,)*3))
                     for im in crops[i:i+8]]
            x = torch.from_numpy(np.stack(batch)).permute(0, 3, 1, 2).float() / 255
            vectors.extend(net(x, embed=LAYERS))
    return torch.stack(vectors).cpu().numpy().astype(np.float64)


def normalize(x):
    return x / np.maximum(np.linalg.norm(x, axis=1, keepdims=True), 1e-9)


def fit(x, labels):
    """Class-balanced ridge regression in the sample space."""
    counts = Counter(labels)
    if set(counts) != set(LABELS) or len(x) != len(labels):
        raise ValueError("All four breaker types must be represented")
    center = x.mean(axis=0)
    z = normalize(x - center)
    y = np.eye(len(LABELS))[[LABELS.index(label) for label in labels]]
    penalty = np.array([counts[k] * len(LABELS) / len(labels) for k in labels])
    coef = z.T @ np.linalg.solve(z @ z.T + np.diag(penalty), y)
    return center, coef


def classify(model, x):
    center, coef = model
    scores = normalize(x - center) @ coef
    results = []
    for values in scores:
        best, runner_up = np.argsort(-values, kind="stable")[:2]
        results.append((LABELS[best], float(values[best] - values[runner_up])))
    return results


def crop_candidates(predictions):
    """Never rewrite another family or silently resolve competing breaker boxes."""
    indices = [i for i, b in enumerate(predictions) if b.class_name in LABELS]
    return [i for i in indices if all(
        i == j or _intersection_over_union(predictions[i], predictions[j]) < 0.80
        for j in indices)]


def collect(detector, net, model, rows, directory, active):
    samples = []
    for row in rows:
        image = load_photo(directory/row["sha256"], row["label"] is not None)
        truth = []
        if row["label"]:
            truth = [OpenVocabularyProposal("", row["label"], "", 1, *pixel_box(image, row["box"]))]
        result = detector.predict(image, imgsz=352, conf=0.35, device="cpu", verbose=False)[0]
        detections = []
        for item in result.boxes:
            label = result.names[int(item.cls.item())]
            if label in active:
                detections.append(OpenVocabularyProposal(
                    label, label, label, float(item.conf.item()), *item.xyxy[0].tolist()))
        predictions = _deduplicate_proposals(detections)
        candidates = crop_candidates(predictions)
        crops = []
        for index in candidates:
            b = predictions[index]
            crop = image.crop((b.x1, b.y1, b.x2, b.y2))
            crops.append(crop)
        votes = classify(model, features(net, crops)) if crops else []
        samples.append((row["sha256"], truth, predictions, dict(zip(candidates, votes))))
    return samples


def measure(samples, margin=None, pair_only=False):
    totals = Counter(tp=0, fp=0, fn=0)
    details = {k: Counter(tp=0, fp=0, fn=0) for k in LABELS}
    changes = []
    alerts = 0
    for digest, truth, predictions, votes in samples:
        revised = []
        for index, b in enumerate(predictions):
            label, gap = votes.get(index, (b.class_name, 0))
            allowed = not pair_only or {b.class_name, label} == {"mcb", "rcbo"}
            if allowed and margin is not None and gap > margin and label != b.class_name:
                changes.append(dict(sha256=digest, original=b.class_name, proposed=label,
                                    target=truth[0].class_name if truth else None, margin=gap))
                # Retain detection order for scoring. The margin is not a probability.
                b = replace(b, class_name=label, predicted_phrase=label, display_name=label)
            revised.append(b)
        alerts += int(not truth and bool(revised))
        for name, event in score(revised, truth):
            totals[event] += 1
            if name in details:
                details[name][event] += 1
    return dict(photos=len(samples), counts=totals, breakers=details,
                changes=changes, controls_with_alerts=alerts)


def diagnose_misses(samples):
    """Count missed targets by cause before the crop classifier changes any labels."""
    reasons = defaultdict(Counter)
    for _, truth, predictions, _ in samples:
        for label, event in score(predictions, truth):
            if event == "fn":
                reasons[label][miss_reason(truth[0], predictions)] += 1
    return dict(reasons)


def select(validation):
    """Choose by validation matches alone, retaining the baseline on ties."""
    rules = [(None, False), (0.0, True), (0.20, False), (0.10, False), (0.0, False)]
    results = [dict(margin=m, pair_only=pair, **measure(validation, m, pair))
               for m, pair in rules]
    best = max(results, key=lambda result: result["counts"]["tp"])
    return (best["margin"], best["pair_only"]), results


def run(weights, inputs, output, fetch=False):
    from ultralytics import YOLO

    report = check_model(weights, load_records())
    if report["sha256"] != BASELINE:
        raise ValueError("Expected the research checkpoint from run 52230201455")
    train, val, held_out = partitions()
    prepare_inputs(train + val, inputs, fetch)
    output.mkdir(parents=True, exist_ok=False)
    detector = YOLO(str(weights))
    validate_model_class_map(detector.names)
    # Keep the feature extractor separate from any fusion done by predict().
    net = copy.deepcopy(detector.model).eval()
    labels, crops = zip(*training_crops(train, inputs))
    model = fit(features(net, crops), labels)
    np.savez(output/"breaker_ridge.npz", center=model[0], coef=model[1], labels=LABELS)
    evaluate(inputs, output, detector, net, model, report, val, held_out,
             len(train), Counter(labels), fetch)


def evaluate(inputs, output, detector, net, model, report, val, held_out,
             train_photos, train_counts, fetch):
    active = set(report["trained_classes"])
    validation = collect(detector, net, model, val, inputs, active)
    rule, sweep = select(validation)
    result = dict(checkpoint=report["sha256"], train_photos=train_photos, train_boxes=train_counts,
                  feature_layers=LAYERS, crop_size=SIZE, validation=sweep,
                  selected=dict(margin=rule[0], pair_only=rule[1]), evaluation={})
    print("Validation selection", result["selected"], flush=True)
    for split, rows in held_out.items():
        prepare_inputs(rows, inputs, fetch)
        samples = collect(detector, net, model, rows, inputs, active)
        before, after = measure(samples), measure(samples, *rule)
        if split == "test":
            expected = report["desktop"]["counts"]
            if (before["breakers"] != {k: expected[k] for k in LABELS}
                    or any(sum(row[key] for row in expected.values()) != before["counts"][key]
                           for key in ("tp", "fp", "fn"))):
                raise ValueError("Desktop baseline did not reproduce")
        result["evaluation"][split] = dict(
            baseline=before, candidate=after, baseline_missed_targets=diagnose_misses(samples))
        print(split, before["counts"], after["counts"], flush=True)
    (output/"breaker_refinement.json").write_text(json.dumps(result, indent=2)+"\n")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("weights", type=Path)
    parser.add_argument("--inputs", type=Path, default=Path(".datasets/breaker-refiner"))
    parser.add_argument("--output", type=Path, default=Path("runs/breaker-refiner"))
    parser.add_argument("--fetch", action="store_true")
    args = parser.parse_args()
    run(args.weights, args.inputs, args.output, args.fetch)
