"""Research-only confirmation of an empty-scan retry, using the same frozen YOLO model."""
import argparse
from dataclasses import replace
import json
from pathlib import Path

from PIL import ImageOps

from desktop.services.component_detector import validate_model_class_map
from desktop.services.component_pipeline import _intersection_over_union
from scripts.component_pilot import ROOT, load_records
from scripts.evaluate_component_review import check_model, prepare_inputs
from scripts.evaluate_empty_retry import BASE_SIZE, MIN_SCORE, collect, measure, retry
from scripts.train_breaker_refiner import BASELINE, load_photo, partitions

RETRY = "448"
OVERLAP = 0.55
# Smallest input first to break ties without consulting test photos.
CHECKS = ("padded", "416", "mirror", "480", "512", "640")


def second_view(detector, image, active, view):
    if view == "mirror":
        boxes = retry(detector, ImageOps.mirror(image), active, RETRY)
        return [replace(b, x1=image.width-b.x2, x2=image.width-b.x1) for b in boxes]
    return retry(detector, image, active, view)


def agrees(candidate, supporting):
    """Only the highest-scoring class counts. Never pick a lower-ranked matching box."""
    return bool(supporting and candidate.class_name == supporting[0].class_name
                and _intersection_over_union(candidate, supporting[0]) >= OVERLAP)


def confirm(detector, active, directory, samples, checks, *, originals=False):
    output = []
    evidence = []
    for digest, truth, first, proposals in samples:
        alternatives = dict(proposals)
        if not first:
            candidates = proposals[RETRY]
            for view in checks:
                alternatives[view] = []
            if candidates and checks:
                top = candidates[0]
                image = load_photo(directory/digest, not originals and bool(truth))
                for view in checks:
                    supporting = second_view(detector, image, active, view)
                    accepted = agrees(top, supporting)
                    if accepted:
                        alternatives[view] = [top]
                    evidence.append(dict(
                        sha256=digest, view=view, retry=top.class_name,
                        supporting=supporting[0].class_name if supporting else None,
                        overlap=round(_intersection_over_union(top, supporting[0]), 5)
                        if supporting else None, accepted=accepted,
                    ))
        output.append((digest, truth, first, alternatives))
    return output, evidence


def select(validation):
    """Maximize validation micro F1, preferring fewer extras and then lower cost."""
    ranking = []
    for view in (None, *CHECKS):
        counts = measure(validation, view)["counts"]
        tp, fp, fn = (counts[k] for k in ("tp", "fp", "fn"))
        ranking.append(dict(view=view, counts=counts, f1=2*tp / max(1, 2*tp+fp+fn)))
    best = max(ranking, key=lambda r: (r["f1"], -r["counts"]["fp"]))
    return best["view"], ranking


def check_replay(result, recorded):
    for key in ("photos", "counts", "by_label", "empty_targets", "controls_with_alerts"):
        if result[key] != recorded[key]:
            raise ValueError(f"Previous retry experiment did not reproduce {key}")
    fields = ("sha256", "target", "prediction", "matched")
    if [[row[k] for k in fields] for row in result["additions"]] != [
            [row[k] for k in fields] for row in recorded["additions"]]:
        raise ValueError("Previous retry additions changed")


def run(weights, directory, fetch=False):
    from ultralytics import YOLO

    report = check_model(weights, load_records())
    prior = json.loads((ROOT/"docs/empty_retry.json").read_text())
    if (report["sha256"] != BASELINE or prior["checkpoint"] != BASELINE
            or prior["base_size"] != BASE_SIZE or prior["base_threshold"] != MIN_SCORE
            or prior["selected"] != {"view": RETRY, "threshold": MIN_SCORE}):
        raise ValueError("Expected the original empty-scan experiment and checkpoint")
    detector = YOLO(str(weights))
    validate_model_class_map(detector.names)
    active = set(report["trained_classes"])
    _, validation, held_out = partitions()
    prepare_inputs(validation, directory, fetch)
    base = collect(detector, active, validation, directory, [RETRY])
    validated, _ = confirm(detector, active, directory, base, CHECKS)
    chosen, ranking = select(validated)
    print("Validation", ranking, "selected", chosen, flush=True)
    result = dict(checkpoint=BASELINE, first_size=BASE_SIZE, retry=RETRY, threshold=MIN_SCORE,
                  overlap=OVERLAP, validation=ranking, selected=chosen, evaluation={})
    for name, rows in held_out.items():
        prepare_inputs(rows, directory, fetch)
        samples = collect(detector, active, rows, directory, [RETRY])
        first, single = measure(samples), measure(samples, RETRY)
        check_replay(first, prior["evaluation"][name]["baseline"])
        check_replay(single, prior["evaluation"][name]["candidate"])
        result["evaluation"][name] = compare(detector, active, directory, samples, chosen)
    # Same test photos, same locked settings. No new sample count or rule selection.
    result["originals"] = evaluate_originals(detector, active, directory, held_out, chosen)
    return result


def compare(detector, active, directory, samples, chosen, *, originals=False):
    verified, evidence = confirm(detector, active, directory, samples,
                                 [chosen] if chosen else [], originals=originals)
    after = measure(verified, chosen)
    return dict(
        baseline=measure(samples)["counts"], single_retry=measure(samples, RETRY)["counts"],
        confirmed=after["counts"], confirmations=len(evidence),
        controls_with_alerts=after["controls_with_alerts"],
        additions=after["additions"], evidence=evidence,
    )


def evaluate_originals(detector, active, directory, held_out, chosen):
    result = {}
    for name in ("test", "breakers"):
        samples = collect(detector, active, held_out[name], directory, [RETRY], originals=True)
        result[name] = compare(detector, active, directory, samples, chosen, originals=True)
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("weights", type=Path)
    parser.add_argument("--inputs", type=Path, default=Path(".datasets/component-review/inputs"))
    parser.add_argument("--fetch", action="store_true")
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    if args.out.exists():
        parser.error("Use a new path for the comparison")
    result = run(args.weights, args.inputs, args.fetch)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    with args.out.open("x", encoding="utf-8") as handle:
        json.dump(result, handle, indent=2, sort_keys=True)
        handle.write("\n")
