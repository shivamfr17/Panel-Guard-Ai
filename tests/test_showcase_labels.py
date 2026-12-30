"""Exercise the public demo files through the desktop and phone result paths."""
import base64
from io import BytesIO
import json
from pathlib import Path
from queue import Queue
import urllib.request

from PIL import Image
import pytest

from desktop.services import mobile_transfer, sqlite_store
from desktop.services.comparison_overlay import create_comparison_overlay
from desktop.services.ocr_service import configure_tesseract, run_tesseract_ocr
from desktop.services.reference_compare import compare_ocr_to_reference, load_reference_labels
from desktop.services.reference_document import import_reference_document

SAMPLE = Path(__file__).resolve().parents[1] / "showcase"


def test_demo_list_and_image_remain_usable():
    with Image.open(SAMPLE / "terminal-board.png") as image:
        assert image.size == (1440, 860)
        image.verify()
    rows = load_reference_labels(SAMPLE / "reference.csv")
    assert [row["label"] for row in rows] == [f"W10{i}" for i in range(1, 7)]
    assert rows[4]["expected_region_pct"] == [37, 62, 63, 82]


def test_demo_upload_real_ocr_comparison_and_phone_preview(tmp_path, monkeypatch):
    try:
        configure_tesseract()
    except RuntimeError as exc:
        pytest.skip(f"English Tesseract is required for the live scan: {exc}")

    monkeypatch.setattr(sqlite_store, "database_path", lambda: tmp_path / "demo.db")
    sqlite_store.initialize_database()
    sqlite_store.create_inspection("demo", str(tmp_path), "Training panel")
    reference, _ = import_reference_document(SAMPLE / "reference.csv", tmp_path)
    incoming = Queue()
    server = mobile_transfer.MobileTransferServer(
        "demo", tmp_path, incoming.put, bind_host="127.0.0.1", advertise_host="127.0.0.1"
    )
    try:
        base = server.start().split("/?")[0]
        headers = {"X-Panel-Token": server.token, "X-File-Name": "terminal-board.png",
                   "Content-Type": "application/octet-stream"}
        original = (SAMPLE / "terminal-board.png").read_bytes()
        request = urllib.request.Request(base + "/upload", data=original, headers=headers)
        with urllib.request.urlopen(request, timeout=10) as response:
            job = json.load(response)["job"]
        path = Path(incoming.get(timeout=5))
        result = run_tesseract_ocr(path, tmp_path / "results")
        server.publish_scan(path, result)
        request = urllib.request.Request(base + "/result", headers={
            "X-Panel-Token": server.token, "X-Panel-Job": job,
        })
        with urllib.request.urlopen(request, timeout=10) as response:
            phone = json.load(response)
        assert phone["state"] == "ready"
        assert all(len(word["region"]) == 4 for word in phone["readings"])
        assert sorted(word["text"] for word in phone["readings"]) == [
            "W101", "W102", "W103", "W104", "W106", "W109"]
        with Image.open(BytesIO(base64.b64decode(phone["preview"]))) as preview:
            assert preview.width == 1024
            preview.verify()

        check = compare_ocr_to_reference(result["json_path"], reference)
        assert check["summary"]["matched_count"] == 5
        assert check["results"][4]["status"] == "NOT_FOUND_IN_OCR_REVIEW"
        assert check["extra_readings"] == ["W109"]
        overlay = create_comparison_overlay(path, result["json_path"], check, tmp_path / "review.png")
        assert overlay.is_file() and path.read_bytes() == original
    finally:
        server.stop()


@pytest.mark.parametrize("board, count, checks", [
    ("aligned", 6, set()), ("swapped", 4, {"W102", "W105"}),
])
def test_live_ocr_distinguishes_the_same_six_identifiers_in_different_locations(tmp_path, board, count, checks):
    try:
        configure_tesseract()
    except RuntimeError as exc:
        pytest.skip(f"English Tesseract is required for the live scan: {exc}")
    result = run_tesseract_ocr(SAMPLE / f"{board}.png", tmp_path)
    check = compare_ocr_to_reference(result["json_path"], SAMPLE / "reference.csv")
    assert check["image_size"] == [1440, 860]
    assert check["summary"]["matched_count"] == count
    assert check["summary"]["review_count"] == len(checks)
    assert not check["extra_readings"]
    assert {row["expected_label"] for row in check["results"] if row.get("position") == "outside"} == checks
