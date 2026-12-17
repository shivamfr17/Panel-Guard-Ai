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
<meta name="viewport" content="width=device-width,initial-scale=1,viewport-fit=cover">
<meta name="color-scheme" content="dark">
<meta name="theme-color" content="#14212b">
<title>Panel Guard AI · Send photos</title>
<style>
:root{font-family:system-ui,-apple-system,BlinkMacSystemFont,"Segoe UI",sans-serif;color:#edf4f7;background:#14212b}
*{box-sizing:border-box}
body{margin:0;padding:clamp(14px,4vw,28px);min-height:100vh;min-height:100dvh;display:grid;place-items:center}
main{width:min(100%,540px);background:#263541;border:1px solid #405361;border-radius:18px;padding:clamp(18px,5vw,28px);box-shadow:0 18px 55px #0004}
.brand{display:flex;align-items:center;gap:9px;margin-bottom:22px;color:#b9cbd5;font-size:.82rem;font-weight:700;letter-spacing:.06em;text-transform:uppercase}
.brand-mark{display:grid;place-items:center;width:34px;height:34px;border-radius:9px;background:#0f172a;color:white;font-weight:800;letter-spacing:0}
h1{font-size:clamp(1.35rem,5vw,1.65rem);line-height:1.2;margin:0 0 10px}
p{color:#bac8d0;line-height:1.55;margin:0 0 20px}
.picker{display:flex;flex-direction:column;align-items:center;justify-content:center;gap:9px;min-height:156px;width:100%;padding:20px;border:2px dashed #6d8797;border-radius:14px;background:#1c2933;text-align:center;cursor:pointer;-webkit-tap-highlight-color:transparent}
.picker:active{background:#223746;border-color:#8bb7ca}
.picker-icon{display:grid;place-items:center;width:44px;height:44px;border-radius:12px;background:#264c62;color:#d8f0fa;font-size:1.8rem;line-height:1}
.picker strong{color:#fff;font-size:1.05rem}
.picker span:last-child{color:#b6c8d1;font-size:.88rem;line-height:1.4}
#photos{position:absolute;width:1px;height:1px;padding:0;margin:-1px;overflow:hidden;clip:rect(0,0,0,0);white-space:nowrap;border:0}
#photos:focus-visible + .picker{outline:3px solid #8bd5e8;outline-offset:3px}
#file-list{margin:14px 0 0;padding:0;list-style:none}
#file-list li{display:flex;justify-content:space-between;gap:12px;padding:9px 11px;margin-top:7px;border-radius:8px;background:#1c2933;color:#e8f0f3;font-size:.88rem;overflow-wrap:anywhere}
#file-list .size{flex:none;color:#91a8b4}
button{width:100%;min-height:52px;margin-top:18px;border:0;border-radius:11px;background:#16839a;color:white;font-weight:750;font-size:1rem;padding:14px 18px;cursor:pointer;touch-action:manipulation}
button:active:not(:disabled){background:#116b7e}
button:disabled{opacity:.45;cursor:not-allowed}
button.picker{width:100%;min-height:156px;margin:0;padding:20px;border:2px dashed #6d8797;border-radius:14px;background:#1c2933;color:#edf4f7;display:flex;flex-direction:column;align-items:center;justify-content:center;gap:9px;text-align:center;font-weight:400;white-space:normal}
button.picker:active:not(:disabled){background:#223746;border-color:#8bb7ca}
button.picker strong{color:#fff;font-size:1.05rem}
button.picker span:last-child{color:#b6c8d1;font-size:.88rem;line-height:1.4}
#status{margin-top:15px;padding:12px 13px;border-radius:9px;background:#1c2933;white-space:pre-wrap;overflow-wrap:anywhere;font-size:.92rem;line-height:1.45;color:#d6e5e9}
small{display:block;margin-top:18px;color:#91a7b2;line-height:1.5}
@media(max-width:380px){main{padding:17px}.picker{min-height:140px}}
</style>
</head>
<body><main>
<div class="brand"><span class="brand-mark">PG</span> Panel Guard AI · Local photo transfer</div>
<h1>Send photos to Panel Guard AI</h1>
<p>Choose one or more panel photographs from your phone. On most phones, you can select images from your gallery or take a new photo.</p>
<input id="photos" type="file" accept="image/*" multiple aria-describedby="picker-help" hidden>
<button id="choose" class="picker" type="button" aria-controls="photos">
  <span class="picker-icon" aria-hidden="true">＋</span>
  <strong>Choose photos</strong>
  <span id="picker-help">Tap to open your photo gallery or camera.</span>
</button>
<ul id="file-list" aria-live="polite"><li>No photos selected yet.</li></ul>
<button id="send" type="button" disabled>Send photos to computer</button>
<div id="status" role="status" aria-live="polite">Choose photos to begin.</div>
<small>Keep this page open until the transfer finishes. Maximum 40 MB per photo. Only send images to a trusted private Wi-Fi network.</small>
</main>
<script>
const token = new URLSearchParams(location.search).get("token") || "";
const picker = document.getElementById("photos");
const button = document.getElementById("send");
const statusBox = document.getElementById("status");
const fileList = document.getElementById("file-list");
const pickerHelp = document.getElementById("picker-help");
const chooseButton = document.getElementById("choose");
const maxBytes = 40 * 1024 * 1024;

// Open the native picker directly from a trusted tap for reliable mobile behaviour.
chooseButton.addEventListener("click", () => picker.click());

function formatSize(bytes) {
  if (bytes < 1024 * 1024) return Math.max(1, Math.round(bytes / 1024)) + " KB";
  return (bytes / (1024 * 1024)).toFixed(1) + " MB";
}

picker.addEventListener("change", () => {
  const files = Array.from(picker.files || []);
  fileList.replaceChildren();
  if (!files.length) {
    fileList.innerHTML = "<li>No photos selected yet.</li>";
    pickerHelp.textContent = "Tap here to open your photo gallery or camera.";
    button.disabled = true;
    button.textContent = "Send photos to computer";
    statusBox.textContent = "Choose photos to begin.";
    return;
  }
  pickerHelp.textContent = files.length + " photo(s) selected. Tap to change selection.";
  button.disabled = false;
  button.textContent = "Send " + files.length + " photo(s) to computer";
  for (const file of files) {
    const item = document.createElement("li");
    const name = document.createElement("span");
    name.textContent = file.name;
    const size = document.createElement("span");
    size.className = "size";
    size.textContent = formatSize(file.size);
    item.append(name, size);
    fileList.append(item);
  }
  statusBox.textContent = "Ready to send " + files.length + " photo(s).";
});

button.addEventListener("click", async () => {
  const files = Array.from(picker.files || []);
  if (!files.length) { statusBox.textContent = "Tap Choose photos first."; return; }
  const oversized = files.filter(file => file.size > maxBytes);
  if (oversized.length) {
    statusBox.textContent = "These files are larger than 40 MB:\\n" + oversized.map(file => file.name).join("\\n");
    return;
  }
  button.disabled = true;
  chooseButton.disabled = true;
  let sent = 0, failed = [];
  for (const file of files) {
    statusBox.textContent = "Sending " + (sent + failed.length + 1) + " of " + files.length + ": " + file.name;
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
      failed.push(file.name + ": " + (error && error.message ? error.message : "Network error"));
    }
  }
  statusBox.textContent = sent + " photo(s) sent." +
    (failed.length ? "\\nNot sent:\\n" + failed.join("\\n") : "");
  button.disabled = false;
  chooseButton.disabled = false;
  button.textContent = sent ? "Send again" : "Retry sending photos";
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
