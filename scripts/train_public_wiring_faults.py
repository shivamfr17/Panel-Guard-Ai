from __future__ import annotations

import argparse
import hashlib
import json
import math
import os
import shutil
import stat
import sys
import urllib.request
import urllib.error
import zipfile
from pathlib import Path, PurePosixPath
from typing import Any

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from scripts.fetch_cable_pilot import MODEL, MODEL_HASH, fetch

DATASET_URL = "https://prod-dcd-datasets-cache-zipfiles.s3.eu-west-1.amazonaws.com/g6rbmc2ggc-1.zip"
DATASET_DOI = "10.17632/g6rbmc2ggc.1"
MAX_ARCHIVE_BYTES = 2 * 1024**3
MAX_EXTRACTED_BYTES = 4 * 1024**3
SPLITS = {"train": "train01", "val": "val01", "test": "test01"}
IMAGE_EXTENSIONS = {".jpg", ".jpeg", ".png", ".bmp"}


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as source:
        for chunk in iter(lambda: source.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def download_archive(destination: Path) -> str:
    destination.parent.mkdir(parents=True, exist_ok=True)
    temporary = destination.with_suffix(destination.suffix + ".part")
    request = urllib.request.Request(DATASET_URL)
    try:
        with urllib.request.urlopen(request, timeout=90) as response:
            content_length = response.headers.get("Content-Length")
            if content_length and int(content_length) > MAX_ARCHIVE_BYTES:
                raise ValueError("The wiring dataset archive exceeds the 2 GiB safety limit.")
            digest = hashlib.sha256()
            total = 0
            with temporary.open("wb") as target:
                while chunk := response.read(1024 * 1024):
                    total += len(chunk)
                    if total > MAX_ARCHIVE_BYTES:
                        raise ValueError("The wiring dataset archive exceeds the 2 GiB safety limit.")
                    digest.update(chunk)
                    target.write(chunk)
        os.replace(temporary, destination)
    except urllib.error.HTTPError as exc:
        temporary.unlink(missing_ok=True)
        body = exc.read(512).decode("utf-8", errors="replace").strip()
        raise RuntimeError(
            f"The Mendeley download endpoint returned HTTP {exc.code}: {body}"
        ) from exc
    except (OSError, ValueError):
        temporary.unlink(missing_ok=True)
        raise
    return digest.hexdigest()


def extract_archive(archive_path: Path, destination: Path) -> None:
    if destination.exists():
        raise FileExistsError(f"Choose a fresh extraction directory: {destination}")
    destination.mkdir(parents=True)
    extracted_bytes = 0
    member_count = 0
    with zipfile.ZipFile(archive_path) as archive:
        for member in archive.infolist():
            member_count += 1
            if member_count > 20_000:
                raise ValueError("The wiring dataset archive contains too many files.")
            if "\\" in member.filename:
                raise ValueError(f"Unsafe backslash in archive path: {member.filename}")
            relative = PurePosixPath(member.filename)
            if relative.is_absolute() or any(part in {"", ".", ".."} for part in relative.parts):
                raise ValueError(f"Unsafe path in wiring dataset archive: {member.filename}")
            if relative.parts and ":" in relative.parts[0]:
                raise ValueError(f"Unsafe drive path in archive: {member.filename}")
            mode = member.external_attr >> 16
            if stat.S_ISLNK(mode):
                raise ValueError(f"Symbolic links are not allowed in dataset archives: {member.filename}")

            target = destination.joinpath(*relative.parts)
            if not target.resolve().is_relative_to(destination.resolve()):
                raise ValueError(f"Archive path escapes the extraction directory: {member.filename}")
            if member.is_dir():
                target.mkdir(parents=True, exist_ok=True)
                continue
            extracted_bytes += member.file_size
            if extracted_bytes > MAX_EXTRACTED_BYTES:
                raise ValueError("The expanded wiring dataset exceeds the 4 GiB safety limit.")
            target.parent.mkdir(parents=True, exist_ok=True)
            with archive.open(member) as source, target.open("xb") as output:
                shutil.copyfileobj(source, output)


def ordered_names(value: Any) -> list[str]:
    if isinstance(value, dict):
        try:
            value = [value[index] if index in value else value[str(index)] for index in range(len(value))]
        except KeyError as exc:
            raise ValueError("Dataset class IDs must be continuous and start at zero.") from exc
    if not isinstance(value, (list, tuple)) or not value:
        raise ValueError("Dataset metadata must provide a non-empty 'names' list or mapping.")
    if not all(isinstance(name, str) for name in value):
        raise ValueError("Dataset class names must be strings.")
    names = [name.strip() for name in value]
    if any(not name for name in names) or len({name.casefold() for name in names}) != len(names):
        raise ValueError("Dataset class names must be non-empty and unique.")
    return names


def parse_label_text(text: str, class_count: int, label_path: Path) -> list[int]:
    classes = []
    for line_number, row in enumerate(text.splitlines(), start=1):
        if not row.strip():
            continue
        parts = row.split()
        if len(parts) != 5:
            raise ValueError(f"Expected YOLO box row at {label_path}:{line_number}.")
        try:
            class_id = int(parts[0])
            x_center, y_center, width, height = map(float, parts[1:])
        except ValueError as exc:
            raise ValueError(f"Invalid YOLO box at {label_path}:{line_number}.") from exc
        if class_id < 0 or class_id >= class_count:
            raise ValueError(f"Class ID is out of range at {label_path}:{line_number}.")
        if not all(math.isfinite(value) for value in (x_center, y_center, width, height)):
            raise ValueError(f"Non-finite box coordinates at {label_path}:{line_number}.")
        if (
            width <= 0
            or height <= 0
            or x_center < 0
            or x_center > 1
            or y_center < 0
            or y_center > 1
            or x_center - width / 2 < 0
            or x_center + width / 2 > 1
            or y_center - height / 2 < 0
            or y_center + height / 2 > 1
        ):
            raise ValueError(f"Box is outside normalized image bounds at {label_path}:{line_number}.")
        classes.append(class_id)
    return classes


def per_class_ap50(result: Any, class_names: list[str]) -> dict[str, float]:
    box_metrics = getattr(result, "box", None)
    ap50 = getattr(box_metrics, "ap50", None)
    class_ids = getattr(box_metrics, "ap_class_index", None)
    if ap50 is None:
        return {}
    values = ap50.tolist() if hasattr(ap50, "tolist") else ap50
    if isinstance(values, (int, float)):
        values = [values]
    ids = class_ids.tolist() if hasattr(class_ids, "tolist") else class_ids
    if ids is None:
        ids = range(len(values))
    return {
        class_names[int(class_id)]: float(value)
        for class_id, value in zip(ids, values)
        if 0 <= int(class_id) < len(class_names)
    }


def _find_layout(root: Path) -> tuple[Path, Path, Path]:
    layouts = []
    for images in root.rglob("images"):
        if not images.is_dir() or not all((images / split).is_dir() for split in SPLITS.values()):
            continue
        labels = images.parent / "labels"
        if labels.is_dir() and all((labels / split).is_dir() for split in SPLITS.values()):
            layouts.append((images.parent, images, labels))
    if not layouts:
        raise FileNotFoundError("Expected paired images/{train01,val01,test01} and labels directories.")
    if len(layouts) > 1:
        raise ValueError("Multiple wiring datasets found. Refusing to choose a layout by directory order.")
    return layouts[0]


def _read_class_names(dataset_root: Path, extraction_root: Path) -> list[str]:
    try:
        import yaml
    except ImportError as exc:
        raise RuntimeError("Dataset preparation requires PyYAML.") from exc

    # Use the closest metadata on the selected layout's ancestry. An unrelated
    # experiment elsewhere in the archive may reverse the meaning of class IDs.
    folder, root = dataset_root.resolve(), extraction_root.resolve()
    if not folder.is_relative_to(root):
        raise ValueError("Dataset must be within the extracted archive.")
    while True:
        mappings = []
        for path in sorted(folder.iterdir()):
            if not path.is_file() or path.suffix.lower() not in {".yaml", ".yml"}:
                continue
            config = yaml.safe_load(path.read_text(encoding="utf-8"))
            if not isinstance(config, dict) or "names" not in config:
                continue
            names = ordered_names(config["names"])
            if config.get("nc") is not None and int(config["nc"]) != len(names):
                raise ValueError(f"Dataset nc does not match names in {path}.")
            if mappings and names != mappings[0]:
                raise ValueError(f"Conflicting YAML class mappings in {folder}.")
            mappings.append(names)
        if mappings:
            return mappings[0]
        if folder == root:
            break
        folder = folder.parent
    raise FileNotFoundError(f"No YAML class mapping for {dataset_root}. Refusing to infer labels.")


def decoded_image_digest(path: Path) -> str:
    from PIL import Image, ImageOps

    with Image.open(path) as raw:
        image = ImageOps.exif_transpose(raw).convert("RGB")
        digest = hashlib.sha256(f"{image.width}x{image.height}:".encode())
        digest.update(image.tobytes())
        return digest.hexdigest()


def _split_files(folder: Path) -> list[Path]:
    return [path for path in folder.iterdir()
            if not (path.is_file() and path.name in {".DS_Store", "Thumbs.db"})]


def audit_dataset(extraction_root: Path, output_root: Path) -> dict[str, Any]:
    dataset_root, image_root, label_root = _find_layout(extraction_root)
    names = _read_class_names(dataset_root, extraction_root)
    all_hashes: dict[str, str] = {}
    decoded: dict[str, str] = {}
    splits = {}

    for split_name, source_split in SPLITS.items():
        # Ultralytics walks subdirectories. Never let an unaudited image enter training.
        entries = _split_files(image_root / source_split)
        if any(path.is_dir() or path.suffix.lower() not in IMAGE_EXTENSIONS for path in entries):
            raise ValueError(f"Unexpected file or subdirectory in the {split_name} image folder.")
        images = sorted(entries)
        image_ids = {image.stem for image in images}
        annotations = _split_files(label_root / source_split)
        if len(image_ids) != len(images):
            raise ValueError(f"Multiple images share an annotation in {split_name}.")
        if any(not path.is_file() or path.suffix != ".txt" or path.stem not in image_ids
               for path in annotations):
            raise ValueError(f"Unpaired annotation in {split_name}.")
        if not images:
            raise ValueError(f"The {split_name} split has no supported images.")
        counts = [0] * len(names)
        total_boxes = 0
        for image in images:
            label = label_root / source_split / f"{image.stem}.txt"
            if not label.is_file():
                raise FileNotFoundError(f"Missing YOLO annotation file: {label}")
            digest = sha256_file(image)
            if digest in all_hashes:
                raise ValueError(
                    f"Duplicate image content across dataset files: {image.name} and {all_hashes[digest]}"
                )
            all_hashes[digest] = image.name
            pixels = decoded_image_digest(image)
            if pixels in decoded:
                raise ValueError(f"Repeated decoded photo: {image} and {decoded[pixels]}")
            decoded[pixels] = str(image)
            for class_id in parse_label_text(label.read_text(encoding="utf-8"), len(names), label):
                counts[class_id] += 1
                total_boxes += 1
        missing = [name for name, count in zip(names, counts) if count == 0]
        if missing:
            raise ValueError(f"The {split_name} split has no examples for classes: {missing}")
        splits[split_name] = {
            "images": len(images),
            "boxes": total_boxes,
            "boxes_by_class": dict(zip(names, counts)),
        }

    output_root.mkdir(parents=True, exist_ok=True)
    data_config_path = output_root / "data.yaml"
    data_config = {
        "path": str(dataset_root.resolve()),
        "train": f"images/{SPLITS['train']}",
        "val": f"images/{SPLITS['val']}",
        "test": f"images/{SPLITS['test']}",
        "nc": len(names),
        "names": names,
    }
    import yaml
    data_config_path.write_text(yaml.safe_dump(data_config, sort_keys=False), encoding="utf-8")

    return {
        "source_url": "https://data.mendeley.com/datasets/g6rbmc2ggc/1",
        "source_doi": DATASET_DOI,
        "source_license": "CC BY 4.0",
        "class_names": names,
        "splits": splits,
        "unique_image_hashes": len(all_hashes),
        "unique_decoded_images": len(decoded),
        "data_yaml": str(data_config_path),
    }


def _parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Train an isolated YOLO research pilot on the CC BY 4.0 computer-wiring fault dataset."
    )
    parser.add_argument("--work-dir", type=Path, default=PROJECT_ROOT / ".datasets/wiring-fault-pilot")
    parser.add_argument("--output-dir", type=Path, default=PROJECT_ROOT / "runs/research/wiring-fault-pilot")
    parser.add_argument("--epochs", type=int, default=24)
    parser.add_argument("--imgsz", type=int, default=640)
    parser.add_argument("--batch", type=int, default=8)
    parser.add_argument("--device", default="cpu")
    return parser.parse_args()


