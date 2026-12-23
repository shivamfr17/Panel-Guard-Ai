from __future__ import annotations

import argparse
import hashlib
import json
import random
import shutil
from pathlib import Path

import cv2
import numpy as np
import yaml
from PIL import Image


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


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def mask_to_yolo(mask_path: Path, class_id: int, min_area: int) -> list[str]:
    mask = cv2.imread(str(mask_path), cv2.IMREAD_GRAYSCALE)
    if mask is None:
        raise ValueError(f"Could not read mask: {mask_path}")
    binary = np.where(mask > 127, 255, 0).astype(np.uint8)
    contours, _ = cv2.findContours(binary, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    height, width = binary.shape[:2]
    rows: list[str] = []
    for contour in contours:
        area = cv2.contourArea(contour)
        if area < min_area:
            continue
        x, y, box_width, box_height = cv2.boundingRect(contour)
        center_x = (x + box_width / 2) / width
        center_y = (y + box_height / 2) / height
        normalized_width = box_width / width
        normalized_height = box_height / height
        rows.append(
            f"{class_id} {center_x:.9f} {center_y:.9f} "
            f"{normalized_width:.9f} {normalized_height:.9f}"
        )
    return rows


def copy_image(source: Path, destination: Path) -> None:
    destination.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(source, destination)


def prepare(source: Path, output: Path, seed: int, val_fraction: float, min_area: int) -> dict:
    cable = source / "cable"
    if not cable.is_dir():
        raise FileNotFoundError(f"MVTec cable category not found: {cable}")

    for split in ("train", "val", "test"):
        for folder in ("images", "labels"):
            (output / split / folder).mkdir(parents=True, exist_ok=True)

    train_good = sorted((cable / "train" / "good").glob("*.png"))
    if not train_good:
        raise ValueError("No normal cable training images found.")
    random.Random(seed).shuffle(train_good)
    val_count = max(1, round(len(train_good) * val_fraction))
    val_good = train_good[:val_count]
    fit_good = train_good[val_count:]

    manifest = {
        "category": "cable",
        "source": str(source.resolve()),
        "license_warning": "MVTec AD is for noncommercial research use. Images are not copied to the public repository.",
        "limitations": [
            "Close-up cable and connector images, not complete electrical cabinets.",
            "Images may not represent cabinet-level defect appearance.",
            "Predictions are candidate anomaly regions requiring human review.",
        ],
        "classes": DEFECT_CLASSES,
        "seed": seed,
        "train": [],
        "val": [],
        "test": [],
    }

    for split, images in (("train", fit_good), ("val", val_good)):
        for source_image in images:
            destination_image = output / split / "images" / source_image.name
            copy_image(source_image, destination_image)
            (output / split / "labels" / f"{source_image.stem}.txt").write_text(
                "", encoding="utf-8"
            )
            manifest[split].append({
                "image": destination_image.name,
                "source_sha256": sha256(source_image),
                "class": "good",
                "boxes": 0,
            })

    for defect_class in DEFECT_CLASSES:
        test_images = sorted((cable / "test" / defect_class).glob("*.png"))
        for source_image in test_images:
            mask = cable / "ground_truth" / defect_class / f"{source_image.stem}_mask.png"
            if not mask.is_file():
                raise FileNotFoundError(f"Missing ground-truth mask: {mask}")
            rows = mask_to_yolo(mask, DEFECT_CLASSES.index(defect_class), min_area)
            if not rows:
                raise ValueError(f"Mask produced no boxes: {mask}")
            destination_name = f"{defect_class}_{source_image.name}"
            destination_image = output / "test" / "images" / destination_name
            copy_image(source_image, destination_image)
            (output / "test" / "labels" / f"{Path(destination_name).stem}.txt").write_text(
                "\n".join(rows) + "\n", encoding="utf-8"
            )
            manifest["test"].append({
                "image": destination_image.name,
                "source_sha256": sha256(source_image),
                "mask_sha256": sha256(mask),
                "class": defect_class,
                "boxes": len(rows),
            })

    test_good = sorted((cable / "test" / "good").glob("*.png"))
    for source_image in test_good:
        destination_image = output / "test" / "images" / source_image.name
        copy_image(source_image, destination_image)
        (output / "test" / "labels" / f"{source_image.stem}.txt").write_text(
            "", encoding="utf-8"
        )
        manifest["test"].append({
            "image": destination_image.name,
            "source_sha256": sha256(source_image),
            "class": "good",
            "boxes": 0,
        })

    yaml_path = output / "cable_defects.yaml"
    yaml_payload = {
        "path": str(output.resolve()),
        "train": "train/images",
        "val": "val/images",
        "test": "test/images",
        "nc": len(DEFECT_CLASSES),
        "names": DEFECT_CLASSES,
    }
    yaml_path.write_text(
        yaml.safe_dump(yaml_payload, sort_keys=False),
        encoding="utf-8",
    )
    manifest_path = output / "dataset_manifest.json"
    manifest_path.write_text(
        json.dumps(manifest, indent=2) + "\n",
        encoding="utf-8",
    )

    print(f"Dataset: {output}")
    print(f"Train images: {len(fit_good)}")
    print(f"Validation images: {len(val_good)}")
    print(f"Independent test images: {len(test_good) + sum(len(sorted((cable/'test'/name).glob('*.png'))) for name in DEFECT_CLASSES)}")
    print(f"Classes: {', '.join(DEFECT_CLASSES)}")
    print(f"Config: {yaml_path}")
    print(f"Manifest: {manifest_path}")
    return manifest


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Prepare MVTec cable masks as an independent YOLO defect dataset."
    )
    parser.add_argument("--source", required=True)
    parser.add_argument("--output", default="datasets/cable_defects")
    parser.add_argument("--seed", type=int, default=2026)
    parser.add_argument("--val-fraction", type=float, default=0.20)
    parser.add_argument("--min-mask-area", type=int, default=20)
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    if not 0.05 <= args.val_fraction < 0.5:
        raise ValueError("--val-fraction must be at least 0.05 and below 0.5.")
    if args.min_mask_area < 1:
        raise ValueError("--min-mask-area must be positive.")
    prepare(
        Path(args.source).expanduser().resolve(),
        Path(args.output).expanduser().resolve(),
        args.seed,
        args.val_fraction,
        args.min_mask_area,
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
