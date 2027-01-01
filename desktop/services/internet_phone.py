"""One encrypted photo per pairing. All network operations run off the GUI thread."""
import base64
import hashlib
import io
import json
import secrets
import tempfile
import threading
import time
from pathlib import Path
from urllib.request import Request, urlopen

from PIL import Image
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import rsa, padding
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

from desktop.services.mobile_transfer import MobileTransferServer, SCAN_LABELS
from desktop.services.image_store import import_original_image
from desktop.services.sqlite_store import add_inspection_photo

PHONE_URL = "https://shivamfr17.github.io/Panel-Guard-Ai/phone/"
ENDPOINT = "https://tdsraftjzatcqhpknuva.supabase.co/rest/v1/rpc/phone_link"
API_KEY = "sb_publishable_rv2YGGH3N1mUHnQQF7kp1Q_NoOSj6mq"


def relay(**data):
    request = Request(ENDPOINT, json.dumps({"p": data}).encode(),
                      {"Content-Type": "application/json", "apikey": API_KEY})
    with urlopen(request, timeout=15) as response:
        return json.loads(response.read(3_100_000))


def encode(data):
    return base64.b64encode(data).decode("ascii")


class InternetPhone(MobileTransferServer):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.cancelled = threading.Event()
        self.approved = threading.Event()
        self.status = "Connecting…"
        self.check = ""
        self.code = ""
        self.done = False
        self.token = secrets.token_hex(32)

    def start(self):
        self.thread = threading.Thread(target=self._run, daemon=True)
        self.thread.start()

    def stop(self):
        self.cancelled.set()

    def _call(self, action, **fields):
        return relay(action=action, token=self.token, **fields)

    def _receive(self, raw, mode):
        if mode not in self.scan_modes or len(raw) > 2_100_000:
            raise ValueError("Invalid upload")
        with Image.open(io.BytesIO(raw), formats=["JPEG"]) as photo:
            if max(photo.size) > 2560:
                raise ValueError("Image too large")
            photo.load()
            with tempfile.TemporaryDirectory() as folder:
                path = Path(folder) / "phone.jpg"
                photo.convert("RGB").save(path, quality=96)
                saved = import_original_image(path, self.inspection_folder / "originals")
        try:
            if self.cancelled.is_set():
                raise ValueError("Cancelled")
            add_inspection_photo(self.inspection_id, str(saved))
        except Exception:
            saved.unlink(missing_ok=True)
            raise
        job = self._register(saved, mode)
        self.on_photo(saved)
        return job

    def _run(self):
        try:
            self._session()
        except (OSError, TimeoutError):
            self.status = "Connection interrupted. Check internet access and start a new session."
        except Exception:
            self.status = "Transfer failed or expired. Close this window and try a new code."
        finally:
            self.done = True
            self.code = self.check = ""
            if self.cancelled.is_set() or self.status != "Result sent":
                try:
                    self._call("close")
                except Exception:
                    pass

    def _session(self):
        private = rsa.generate_private_key(public_exponent=65537, key_size=2048)
        public = private.public_key().public_bytes(
            serialization.Encoding.DER, serialization.PublicFormat.SubjectPublicKeyInfo)
        modes = {m: SCAN_LABELS[m] for m in self.scan_modes}
        self.code = self._call("open", pub=encode(public), modes=modes)["code"]
        self.status = "Enter this code on the phone within 3 minutes."
        end = time.monotonic() + 590
        job = None
        cipher = None
        while time.monotonic() < end and not self.cancelled.wait(2):
            if job:
                with self._lock:
                    result = self._jobs[job].copy()
                if result["state"] in ("ready", "failed"):
                    nonce = secrets.token_bytes(12)
                    packet = cipher.encrypt(nonce, json.dumps(result).encode(), b"result")
                    if not self._call("finish", data=encode(nonce + packet)).get("ok"):
                        raise ValueError("Expired")
                    self.status = "Result sent"
                    return
                continue
            message = self._call("poll")
            state = message["state"]
            if state == "waiting":
                continue
            if state == "paired":
                if cipher is None:
                    key = private.decrypt(base64.b64decode(message["wrapped"], validate=True),
                        padding.OAEP(mgf=padding.MGF1(hashes.SHA256()), algorithm=hashes.SHA256(), label=None))
                    cipher = AESGCM(key)
                    self.code = ""
                    self.check = hashlib.sha256(key).hexdigest()[:8].upper()
                    self.status = "Approve only if this check matches your phone."
                if self.approved.is_set():
                    if not self._call("approve").get("ok"):
                        raise ValueError("Expired")
                    self.check = ""
                    self.status = "Connected. Choose a photo and scan on your phone."
                continue
            if state == "approved":
                continue
            if state != "uploaded" or not self.approved.is_set() or cipher is None:
                raise ValueError("Invalid state")
            packet = base64.b64decode(message["data"], validate=True)
            mode = message["mode"]
            raw = cipher.decrypt(packet[:12], packet[12:], ("photo:" + mode).encode())
            job = self._receive(raw, mode)
            self._call("received")
            self.status = "Photo received. Scanning on this computer…"
        self.status = "Session expired. Start again for a fresh code."
