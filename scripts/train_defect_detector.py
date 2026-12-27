from __future__ import annotations

import argparse
import json
import shutil
from pathlib import Path

if __package__:
    from .supervised_cable_split import verify
else:
    from supervised_cable_split import verify

import torch
import yaml
from ultralytics import YOLO


DEFECT_CLASSES = [
    "bent_wire",
    "cable_swap",
    "combined",
    "cut_inner_insulation",
    "cut_outer_insulation",
    "missing_cable",
    "missing_wire",
    "poke_insulation",
]


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Train and evaluate a YOLO11n cable-defect pilot."
    )
    parser.add_argument("--data", required=True)
    parser.add_argument("--model", default="yolo11n.pt")
    parser.add_argument("--output", default="runs/research/cable_pilot.pt")
    parser.add_argument("--epochs", type=int, default=100)
    parser.add_argument("--imgsz", type=int, default=640)
    parser.add_argument("--batch", type=int, default=8)
    parser.add_argument("--workers", type=int, default=4)
    parser.add_argument("--device", default="auto")
    parser.add_argument("--project", default="runs/cable_defects")
    parser.add_argument("--name", default="yolo11n")
    parser.add_argument("--pilot", action="store_true", help="Use the frozen-backbone pilot recipe")
    parser.add_argument("--refine", action="store_true", help="Fine-tune an existing cable pilot at desktop resolution")
    return parser.parse_args()


def validate_config(data_path: Path) -> dict:
    config = yaml.safe_load(data_path.read_text(encoding="utf-8"))
    names = config.get("names")
    if names != DEFECT_CLASSES:
        raise ValueError(
            "Cable-defect dataset class names must match the canonical 8-class order."
        )
    if int(config.get("nc", -1)) != len(DEFECT_CLASSES):
        raise ValueError("Cable-defect dataset nc must be 8.")
    dataset_root = Path(str(config["path"])).resolve()
    for split in ("train", "val", "test"):
        folder = dataset_root / str(config[split])
        if not folder.is_dir():
            raise FileNotFoundError(f"Dataset split is missing: {folder}")
        if folder.resolve() != (dataset_root / split / "images").resolve():
            raise ValueError(f"Expected {split}/images in the supervised cable dataset")
    print("Images by category (last is normal):", verify(dataset_root))
    return config


def main() -> int:
    args = parse_args()
    data_path = Path(args.data).expanduser().resolve()
    model_path = Path(args.model).expanduser().resolve()
    output_path = Path(args.output).expanduser().resolve()

    if model_path == output_path:
        raise ValueError("Use a separate output to preserve the starting checkpoint.")
    if not data_path.is_file():
        raise FileNotFoundError(f"Dataset YAML not found: {data_path}")
    if not model_path.is_file():
        raise FileNotFoundError(
            f"Base YOLO checkpoint not found: {model_path}. "
            "Supply a licensed local yolo11n.pt checkpoint."
        )
    validate_config(data_path)

    if args.device == "auto":
        device = "0" if torch.cuda.is_available() else "cpu"
    else:
        device = args.device

    print(f"PyTorch: {torch.__version__}")
    print(f"CUDA available: {torch.cuda.is_available()}")
    print(f"Training device: {device}")
    print("Limit: MVTec cable close-ups are not validated cabinet-panel defects.")

    recipe = {}
    if args.pilot:
        recipe = dict(seed=2026, patience=10, freeze=10, mosaic=0.35, close_mosaic=4,
                      scale=0.22, translate=0.08, fliplr=0.5, amp=False,
                      optimizer="AdamW", lr0=0.002, warmup_epochs=1)
    if args.refine:
        if not args.pilot or args.imgsz != 640:
            raise ValueError("Refinement requires --pilot --imgsz 640")
        recipe.update(lr0=0.0006, mosaic=0.0, close_mosaic=0, scale=0.15,
                      translate=0.05, patience=9, warmup_epochs=1)
    model = YOLO(str(model_path))
    if args.refine and list(model.names.values()) != DEFECT_CLASSES:
        raise ValueError("Expected the eight-class cable pilot")
    baseline = None
    if args.refine:
        baseline = YOLO(str(model_path)).val(data=str(data_path), split="val",
            imgsz=args.imgsz, batch=args.batch, device=device,
            workers=args.workers, plots=False).results_dict
        print("Baseline at 640 (validation)", baseline)
    model.train(
        data=str(data_path),
        epochs=args.epochs,
        imgsz=args.imgsz,
        batch=args.batch,
        device=device,
        workers=args.workers,
        project=args.project,
        name=args.name,
        exist_ok=False,
        cache="ram" if args.pilot else False,
        pretrained=True,
        plots=not args.pilot,
        verbose=not args.pilot,
        **recipe,
    )

    run_dir = Path(model.trainer.save_dir).resolve()
    best = run_dir / "weights" / "best.pt"
    if not best.is_file():
        raise RuntimeError(f"Training did not produce best.pt: {best}")

    trained = YOLO(str(best))
    names = getattr(trained, "names", None)
    if isinstance(names, dict):
        names = [names[index] for index in range(len(names))]
    if list(names or []) != DEFECT_CLASSES:
        raise RuntimeError("Trained defect checkpoint class order is not canonical.")

    selected = trained.val(
        data=str(data_path), split="val", imgsz=args.imgsz, batch=args.batch,
        device=device, workers=args.workers, plots=False,
    ).results_dict
    print("Selected model (validation)", selected)
    validation = trained.val(
        data=str(data_path),
        split="test",
        imgsz=args.imgsz,
        batch=args.batch,
        device=device,
        workers=args.workers,
        plots=not args.pilot,
    )
    metric_values = {
        str(key): float(value)
        for key, value in getattr(validation, "results_dict", {}).items()
        if isinstance(value, (int, float))
    }

    output_path.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(best, output_path)

    import hashlib
    report = {
        "sha256": hashlib.sha256(output_path.read_bytes()).hexdigest(),
        "imgsz": args.imgsz,
        "epochs_requested": args.epochs,
        "recipe": recipe,
        "baseline_validation": baseline,
        "selected_validation": selected,
        "base_sha256": hashlib.sha256(model_path.read_bytes()).hexdigest(),
        "per_class_ap50": dict(zip(DEFECT_CLASSES, validation.box.ap50.tolist())),
        "checkpoint": str(output_path),
        "base_checkpoint": str(model_path),
        "dataset_yaml": str(data_path),
        "classes": DEFECT_CLASSES,
        "device": device,
        "metrics": metric_values,
        "limitations": [
            "Supervised re-split of MVTec cable close-ups, not the original benchmark.",
            "The close-up cable category does not validate cabinet-level defect detection.",
            "Predictions are candidate anomaly regions for human review.",
            "No electrical safety conclusion can be derived from photographs.",
        ],
    }
    report_path = run_dir / "cable_defect_metrics.json"
    report_path.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(f"Checkpoint: {output_path}")
    print(f"Independent test metrics: {report_path}")
    print(f"Metrics: {json.dumps(metric_values, sort_keys=True)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
