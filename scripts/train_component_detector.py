from __future__ import annotations

import argparse
import json
import shutil
import sys
from pathlib import Path
from typing import Any

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from desktop.services.component_catalog import COMPONENT_CLASSES
from desktop.services.component_detector import validate_model_class_map


def _ordered_names(names: Any) -> list[str]:
    if isinstance(names, dict):
        try:
            ordered = [names[index] for index in range(len(names))]
        except (KeyError, TypeError):
            raise ValueError("Dataset class IDs must be continuous and start at zero.")
    elif isinstance(names, (list, tuple)):
        ordered = list(names)
    else:
        raise ValueError("Dataset YAML must define 'names' as a list or ID-to-name mapping.")
    return [
        str(value).strip().lower().replace("-", "_").replace(" ", "_")
        for value in ordered
    ]


def validate_dataset_config(config: dict[str, Any], config_path: str | Path) -> dict[str, Any]:
    """Validate a local Ultralytics dataset YAML before allocating training resources."""
    if not isinstance(config, dict):
        raise ValueError("Dataset YAML must contain a mapping at its top level.")

    names = _ordered_names(config.get("names"))
    if not names:
        raise ValueError("Dataset must define at least one class in 'names'.")
    if len(names) != len(set(names)):
        raise ValueError("Dataset class names must be unique.")
    unknown = [name for name in names if name not in COMPONENT_CLASSES]
    if unknown:
        raise ValueError(
            "Dataset contains class names not supported by Panel Guard AI: "
            + ", ".join(unknown)
        )
    if config.get("nc") is not None and int(config["nc"]) != len(names):
        raise ValueError(f"Dataset nc must equal the number of names ({len(names)}).")

    source_yaml = Path(config_path).expanduser().resolve()
    configured_root = Path(str(config.get("path") or ".")).expanduser()
    dataset_root = (
        configured_root.resolve()
        if configured_root.is_absolute()
        else (source_yaml.parent / configured_root).resolve()
    )

    resolved_splits: dict[str, list[str]] = {}
    for split in ("train", "val"):
        value = config.get(split)
        values = value if isinstance(value, list) else [value]
        if not values or values == [None]:
            raise ValueError(f"Dataset YAML must define a '{split}' image path.")
        resolved = []
        for raw in values:
            split_path = Path(str(raw)).expanduser()
            candidate = split_path.resolve() if split_path.is_absolute() else (dataset_root / split_path).resolve()
            if not candidate.exists():
                raise FileNotFoundError(f"Dataset {split} path does not exist: {candidate}")
            if not (candidate.is_dir() or candidate.is_file()):
                raise ValueError(f"Dataset {split} path is not a readable file or directory: {candidate}")
            resolved.append(str(candidate))
        resolved_splits[split] = resolved

    return {"dataset_root": str(dataset_root), "splits": resolved_splits, "class_count": len(names)}


def _parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Train and validate a YOLO detector using any supported Panel Guard AI class subset."
    )
    parser.add_argument("--data", required=True, help="Path to the labelled Ultralytics dataset YAML.")
    parser.add_argument("--model", required=True, help="Path to a local pretrained YOLO .pt checkpoint.")
    parser.add_argument("--output", default="models/panel_components.pt", help="Final local checkpoint path.")
    parser.add_argument("--epochs", type=int, default=100)
    parser.add_argument("--imgsz", type=int, default=640)
    parser.add_argument("--batch", type=int, default=2)
    parser.add_argument("--device", default="auto", help="auto, cpu, or a CUDA device index such as 0.")
    parser.add_argument("--workers", type=int, default=2)
    parser.add_argument("--project", default="runs/panel_guard")
    parser.add_argument("--name", default="component_detector")
    return parser.parse_args()


