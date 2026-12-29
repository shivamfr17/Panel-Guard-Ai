from collections import Counter
from hashlib import sha256

import pytest
from PIL import Image

from desktop.services.open_vocabulary_detector import OpenVocabularyProposal
from scripts import evaluate_cabinet_holdout as check


def proposal(label, box, confidence=0.80):
    return OpenVocabularyProposal(label, label, label, confidence, *box)


def test_reserved_cabinet_photos_stay_outside_all_pilot_manifests():
    photos = check.load_holdout()
    assert len(photos) == 7
    views = [v for photo in photos for v in photo["views"]]
    assert len(views) == 8
    assert sum(not v["boxes"] for v in views) == 4
    assert Counter(b[0] for v in views for b in v["boxes"]) == dict(mcb=25, rcbo=11, mccb=2)
    with pytest.raises(ValueError, match="reserved"):
        check.validate(photos, {photos[0]["sha256"]})
    with pytest.raises(ValueError, match="Repeated"):
        check.validate(photos + [photos[0]], set())


def test_duplicate_pixels_unknown_classes_and_partial_targets_fail_closed():
    photo = check.load_holdout()[1]
    positive, negative = photo["views"]
    negative["region"][1] = positive["region"][3] - 1
    with pytest.raises(ValueError, match="Overlapping"):
        check.validate([photo], set())
    photo["views"] = [positive]
    positive["boxes"][0][1] = -1
    with pytest.raises(ValueError, match="coordinates"):
        check.validate([photo], set())
    positive["boxes"][0] = ["other", 10, 460, 110, 520]
    with pytest.raises(ValueError, match="label"):
        check.validate([photo], set())


def test_offline_input_requires_expected_bytes_and_orientation(tmp_path):
    photo = check.load_holdout()[0]
    with pytest.raises(FileNotFoundError):
        check.load_image(photo, tmp_path)
    exif = Image.Exif()
    exif[274] = 6
    sample = tmp_path / "portrait.jpg"
    Image.new("RGB", (80, 60)).save(sample, exif=exif)
    digest = sha256(sample.read_bytes()).hexdigest()
    saved = sample.rename(tmp_path / digest)
    example = dict(photo, sha256=digest, size=[60, 80])
    assert check.load_image(example, tmp_path).size == (60, 80)
    with pytest.raises(ValueError, match="dimensions"):
        check.load_image(dict(example, size=[80, 60]), tmp_path)
    saved.write_bytes(b"damaged")
    with pytest.raises(ValueError, match="Unexpected existing"):
        check.load_image(example, tmp_path)


def test_grid_covers_odd_edges_without_duplicate_tiles():
    for width, height in [(99, 101), (245, 21), (9, 160), (2, 3)]:
        cells = list(check.grid(width, height))
        assert len(set(cells)) == len(cells)
        mask = Image.new("L", (width, height))
        for box in cells:
            assert check.inside(box, (0, 0, width, height))
            mask.paste(255, box)
        assert mask.getextrema() == (255, 255)


def test_grid_distributes_rounding_instead_of_repeating_an_edge():
    positions = sorted({x for x, *_ in check.grid(3490, 1006)})
    gaps = [b-a for a, b in zip(positions, positions[1:])]
    assert positions[0] == 0 and positions[-1] == 3490 - 873
    assert max(gaps) - min(gaps) <= 1


def test_tile_edges_and_origin_translation():
    image = Image.new("RGB", (80, 20))
    for x in range(80):
        image.putpixel((x, 0), (x, 0, 0))

    def infer(tile):
        offset = tile.getpixel((0, 0))[0]
        if offset in (0, 10):
            return [proposal("rcbo", [0, 0, 12, 19])]
        if offset == 60:
            return [proposal("mccb", [3, 2, 20, 20])]
        return []

    assert list(check.scan_tiles(image, infer)) == [
        proposal("rcbo", [0, 0, 12, 19]), proposal("mccb", [63, 2, 80, 20]),
    ]


def test_multiple_devices_negative_views_and_scope(monkeypatch):
    photos = [dict(views=[
        dict(name="panel", region=[10, 20, 90, 40],
             boxes=[["mcb", 11, 21, 25, 38], ["rcbo", 42, 21, 56, 38]]),
        dict(name="meter", region=[0, 50, 50, 80], boxes=[]),
    ])]
    mcb = proposal("mcb", [1, 1, 15, 18])
    rcbo = proposal("rcbo", [32, 1, 46, 18])
    meter = proposal("mccb", [1, 1, 11, 12])

    def infer(image):
        return [mcb, proposal("rcd", [32, 1, 46, 18])] if image.width == 80 else []

    monkeypatch.setattr(check, "scan_tiles", lambda image, _: [mcb, rcbo] if image.width == 80 else [meter])
    report = check.evaluate(photos, lambda _: Image.new("RGB", (90, 80)), infer)
    assert report["source_photos"] == 1
    assert report["views"]["panel"]["single"]["unscored"] == {"rcd": 1}
    assert report["summary"]["single"]["counts"] == dict(tp=1, fp=0, fn=1)
    details = report["views"]["panel"]["combined"]["predictions"]
    assert details[1]["xyxy"] == [42, 21, 56, 38]
    assert details[1]["best_same_class_iou"] == 1
    assert report["views"]["meter"]["combined"]["predictions"][0]["best_same_class_iou"] == 0
    combined = report["summary"]["combined"]
    assert combined["counts"] == dict(tp=2, fp=1, fn=0)
    assert combined["by_class"]["mccb"]["fp"] == 1
    assert combined["negative_views_with_alerts"] == 1
