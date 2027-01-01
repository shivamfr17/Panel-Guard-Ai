"""Replay the saved DIN whole-view detections offline without changing model defaults."""
from collections import Counter
from hashlib import sha256
import json

from desktop.services.component_pipeline import _intersection_over_union
from desktop.services.open_vocabulary_detector import OpenVocabularyProposal as Box
from scripts import evaluate_cabinet_holdout as cabinet
from scripts import train_din_transfer as din
from scripts.evaluate_cable_desktop import score
from scripts.evaluate_din_transfer import cabinet_metrics

REPORTS = {
    352: ("din_transfer_results.json", "491272ff86274a479ea5bbeb71bb1ecfad07e2564e7a27cc214e69df880add96"),
    640: ("din_whole_results.json", "09f2259d9242e782361f840ef6ed04eb220caa24d1d0afe84988dd5ba035fb2d"),
}


def read_predictions(size, views):
    filename, digest = REPORTS[size]
    data = (din.ROOT / "docs" / filename).read_text(encoding="utf-8")
    if sha256(data.encode()).hexdigest() != digest:
        raise ValueError("Saved DIN report changed. Review the replay inputs.")
    report = json.loads(data)
    if report["input_size"] != size or report["confidence"] != 0.35 or report["match_iou"] != 0.5:
        raise ValueError("Incompatible replay settings")
    rows = {}
    for group in report["candidate"]["predictions"].values():
        for name, row in group.items():
            if name in rows or name not in views:
                raise ValueError("Unexpected cabinet view")
            # Prediction coordinates are saved relative to the source photograph.
            rows[name] = [Box(p["label"], p["label"], p["label"], p["confidence"], *p["xyxy"])
                          for p in row["single"]["predictions"]]
    if rows.keys() != views.keys():
        raise ValueError("Missing cabinet view")
    expected = report["candidate"]["cabinets"]["all_cabinets"]["single"]
    if summarize(views, rows)["overall"] != expected:
        raise ValueError("Rounded predictions do not reproduce the original totals")
    return report["training"]["checkpoint_sha256"], rows


def summarize(views, predictions):
    rows = {}
    for name, view in views.items():
        truth = [Box(label, label, label, 1.0, *box) for label, *box in view["boxes"]]
        events = list(score(predictions[name], truth))
        counts = Counter(outcome for _, outcome in events)
        by_class = {k: Counter(action for label, action in events if label == k)
                    for k in cabinet.TARGETS}
        rows[name] = dict(targets=len(truth), single=dict(counts=counts, by_class=by_class))
    return dict(overall=cabinet_metrics(rows, whole=True)["single"],
                per_view={name: row["single"]["counts"] for name, row in rows.items()})


def replay():
    photos = cabinet.load_holdout() + din.mounted.load()["test"] + din.load()["test"]
    views = {v["name"]: v for photo in photos for v in photo["views"]}
    if len(views) != sum(len(photo["views"]) for photo in photos):
        raise ValueError("Duplicate cabinet view")
    checkpoint, small = read_predictions(352, views)
    other, large = read_predictions(640, views)
    if checkpoint != other:
        raise ValueError("Different checkpoints cannot form a same-model scale comparison")
    # Use the fixed class split from the DIN experiment log. No ground truth
    # is consulted to select predictions within a photograph.
    dual = {key: [p for p in small[key] if p.class_name == "mccb"] +
                 [p for p in large[key] if p.class_name != "mccb"] for key in views}
    methods = {name: summarize(views, rows)
               for name, rows in (("352", small), ("640", large), ("dual", dual))}
    # Diagnostic only. Even an overlap can reflect a competing type or a duplicate.
    overlaps = {}
    for label in cabinet.TARGETS:
        counts = Counter()
        for name, view in views.items():
            for kind, *coords in view["boxes"]:
                if kind != label:
                    continue
                target = Box(kind, kind, kind, 1.0, *coords)
                nearby = {p.class_name for p in dual[name] if _intersection_over_union(p, target) >= .5}
                counts["same_type" if kind in nearby else "other_type" if nearby else "none"] += 1
        overlaps[label] = counts
    return dict(checkpoint=checkpoint, photos=len(photos), views=len(views),
                methods=methods, dual_overlap_diagnostic=overlaps)


if __name__ == "__main__":
    print(json.dumps(replay(), indent=2, sort_keys=True))
