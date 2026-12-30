"""Offline second-size confirmation experiment for the mounted breaker checkpoint."""
import argparse
from collections import Counter
from dataclasses import dataclass
from hashlib import sha256
import json
from pathlib import Path

from desktop.services.component_detector import validate_model_class_map
from desktop.services.component_pipeline import _deduplicate_proposals, _intersection_over_union
from desktop.services.open_vocabulary_detector import OpenVocabularyProposal
from scripts import evaluate_cabinet_holdout as cabinet
from scripts import mounted_breakers
from scripts.component_pilot import ROOT
from scripts.evaluate_breaker_rows import summarize
from scripts.evaluate_component_review import prepare_inputs
from scripts.evaluate_empty_retry import BASE_SIZE, MIN_SCORE, predict
from scripts.evaluate_retry_agreement import OVERLAP, RETRY
from scripts.train_breaker_refiner import LABELS, load_photo, partitions, pixel_box

REFERENCE = ROOT / "docs/mounted_breaker_results.json"
REFERENCE_SHA256 = "5daa62d1bce62ab088968c2d238a99ec7a647418785944b96f930b2452d9fd0a"
SECOND_SIZE = int(RETRY)


def load_reference():
    # Decisions are indexed by the original box order, including within a tile.
    data = REFERENCE.read_text(encoding="utf-8").encode()
    if sha256(data).hexdigest() != REFERENCE_SHA256:
        raise ValueError("The recorded prediction order or other reference data changed")
    return json.loads(data)


@dataclass
class CheckedBox(OpenVocabularyProposal):
    # dataclasses.replace also preserves this field when mapping tiles back.
    support_iou: float = 0.0

    @property
    def confirmed(self):
        return self.support_iou >= OVERLAP


def pair(primary, secondary):
    """Give each supporting detection to at most one same-class primary box."""
    available = list(secondary)
    checked = []
    for box in sorted(primary, key=lambda p: p.confidence, reverse=True):
        candidates = [(_intersection_over_union(box, other), i)
                      for i, other in enumerate(available) if other.class_name == box.class_name]
        overlap, index = max(candidates, default=(0.0, -1))
        if overlap >= OVERLAP:
            available.pop(index)
        checked.append(CheckedBox(**box.to_dict(), support_iou=overlap))
    return checked


def check(image, infer, calls):
    primary = infer(image, BASE_SIZE)
    calls["primary"] += 1
    if not primary:
        return []
    calls["secondary"] += 1
    return pair(primary, infer(image, SECOND_SIZE))


def compare(samples, prior=None):
    original = summarize(samples)
    if prior is not None and original != prior:
        raise ValueError("First pass differs from the frozen reference")
    reduced = [(key, truth, [p for p in boxes if p.confirmed], {})
               for key, truth, boxes, _ in samples]
    return dict(original=original, confirmed=summarize(reduced))


def closeups(rows, inputs, infer, prior):
    calls = Counter(primary=0, secondary=0)
    samples = []
    prepare_inputs(rows, inputs, False)
    for row in rows:
        image = load_photo(inputs / row["sha256"], row["label"] is not None)
        truth = []
        if row["label"] is not None:
            truth = [OpenVocabularyProposal("", row["label"], "", 1, *pixel_box(image, row["box"]))]
        samples.append((row["sha256"], truth, check(image, infer, calls), {}))
    return dict(calls=calls, **compare(samples, prior))


def cabinet_set(photos, directory, infer, prior):
    calls = Counter(primary=0, secondary=0)
    modes = {"single": [], "combined": []}
    details = {}

    def detect(frame):
        return check(frame, infer, calls)

    for photo in photos:
        image = cabinet.load_image(photo, directory)
        for view in photo["views"]:
            name = view["name"]
            truth = cabinet.targets(view)
            crop = image.crop(view["region"])
            full = detect(crop)
            # Suppress duplicates before filtering. A rejected box must never
            # reveal an otherwise suppressed prediction from an adjacent tile.
            combined = _deduplicate_proposals([*full, *cabinet.scan_tiles(crop, detect)])
            details[name] = {}
            for mode, predictions in (("single", full), ("combined", combined)):
                boxes = [p for p in predictions if p.class_name in cabinet.TARGETS]
                records = [cabinet.prediction_detail(p, truth, view["region"]) for p in boxes]
                if records != prior[name][mode]["predictions"]:
                    raise ValueError(f"Cabinet first pass changed for {name} ({mode})")
                details[name][mode] = [dict(support_iou=round(p.support_iou, 6), keep=p.confirmed)
                                       for p in boxes]
                modes[mode].append((name, truth, boxes, {}))

    result = dict(calls=calls, decisions=details)
    for mode, samples in modes.items():
        # The cabinet scope excludes RCD. Never count it as a false alert.
        result[mode] = compare(samples)
        for counts in result[mode].values():
            counts["by_label"].pop("rcd")
    return result


def run(weights, inputs, cabinets):
    prior = load_reference()
    digest = sha256(weights.read_bytes()).hexdigest()
    if (digest != prior["training"]["checkpoint_sha256"]
            or prior["training"]["mounted"]["manifest"] != mounted_breakers.DIGEST
            or prior["cabinet_manifest"] != cabinet.MANIFEST_HASH
            or prior["confidence"] != MIN_SCORE or prior["input_size"] != BASE_SIZE
            or prior["match_iou"] != 0.5 or tuple(prior["training"]["labels"]) != LABELS):
        raise ValueError("Expected the recorded mounted checkpoint and evaluation settings")
    import torch
    from ultralytics import YOLO

    model = YOLO(str(weights))
    validate_model_class_map(model.names)
    model.add_callback("on_predict_start", lambda predictor: torch.set_num_threads(2))

    def infer(image, size):
        return predict(model, image, LABELS, size)

    report = dict(checkpoint=digest, input_size=BASE_SIZE, second_size=SECOND_SIZE,
                  confidence=MIN_SCORE, confirmation_iou=OVERLAP, match_iou=0.5,
                  cabinet_manifest=cabinet.MANIFEST_HASH, mounted_manifest=mounted_breakers.DIGEST)
    _, val, held = partitions()
    for name, rows in {"validation": val, **held}.items():
        report[name] = closeups(rows, inputs, infer, prior["specialist"][name])
        print(name, report[name]["confirmed"]["counts"], flush=True)
    for key, photos, directory, reference in (
        ("cabinet", cabinet.load_holdout(), cabinets, prior["specialist_views"]),
        ("additional", mounted_breakers.load()["test"], inputs, prior["additional_test"]["specialist"]["views"]),
    ):
        report[key] = cabinet_set(photos, directory, infer, reference)
        print(key, report[key]["combined"]["confirmed"]["counts"], flush=True)
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("weights", type=Path)
    parser.add_argument("--inputs", type=Path, default=Path(".datasets/component-review/inputs"))
    parser.add_argument("--cabinets", type=Path, default=Path(".datasets/cabinet-holdout"))
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    if args.out.exists():
        parser.error("Choose a new output file")
    results = run(args.weights, args.inputs, args.cabinets)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    with args.out.open("x", encoding="utf-8") as handle:
        json.dump(results, handle, indent=2, sort_keys=True)
        handle.write("\n")
