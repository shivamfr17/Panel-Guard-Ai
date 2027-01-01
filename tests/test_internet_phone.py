import base64
import io
import json

import pytest
from PIL import Image
from cryptography.hazmat.primitives import serialization, hashes
from cryptography.hazmat.primitives.asymmetric import padding
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

from desktop.services import internet_phone as net


def test_approved_encrypted_round_trip(tmp_path, monkeypatch):
    key = AESGCM.generate_key(bit_length=256)
    cipher = AESGCM(key)
    calls = []
    photos = []
    receiver = net.InternetPhone("inspection", tmp_path)
    monkeypatch.setattr(net, "add_inspection_photo", lambda i, path: photos.append((i, path)))
    monkeypatch.setattr(receiver.cancelled, "wait", lambda _: False)

    def scan(path):
        assert receiver.scan_mode(path) == "ocr"
        receiver.publish_scan(path, {"words": [{"text": "W101", "confidence": 92}], "annotated_path": path})

    receiver.on_photo = scan

    def call(action, **fields):
        calls.append(action)
        assert len(calls) < 10
        if action == "open":
            call.pub = serialization.load_der_public_key(base64.b64decode(fields["pub"]))
            return {"code": "004123"}
        if action == "poll" and "approve" not in calls:
            if receiver.check:
                assert not photos
                receiver.approved.set()
            wrapped = call.pub.encrypt(key, padding.OAEP(
                mgf=padding.MGF1(hashes.SHA256()), algorithm=hashes.SHA256(), label=None))
            return {"state": "paired", "wrapped": net.encode(wrapped)}
        if action == "poll":
            buf = io.BytesIO()
            Image.new("RGB", (32, 32)).save(buf, "JPEG")
            nonce = net.secrets.token_bytes(12)
            packet = nonce + cipher.encrypt(nonce, buf.getvalue(), b"photo:ocr")
            return {"state": "uploaded", "mode": "ocr", "data": net.encode(packet)}
        if action == "finish":
            packet = base64.b64decode(fields["data"])
            result = json.loads(cipher.decrypt(packet[:12], packet[12:], b"result"))
            assert result["readings"][0]["text"] == "W101"
            assert result["preview"]
        return {"ok": True}

    monkeypatch.setattr(receiver, "_call", call)
    receiver._session()
    assert calls == ["open", "poll", "poll", "approve", "poll", "received", "finish"]
    assert len(photos) == 1 and photos[0][0] == "inspection"


def test_reject_invalid_or_disabled_upload(tmp_path):
    receiver = net.InternetPhone("inspection", tmp_path)
    with pytest.raises(ValueError):
        receiver._receive(b"x", "defects")
    with pytest.raises(OSError):
        receiver._receive(b"invalid", "ocr")
    assert not list(tmp_path.iterdir())


def test_cancel_closes_session(tmp_path, monkeypatch):
    receiver = net.InternetPhone("inspection", tmp_path)
    calls = []
    def reply(action, **fields):
        calls.append(action)
        return {"code": "012345"}
    monkeypatch.setattr(receiver, "_call", reply)
    receiver.stop()
    receiver._run()
    assert calls == ["open", "close"]
    assert receiver.done and not receiver.code
