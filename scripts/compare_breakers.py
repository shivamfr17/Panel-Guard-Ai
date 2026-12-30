"""Evaluate 16 additional breaker photos from the repository root."""
import argparse
from collections import Counter
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from desktop.services.component_pipeline import (
    BreakerConflict, _deduplicate_proposals, _group_breaker_conflicts,
)
from scripts.component_pilot import (
    ADDITIONS, BREAKER_CHECK_HASH, RCBO_TRAINING, add_breaker_training, breaker_cases, load_records,
)
from scripts.evaluate_component_review import predict, check_model, prepare_inputs
from scripts.evaluate_cable_desktop import score


def evaluate(weights, directory, download=False):
    pilot = load_records()
    report = check_model(weights, pilot)
    for manifest in (ADDITIONS, RCBO_TRAINING):
        pilot = add_breaker_training(pilot, json.loads(manifest.read_text()))
    rows = breaker_cases(pilot)
    prepare_inputs(rows, directory, download)
    totals = Counter({"tp":0, "fp":0, "fn":0})
    hits = Counter({k:0 for k in ("mcb","mccb","rcbo","rcd")})
    cases = []
    with TemporaryDirectory() as scratch:
        for row in rows:
            truth, raw = predict(row, directory, Path(scratch), weights)
            detections = _deduplicate_proposals([b for b in raw if b.class_name in report["trained_classes"]])
            events = list(score(detections, [truth]))
            for label, event in events:
                totals[event] += 1
                if event == "tp":
                    hits[label] += 1
            # Score the original detections. A review box must never hide a false positive.
            conflicts = [region.to_dict() for region in _group_breaker_conflicts(detections)
                         if isinstance(region, BreakerConflict)]
            cases.append(dict(sha256=row["sha256"], target=truth.class_name,
                              detections=[(b.class_name,round(b.confidence,4)) for b in detections],
                              events=events, breaker_conflicts=conflicts))
    return dict(weights=report["sha256"], manifest=BREAKER_CHECK_HASH,
                totals=totals, hits=hits, cases=cases,
                photos_with_conflicts=sum(bool(c["breaker_conflicts"]) for c in cases))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("weights", type=Path)
    parser.add_argument("--inputs", type=Path, default=Path(".datasets/breaker-check"))
    parser.add_argument("--fetch", action="store_true")
    parser.add_argument("--out", required=True, type=Path)
    args = parser.parse_args()
    result = evaluate(args.weights, args.inputs, args.fetch)
    print(result["totals"], result["hits"])
    print("Photos with conflicting breaker labels", result["photos_with_conflicts"])
    args.out.write_text(json.dumps(result, indent=2)+"\n")