def main() -> int:
    args = _parse_args()
    if not 1 <= args.epochs <= 100:
        raise ValueError("--epochs must be between 1 and 100.")
    if not 320 <= args.imgsz <= 1280:
        raise ValueError("--imgsz must be between 320 and 1280.")
    if not 1 <= args.batch <= 32:
        raise ValueError("--batch must be between 1 and 32.")

    archive_path = args.work_dir / "source.zip"
    extraction_root = args.work_dir / "source"
    if archive_path.is_file():
        archive_sha256 = sha256_file(archive_path)
    else:
        archive_sha256 = download_archive(archive_path)
    extract_archive(archive_path, extraction_root)
    audit = audit_dataset(extraction_root, args.work_dir / "prepared")
    audit["source_archive_sha256"] = archive_sha256
    audit["source_archive_bytes"] = archive_path.stat().st_size
    audit_path = args.work_dir / "dataset_audit.json"
    audit_path.write_text(json.dumps(audit, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(audit, indent=2))

    try:
        import torch
        from ultralytics import YOLO
    except ImportError as exc:
        raise RuntimeError("Training requires the pinned CPU PyTorch and Ultralytics packages.") from exc

    base_checkpoint = args.work_dir / "yolo11n.pt"
    fetch(base_checkpoint, MODEL_HASH, [MODEL])
    model = YOLO(str(base_checkpoint))
    model.train(
        data=audit["data_yaml"],
        epochs=args.epochs,
        imgsz=args.imgsz,
        batch=args.batch,
        device=args.device,
        workers=0,
        project=str(args.output_dir),
        name="train",
        exist_ok=False,
        cache=False,
        pretrained=True,
        seed=2026,
        patience=8,
        plots=True,
        verbose=True,
    )

    run_dir = Path(str(model.trainer.save_dir)).resolve()
    best_checkpoint = run_dir / "weights" / "best.pt"
    if not best_checkpoint.is_file():
        raise RuntimeError(f"Training completed without producing best.pt: {best_checkpoint}")
    trained_model = YOLO(str(best_checkpoint))
    model_names = getattr(trained_model, "names", None)
    if isinstance(model_names, dict):
        model_names = [model_names[index] for index in range(len(model_names))]
    if list(model_names or []) != audit["class_names"]:
        raise RuntimeError("The trained checkpoint class order differs from the source dataset.")

    validation = trained_model.val(
        data=audit["data_yaml"],
        split="val",
        imgsz=args.imgsz,
        batch=args.batch,
        device=args.device,
        workers=0,
        plots=False,
    )
    test = trained_model.val(
        data=audit["data_yaml"],
        split="test",
        imgsz=args.imgsz,
        batch=args.batch,
        device=args.device,
        workers=0,
        plots=True,
    )

    def metric_values(result: Any) -> dict[str, float]:
        values = {}
        for key, value in getattr(result, "results_dict", {}).items():
            try:
                values[str(key)] = float(value)
            except (TypeError, ValueError):
                continue
        return values

    report = {
        **audit,
        "base_checkpoint_sha256": sha256_file(base_checkpoint),
        "trained_checkpoint_sha256": sha256_file(best_checkpoint),
        "architecture": "Ultralytics YOLO11n",
        "torch_version": torch.__version__,
        "epochs_requested": args.epochs,
        "image_size": args.imgsz,
        "batch_size": args.batch,
        "device": args.device,
        "validation_metrics": metric_values(validation),
        "validation_ap50_by_class": per_class_ap50(validation, audit["class_names"]),
        "held_out_test_metrics": metric_values(test),
        "held_out_test_ap50_by_class": per_class_ap50(test, audit["class_names"]),
        "limitations": [
            "The source contains one desktop-computer wiring setup, not electrical cabinets or distribution panels.",
            "Its supplied test split is not an independent cabinet or site evaluation.",
            "These results do not validate or improve Panel Guard AI cabinet-component accuracy.",
            "Predictions are research prompts only; images cannot establish electrical continuity or safety.",
            "This checkpoint is not integrated into the app or installer.",
        ],
    }
    report_path = run_dir / "wiring_fault_pilot_metrics.json"
    report_path.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(report, indent=2))
    print(f"Research checkpoint: {best_checkpoint}")
    print(f"Dataset audit: {audit_path}")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except (FileNotFoundError, RuntimeError, ValueError, OSError, zipfile.BadZipFile) as exc:
        print(f"WIRING FAULT PILOT STOPPED: {exc}", file=sys.stderr)
        raise SystemExit(2)
