import os
import sys

import pytest
from PIL import Image

from desktop.services import image_store


def test_import_preserves_original_image_bytes(tmp_path):
    source = tmp_path / "panel.jpg"
    Image.new("RGB", (80, 60), "white").save(source, format="JPEG")
    original = source.read_bytes()

    saved = image_store.import_original_image(source, tmp_path / "workspace" / "originals")

    assert saved.is_file()
    assert saved.read_bytes() == original
    assert saved.name.endswith("_panel.jpg")


def test_import_rejects_misnamed_or_corrupt_image(tmp_path):
    source = tmp_path / "not_really_an_image.png"
    source.write_text("not an image", encoding="utf-8")

    with pytest.raises(ValueError, match="readable image"):
        image_store.import_original_image(source, tmp_path / "originals")


def test_import_rejects_unsupported_extension(tmp_path):
    source = tmp_path / "panel.gif"
    source.write_bytes(b"GIF89a")

    with pytest.raises(ValueError, match="Unsupported image format"):
        image_store.import_original_image(source, tmp_path / "originals")


def test_inspection_root_uses_user_data_location(tmp_path, monkeypatch):
    monkeypatch.setattr(image_store.Path, "home", classmethod(lambda cls: tmp_path))
    if os.name == "nt":
        monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "local"))
        expected_base = tmp_path / "local"
    elif sys.platform == "darwin":
        monkeypatch.setattr(image_store.sys, "platform", "darwin")
        expected_base = tmp_path / "Library" / "Application Support"
    else:
        monkeypatch.delenv("XDG_DATA_HOME", raising=False)
        expected_base = tmp_path / ".local" / "share"

    root = image_store.inspection_root()

    assert root == expected_base / "Panel Guard AI" / "inspections"
    assert root.is_dir()


@pytest.mark.parametrize("orientation", range(1, 9))
@pytest.mark.parametrize("mode", ["RGB", "RGBA", "L"])
def test_decoded_photo_matches_review_coordinates(tmp_path, orientation, mode):
    from PIL import ImageOps

    path = tmp_path / "photo.png"
    image = Image.new("RGB", (48, 24), "white")
    image.paste("red", (0, 0, 12, 6))
    exif = Image.Exif()
    exif[274] = orientation
    image.convert(mode).save(path, exif=exif)
    before = path.read_bytes()
    with Image.open(path) as opened:
        expected = ImageOps.exif_transpose(opened).convert("RGB")
    decoded = image_store.load_oriented_rgb(path)
    assert decoded.mode == "RGB"
    assert decoded.size == expected.size
    assert decoded.tobytes() == expected.tobytes()
    assert decoded.getexif().get(274, 1) == 1
    decoded.paste("blue", (0, 0, 8, 8))
    assert path.read_bytes() == before
