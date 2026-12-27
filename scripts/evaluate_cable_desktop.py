"""Score reviewed cable proposals at the desktop defaults using the frozen pilot split."""
import argparse
import hashlib
import json
from pathlib import Path

from PIL import Image
from desktop.services.cable_defect_detector import DEFECT_CLASSES, detect_cable_defects
from desktop.services.component_pipeline import _deduplicate_proposals, _intersection_over_union
from desktop.services.open_vocabulary_detector import OpenVocabularyProposal, save_proposal_overlay
from scripts.supervised_cable_split import verify


def truths(image):
    with Image.open(image) as frame:
        width, height = frame.size
    label = image.parent.parent / "labels" / (image.stem + ".txt")
    for row in label.read_text().splitlines():
        if not row.strip():
            continue
        cls, x, y, w, h = map(float, row.split())
        name = DEFECT_CLASSES[int(cls)]
        yield OpenVocabularyProposal(name, name, name, 1.0, (x-w/2)*width, (y-h/2)*height,
                                     (x+w/2)*width, (y+h/2)*height)


def score(proposals, labels):
    remaining = list(labels)
    for box in sorted(proposals, key=lambda q: q.confidence, reverse=True):
        candidates = [(_intersection_over_union(box, ref), i) for i, ref in enumerate(remaining)
                      if box.class_name == ref.class_name]
        overlap, index = max(candidates, default=(0, -1))
        if overlap >= 0.5:
            remaining.pop(index)
            yield box.class_name, "tp"
        else:
            yield box.class_name, "fp"
    for missed in remaining:
        yield missed.class_name, "fn"


def evaluate(root, weights, split, output, overlays=False):
    verify(root)
    counts = {name: dict(tp=0, fp=0, fn=0) for name in DEFECT_CLASSES}
    normal = false_alarms = photos = 0
    images = sorted((root / split / "images").iterdir())
    for image in images:
        if image.suffix.lower() not in {".jpg", ".jpeg", ".png"}:
            continue
        labels = list(truths(image))
        rows = _deduplicate_proposals(detect_cable_defects(image, weights, 0.35, 640))
        photos += 1
        if not labels:
            normal += 1
            false_alarms += bool(rows)
        for name, outcome in score(rows, labels):
            counts[name][outcome] += 1
        if overlays:
            saved = save_proposal_overlay(image, rows, output.parent / "overlays",
                                          filename_suffix="defect_review")
            with Image.open(saved) as preview:
                preview.verify()
        print(photos, image.stem[:8], len(labels), len(rows), flush=True)
    tp, fp, fn = (sum(row[key] for row in counts.values()) for key in ("tp", "fp", "fn"))
    report = dict(split=split, sha256=hashlib.sha256(weights.read_bytes()).hexdigest(),
                  images=photos, normal_images=normal, normal_images_flagged=false_alarms,
                  imgsz=640, confidence=0.35, iou=0.50, per_class=counts, tp=tp, fp=fp, fn=fn,
                  precision=tp/(tp+fp) if tp+fp else None, recall=tp/(tp+fn) if tp+fn else None)
    output.parent.mkdir(exist_ok=True, parents=True)
    output.write_text(json.dumps(report, indent=2) + "\n")
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("dataset", type=Path)
    parser.add_argument("weights", type=Path)
    parser.add_argument("report", type=Path)
    parser.add_argument("--split", choices=["val", "test"], default="val")
    parser.add_argument("--overlays", action="store_true")
    args = parser.parse_args()
    print(evaluate(args.dataset, args.weights, args.split, args.report, args.overlays))
