"""Score a completed DIN trial against the mounted parent without installing either."""
import argparse
from hashlib import sha256
import json
from pathlib import Path

from desktop.services.component_detector import validate_model_class_map
from scripts import evaluate_cabinet_holdout as cabinet
from scripts import mounted_breakers as mounted
from scripts import train_din_transfer as din
from scripts.evaluate_breaker_rows import summarize, training_curve, verify_training
from scripts.evaluate_component_review import prepare_inputs
from scripts.evaluate_empty_retry import BASE_SIZE, MIN_SCORE, collect, predict
from scripts.evaluate_mounted_confirmation import load_reference
from scripts.fetch_cable_pilot import fetch
from scripts.train_breaker_refiner import LABELS, partitions


def metrics(counts):
    tp, fp, fn = (counts.get(key, 0) for key in ("tp", "fp", "fn"))
    return dict(matches=tp, extras=fp, misses=fn,
                precision=round(tp / (tp + fp), 5) if tp + fp else None,
                recall=round(tp / (tp + fn), 5) if tp + fn else None)


def cabinet_metrics(views, *, whole=False):
    # A pooled average can hide failure on RCBOs or MCCBs. Show every class.
    result = {}
    modes = ("single",) if whole else ("single", "combined")
    for mode in modes:
        totals = cabinet.summarize(views, mode)
        classes = {k: metrics(v) for k, v in totals["by_class"].items()}
        supported = [v for v in totals["by_class"].values() if v["tp"] + v["fn"]]
        # Compare unrounded ratios. A class with no ground truth cannot pass.
        on_target = len(supported) == len(cabinet.TARGETS) and all(
            c["tp"] * 5 >= 4 * (c["tp"] + c["fp"])
            and c["tp"] * 5 >= 4 * (c["tp"] + c["fn"])
            for c in supported)
        result[mode] = dict(**metrics(totals["counts"]), by_class=classes,
                            negative_views=totals["negative_views"],
                            negatives_with_alerts=totals["negative_views_with_alerts"],
                            every_class_at_80_precision_and_recall=on_target)
    return result


def check_trial(parent, folder):
    if sha256(parent.read_bytes()).hexdigest() != din.PARENT:
        raise ValueError("Unexpected mounted parent checkpoint")
    weights, meta = verify_training(folder)
    if (meta["parent_sha256"] != din.PARENT or tuple(meta["labels"]) != LABELS
            or meta["mounted"]["manifest"] != mounted.DIGEST
            or meta["din"]["manifest"] != din.DIGEST or meta["epochs"] != din.EPOCHS
            or meta["transfer_seed"] != din.SEED):
        raise ValueError("Incompatible DIN experiment or splits")
    meta["validation_history"] = training_curve(folder, meta["epochs"])
    return weights, meta


def cabinet_views(detector, photos, inputs, download, size):
    active = set(LABELS)
    return cabinet.evaluate(
        photos, lambda p: cabinet.load_image(p, inputs, download),
        lambda image: predict(detector, image, active, size), include_tiles=size == BASE_SIZE)["views"]


def run(parent, folder, inputs, cabinets, download=False, whole=False):
    weights, meta = check_trial(parent, folder)
    previous = load_reference()
    if (previous["training"]["checkpoint_sha256"] != din.PARENT
            or previous["confidence"] != MIN_SCORE or previous["input_size"] != BASE_SIZE
            or previous["cabinet_manifest"] != cabinet.MANIFEST_HASH
            or previous["training"]["mounted"]["manifest"] != mounted.DIGEST
            or previous["match_iou"] != .5):
        raise ValueError("Previous results used different settings")
    from ultralytics import YOLO
    import torch

    fresh = din.load()["test"]
    if download:
        # One of these two pinned originals is larger than the usual pilot limit.
        for photo in fresh:
            fetch(inputs / photo["sha256"], photo["sha256"], [photo["url"]],
                  max_bytes=16 * 1024 * 1024)
    _, val, held = partitions()
    size = 640 if whole else BASE_SIZE
    report = dict(training=meta, input_size=size, confidence=MIN_SCORE, match_iou=.5,
                  cabinet_manifest=cabinet.MANIFEST_HASH)
    for name, checkpoint in (("parent", parent), ("candidate", weights)):
        detector = YOLO(str(checkpoint))
        validate_model_class_map(detector.names)
        detector.add_callback("on_predict_start", lambda predictor: torch.set_num_threads(2))
        if name == "parent" and not whole:
            # Reuse the hash-pinned parent results only for the identical earlier sets.
            closeups = {k: v for k, v in previous["specialist"].items() if k != "cabinet"}
            original = previous["specialist_views"]
            additional = previous["additional_test"]["specialist"]["views"]
        else:
            closeups = {}
            for key, cases in {"validation": val, **held}.items():
                prepare_inputs(cases, inputs, download)
                for raw in ([False, True] if key in ("test", "breakers") else [False]):
                    samples = collect(detector, set(LABELS), cases, inputs, [], originals=raw,
                                      first_size=size)
                    closeups[key + ("_originals" if raw else "")] = summarize(samples)
            original = cabinet_views(detector, cabinet.load_holdout(), cabinets, download, size)
            additional = cabinet_views(detector, mounted.load()["test"], inputs, download, size)

        new = cabinet_views(detector, fresh, inputs, download, size)
        groups = {"original": original, "meter_box": additional, "fresh": new}
        aggregate = {k: v for group in groups.values() for k, v in group.items()}
        if len(aggregate) != sum(map(len, groups.values())):
            raise ValueError("Duplicate view in cabinet sets")
        totals = {key: cabinet_metrics(views, whole=whole) for key, views in groups.items()}
        totals["all_cabinets"] = cabinet_metrics(aggregate, whole=whole)
        report[name] = dict(closeups=closeups, cabinets=totals,
                            predictions=groups if name == "candidate" or whole else {"fresh": new})
        print(name, totals["all_cabinets"], flush=True)
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("parent", type=Path)
    parser.add_argument("trial", type=Path)
    parser.add_argument("--inputs", type=Path, default=Path(".datasets/component-review/inputs"))
    parser.add_argument("--cabinets", type=Path, default=Path(".datasets/cabinet-holdout"))
    parser.add_argument("--fetch", action="store_true")
    parser.add_argument("--whole", action="store_true", help="Rescore both models at 640 px without tiling")
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    if args.out.exists():
        parser.error("Choose a new output path")
    result = run(args.parent, args.trial, args.inputs, args.cabinets, args.fetch, args.whole)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    with args.out.open("x", encoding="utf-8") as handle:
        json.dump(result, handle, indent=2, sort_keys=True)
        handle.write("\n")
