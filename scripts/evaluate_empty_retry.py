"""Evaluate one optional second pass on empty YOLO close-ups, offline by default."""
import argparse
from collections import Counter
from dataclasses import replace
import json
from pathlib import Path

from PIL import Image, ImageOps

from desktop.services.component_detector import validate_model_class_map
from desktop.services.component_pipeline import _deduplicate_proposals
from desktop.services.marked_image import BREAKER_REVIEW, EXPECTED, Markup, save_png
from desktop.services.open_vocabulary_detector import OpenVocabularyProposal
from scripts.component_pilot import load_records
from scripts.evaluate_cable_desktop import score
from scripts.evaluate_component_review import check_model, miss_reason, prepare_inputs
from scripts.train_breaker_refiner import BASELINE, load_photo, partitions, pixel_box

BASE_SIZE = 352
MIN_SCORE = 0.35
# A padded view preserves aspect ratio while shrinking objects that fill the frame.
VIEWS = ("320", "padded", "448", "512", "640")


def predict(detector, image, active, size):
    result = detector.predict(image, imgsz=size, conf=MIN_SCORE, device="cpu", verbose=False)[0]
    proposals = []
    for box in result.boxes:
        label = result.names[int(box.cls.item())]
        if label in active:
            proposals.append(OpenVocabularyProposal(
                label, label, label, float(box.conf.item()), *box.xyxy[0].tolist()))
    return _deduplicate_proposals(proposals)


def retry(detector, image, active, view):
    if view != "padded":
        return predict(detector, image, active, int(view))
    dx, dy = round(image.width/8), round(image.height/8)
    padded = ImageOps.expand(image, border=(dx, dy), fill="white")
    mapped = []
    for b in predict(detector, padded, active, BASE_SIZE):
        left, top = max(0, b.x1-dx), max(0, b.y1-dy)
        right, bottom = min(image.width, b.x2-dx), min(image.height, b.y2-dy)
        if left < right and top < bottom:
            mapped.append(replace(b, x1=left, y1=top, x2=right, y2=bottom))
    return mapped


def collect(detector, active, rows, directory, views, *, originals=False, first_size=BASE_SIZE):
    samples = []
    for row in rows:
        image = load_photo(directory/row["sha256"], not originals and row["label"] is not None)
        first = predict(detector, image, active, first_size)
        alternatives = {} if first else {v: retry(detector, image, active, v) for v in views}
        truth = []
        if row["label"] is not None:
            truth = [OpenVocabularyProposal("", row["label"], "", 1, *pixel_box(image, row["box"]))]
        samples.append((row["sha256"], truth, first, alternatives))
    return samples


def comparison_preview(image, truth, prediction):
    """A private diagnostic image with independent reference and prediction panels."""
    left, right = image.copy(), image.copy()
    if truth:
        ref = truth[0]
        Markup(left).box((ref.x1, ref.y1, ref.x2, ref.y2), EXPECTED,
                         f"Reference {ref.class_name}")
    p = prediction
    Markup(right).box((p.x1, p.y1, p.x2, p.y2), BREAKER_REVIEW,
                      f"Retry {p.class_name} {p.confidence:.0%}")
    both = Image.new("RGB", (2*image.width+4, image.height), "#20272d")
    both.paste(left)
    both.paste(right, (image.width+4, 0))
    return both


