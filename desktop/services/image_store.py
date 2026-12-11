from __future__ import annotations

import shutil
from pathlib import Path
from uuid import uuid4

from PySide6.QtGui import QImageReader
from PySide6.QtCore import QStandardPaths


ALLOWED_SUFFIXES = {".jpg", ".jpeg", ".png", ".bmp", ".webp"}
MAX_IMAGE_BYTES = 40 * 1024 * 1024


def inspection_root() -> Path:
    base = Path(QStandardPaths.writableLocation(
        QStandardPaths.StandardLocation.AppLocalDataLocation
    ))
    root = base / "inspections"
    root.mkdir(parents=True, exist_ok=True)
    return root


def create_inspection_folder() -> Path:
    folder = inspection_root() / f"inspection-{uuid4().hex[:10]}"
    folder.mkdir(parents=True, exist_ok=False)
    return folder


def import_original_image(source: str | Path, destination: Path) -> Path:
    source_path = Path(source)
    if not source_path.is_file():
        raise ValueError("The selected file does not exist.")
    if source_path.suffix.lower() not in ALLOWED_SUFFIXES:
        raise ValueError("Unsupported image format. Choose JPG, JPEG, PNG, BMP or WEBP.")
    if source_path.stat().st_size > MAX_IMAGE_BYTES:
        raise ValueError("Image is larger than the 40 MB import limit.")

    reader = QImageReader(str(source_path))
    reader.setAutoTransform(True)
    if not reader.canRead():
        raise ValueError("The image could not be decoded.")

    destination.mkdir(parents=True, exist_ok=True)
    target = destination / f"{uuid4().hex[:8]}_{source_path.name}"
    shutil.copy2(source_path, target)
    return target
