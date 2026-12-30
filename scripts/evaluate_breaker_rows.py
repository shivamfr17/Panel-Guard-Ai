"""Evaluate a local row-trained specialist against the frozen detector, without installing either."""
import argparse
from collections import Counter
import csv
from hashlib import sha256
import json
from pathlib import Path

from desktop.services.component_detector import validate_model_class_map
from scripts import evaluate_cabinet_holdout as cabinet
from scripts.component_pilot import ROOT, load_records
from scripts.evaluate_cable_desktop import score
from scripts.evaluate_component_review import check_model, prepare_inputs
from scripts.evaluate_empty_retry import BASE_SIZE, MIN_SCORE, collect, measure, predict
from scripts.train_breaker_refiner import BASELINE, LABELS, partitions


def summarize(samples):
    """Other labeled components are negatives for this four-label-only comparison."""
    totals = Counter(tp=0, fp=0, fn=0)
    by_label = {label: Counter(tp=0, fp=0, fn=0) for label in LABELS}
    positives = negatives = alerts = 0
    for _, truth, proposals, _ in samples:
        targets = [t for t in truth if t.class_name in LABELS]
        findings = [p for p in proposals if p.class_name in LABELS]
        if not targets:
            negatives += 1
            alerts += bool(findings)
        positives += len(targets)
        for label, outcome in score(findings, targets):
            totals[outcome] += 1
            by_label[label][outcome] += 1
    return dict(counts=totals, by_label=by_label, targets=positives,
                negatives=negatives, negatives_with_alerts=alerts)


def verify_training(folder):
    metadata = json.loads((folder / "training.json").read_text())
    weights = folder / "fit/weights/best.pt"
    ordered_classes = tuple(sorted({r["label"] for r in load_records()}))
    if (metadata["base_sha256"] != BASELINE or tuple(metadata["labels"]) not in (LABELS, ordered_classes)
            or sha256(weights.read_bytes()).hexdigest() != metadata["checkpoint_sha256"]):
        raise ValueError("Unexpected breaker specialist checkpoint or class list")
    return weights, metadata


def training_curve(folder, epochs):
    """Record the validation curve without paths, photos or optimizer state."""
    with (folder / "fit/results.csv").open(newline="", encoding="utf-8") as handle:
        rows = list(csv.DictReader(handle))
    if [int(row["epoch"]) for row in rows] != list(range(1, epochs+1)):
        raise ValueError("Unexpected training history")
    return [dict(epoch=int(row["epoch"]), map50=float(row["metrics/mAP50(B)"]),
                 map50_95=float(row["metrics/mAP50-95(B)"])) for row in rows]


def comparison_set(training, reference):
    """Only open the new test set for a completed, matching experiment."""
    if "mounted" not in training:
        if reference is not None:
            raise ValueError("A row reference requires a mounted trial")
        return [], None
    from scripts import mounted_breakers
    if (training["mounted"]["manifest"] != mounted_breakers.DIGEST
            or tuple(training["labels"]) != LABELS):
        raise ValueError("Incompatible mounted breaker trial")
    test = mounted_breakers.load()["test"]
    if reference is None:
        return test, None
    weights, previous = verify_training(reference)
    for key in ("base_sha256", "epochs", "seed", "labels", "layouts", "synthetic_boxes",
                "train_photos", "val_photos", "backgrounds"):
        if previous[key] != training[key]:
            raise ValueError("Incompatible row reference")
    if "mounted" in previous:
        raise ValueError("Reference must exclude mounted training photos")
    return test, (weights, previous["checkpoint_sha256"])


def evaluate(weights, folder, inputs, cabinets, download=False, reference=None):
    from ultralytics import YOLO
    import torch

    if check_model(weights, load_records())["sha256"] != BASELINE:
        raise ValueError("Unexpected baseline")
    candidate, training = verify_training(folder)
    additional, prior = comparison_set(training, reference)
    _, val, held = partitions()
    cases = {"validation": val, **held}
    for rows in cases.values():
        prepare_inputs(rows, inputs, download)
    photos = cabinet.load_holdout()
    baseline = json.loads((ROOT / "docs/cabinet_holdout_results.json").read_text())
    if (baseline["checkpoint"] != BASELINE or baseline["manifest"] != cabinet.MANIFEST_HASH
            or baseline["input_size"] != BASE_SIZE or baseline["confidence"] != MIN_SCORE):
        raise ValueError("Incompatible cabinet baseline")

    training["validation_history"] = training_curve(folder, training["epochs"])
    result = dict(training=training, input_size=BASE_SIZE, confidence=MIN_SCORE,
                  cabinet_manifest=cabinet.MANIFEST_HASH, match_iou=0.5)
    active = set(training["labels"])
    mixed = active != set(LABELS)
    if mixed:
        result["all_components"] = {}
    checkpoints = [("baseline", weights), ("mixed" if mixed else "specialist", candidate)]
    if prior:
        checkpoints.append(("reference", prior[0]))
        result["reference_sha256"] = prior[1]
    for method, checkpoint in checkpoints:
        model = YOLO(str(checkpoint))
        validate_model_class_map(model.names)
        model.add_callback("on_predict_start", lambda predictor: torch.set_num_threads(2))
        if additional:
            check = cabinet.evaluate(additional, lambda p: cabinet.load_image(p, inputs, download),
                                     lambda image: predict(model, image, active, BASE_SIZE))
            result.setdefault("additional_test", {})[method] = check
            print(method, "additional", check["summary"]["single"]["counts"], flush=True)
        if method == "reference":
            # Do not repeat the original evaluation of this existing checkpoint.
            continue
        result[method] = {}
        if mixed:
            result["all_components"][method] = {}
        for name, rows in cases.items():
            # Original files cover the same subjects as the prepared JPEGs.
            for original in ([False, True] if name in ("test", "breakers") else [False]):
                key = name + ("_originals" if original else "")
                samples = collect(model, active, rows, inputs, [], originals=original)
                result[method][key] = summarize(samples)
                if mixed:
                    measured = measure(samples)
                    result["all_components"][method][key] = {
                        k: measured[k] for k in ("counts", "by_label", "controls_with_alerts")
                    }
                print(method, key, result[method][key]["counts"], flush=True)
        if method == "baseline":
            result[method]["cabinet"] = baseline["summary"]
        else:
            data = cabinet.evaluate(photos, lambda p: cabinet.load_image(p, cabinets, download),
                                    lambda image: predict(model, image, active, BASE_SIZE))
            result[method]["cabinet"] = data["summary"]
            result[method + "_views"] = data["views"]
        for mode, summary in result[method]["cabinet"].items():
            print(method, "cabinet", mode, summary["counts"], flush=True)
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("weights", type=Path)
    parser.add_argument("trial", type=Path)
    parser.add_argument("--inputs", type=Path, default=Path(".datasets/component-review/inputs"))
    parser.add_argument("--cabinets", type=Path, default=Path(".datasets/cabinet-holdout"))
    parser.add_argument("--fetch", action="store_true")
    parser.add_argument("--row-reference", type=Path,
                        help="Also score the original four-class trial on the new cabinet test")
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    if args.out.exists():
        parser.error("Use a new output file")
    report = evaluate(args.weights, args.trial, args.inputs, args.cabinets, args.fetch, args.row_reference)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    with args.out.open("x", encoding="utf-8") as handle:
        json.dump(report, handle, indent=2, sort_keys=True)
        handle.write("\n")