def measure(samples, view=None, threshold=MIN_SCORE, on_addition=None):
    counts = Counter(tp=0, fp=0, fn=0)
    by_label = {}
    empty = alerts = retries = 0
    additions = []
    for digest, truth, first, views in samples:
        predictions = first
        if not first and view is not None:
            retries += 1
            # One extra suggestion at most. This is a single-object close-up experiment.
            predictions = [p for p in views[view] if p.confidence >= threshold][:1]
        empty += int(bool(truth) and not predictions)
        alerts += int(not truth and bool(predictions))
        events = list(score(predictions, truth))
        for label, event in events:
            counts[event] += 1
            by_label.setdefault(label, Counter(tp=0, fp=0, fn=0))[event] += 1
        if not first and predictions:
            p = predictions[0]
            if on_addition is not None:
                on_addition(digest, truth, p)
            reason = None
            if truth and (truth[0].class_name, "fn") in events:
                reason = miss_reason(truth[0], predictions)
            additions.append(dict(sha256=digest, target=truth[0].class_name if truth else None,
                                  prediction=p.class_name, score=round(p.confidence, 5),
                                  matched=any(e == "tp" for _, e in events), miss_reason=reason))
    return dict(photos=len(samples), counts=counts, by_label=by_label, retries=retries,
                empty_targets=empty, controls_with_alerts=alerts, additions=additions)


def select(validation):
    """Maximize micro F1 on validation. Prefer fewer extras then baseline on ties."""
    candidates = [(None, MIN_SCORE)] + [(v, t) for v in VIEWS for t in (0.55, MIN_SCORE)]
    ranking = []
    for view, threshold in candidates:
        counts = measure(validation, view, threshold)["counts"]
        tp, fp, fn = (counts[k] for k in ("tp", "fp", "fn"))
        f1 = 2*tp / max(1, 2*tp + fp + fn)
        ranking.append(dict(view=view, threshold=threshold, counts=counts, f1=f1))
    best = max(ranking, key=lambda r: (r["f1"], -r["counts"]["fp"]))
    return (best["view"], best["threshold"]), ranking


def run(weights, directory, fetch=False, review_dir=None):
    from ultralytics import YOLO

    report = check_model(weights, load_records())
    if report["sha256"] != BASELINE:
        raise ValueError("Expected the research checkpoint from run 52230201455")
    _, validation, held_out = partitions()
    prepare_inputs(validation, directory, fetch)
    if review_dir is not None:
        review_dir.mkdir(parents=True, exist_ok=False)
    detector = YOLO(str(weights))
    validate_model_class_map(detector.names)
    active = set(report["trained_classes"])
    samples = collect(detector, active, validation, directory, VIEWS)
    rule, ranking = select(samples)
    print("Validation", ranking, flush=True)
    selected, threshold = rule
    result = dict(checkpoint=BASELINE, base_size=BASE_SIZE, base_threshold=MIN_SCORE,
                  validation=ranking, selected=dict(view=selected, threshold=threshold),
                  evaluation={})
    # Only the locked validation choice runs on the three held-out sets.
    views = [selected] if selected else []
    for split, rows in held_out.items():
        prepare_inputs(rows, directory, fetch)
        samples = collect(detector, active, rows, directory, views)

        def save_review(digest, truth, prediction):
            path = directory/digest
            preview = comparison_preview(load_photo(path, bool(truth)), truth, prediction)
            save_png(preview, path, review_dir/split/(digest+".png"))

        before = measure(samples)
        after = measure(samples, *rule, on_addition=save_review if review_dir else None)
        if split == "test":
            expected = report["desktop"]["counts"]
            if any(before["by_label"].get(k, Counter()) != Counter(v) for k, v in expected.items()):
                raise ValueError("Desktop baseline did not reproduce")
        result["evaluation"][split] = dict(baseline=before, candidate=after)
        print(split, before["counts"], after["counts"], after["empty_targets"], flush=True)
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("weights", type=Path)
    parser.add_argument("--inputs", type=Path, default=Path(".datasets/component-review/inputs"))
    parser.add_argument("--fetch", action="store_true")
    parser.add_argument("--review-dir", type=Path,
                        help="New private directory for local reference and retry PNGs")
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    if args.out.exists():
        parser.error("Use a new path for the comparison")
    result = run(args.weights, args.inputs, args.fetch, args.review_dir)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    with args.out.open("x", encoding="utf-8") as handle:
        json.dump(result, handle, indent=2, sort_keys=True)
        handle.write("\n")
