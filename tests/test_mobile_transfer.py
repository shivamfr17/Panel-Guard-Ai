from __future__ import annotations

import io
import json
import urllib.error
import urllib.request
from pathlib import Path

from PIL import Image

from desktop.services import mobile_transfer


def _jpeg_bytes() -> bytes:
    image = Image.new("RGB", (32, 24), (30, 120, 80))
    buffer = io.BytesIO()
    image.save(buffer, format="JPEG")
    return buffer.getvalue()


def test_mobile_receiver_requires_token_and_imports_photo(tmp_path, monkeypatch):
    inspection_folder = tmp_path / "inspection-test"
    inspection_folder.mkdir()
    saved_records = []
    received = []

    monkeypatch.setattr(
        mobile_transfer,
        "add_inspection_photo",
        lambda inspection_id, path: saved_records.append((inspection_id, path)),
    )
    receiver = mobile_transfer.MobileTransferServer(
        "inspection-test",
        inspection_folder,
        on_photo=received.append,
        bind_host="127.0.0.1",
        advertise_host="127.0.0.1",
    )
    try:
        url = receiver.start()
        base = url.split("/?token=", 1)[0]
        token = receiver.token

        try:
            urllib.request.urlopen(base + "/")
            assert False, "A missing token must not open the upload page."
        except urllib.error.HTTPError as exc:
            assert exc.code == 403

        with urllib.request.urlopen(url) as response:
            assert response.status == 200
            page = response.read()
            assert b"Send photos to Panel Guard AI" in page
            assert b'id="photos" type="file"' in page
            assert b'id="pick-photos" class="picker" type="button" aria-controls="photos"' in page
            assert b'pickButton.addEventListener("click"' in page
            assert b'if (!pickButton.disabled) picker.click();' in page
            assert b"Choose photos" in page
            assert b'id="send" type="button" disabled' in page
            assert b'accept="image/*" multiple' in page
            assert b"picker.addEventListener(\"change\"" in page
            assert b"pickButton.disabled = true;" in page
            assert b"picker.disabled = true;" in page
            assert b"pickButton.disabled = false;" in page
            assert b"picker.disabled = false;" in page
            assert b"} finally {" in page
            assert b'"These files are larger than 40 MB:\\n"' in page
            assert b'"\\nNot sent:\\n"' in page
            assert b'sent ? "Send again" : "Retry sending photos"' in page

        request = urllib.request.Request(
            base + "/upload",
            data=_jpeg_bytes(),
            headers={
                "X-Panel-Token": token,
                "X-File-Name": "cabinet-front.jpg",
                "Content-Type": "application/octet-stream",
            },
            method="POST",
        )
        with urllib.request.urlopen(request) as response:
            result = json.loads(response.read().decode("utf-8"))
            assert response.status == 200
            assert result["ok"] is True

        assert len(saved_records) == 1
        assert saved_records[0][0] == "inspection-test"
        saved_path = saved_records[0][1]
        assert Path(saved_path).suffix == ".jpg"
        assert "cabinet-front" in Path(saved_path).name
        assert len(received) == 1
        assert str(received[0]) == saved_path
        assert Path(saved_path).is_file()
    finally:
        receiver.stop()
    assert receiver.httpd is None


def test_mobile_receiver_rejects_invalid_token_and_unsupported_file(tmp_path, monkeypatch):
    inspection_folder = tmp_path / "inspection-test"
    inspection_folder.mkdir()
    monkeypatch.setattr(mobile_transfer, "add_inspection_photo", lambda *_: None)
    receiver = mobile_transfer.MobileTransferServer(
        "inspection-test",
        inspection_folder,
        bind_host="127.0.0.1",
        advertise_host="127.0.0.1",
    )
    try:
        url = receiver.start()
        base = url.split("/?token=", 1)[0]
        request = urllib.request.Request(
            base + "/upload",
            data=_jpeg_bytes(),
            headers={
                "X-Panel-Token": "wrong-token",
                "X-File-Name": "cabinet.jpg",
            },
            method="POST",
        )
        try:
            urllib.request.urlopen(request)
            assert False, "An invalid token must not upload a file."
        except urllib.error.HTTPError as exc:
            assert exc.code == 403

        request = urllib.request.Request(
            base + "/upload",
            data=b"not-an-image",
            headers={
                "X-Panel-Token": receiver.token,
                "X-File-Name": "document.txt",
            },
            method="POST",
        )
        try:
            urllib.request.urlopen(request)
            assert False, "Unsupported extensions must be rejected."
        except urllib.error.HTTPError as exc:
            assert exc.code == 400
    finally:
        receiver.stop()
