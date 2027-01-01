from __future__ import annotations

import os
import shutil
import sys
from pathlib import Path
from uuid import uuid4

from PIL import Image, ImageOps, UnidentifiedImageError


ALLOWED_SUFFIXES = {".jpg", ".jpeg", ".png", ".bmp", ".webp"}
MAX_IMAGE_BYTES = 40 * 1024 * 1024
MAX_IMAGE_PIXELS = 80_000_000


def load_oriented_rgb(path: str | Path) -> Image.Image:
    """Decode one writable photo in the coordinate system used by review boxes."""
    with Image.open(path) as photo:
        # Pillow loads the pixels before transposing. Keep the existing RGB
        # buffer for upright photos instead of copying it twice.
        ImageOps.exif_transpose(photo, in_place=True)
        photo.load()
        return photo if photo.mode == "RGB" else photo.convert("RGB")


def inspection_root() -> Path:
    """Return the platform's per-user application-data folder without requiring Qt."""
    home = Path.home()
    if os.name == "nt":
        base = Path(
            os.environ.get("LOCALAPPDATA")
            or os.environ.get("APPDATA")
            or home / "AppData" / "Local"
        )
    elif sys.platform == "darwin":
        base = home / "Library" / "Application Support"
    else:
        data_home = os.environ.get("XDG_DATA_HOME") or str(home / ".local" / "share")
        base = Path(data_home).expanduser()
        if not base.is_absolute():
            base = home / ".local" / "share"

    root = base / "Panel Guard AI" / "inspections"
    root.mkdir(parents=True, exist_ok=True)
    return root


def create_inspection_folder() -> Path:
    folder = inspection_root() / f"inspection-{uuid4().hex[:10]}"
    folder.mkdir(parents=True, exist_ok=False)
    return folder


def _validate_image(source_path: Path) -> None:
    try:
        with Image.open(source_path) as image:
            width, height = image.size
            if width <= 0 or height <= 0:
                raise ValueError("The image has invalid dimensions.")
            if width * height > MAX_IMAGE_PIXELS:
                raise ValueError(
                    f"Image dimensions are too large ({width} × {height} pixels). "
                    f"The limit is {MAX_IMAGE_PIXELS:,} pixels."
                )
            image.verify()
    except ValueError:
        raise
    except (UnidentifiedImageError, OSError, Image.DecompressionBombError) as exc:
        raise ValueError(f"The selected file is not a readable image: {exc}") from exc


def import_original_image(source: str | Path, destination: Path) -> Path:
    source_path = Path(source)
    if not source_path.is_file():
        raise ValueError("The selected file does not exist.")
    if source_path.suffix.lower() not in ALLOWED_SUFFIXES:
        raise ValueError("Unsupported image format. Choose JPG, JPEG, PNG, BMP or WEBP.")

    try:
        file_size = source_path.stat().st_size
    except OSError as exc:
        raise ValueError(f"Could not read the selected file: {exc}") from exc
    if file_size <= 0:
        raise ValueError("The selected image file is empty.")
    if file_size > MAX_IMAGE_BYTES:
        raise ValueError("Image is larger than the 40 MB import limit.")

    _validate_image(source_path)

    destination.mkdir(parents=True, exist_ok=True)
    target = destination / f"{uuid4().hex[:8]}_{source_path.name}"
    shutil.copy2(source_path, target)
    return target


def detail_windows(size):
    """A bounded second pass with overlap for labels and cable close-ups."""
    width, height = size
    def intervals(n):
        if n < 600:
            return [(0, n)]
        span = (n * 3 + 4) // 5
        return [(0, span), (n - span, n)]
    for y, bottom in intervals(height):
        for x, right in intervals(width):
            if (right - x, bottom - y) != size:
                yield x, y, right, bottom


def inside_window(box, window, size, margin=3):
    """Reject fragments along artificial crop edges, preserving real photo edges."""
    x, y, right, bottom = window
    a, b, c, d = box
    return ((not x or a > margin) and (not y or b > margin)
            and (right == size[0] or c < right - x - margin)
            and (bottom == size[1] or d < bottom - y - margin))
