"""Render local review overlays from the recorded cabinet predictions. No model required."""
import argparse
import json
from pathlib import Path

from desktop.services.marked_image import BREAKER_REVIEW, COMPONENT, EXPECTED, Markup, save_png
from scripts import evaluate_cabinet_holdout as cabinet
from scripts import mounted_breakers
from scripts.evaluate_mounted_confirmation import REFERENCE, OVERLAP, load_reference

REPORT = REFERENCE.with_name("mounted_confirmation.json")


def review_boxes(view, predictions, decisions):
    """Coordinates in both reports are relative to the oriented source photo."""
    if len(predictions) != len(decisions):
        raise ValueError("Different prediction and decision counts")
    x, y = view["region"][:2]
    for i, (prediction, decision) in enumerate(zip(predictions, decisions), 1):
        label = prediction["label"]
        left, top, right, bottom = prediction["xyxy"]
        if label not in cabinet.TARGETS or not isinstance(decision["keep"], bool):
            raise ValueError("Invalid recorded decision")
        state = "supported" if decision["keep"] else "rejected"
        yield state, (left-x, top-y, right-x, bottom-y), f"#{i} {label.upper()}"


def render(image, view, predictions, decisions, source, folder):
    """Use separate images so overlapping reference and predicted marks remain visible."""
    items = list(review_boxes(view, predictions, decisions))
    for state, color in (("reference", EXPECTED), ("supported", COMPONENT), ("rejected", BREAKER_REVIEW)):
        crop = image.crop(view["region"])
        marks = Markup(crop)
        if state == "reference":
            for i, box in enumerate(cabinet.targets(view), 1):
                marks.box((box.x1, box.y1, box.x2, box.y2), color, f"#{i} {box.class_name.upper()}")
        else:
            for group, coords, caption in items:
                if group == state:
                    marks.box(coords, color, caption)
        save_png(crop, source, folder / f"{state}.png")


def review(inputs, cabinets, output, mode="combined"):
    prior = load_reference()
    report = json.loads(REPORT.read_text(encoding="utf-8"))
    if (report["checkpoint"] != prior["training"]["checkpoint_sha256"]
            or report["cabinet_manifest"] != cabinet.MANIFEST_HASH
            or report["mounted_manifest"] != mounted_breakers.DIGEST
            or report["confirmation_iou"] != OVERLAP):
        raise ValueError("Incompatible confirmation report")
    groups = (
        ("cabinet", cabinet.load_holdout(), cabinets, prior["specialist_views"]),
        ("additional", mounted_breakers.load()["test"], inputs, prior["additional_test"]["specialist"]["views"]),
    )
    output = output.resolve()
    if any(output.is_relative_to(root.resolve()) for root in (inputs, cabinets, cabinet.ROOT / "models")):
        raise ValueError("Keep review images outside the input caches and models directory")
    output.mkdir(parents=True, exist_ok=False)
    for group, photos, cache, saved in groups:
        for photo in photos:
            image = cabinet.load_image(photo, cache)
            for view in photo["views"]:
                key = view["name"]
                predictions = saved[key][mode]["predictions"]
                decisions = report[group]["decisions"][key][mode]
                render(image, view, predictions, decisions, cache / photo["sha256"], output / group / key)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--inputs", type=Path, default=Path(".datasets/component-review/inputs"))
    parser.add_argument("--cabinets", type=Path, default=Path(".datasets/cabinet-holdout"))
    parser.add_argument("--mode", choices=("single", "combined"), default="combined")
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    review(args.inputs, args.cabinets, args.out, args.mode)
