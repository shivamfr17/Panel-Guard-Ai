"""Choose one confidence threshold per 20-class model on validation only."""
import argparse
from collections import Counter
from fractions import Fraction
import json
from pathlib import Path

from desktop.services.component_detector import validate_model_class_map
from scripts import evaluate_cabinet_holdout as cabinet
from scripts.component_pilot import load_records
from scripts.evaluate_breaker_rows import verify_training
from scripts.evaluate_cable_desktop import score
from scripts.evaluate_component_review import check_model, prepare_inputs
from scripts.evaluate_empty_retry import BASE_SIZE, MIN_SCORE, collect, predict
from scripts.train_breaker_refiner import BASELINE, partitions

THRESHOLDS = tuple(i / 100 for i in range(35, 81, 5))


def counts(samples, threshold):
    total = Counter(tp=0, fp=0, fn=0)
    for truth, proposals in samples:
        retained = [p for p in proposals if p.confidence >= threshold]
        total.update(action for _, action in score(retained, truth))
    return total


def f1(stats):
    numerator = 2 * stats["tp"]
    return Fraction(numerator, max(1, numerator + stats["fp"] + stats["fn"]))


def select(validation):
    if not validation or not any(truth for truth, _ in validation):
        raise ValueError("Expected labeled validation photos")
    candidates = [dict(threshold=t, counts=counts(validation, t)) for t in THRESHOLDS]
    # Break exact ties in favour of more matches, then the lower threshold.
    selected = max(candidates, key=lambda row: (f1(row["counts"]), row["counts"]["tp"], -row["threshold"]))
    return selected["threshold"], candidates


def compare(samples, chosen):
    return {"default": counts(samples, MIN_SCORE), "selected": counts(samples, chosen)}


def cabinet_samples(detector, directory, download):
    samples = []
    for photo in cabinet.load_holdout():
        image = cabinet.load_image(photo, directory, download)
        for view in photo["views"]:
            proposals = predict(detector, image.crop(view["region"]), cabinet.TARGETS, BASE_SIZE)
            samples.append((cabinet.targets(view), proposals))
    return samples


def run(weights, folder, inputs, cabinets, download=False):
    from ultralytics import YOLO
    import torch

    info = check_model(weights, load_records())
    if info["sha256"] != BASELINE:
        raise ValueError("Unexpected frozen baseline")
    candidate, row_info = verify_training(folder)
    active = set(info["trained_classes"])
    if set(row_info["labels"]) != active:
        raise ValueError("Compare the two 20-class models only")
    _, validation, held_out = partitions()
    prepare_inputs(validation, inputs, download)
    results = dict(baseline_sha256=BASELINE, mixed_sha256=row_info["checkpoint_sha256"],
                   input_size=BASE_SIZE, default=MIN_SCORE, match_iou=0.5,
                   cabinet_manifest=cabinet.MANIFEST_HASH)

    def scan(detector, records, original=False):
        rows = collect(detector, active, records, inputs, [], originals=original)
        return [(truth, boxes) for _, truth, boxes, _ in rows]

    models = {}
    for name, checkpoint in [("baseline", weights), ("mixed", candidate)]:
        model = YOLO(str(checkpoint))
        validate_model_class_map(model.names)
        model.add_callback("on_predict_start", lambda predictor: torch.set_num_threads(2))
        models[name] = model
        chosen, sweep = select(scan(model, validation))
        results[name] = dict(chosen=chosen, validation=sweep, checks={})
        print(name, "selected", chosen, flush=True)

    # No evaluation split is opened for prediction until both settings are fixed.
    for group in held_out.values():
        prepare_inputs(group, inputs, download)
    for name, model in models.items():
        chosen = results[name]["chosen"]
        checks = results[name]["checks"]
        for group, records in held_out.items():
            checks[group] = compare(scan(model, records), chosen)
            if group != "controls":
                checks[group + "_originals"] = compare(scan(model, records, True), chosen)
        checks["cabinet_single"] = compare(cabinet_samples(model, cabinets, download), chosen)
        print(name, checks, flush=True)
    return results


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("weights", type=Path)
    parser.add_argument("trial", type=Path)
    parser.add_argument("--inputs", type=Path, default=Path(".datasets/component-review/inputs"))
    parser.add_argument("--cabinets", type=Path, default=Path(".datasets/cabinet-holdout"))
    parser.add_argument("--fetch", action="store_true")
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    if args.out.exists():
        parser.error("Use a new output file")
    result = run(args.weights, args.trial, args.inputs, args.cabinets, args.fetch)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    with args.out.open("x", encoding="utf-8") as handle:
        json.dump(result, handle, sort_keys=True, indent=2)
        handle.write("\n")
