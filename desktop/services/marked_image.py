"""Full-resolution review marks in the EXIF-oriented photo coordinate system."""
import math
from pathlib import Path
from tempfile import NamedTemporaryFile

from PIL import ImageDraw, ImageFont

COMPONENT = (3, 100, 150)
BREAKER_REVIEW = (168, 89, 3)
DAMAGE = (198, 32, 43)
WIRE = (0, 118, 103)
EXPECTED = (123, 53, 182)
DAMAGE_LABELS = {
    "bent_wire": "Check wire bend",
    "cable_swap": "Check cable order",
    "combined": "Check cable",
    "cut_inner_insulation": "Check inner insulation",
    "cut_outer_insulation": "Check outer insulation",
    "missing_cable": "Check cable position",
    "missing_wire": "Check wire position",
    "poke_insulation": "Check insulation",
    "cut_wire": "Check cut wire", "damaged_wire": "Check insulation",
    "exposed_conductor": "Check exposed conductor", "burn_mark": "Check burn mark",
}


class Markup:
    def __init__(self, image):
        self.draw = ImageDraw.Draw(image)
        self.w, self.h = image.size
        unit = min(self.w, self.h)
        self.stroke = max(3, round(unit / 180))
        size = max(11, round(unit / 38))
        try:
            self.font = ImageFont.truetype("arialbd.ttf", size)
        except OSError:
            try:
                self.font = ImageFont.truetype("DejaVuSans-Bold.ttf", size)
            except OSError:
                self.font = ImageFont.load_default()
        self.tags = []

    def box(self, coords, color, caption):
        if not all(math.isfinite(v) for v in coords):
            return
        x, y, right, bottom = coords
        x, y = max(0, int(x)), max(0, int(y))
        right, bottom = min(self.w - 1, int(right)), min(self.h - 1, int(bottom))
        if right <= x or bottom <= y:
            return
        width = max(1, min(self.stroke, (right - x) // 3, (bottom - y) // 3))
        if width >= 5:
            self.draw.rectangle((x, y, right, bottom), outline="white", width=width + 2)
        self.draw.rectangle((x, y, right, bottom), outline=color, width=width)
        pad = max(2, self.stroke // 2)
        text = str(caption).replace("\n", " ")[:64]
        while text and self.draw.textlength(text, font=self.font) + 2 * pad > self.w:
            text = text[:-1]
        if not text:
            return
        l, t, r, b = self.draw.textbbox((0, 0), text, font=self.font)
        width, height = r - l + 2 * pad, b - t + 2 * pad
        # Prefer a label outside the box. Try both ends on crowded rows.
        for ty in (y - height, bottom + 1, y + self.stroke, bottom - height - self.stroke):
            if ty < 0 or ty + height > self.h:
                continue
            for tx in (x, right - width):
                tx = max(0, min(tx, self.w - width))
                if any(tx < x2 and tx + width > x1 and ty < y2 and ty + height > y1
                       for x1, y1, x2, y2 in self.tags):
                    continue
                tag = (tx, ty, tx + width - 1, ty + height - 1)
                self.tags.append(tag)
                self.draw.rectangle(tag, fill=color)
                self.draw.text((tx + pad - l, ty + pad - t), text, font=self.font, fill="white")
                return

    def proposal(self, index, item):
        key = getattr(item, "class_name", "")
        if getattr(item, "breaker_candidates", None):
            self.box((item.x1, item.y1, item.x2, item.y2), BREAKER_REVIEW,
                     f"#{index} Check breaker type")
            return
        color = COMPONENT
        title = {"mcb": "MCB", "mccb": "MCCB", "rcbo": "RCBO", "rcd": "RCD"}.get(key, item.display_name)
        if key in DAMAGE_LABELS:
            color, title = DAMAGE, DAMAGE_LABELS[key]
        elif key in ("wire", "wire_marker", "cable_connector"):
            color = WIRE
        self.box((item.x1, item.y1, item.x2, item.y2), color,
                 f"#{index} {title} {item.confidence:.0%}")


def save_png(image, source, destination):
    destination = Path(destination)
    if Path(source).resolve() == destination.resolve():
        raise ValueError("Choose a separate destination for the marked photograph.")
    destination.parent.mkdir(parents=True, exist_ok=True)
    with NamedTemporaryFile(dir=destination.parent, delete=False) as handle:
        temp = Path(handle.name)
    try:
        image.save(temp, format="PNG")
        temp.replace(destination)
    finally:
        temp.unlink(missing_ok=True)
    return destination
