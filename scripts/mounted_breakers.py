"""Load reviewed cabinet regions and create training-only exposure and scale variants."""
from collections import Counter
from hashlib import sha256
import json
import random

from PIL import ImageEnhance

from scripts import evaluate_cabinet_holdout as cabinet
from scripts.component_pilot import ROOT
from scripts.train_breaker_refiner import LABELS

MANIFEST = ROOT / "examples/mounted_breakers.json"
DIGEST = "067b39af2b154086469802b1b79eb9d787d1b24331c6bf6548b5fb512ac7eca1"
VARIANTS = 8
# Wider or alternate views of two holdout boards. A distinct file is not
# necessarily a distinct physical cabinet.
ALTERNATE_VIEWS = {
    "Distribution_board_in_Slovakia_02.jpg": "a526355a6fd90b28f5110a1bbca379ea10cae4ac19c6a1b67f03c3723cc77080",
    "Distribution_board.JPG": "24f42aaef2302503b7cc644611b26eb851e260103dcf851d91517d8e28c78b75",
}


def partition(photos):
    reserved = cabinet.load_holdout()
    blocked = cabinet.existing_digests() | {p["sha256"] for p in reserved}
    blocked.update(ALTERNATE_VIEWS.values())
    cabinet.validate(photos, blocked, labels=LABELS)
    pages = {p["page"] for p in reserved}
    pages.update("https://commons.wikimedia.org/wiki/File:" + name for name in ALTERNATE_VIEWS)
    urls = {p["url"] for p in reserved}
    groups = {}
    result = {"train": [], "test": []}
    for photo in photos:
        group, split = photo["cabinet"], photo["split"]
        if not group or split not in result or groups.setdefault(group, split) != split:
            raise ValueError("Each cabinet must have exactly one split")
        if photo["page"] in pages or photo["url"] in urls:
            raise ValueError("Repeated source or reserved cabinet")
        pages.add(photo["page"])
        urls.add(photo["url"])
        if not photo["views"]:
            raise ValueError("Empty cabinet record")
        for view in photo["views"]:
            if split == "test" and any(b[0] not in cabinet.TARGETS for b in view["boxes"]):
                raise ValueError("Unsupported evaluation label")
            if len(set(tuple(b[1:]) for b in view["boxes"])) != len(view["boxes"]):
                raise ValueError("Repeated device box")
        result[split].append(photo)
    if not all(result.values()):
        raise ValueError("Missing cabinet split")
    return result


def load():
    data = MANIFEST.read_text(encoding="utf-8").encode()
    if sha256(data).hexdigest() != DIGEST:
        raise ValueError("The mounted breaker annotations have changed")
    return partition(json.loads(data))


def variants(image, view, rng):
    """Keep every labeled device fully visible while varying surrounding context."""
    left, top, right, bottom = view["region"]
    boxes = view["boxes"]
    inner = (min((b[1] for b in boxes), default=(left + right) // 2),
             min((b[2] for b in boxes), default=(top + bottom) // 2),
             max((b[3] for b in boxes), default=(left + right) // 2),
             max((b[4] for b in boxes), default=(top + bottom) // 2))
    for index in range(VARIANTS):
        if index:
            area = [round(edge + (limit - edge) * rng.uniform(0, 0.85))
                    for edge, limit in zip(view["region"], inner)]
        else:
            area = view["region"]
        x, y, end_x, end_y = area
        width, height = end_x - x, end_y - y
        marks = [(label, ((a-x)/width, (b-y)/height, (c-x)/width, (d-y)/height))
                 for label, a, b, c, d in boxes]
        frame = image.crop(area)
        frame.thumbnail((896, 896))
        if index:
            frame = ImageEnhance.Contrast(frame).enhance(rng.uniform(0.8, 1.2))
            frame = ImageEnhance.Brightness(frame).enhance(rng.uniform(0.78, 1.15))
        yield frame, marks


def export(directory, download, save, seed):
    rows = load()["train"]
    rng = random.Random(seed)
    counts = Counter()
    images = regions = 0
    for photo in rows:
        image = cabinet.load_image(photo, directory, download)
        for view in photo["views"]:
            regions += 1
            counts.update(b[0] for b in view["boxes"])
            for frame, marks in variants(image, view, rng):
                save(f"mounted_{images:04}", frame, marks)
                images += 1
    return dict(manifest=DIGEST, training_photos=len(rows), regions=regions,
                unique_boxes=counts, training_images=images)
