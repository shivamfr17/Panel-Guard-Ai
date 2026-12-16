from __future__ import annotations

import hmac
import json
import re
import secrets
import socket
import tempfile
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import unquote, urlsplit

from desktop.services.image_store import ALLOWED_SUFFIXES, MAX_IMAGE_BYTES, import_original_image
from desktop.services.sqlite_store import add_inspection_photo


_UPLOAD_PAGE = """<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<meta name="color-scheme" content="dark">
<title>Panel Guard AI · Send photos</title>
<style>
:root{font-family:system-ui,-apple-system,Segoe UI,sans-serif;color:#edf4f7;background:#17232d}
*{box-sizing:border-box}body{margin:0;padding:24px;min-height:100vh;display:grid;place-items:center}
main{width:min(100%,520px);background:#263541;border:1px solid #405361;border-radius:18px;padding:24px}
h1{font-size:1.45rem;margin:0 0 8px}p{color:#bac8d0;line-height:1.5}
input{width:100%;margin:18px 0;padding:14px;background:#1c2933;border:1px solid #526571;border-radius:10px;color:#fff}
button{width:100%;border:0;border-radius:10px;background:#167989;color:white;font-weight:700;font-size:1rem;padding:15px}
button:disabled{opacity:.55}#status{margin-top:16px;white-space:pre-wrap;font-size:.95rem;color:#d6e5e9}
small{display:block;margin-top:20px;color:#8fa4ae}
</style>
</head>
<body><main>
<h1>Send photos to Panel Guard AI</h1>
<p>Choose panel photos from your phone. They will be transferred directly to the desktop on this Wi-Fi network.</p>
<input id="photos" type="file" accept="image/jpeg,image/png,image/webp,image/bmp" multiple>
<button id="send">Send selected photos</button>
<div id="status" role="status">Waiting for photos.</div>
<small>Keep this page open until the transfer finishes. Maximum 40 MB per photo.</small>
</main>
<script>
const token = new URLSearchParams(location.search).get("token") || "";
const picker = document.getElementById("photos");
const button = document.getElementById("send");
const statusBox = document.getElementById("status");
button.addEventListener("click", async () => {
  const files = Array.from(picker.files || []);
  if (!files.length) { statusBox.textContent = "Choose at least one photo first."; return; }
  button.disabled = true;
  let sent = 0, failed = [];
  for (const file of files) {
    statusBox.textContent = "Sending " + (sent + 1) + " of " + files.length + ": " + file.name;
    try {
      const response = await fetch("/upload", {
        method: "POST",
        headers: {
          "X-Panel-Token": token,
          "X-File-Name": encodeURIComponent(file.name),
          "Content-Type": "application/octet-stream"
        },
        body: file
      });
      const result = await response.json();
      if (!response.ok) throw new Error(result.error || "Upload failed");
      sent++;
    } catch (error) {
      failed.push(file.name + ": " + error.message);
    }
  }
  statusBox.textContent = sent + " photo(s) sent." + (failed.length ? "\\nNot sent:\\n" + failed.join("\\n") : "");
  button.disabled = false;
});
</script></body></html>
"""


def _discover_lan_ip() -> str | None:
    """Find the outbound LAN interface address without sending application data."""
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as probe:
            probe.settimeout(1.0)
            probe.connect(("192.0.2.1", 80))
            address = probe.getsockname()[0]
            if address and not address.startswith("127."):
                return address
    except OSError:
        pass
    try:
        for address in socket.gethostbyname_ex(socket.gethostname())[2]:
            if address and not address.startswith("127."):
                return address
    except OSError:
        pass
    return None


def _safe_filename(value: str) -> str:
    name = unquote(value).replace("\\", "/").split("/")[-1].strip()
    name = re.sub(r"[^A-Za-z0-9._ -]", "_", name).strip(" .")
    if not name or name in {".", ".."}:
        raise ValueError("The uploaded file has an invalid filename.")
    suffix = Path(name).suffix.lower()
    if suffix not in ALLOWED_SUFFIXES:
        raise ValueError("Unsupported image format. Send JPG, PNG, WEBP or BMP.")
    suffix = Path(name).suffix
    stem = Path(name).stem[:120]
    return f"{stem}{suffix}"


