from __future__ import annotations

import base64
import io
import hmac
import ipaddress
import json
import re
import secrets
import socket
import tempfile
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import unquote, urlsplit

from PIL import Image

from desktop.services.image_store import ALLOWED_SUFFIXES, MAX_IMAGE_BYTES, import_original_image
from desktop.services.sqlite_store import add_inspection_photo


SCAN_LABELS = {
    "ocr": "Read labels (OCR)",
    "grounding": "Components · Grounding DINO",
    "yolo": "Components · Panel YOLO",
    "defects": "Cable damage · YOLO",
}

_UPLOAD_PAGE = """<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1,viewport-fit=cover">
<meta name="color-scheme" content="dark">
<meta name="theme-color" content="#14212b">
<title>Send photos to Panel Guard AI</title>
<meta name="referrer" content="no-referrer">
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
.picker:active:not(:disabled){background:#223746;border-color:#8bb7ca}
.picker-icon{display:grid;place-items:center;width:44px;height:44px;border-radius:12px;background:#264c62;color:#d8f0fa;font-size:1.8rem;line-height:1}
.picker strong{color:#fff;font-size:1.05rem}
.picker span:last-child{color:#b6c8d1;font-size:.88rem;line-height:1.4}
#photos{position:absolute;width:1px;height:1px;padding:0;margin:-1px;overflow:hidden;clip:rect(0,0,0,0);white-space:nowrap;border:0}
#photos:focus-visible + #pick-photos{outline:3px solid #8bd5e8;outline-offset:3px}
#scan-mode{display:block;width:100%;margin:6px 0 0;min-height:48px;padding:10px;border:1px solid #6d8797;border-radius:9px;background:#14212b;color:#fff;font:inherit}
#scan-help{display:block;margin:8px 0 18px;color:#c3d7e2}
.scan-heading{display:flex;align-items:center;justify-content:space-between}
#refresh-modes{width:auto;margin:0;min-height:44px;padding:8px;background:transparent;color:#8bd5e8}
#file-list{margin:14px 0 0;padding:0;list-style:none}
#file-list li{display:flex;justify-content:space-between;gap:12px;padding:9px 11px;margin-top:7px;border-radius:8px;background:#1c2933;color:#e8f0f3;font-size:.88rem;overflow-wrap:anywhere}
#file-list .size{flex:none;color:#91a8b4}
button{width:100%;min-height:52px;margin-top:18px;border:0;border-radius:11px;background:#16839a;color:white;font-weight:750;font-size:1rem;padding:14px 18px;cursor:pointer;touch-action:manipulation}
button.picker{margin-top:0;font:inherit;font-weight:750;color:#fff;white-space:normal}
button:active:not(:disabled){background:#116b7e}
button:disabled{opacity:.45;cursor:not-allowed}
#status{margin-top:15px;padding:12px 13px;border-radius:9px;background:#1c2933;white-space:pre-wrap;overflow-wrap:anywhere;font-size:.92rem;line-height:1.45;color:#d6e5e9}
small{display:block;margin-top:18px;color:#91a7b2;line-height:1.5}
@media(max-width:380px){main{padding:17px}.picker{min-height:140px}}
.sources{display:grid;grid-template-columns:1fr 1fr;gap:10px}
.sources .picker{padding:12px 6px;min-height:114px;border:1px solid #48647a}
.sources .picker strong{font-size:.95rem}
.sources svg{width:52px;height:52px}
#results article{margin-top:16px;background:#f7fbff;color:#15344a;border-radius:12px;padding:14px;overflow-wrap:anywhere}
#file-list li{align-items:center;gap:8px}
#file-list .thumb{width:44px;height:44px;border-radius:7px;object-fit:cover}
#file-list .name{flex:1}
#file-list .remove{width:36px;min-height:38px;margin:0;padding:4px;background:#324758;font-size:20px}
#results .photo{position:relative;overflow:hidden;margin-top:12px;border-radius:8px}
#results img{width:100%;display:block}
#results .highlight{position:absolute;outline:3px solid #ffcd48;box-shadow:0 0 0 5px #102b39,0 0 0 2000px #102b394d;pointer-events:none}
#results button.reading{background:transparent;color:#15344a;margin:0;border-radius:6px;padding:10px 8px;align-items:center;font-weight:500}
#results button[aria-pressed="true"]{background:#ccfbf1;color:#115e59}
#results .score{font-size:.85rem;border-radius:15px;padding:4px 10px;background:#d3f6e8;color:#086558}
#results .low{background:#fff0d6;color:#8a4904}
#results h2{font-size:1rem;margin:0 0 6px}
#results .reading{display:flex;justify-content:space-between;gap:10px;padding:8px 0;border-top:1px solid #dae5ed}
#results small{color:#436274;margin:10px 0}
main{min-width:0}
body{grid-template-columns:minmax(0,1fr)}
</style>
</head>
<body><main>
<div class="brand"><span class="brand-mark">PG</span> Panel Guard AI</div>
<section id="upload-view">
<h1>Scan a panel photo</h1>
<p>Take a photo or choose one from your gallery. The PC scans it and sends the results here.</p>
<div class="scan-heading"><label for="scan-mode">Scan on PC</label>
<button id="refresh-modes" type="button">Refresh scans</button></div>
<select id="scan-mode" aria-describedby="scan-help"><!--SCAN_OPTIONS--></select>
<small id="scan-help" role="status"></small>
<div class="sources">
<input id="camera" type="file" accept="image/*" capture="environment" hidden>
<button id="take" class="picker" type="button">
<svg aria-hidden="true" viewBox="0 0 64 64"><rect x="5" y="16" width="54" height="39" rx="8" fill="#39b8ed"/><path fill="#39b8ed" d="M16 18L23 9H40L48 18Z"/><circle cx="32" cy="35" r="14" fill="#173e77" stroke="#e0faff" stroke-width="4"/><circle cx="28" cy="31" r="4" fill="#87dcff"/></svg>
<strong>Take photo</strong></button>
<input id="photos" type="file" accept="image/*" multiple aria-describedby="picker-help">
<button id="pick-photos" class="picker" type="button" aria-controls="photos">
<svg aria-hidden="true" viewBox="0 0 64 64"><rect x="14" y="9" width="45" height="39" rx="6" fill="#416bd0" transform="rotate(15 36 28)"/><rect x="3" y="19" width="49" height="39" rx="6" fill="#28b0ea"/><circle cx="39" cy="30" r="4" fill="#dcfaff"/><path fill="#153f76" d="M3 50L21 33L46 58H9Q3 58 3 50"/></svg>
<strong>Choose photos</strong></button>
</div>
<small id="picker-help">JPG, PNG, WEBP or BMP · Up to 40 MB each</small>
<ul id="file-list" aria-live="polite"></ul>
<button id="send" type="button" disabled>Send and scan</button>
<div id="status" role="status" aria-live="polite" hidden></div>
<button id="recent" type="button" hidden>View scans</button>
</section>
<section id="scan-view" hidden>
<h1>Scan results</h1>
<button id="more" type="button">Scan more</button>
<div id="results" aria-live="polite"></div>
</section>
<small>Keep this page open on trusted private Wi-Fi. Stop the phone session on your PC when finished.</small>
</main>
<script>
const token = new URLSearchParams(location.search).get("token") || "";
const picker = document.getElementById("photos");
const pickButton = document.getElementById("pick-photos");
const button = document.getElementById("send");
const statusBox = document.getElementById("status");
const fileList = document.getElementById("file-list");
const pickerHelp = document.getElementById("picker-help");
const camera = document.getElementById("camera");
const take = document.getElementById("take");
const results = document.getElementById("results");
const mode = document.getElementById("scan-mode");
function explainScan() {
  const notes = {
    ocr: "Read printed labels and wire numbers.",
    grounding: "General component suggestions. Review each marked area.",
    yolo: "Uses the PC's trained classes. The bundled pilot covers fuses only.",
    defects: "Review possible cable damage. A photo can miss defects."
  };
  const missing = mode.querySelector('option[value="defects"]:disabled');
  document.getElementById("scan-help").textContent =
    (notes[mode.value] || (mode.querySelector("option:enabled")
      ? "Choose a scan to continue."
      : "No scans ready. Refresh scans after the PC finishes checking tools.")) +
    (missing && mode.value ? " Cable scanning needs a separate model on the PC." : "");
}
const refreshModes = document.getElementById("refresh-modes");
const labels = Array.from(mode.options, option => option.textContent.replace(/ [(]unavailable[)]$/, ""));
let needsChoice = false;
mode.onchange = () => {
  needsChoice = false;
  button.disabled = !selected.length || !mode.value;
  explainScan();
};
function applyModes(available) {
  const previous = mode.value;
  if (previous && !available.includes(previous)) needsChoice = true;
  for (const [i, option] of Array.from(mode.options).entries()) {
    const disabled = !available.includes(option.value);
    if (option.disabled !== disabled) {
      option.disabled = disabled;
      option.textContent = labels[i] + (disabled ? " (unavailable)" : "");
    }
  }
  // Never silently replace an explicitly selected detector with another.
  const first = mode.querySelector("option:enabled");
  mode.value = needsChoice || !first ? "" : previous || first.value;
  button.disabled = !selected.length || !mode.value;
  explainScan();
}
async function checkModes(manual = false) {
  if (refreshModes.disabled || mode.disabled || document.hidden) return;
  refreshModes.disabled = true;
  const controller = new AbortController();
  const timeout = setTimeout(() => controller.abort(), 5000);
  try {
    const response = await fetch("/v1/health", {
      headers: {"X-Panel-Token": token}, signal: controller.signal, cache: "no-store"
    });
    if (!response.ok) throw new Error();
    const data = await response.json();
    if (!Array.isArray(data.scan_modes)) throw new Error();
    if (!mode.disabled) {
      applyModes(data.scan_modes);
      if (manual) document.getElementById("scan-help").textContent =
        "Scans refreshed. " + document.getElementById("scan-help").textContent;
    }
  } catch {
    if (manual) document.getElementById("scan-help").textContent =
      "Cannot reach the PC. Check Wi-Fi and the QR session, then refresh scans.";
  } finally {
    clearTimeout(timeout);
    refreshModes.disabled = false;
  }
}
refreshModes.onclick = () => checkModes(true);
document.addEventListener("visibilitychange", () => checkModes());
// Cover startup checks without permanently polling the local network.
for (const delay of [2000, 5000, 10000, 20000, 40000]) setTimeout(() => checkModes(), delay);
const recent = document.getElementById("recent");
const more = document.getElementById("more");
function showResults(show) {
  document.getElementById("upload-view").hidden = show;
  document.getElementById("scan-view").hidden = !show;
  recent.hidden = !results.childElementCount;
  more.textContent = selected.length ? "Back to photos" : "Scan more";
  window.scrollTo(0, 0);
}
recent.onclick = () => showResults(true);
more.onclick = () => {
  showResults(false);
};
let selected = [];
explainScan();
take.addEventListener("click", () => { camera.value = ""; camera.click(); });
camera.addEventListener("change", () => selectFiles(camera.files));
const maxBytes = 40 * 1024 * 1024;

pickButton.addEventListener("click", () => {
  picker.value = "";
  if (!pickButton.disabled) picker.click();
});

function formatSize(bytes) {
  if (bytes < 1024 * 1024) return Math.max(1, Math.round(bytes / 1024)) + " KB";
  return (bytes / (1024 * 1024)).toFixed(1) + " MB";
}

picker.addEventListener("change", () => selectFiles(picker.files));
function selectFiles(input) {
  selected = Array.from(input || []);
  for (const image of fileList.querySelectorAll("img")) URL.revokeObjectURL(image.src);
  fileList.replaceChildren();
  statusBox.hidden = true;
  pickerHelp.textContent = "JPG, PNG, WEBP or BMP · Up to 40 MB each";
  button.disabled = !selected.length || !mode.value;
  button.textContent = selected.length > 1 ? "Scan " + selected.length + " photos" : "Send and scan";
  for (const [index, file] of selected.entries()) {
    const item = element(fileList, "li", "");
    const thumb = element(item, "img", "");
    thumb.className = "thumb";
    thumb.alt = "";
    thumb.loading = "lazy";
    thumb.src = URL.createObjectURL(file);
    element(item, "span", file.name.length > 24 ? "Photo " + (index + 1) : file.name).className = "name";
    element(item, "span", formatSize(file.size)).className = "size";
    const remove = element(item, "button", "×");
    remove.className = "remove";
    remove.setAttribute("aria-label", "Remove photo " + (index + 1));
    remove.onclick = () => selectFiles(selected.filter((_, i) => i !== index));
  }
}

function element(parent, tag, text) {
  const node = document.createElement(tag);
  node.textContent = text;
  parent.append(node);
  return node;
}

let photoNumber = 0;
async function watchScan(id, number = ++photoNumber) {
  const card = document.createElement("article");
  results.prepend(card);
  const heading = element(card, "h2", "Photo " + number);
  const state = element(card, "div", "Queued on computer…");
  let failures = 0;
  for (;;) {
    try {
      const response = await fetch("/result", {headers:{"X-Panel-Token": token, "X-Panel-Job": id},
                                              cache:"no-store"});
      if (!response.ok) { state.textContent = "Session expired. Check this scan on the PC."; return; }
      const data = await response.json();
      failures = 0;
      if (data.photo) heading.textContent = "Photo " + data.photo;
      if (data.state === "failed") { state.textContent = data.message; return; }
      if (data.state === "ready") {
        const detected = Boolean(data.detector);
        if (detected) {
          heading.textContent += " · " + data.detector;
          state.textContent = data.readings.length
            ? "Review each suggestion against the original photo."
            : "No suggestions. The model may miss components or damage.";
        } else {
          state.textContent = data.readings.length ? "Scan complete" : "No clear labels. Try a closer photo.";
        }
        let marker;
        if (data.preview) {
          const frame = element(card, "div", "");
          frame.className = "photo";
          const image = element(frame, "img", "");
          image.alt = "Marked photograph";
          image.src = "data:image/jpeg;base64," + data.preview;
          marker = element(frame, "span", "");
          marker.className = "highlight";
          marker.hidden = true;
        }
        const interactive = marker && data.readings.some(word => word.region);
        if (data.readings.length) {
          element(card, "small", detected
            ? (interactive ? "Tap a suggestion to locate it. " : "") + "Percentages are model scores."
            : interactive ? "Tap a reading to locate it in the photo · OCR confidence"
                          : "Verify the readings and confidence scores against the photo.");
        }
        for (const word of data.readings) {
          const locate = marker && word.region;
          const row = element(card, locate ? "button" : "div", "");
          row.className = "reading";
          element(row, "strong", word.text);
          const score = word.confidence == null ? "Review" : Math.round(word.confidence) + "%";
          element(row, "span", score).className = detected || word.confidence < 90 ? "score low" : "score";
          if (locate) {
            row.setAttribute("aria-pressed", "false");
            row.onclick = () => {
              const wasActive = row.getAttribute("aria-pressed") === "true";
              const previous = card.querySelector('[aria-pressed="true"]');
              if (previous) previous.setAttribute("aria-pressed", "false");
              marker.hidden = wasActive;
              if (wasActive) return;
              row.setAttribute("aria-pressed", "true");
              const [x, y, w, h] = word.region;
              Object.assign(marker.style, {left:x+"%", top:y+"%", width:w+"%", height:h+"%"});
              if (marker.getBoundingClientRect().top < 0) marker.scrollIntoView({block:"center"});
            };
          }
        }
        return;
      }
      state.textContent = data.state === "scanning" ? "Scanning on computer…" : "Queued on computer…";
    } catch {
      if (++failures >= 5) {
        state.textContent = "Disconnected. Check that the phone session is still open.";
        const retry = element(card, "button", "Reconnect");
        retry.onclick = () => { card.remove(); watchScan(id, number); };
        return;
      }
      state.textContent = "Reconnecting…";
    }
    await new Promise(resolve => setTimeout(resolve, 1100));
  }
}

button.addEventListener("click", async () => {
  const files = selected;
  const scanMode = mode.value;
  if (!scanMode) return;
  statusBox.hidden = false;
  if (!files.length) return;
  const oversized = files.filter(file => file.size > maxBytes);
  if (oversized.length) {
    statusBox.textContent = "These files are larger than 40 MB:\\n" + oversized.map(file => file.name).join("\\n");
    return;
  }
  button.disabled = true;
  mode.disabled = true;
  pickButton.disabled = true;
  picker.disabled = true;
  take.disabled = true;
  recent.disabled = true;
  for (const remove of fileList.querySelectorAll("button")) remove.disabled = true;
  let sent = 0;
  const failed = [], retryFiles = [];
  try {
    for (const file of files) {
      statusBox.textContent = "Sending " + (sent + failed.length + 1) + " of " + files.length + ": " + file.name;
      try {
        const response = await fetch("/upload", {
          method: "POST",
          headers: {
            "X-Panel-Token": token,
            "X-Panel-Scan": scanMode,
            "X-File-Name": encodeURIComponent(file.name),
            "Content-Type": "application/octet-stream"
          },
          body: file
        });
        const result = await response.json();
        if (!response.ok) throw new Error(result.error || "Upload failed");
        sent++;
        if (result.job) watchScan(result.job);
      } catch (error) {
        retryFiles.push(file);
        failed.push(file.name + ": " + (error && error.message ? error.message : "Network error"));
      }
    }
  } finally {
    button.disabled = false;
    mode.disabled = false;
    pickButton.disabled = false;
    picker.disabled = false;
    take.disabled = false;
    recent.disabled = false;
    for (const remove of fileList.querySelectorAll("button")) remove.disabled = false;
  }
  picker.value = camera.value = "";
  selectFiles(retryFiles);
  statusBox.hidden = false;
  statusBox.textContent = sent + (sent === 1 ? " photo sent." : " photos sent.") +
    (failed.length ? "\\nNot sent:\\n" + failed.join("\\n") : "");
  if (failed.length) button.textContent = "Retry unsent photos";
  if (sent) {
    recent.hidden = false;
    if (!failed.length && results.childElementCount) showResults(true);
  }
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
            if _is_private_address(address):
                return address
    except OSError:
        pass
    try:
        for address in socket.gethostbyname_ex(socket.gethostname())[2]:
            if address and not address.startswith("127.") and _is_private_address(address):
                return address
    except OSError:
        pass
    return None


def _is_private_address(address: str) -> bool:
    try:
        ip = ipaddress.IPv4Address(address)
    except (ValueError, TypeError):
        return False
    return any(ip in network for network in (
        ipaddress.IPv4Network("10.0.0.0/8"),
        ipaddress.IPv4Network("172.16.0.0/12"),
        ipaddress.IPv4Network("192.168.0.0/16"),
    ))


def discover_lan_addresses() -> list[str]:
    """Return private IPv4 addresses suitable for a local pairing QR."""
    addresses: list[str] = []
    try:
        for address in socket.gethostbyname_ex(socket.gethostname())[2]:
            if _is_private_address(address) and address not in addresses:
                addresses.append(address)
    except OSError:
        pass
    outbound = _discover_lan_ip()
    if outbound and _is_private_address(outbound):
        if outbound in addresses:
            addresses.remove(outbound)
        addresses.insert(0, outbound)
    return addresses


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
        scan_modes=("ocr",),
        bind_host: str = "0.0.0.0",
        advertise_host: str | None = None,
    ) -> None:
        self.inspection_id = inspection_id
        self.inspection_folder = Path(inspection_folder).resolve()
        self.on_photo = on_photo
        self.scan_modes = tuple(key for key in SCAN_LABELS if key in scan_modes)
        self.bind_host = bind_host
        self.advertise_host = advertise_host
        self.token = secrets.token_urlsafe(32)
        self.httpd: ThreadingHTTPServer | None = None
        self.thread: threading.Thread | None = None
        self.url: str | None = None
        self._lock = threading.Lock()
        self._jobs = {}
        self._paths = {}

    def _register(self, path: Path, mode="ocr") -> str:
        job = secrets.token_urlsafe(20)
        with self._lock:
            self._paths[str(path)] = job
            self._jobs[job] = {"state": "queued"}
            if mode != "ocr":
                self._jobs[job]["mode"] = mode
        return job

    def scan_mode(self, path):
        with self._lock:
            job = self._paths.get(str(path))
            return self._jobs[job].get("mode", "ocr") if job else None

    def update_scan(self, path, state: str, **data):
        """Publish only scans registered by this specific receiver."""
        with self._lock:
            job = self._paths.get(str(path))
            if job is None:
                return
            self._jobs[job] = {**self._jobs[job], "state": state, **data}
            if state in ("ready", "failed"):
                self._paths.pop(str(path))
                finished = [key for key, result in self._jobs.items()
                            if result["state"] in ("ready", "failed")]
                for key in finished[:-32]:
                    del self._jobs[key]

    def publish_scan(self, path, result):
        readings = [{"text": word["text"], "confidence": word["confidence"]}
                    for word in result["words"]]
        boxes = [word.get("box") or {} for word in result["words"]]
        self._publish_preview(path, result["annotated_path"], readings, boxes)

    def publish_detections(self, path, proposals, overlay, detector):
        """Send only the marked preview, review labels and image-relative coordinates."""
        readings, boxes = [], []
        for index, item in enumerate(proposals, 1):
            title = item.display_name
            if getattr(item, "breaker_candidates", None):
                title += " · " + item.predicted_phrase
            readings.append({
                "text": f"#{index} {title}",
                "confidence": None if item.confidence is None else round(item.confidence * 100, 1),
            })
            boxes.append(dict(x=item.x1, y=item.y1, width=item.x2 - item.x1, height=item.y2 - item.y1))
        self._publish_preview(path, overlay, readings, boxes, detector=detector)

    def _publish_preview(self, path, overlay, readings, boxes, **details):
        preview = ""
        try:
            with Image.open(overlay) as image:
                for reading, box in zip(readings, boxes):
                    if not all(isinstance(box.get(k), (int, float)) for k in ("x", "y", "width", "height")):
                        continue
                    x, y = max(0, box["x"]), max(0, box["y"])
                    right = min(image.width, box["x"] + box["width"])
                    bottom = min(image.height, box["y"] + box["height"])
                    if right > x and bottom > y:
                        reading["region"] = [
                            100 * x / image.width, 100 * y / image.height,
                            100 * (right - x) / image.width, 100 * (bottom - y) / image.height,
                        ]
                image.thumbnail((1024, 1024))
                buffer = io.BytesIO()
                image.convert("RGB").save(buffer, "JPEG", quality=80)
                preview = base64.b64encode(buffer.getvalue()).decode("ascii")
        except (OSError, ValueError):
            pass
        self.update_scan(path, "ready", readings=readings, preview=preview, **details)

    def start(self) -> str:
        if self.httpd is not None:
            if self.url is None:
                raise RuntimeError("The mobile photo receiver is not ready.")
            return self.url

        owner = self

        class UploadHandler(BaseHTTPRequestHandler):
            timeout = 45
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
                if urlsplit(self.path).path == "/v1/health":
                    supplied = self.headers.get("X-Panel-Token", "")
                    if not supplied.isascii() or not hmac.compare_digest(supplied, owner.token):
                        self._send_json(403, {"error": "Invalid or expired connection"})
                        return
                    self._send_json(200, {
                        "ok": True,
                        "application": "Panel Guard AI",
                        "inspection_id": owner.inspection_id,
                        "scan_modes": owner.scan_modes,
                    })
                    return
                if urlsplit(self.path).path == "/result":
                    supplied = self.headers.get("X-Panel-Token", "")
                    if not supplied.isascii() or not hmac.compare_digest(supplied, owner.token):
                        self._send_json(403, {"error": "Invalid or expired connection"})
                        return
                    with owner._lock:
                        result = owner._jobs.get(self.headers.get("X-Panel-Job", ""))
                    if result is None:
                        self._send_json(404, {"error": "Unknown scan"})
                    else:
                        self._send_json(200, result)
                    return
                if urlsplit(self.path).path != "/":
                    self._send_json(404, {"error": "Not found"})
                    return
                query = urlsplit(self.path).query
                from urllib.parse import parse_qs
                supplied = parse_qs(query).get("token", [""])[0]
                if not supplied.isascii() or not hmac.compare_digest(supplied, owner.token):
                    self._send_json(403, {"error": "Invalid or expired connection link"})
                    return
                options = "".join(
                    f'<option value="{key}">{label}</option>' if key in owner.scan_modes
                    else f'<option value="{key}" disabled>{label} (unavailable)</option>'
                    for key, label in SCAN_LABELS.items()
                )
                body = _UPLOAD_PAGE.replace("<!--SCAN_OPTIONS-->", options).encode("utf-8")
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
                if not supplied.isascii() or not hmac.compare_digest(supplied, owner.token):
                    self._send_json(403, {"error": "Invalid or expired connection"})
                    return
                try:
                    mode = self.headers.get("X-Panel-Scan", "ocr")
                    if mode not in owner.scan_modes:
                        raise ValueError("This scan is unavailable on the PC. Refresh scans or reconnect.")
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
                        if not hmac.compare_digest(supplied, owner.token):
                            self._send_json(403, {"error": "Phone session ended"})
                            return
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
                    job = owner._register(saved, mode) if callable(owner.on_photo) else None
                    if job:
                        owner.on_photo(saved)
                    self._send_json(200, {"ok": True, "job": job})
                except (OSError, ValueError) as exc:
                    self._send_json(400, {"error": str(exc) if isinstance(exc, ValueError)
                                          else "The computer could not read this photo."})
                except Exception:
                    self._send_json(500, {"error": "The desktop could not save this photo."})

        self.httpd = ThreadingHTTPServer((self.bind_host, 0), UploadHandler)
        self.httpd.daemon_threads = True
        port = self.httpd.server_address[1]
        addresses = discover_lan_addresses() if self.advertise_host is None else []
        host = self.advertise_host or (addresses[0] if addresses else None)
        if not host:
            self.httpd.server_close()
            self.httpd = None
            raise RuntimeError(
                "Could not find this computer's Wi-Fi address. Connect the PC to Wi-Fi or Ethernet and try again."
            )
        self.url = f"http://{host}:{port}/?token={self.token}"
        self.thread = threading.Thread(
            target=self.httpd.serve_forever,
            kwargs={"poll_interval": 0.1},
            name="PanelGuardMobileReceiver",
            daemon=True,
        )
        self.thread.start()
        return self.url

    def pairing_url(self, host: str) -> str:
        """Generate an alternative link for an active session on another LAN adapter."""
        if self.httpd is None or self.url is None:
            raise RuntimeError("Start the mobile receiver first.")
        if not _is_private_address(host) and host != self.advertise_host:
            raise ValueError("Choose a private PC network address.")
        return f"http://{host}:{self.httpd.server_address[1]}/?token={self.token}"

    def stop(self) -> None:
        server, self.httpd = self.httpd, None
        self.url = None
        self.token = secrets.token_urlsafe(32)
        with self._lock:
            self._jobs.clear()
            self._paths.clear()
        if server is not None:
            server.shutdown()
            server.server_close()
        thread, self.thread = self.thread, None
        if thread is not None and thread.is_alive():
            thread.join(timeout=2.0)
