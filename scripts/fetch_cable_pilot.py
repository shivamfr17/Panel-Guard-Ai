"""Acquire the exact 140-image noncommercial research subset and YOLO base."""
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
from pathlib import Path
from urllib.request import urlopen, Request
import time

ROOT = Path(__file__).resolve().parents[1]
MIRRORS = (
    "https://huggingface.co/datasets/MSherbinii/mvtec-ad-cable/resolve/040d3642c73f597083a5ee0a9ff78f8c7dc90dac/",
    "https://huggingface.co/datasets/foersben/mvtec-ad/resolve/main/",
)
MODEL = "https://huggingface.co/Ultralytics/YOLO11/resolve/main/yolo11n.pt"
MODEL_HASH = "0ebbc80d4a7680d14987a577cd21342b65ecfd94632bd9a8da63ae6417644ee1"


def fetch(path, expected, urls, *, max_bytes=8 * 1024 * 1024):
    if path.is_file():
        if sha256(path.read_bytes()).hexdigest() != expected:
            raise ValueError(f"Unexpected existing file: {path}")
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    for attempt in range(5):
        try:
            request = Request(urls[attempt % len(urls)], headers={"User-Agent": "PanelGuardResearch/1"})
            with urlopen(request, timeout=45) as response:
                data = response.read(max_bytes + 1)
            if len(data) > max_bytes:
                raise ValueError("Download exceeds the configured size limit")
            if sha256(data).hexdigest() != expected:
                raise ValueError("Checksum mismatch")
            path.write_bytes(data)
            return
        except (OSError, ValueError) as error:
            if attempt == 4:
                raise RuntimeError(f"Download failed for {path}") from error
            time.sleep(2 ** attempt)


def download(line):
    digest, name = line.split()
    if not name.startswith("cable/") or ".." in name or not name.endswith(".png"):
        raise ValueError(name)
    fetch(ROOT / ".datasets/pilot" / name, digest, [base + name for base in MIRRORS])


if __name__ == "__main__":
    fetch(ROOT / "yolo11n.pt", MODEL_HASH, [MODEL])
    lines = (ROOT / "examples/cable_pilot.sha256").read_text().splitlines()
    with ThreadPoolExecutor(max_workers=4) as pool:
        list(pool.map(download, lines))
    print(f"Verified {len(lines)} data files and YOLO11n base.")
