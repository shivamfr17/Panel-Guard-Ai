"""Exercise real local OCR over the receiver when the developer opts in."""
import base64
import io
import json
import os
from queue import Queue
from urllib.request import Request, urlopen

from PIL import Image, ImageDraw, ImageFont
import pytest

from desktop.services import mobile_transfer, ocr_service, sqlite_store


@pytest.mark.skipif(not os.getenv("PANEL_GUARD_OCR_TEST_FONT"),
                    reason="Set PANEL_GUARD_OCR_TEST_FONT to a local monospace TTF for real OCR")
def test_rotated_phone_uploads_keep_readings_and_coordinates(tmp_path, monkeypatch):
    monkeypatch.setattr(sqlite_store, "database_path", lambda: tmp_path / "inspection.db")
    sqlite_store.initialize_database()
    sqlite_store.create_inspection("session", str(tmp_path))
    jobs = Queue()
    server = mobile_transfer.MobileTransferServer(
        "session", tmp_path, on_photo=jobs.put, bind_host="127.0.0.1", advertise_host="127.0.0.1",
    )
    target = Image.new("RGB", (1800, 1200), "white")
    draw = ImageDraw.Draw(target)
    font = ImageFont.truetype(os.environ["PANEL_GUARD_OCR_TEST_FONT"], 90)
    labels = {"PANEL": (150, 150), "MAIN": (1000, 150),
              "MOTOR": (150, 800), "POWER": (1000, 800)}
    for text, xy in labels.items():
        draw.text(xy, text, font=font, fill="black")
    try:
        base = server.start().split("/?")[0]
        reference = {}
        for orientation, image in [(1, target), (6, target.transpose(Image.Transpose.ROTATE_90)),
                                   (8, target.transpose(Image.Transpose.ROTATE_270))]:
            data = io.BytesIO()
            tags = Image.Exif()
            tags[274] = orientation
            image.save(data, format="JPEG", exif=tags, quality=95)
            headers = {"X-Panel-Token": server.token, "X-File-Name": "panel.jpg"}
            upload = Request(base + "/upload", data=data.getvalue(), headers=headers)
            with urlopen(upload, timeout=5) as response:
                job = json.load(response)["job"]
            saved = jobs.get(timeout=2)
            assert saved.read_bytes() == data.getvalue()
            result = ocr_service.run_tesseract_ocr(saved, tmp_path / "results")
            server.publish_scan(saved, result)
            poll = Request(base + "/result", headers={**headers, "X-Panel-Job": job})
            with urlopen(poll, timeout=5) as response:
                scan = json.load(response)
            assert scan["state"] == "ready"
            with Image.open(io.BytesIO(base64.b64decode(scan["preview"]))) as preview:
                assert preview.size == (1024, 683)
            regions = {word["text"]: word["region"] for word in scan["readings"]}
            assert regions.keys() == labels.keys()
            for text, (x, y) in labels.items():
                left, top, width, height = regions[text]
                assert abs(left - x / 18) < 3 and abs(top - y / 12) < 5
                assert width > 0 and height > 0
                assert regions[text] == pytest.approx(reference.setdefault(text, regions[text]), abs=0.5)
            assert saved.read_bytes() == data.getvalue()
        assert len(sqlite_store.list_inspection_photos("session")) == 3
    finally:
        server.stop()
