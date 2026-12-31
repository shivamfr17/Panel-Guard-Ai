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


def test_private_lan_address_filter_and_health_endpoint(tmp_path, monkeypatch):
    assert mobile_transfer._is_private_address("192.168.1.25")
    assert mobile_transfer._is_private_address("10.20.30.40")
    assert mobile_transfer._is_private_address("172.31.2.3")
    assert not mobile_transfer._is_private_address("127.0.0.1")
    assert not mobile_transfer._is_private_address("8.8.8.8")
    assert not mobile_transfer._is_private_address("192.168.999.1")
    assert not mobile_transfer._is_private_address("169.254.1.2")

    monkeypatch.setattr(mobile_transfer, "add_inspection_photo", lambda *_: None)
    receiver = mobile_transfer.MobileTransferServer(
        "inspection-test",
        tmp_path,
        bind_host="127.0.0.1",
        advertise_host="127.0.0.1",
    )
    try:
        base = receiver.start().split("/?token=", 1)[0]
        request = urllib.request.Request(
            base + "/v1/health",
            headers={"X-Panel-Token": receiver.token},
        )
        with urllib.request.urlopen(request) as response:
            payload = json.loads(response.read().decode("utf-8"))
            assert response.status == 200
            assert payload["application"] == "Panel Guard AI"
            assert payload["inspection_id"] == "inspection-test"
    finally:
        receiver.stop()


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
            assert b'if (failed.length) button.textContent = "Retry unsent photos"' in page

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


def test_mobile_scan_requires_session_and_matching_job(tmp_path, monkeypatch):
    import base64
    import pytest

    monkeypatch.setattr(mobile_transfer, "add_inspection_photo", lambda *_: None)
    photos = []
    server = mobile_transfer.MobileTransferServer(
        "inspection", tmp_path, photos.append, bind_host="127.0.0.1", advertise_host="127.0.0.1"
    )
    try:
        base = server.start().split("/?")[0]
        token = server.token

        def upload():
            request = urllib.request.Request(base + "/upload", data=_jpeg_bytes(),
                                             headers={"X-Panel-Token": token})
            with urllib.request.urlopen(request, timeout=5) as response:
                return json.load(response)["job"]

        def poll(job, key=token):
            request = urllib.request.Request(base + "/result", headers={
                "X-Panel-Token": key, "X-Panel-Job": job,
            })
            with urllib.request.urlopen(request, timeout=5) as response:
                assert response.headers["Cache-Control"] == "no-store"
                return json.load(response)

        first, second = upload(), upload()
        assert first != second
        assert poll(first) == {"state": "queued"}
        with pytest.raises(urllib.error.HTTPError) as error:
            poll(first, "wrong")
        assert error.value.code == 403
        with pytest.raises(urllib.error.HTTPError) as error:
            poll("unknown")
        assert error.value.code == 404
        server.update_scan(photos[0], "scanning", photo=3)
        assert poll(first)["state"] == "scanning"
        server.publish_scan(photos[0], {
            "words": [{"text": "K1", "confidence": 95, "box": {}},
                      {"text": "W101", "confidence": 92, "box": {"x": 8, "y": 6, "width": 16, "height": 12}}],
            "annotated_path": photos[0], "engine_path": "private",
        })
        result = poll(first)
        assert result["photo"] == 3
        assert result["readings"] == [
            {"text": "K1", "confidence": 95},
            {"text": "W101", "confidence": 92, "region": [25, 25, 50, 50]},
        ]
        assert "private" not in str(result)
        with Image.open(io.BytesIO(base64.b64decode(result["preview"]))) as image:
            assert image.size == (32, 24)
        assert poll(second) == {"state": "queued"}
        server.update_scan(photos[1], "failed", message="Scan failed")
        assert poll(second)["state"] == "failed"
        server.stop()
        base = server.start().split("/?")[0]
        assert server.token != token
        with pytest.raises(urllib.error.HTTPError) as error:
            poll(first, server.token)
        assert error.value.code == 404
    finally:
        server.stop()