class MobileTransferServer:
    """Short-lived, token-protected HTTP receiver for phones on the same LAN."""

    def __init__(
        self,
        inspection_id: str,
        inspection_folder: Path,
        on_photo=None,
        *,
        bind_host: str = "0.0.0.0",
        advertise_host: str | None = None,
    ) -> None:
        self.inspection_id = inspection_id
        self.inspection_folder = Path(inspection_folder).resolve()
        self.on_photo = on_photo
        self.bind_host = bind_host
        self.advertise_host = advertise_host
        self.token = secrets.token_urlsafe(32)
        self.httpd: ThreadingHTTPServer | None = None
        self.thread: threading.Thread | None = None
        self.url: str | None = None

    def start(self) -> str:
        if self.httpd is not None:
            if self.url is None:
                raise RuntimeError("The mobile photo receiver is not ready.")
            return self.url

        owner = self

        class UploadHandler(BaseHTTPRequestHandler):
            server_version = "PanelGuardPhotoReceiver/1.0"

            def log_message(self, format, *args):
                return

            def _send_json(self, status: int, payload: dict) -> None:
                body = json.dumps(payload).encode("utf-8")
                self.send_response(status)
                self.send_header("Content-Type", "application/json; charset=utf-8")
                self.send_header("Content-Length", str(len(body)))
                self.send_header("Cache-Control", "no-store")
                self.end_headers()
                self.wfile.write(body)

            def do_GET(self) -> None:
                if urlsplit(self.path).path != "/":
                    self._send_json(404, {"error": "Not found"})
                    return
                query = urlsplit(self.path).query
                from urllib.parse import parse_qs
                supplied = parse_qs(query).get("token", [""])[0]
                if not hmac.compare_digest(supplied, owner.token):
                    self._send_json(403, {"error": "Invalid or expired connection link"})
                    return
                body = _UPLOAD_PAGE.encode("utf-8")
                self.send_response(200)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.send_header("Content-Length", str(len(body)))
                self.send_header("Cache-Control", "no-store")
                self.send_header("X-Content-Type-Options", "nosniff")
                self.end_headers()
                self.wfile.write(body)

            def do_POST(self) -> None:
                if urlsplit(self.path).path != "/upload":
                    self._send_json(404, {"error": "Not found"})
                    return
                supplied = self.headers.get("X-Panel-Token", "")
                if not hmac.compare_digest(supplied, owner.token):
                    self._send_json(403, {"error": "Invalid or expired connection"})
                    return
                try:
                    length = int(self.headers.get("Content-Length", "0"))
                    if length <= 0:
                        raise ValueError("The selected file is empty.")
                    if length > MAX_IMAGE_BYTES:
                        raise ValueError("Each photo must be 40 MB or smaller.")
                    filename = _safe_filename(self.headers.get("X-File-Name", "photo.jpg"))
                    upload_dir = owner.inspection_folder / ".mobile_uploads"
                    upload_dir.mkdir(parents=True, exist_ok=True)
                    temporary_path = None
                    try:
                        with tempfile.NamedTemporaryFile(
                            mode="wb", prefix=f"incoming_{Path(filename).stem[:60]}_", suffix=Path(filename).suffix,
                            dir=upload_dir, delete=False,
                        ) as temporary:
                            temporary_path = Path(temporary.name)
                            remaining = length
                            while remaining:
                                chunk = self.rfile.read(min(64 * 1024, remaining))
                                if not chunk:
                                    raise ValueError("The upload ended before the full image arrived.")
                                temporary.write(chunk)
                                remaining -= len(chunk)
                        saved = import_original_image(
                            temporary_path, owner.inspection_folder / "originals"
                        )
                    finally:
                        if temporary_path is not None:
                            temporary_path.unlink(missing_ok=True)
                    try:
                        add_inspection_photo(owner.inspection_id, str(saved))
                    except Exception:
                        saved.unlink(missing_ok=True)
                        raise
                    if callable(owner.on_photo):
                        owner.on_photo(saved)
                    self._send_json(200, {"ok": True, "filename": saved.name})
                except (OSError, ValueError) as exc:
                    self._send_json(400, {"error": str(exc)})
                except Exception:
                    self._send_json(500, {"error": "The desktop could not save this photo."})

        self.httpd = ThreadingHTTPServer((self.bind_host, 0), UploadHandler)
        self.httpd.daemon_threads = True
        port = self.httpd.server_address[1]
        host = self.advertise_host or _discover_lan_ip()
        if not host:
            self.httpd.server_close()
            self.httpd = None
            raise RuntimeError(
                "Could not find this computer's Wi-Fi address. Connect the PC to Wi-Fi or Ethernet and try again."
            )
        self.url = f"http://{host}:{port}/?token={self.token}"
        self.thread = threading.Thread(
            target=self.httpd.serve_forever,
            name="PanelGuardMobileReceiver",
            daemon=True,
        )
        self.thread.start()
        return self.url

    def stop(self) -> None:
        server, self.httpd = self.httpd, None
        self.url = None
        if server is not None:
            server.shutdown()
            server.server_close()
        thread, self.thread = self.thread, None
        if thread is not None and thread.is_alive():
            thread.join(timeout=2.0)