def main() -> int:
    args = _parse_args()
    data_path = Path(args.data).expanduser().resolve()
    model_path = Path(args.model).expanduser().resolve()
    output_path = Path(args.output).expanduser().resolve()

    if not data_path.is_file():
        raise FileNotFoundError(f"Dataset YAML not found: {data_path}")
    if not model_path.is_file():
        raise FileNotFoundError(
            f"Local pretrained checkpoint not found: {model_path}. "
            "Place a licensed YOLO checkpoint on disk; this script does not download weights."
        )
    if args.epochs < 1 or args.epochs > 1000:
        raise ValueError("--epochs must be between 1 and 1000.")
    if args.imgsz < 320 or args.imgsz > 2048:
        raise ValueError("--imgsz must be between 320 and 2048.")
    if args.batch < 1 or args.batch > 128:
        raise ValueError("--batch must be between 1 and 128.")
    if args.workers < 0 or args.workers > 32:
        raise ValueError("--workers must be between 0 and 32.")

    try:
        import yaml
        from ultralytics import YOLO
    except ImportError as exc:
        raise RuntimeError(
            "Training requires PyYAML and the required PyTorch/Ultralytics runtime. "
            "Run 'python -m pip install -r requirements.txt' in the project environment."
        ) from exc

    dataset_config = yaml.safe_load(data_path.read_text(encoding="utf-8"))
    validated = validate_dataset_config(dataset_config, data_path)

    device = args.device
    if device == "auto":
        try:
            import torch
            device = "0" if torch.cuda.is_available() else "cpu"
        except ImportError:
            device = "cpu"

    print(f"Dataset: {data_path}")
    print(f"Training images: {validated['splits']['train']}")
    print(f"Validation images: {validated['splits']['val']}")
    print(f"Classes: {validated['class_count']}")
    print(f"Device: {device}")
    print("Reminder: wire-condition predictions are visual prompts, not proof of disconnection or electrical safety.")

    model = YOLO(str(model_path))
    train_result = model.train(
        data=str(data_path),
        epochs=args.epochs,
        imgsz=args.imgsz,
        batch=args.batch,
        device=device,
        workers=args.workers,
        project=args.project,
        name=args.name,
        exist_ok=False,
        cache=False,
        pretrained=True,
        plots=True,
        verbose=True,
    )

    run_dir = Path(str(getattr(train_result, "save_dir", Path(args.project) / args.name))).resolve()
    best_checkpoint = run_dir / "weights" / "best.pt"
    if not best_checkpoint.is_file():
        raise RuntimeError(f"Training completed without producing best.pt: {best_checkpoint}")

    trained_model = YOLO(str(best_checkpoint))
    validate_model_class_map(getattr(trained_model, "names", None))
    metrics = trained_model.val(
        data=str(data_path),
        split="val",
        imgsz=args.imgsz,
        batch=args.batch,
        device=device,
        workers=args.workers,
        plots=True,
    )

    metric_values = {}
    for key, value in getattr(metrics, "results_dict", {}).items():
        try:
            metric_values[str(key)] = float(value)
        except (TypeError, ValueError):
            continue
    metrics_path = run_dir / "panel_guard_validation_metrics.json"
    metrics_path.write_text(
        json.dumps(
            {
                "dataset_yaml": str(data_path),
                "checkpoint": str(best_checkpoint),
                "class_names": names,
                "metrics": metric_values,
                "limitations": [
                    "Metrics are only as representative as the supplied validation split.",
                    "Do not claim reliable wire-condition detection without diverse labelled images and independent evaluation.",
                    "Visual detections cannot establish electrical continuity, connectivity or electrical safety.",
                ],
            },
            indent=2,
        ) + "\n",
        encoding="utf-8",
    )

    output_path.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(best_checkpoint, output_path)
    validate_model_class_map(getattr(trained_model, "names", None))
    print(f"Training run: {run_dir}")
    print(f"Validation metrics: {metrics_path}")
    print(f"Panel Guard AI checkpoint: {output_path}")
    print("Checkpoint class order verified. Review validation metrics before using it.")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except (FileNotFoundError, RuntimeError, ValueError, OSError) as exc:
        print(f"TRAINING STOPPED: {exc}", file=sys.stderr)
        raise SystemExit(2)