def test_alternative_pairing_url_uses_same_session(tmp_path):
    from urllib.parse import urlsplit
    import pytest

    receiver = mobile_transfer.MobileTransferServer(
        "test", tmp_path, bind_host="127.0.0.1", advertise_host="127.0.0.1",
    )
    try:
        original = urlsplit(receiver.start())
        alternate = urlsplit(receiver.pairing_url("192.168.1.25"))
        assert alternate.hostname == "192.168.1.25"
        assert alternate.port == original.port
        assert alternate.query == original.query
        with pytest.raises(ValueError):
            receiver.pairing_url("8.8.8.8")
    finally:
        receiver.stop()


def test_phone_negotiates_scan_modes_and_rejects_unavailable_uploads(tmp_path, monkeypatch):
    import pytest

    photos = []
    monkeypatch.setattr(mobile_transfer, "add_inspection_photo", lambda *_: None)
    server = mobile_transfer.MobileTransferServer(
        "inspection", tmp_path, photos.append, scan_modes=["ocr", "grounding", "bogus"],
        bind_host="127.0.0.1", advertise_host="127.0.0.1",
    )
    try:
        url = server.start()
        base = url.split("/?")[0]
        headers = {"X-Panel-Token": server.token}
        with urllib.request.urlopen(urllib.request.Request(base + "/v1/health", headers=headers), timeout=5) as response:
            assert json.load(response)["scan_modes"] == ["ocr", "grounding"]
        with urllib.request.urlopen(url, timeout=5) as response:
            page = response.read()
            assert b'<option value="grounding">' in page
            assert b'<option value="defects" disabled>' in page
            assert b'"X-Panel-Scan": scanMode' in page
        for mode in ["defects", "unknown", "yolo"]:
            request = urllib.request.Request(base + "/upload", data=_jpeg_bytes(),
                                             headers={**headers, "X-Panel-Scan": mode})
            with pytest.raises(urllib.error.HTTPError) as error:
                urllib.request.urlopen(request, timeout=5)
            assert error.value.code == 400
        assert not photos and not server._jobs
        assert not (tmp_path / "originals").exists()
    finally:
        server.stop()


def test_breaker_conflict_returns_review_label_without_combined_score(tmp_path):
    from desktop.services.component_pipeline import _group_breaker_conflicts
    from desktop.services.open_vocabulary_detector import OpenVocabularyProposal

    server = mobile_transfer.MobileTransferServer("inspection", tmp_path, scan_modes=("yolo",))
    image = tmp_path / "private-name.jpg"
    image.write_bytes(_jpeg_bytes())
    job = server._register(image, "yolo")
    proposals = _group_breaker_conflicts([
        OpenVocabularyProposal("MCB", "mcb", "MCB", 0.84, 2, 3, 18, 15),
        OpenVocabularyProposal("RCBO", "rcbo", "RCBO", 0.79, 2, 3, 18, 15),
    ])
    server.publish_detections(image, proposals, image, "Panel YOLO")
    result = server._jobs[job]
    assert result["state"] == "ready" and result["preview"]
    assert result["readings"] == [{
        "text": "#1 Check breaker type · MCB 84% / RCBO 79%",
        "confidence": None, "region": [6.25, 12.5, 50, 50],
    }]
    assert image.name not in json.dumps(result)
    assert server.scan_mode(image) is None
    server.publish_detections(image, [], image, "Other detector")
    assert server._jobs[job] == result


def test_browser_refreshes_scans_and_preserves_unsent_photos(tmp_path, monkeypatch):
    import base64
    import shutil
    import subprocess

    import pytest

    node = shutil.which("node")
    if not node:
        pytest.skip("Node.js is needed to execute the phone page script")
    saved = []
    monkeypatch.setattr(mobile_transfer, "add_inspection_photo", lambda _, path: saved.append(path))
    receiver = mobile_transfer.MobileTransferServer(
        "inspection", tmp_path, on_photo=lambda path: receiver.update_scan(path, "failed", message="Test"),
        scan_modes=(), bind_host="127.0.0.1", advertise_host="127.0.0.1",
    )
    try:
        url = receiver.start()
        with urllib.request.urlopen(url, timeout=5) as response:
            page = response.read().decode()
        assert 'id="refresh-modes"' in page
        script = page.split("<script>", 1)[1].split("</script>", 1)[0]
        receiver.scan_modes = ("ocr", "yolo")
        # Run the served script against the live receiver, with only the DOM
        # and timers stubbed. Simulate one dropped request before delivery.
        harness = r"""
(function () {
const assert = require("node:assert/strict");
const location = new URL(process.argv[2]);
const nodes = new Map();
const window = {scrollTo() {}};
function makeNode() {
  return {
    children: [],
    addEventListener(event, fn) { this["on" + event] = fn; },
    setAttribute() {},
    append(child) { this.children.push(child); },
    prepend(child) { this.children.unshift(child); },
    get childElementCount() { return this.children.length; },
    replaceChildren() { this.children = []; },
    querySelectorAll() { return []; }
  };
}
const document = {
  createElement: makeNode,
  addEventListener() {},
  getElementById(id) {
    if (!nodes.has(id)) nodes.set(id, makeNode());
    return nodes.get(id);
  }
};
const select = document.getElementById("scan-mode");
select.options = ["ocr", "yolo", "defects"].map(value =>
  ({value, textContent: value + " (unavailable)", disabled: true}));
select.value = "";
select.querySelector = selector => selector === "option:enabled"
  ? select.options.find(o => !o.disabled) : select.options[2];
const timers = [];
const setTimeout = (fn, delay) => timers.push({fn, delay});
const clearTimeout = () => {};
const attempts = [];
const fetch = (path, init) => {
  if (path === "/upload") {
    attempts.push(init.body.name);
    if (attempts.length === 2) throw new Error("Connection lost");
  }
  return globalThis.fetch(new URL(path, location), init);
};
"""
        checks = r"""
(async () => {
  const photo = {name:"cabinet.jpg"};
  selected = [photo];
  await timers[0].fn();
  assert.equal(mode.value, "ocr");
  assert.equal(button.disabled, false);
  assert.equal(mode.options[1].textContent, "yolo");
  mode.value = "yolo";
  mode.onchange();
  await refreshModes.onclick();
  assert.equal(mode.value, "yolo");
  applyModes(["ocr"]);
  assert.equal(button.disabled, true);
  assert.equal(mode.value, "");
  await refreshModes.onclick();
  assert.equal(button.disabled, true);
  mode.value = "ocr";
  mode.onchange();
  assert.equal(button.disabled, false);
  assert.equal(selected[0], photo);
  const makePhoto = name => Object.assign(new Blob([Buffer.from(process.argv[3], "base64")]), {name});
  const second = makePhoto("second.jpg");
  selectFiles([makePhoto("first.jpg"), second]);
  await button.onclick();
  assert.deepEqual(selected, [second]);
  assert.equal(recent.hidden, false);
  recent.onclick();
  assert.equal(more.textContent, "Back to photos");
  more.onclick();
  assert.deepEqual(selected, [second]);
  assert.equal(button.textContent, "Retry unsent photos");
  assert.match(statusBox.textContent, /Connection lost/);
  await button.onclick();
  assert.deepEqual(attempts, ["first.jpg", "second.jpg", "second.jpg"]);
  assert.equal(document.getElementById("scan-view").hidden, false);
  assert.equal(more.textContent, "Scan more");
  more.onclick();
  assert.equal(selected.length, 0);
  assert.equal(button.disabled, true);
  selectFiles([makePhoto("new.jpg")]);
  recent.onclick();
  assert.equal(more.textContent, "Back to photos");
  more.onclick();
  assert.equal(selected[0].name, "new.jpg");
})().catch(error => {console.error(error); process.exitCode = 1});
})();
"""
        subprocess.run([node, "-", url, base64.b64encode(_jpeg_bytes()).decode()], input=harness + script + checks,
                       encoding="utf-8", check=True, timeout=15)
        assert len(saved) == 2
    finally:
        receiver.stop()
