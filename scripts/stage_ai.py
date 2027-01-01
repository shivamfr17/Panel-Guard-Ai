"""Prepare the app-private Windows runtime on a connected build machine."""
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import urllib.request
import zipfile

MODELS = {"grounding": "IDEA-Research/grounding-dino-tiny", "qwen": "Qwen/Qwen3-VL-2B-Instruct"}
REVISIONS = {"grounding": "a2bb814dd30d776dcf7e30523b00659f4f141c71",
             "qwen": "89644892e4d85e24eaac8bacfd4f463576704203"}
DEPENDENCIES = ["torch==2.8.0", "torchvision==0.23.0", "transformers==4.57.3",
                "huggingface-hub==0.36.0", "numpy==2.2.6", "pillow==11.3.0",
                "ultralytics==8.3.228", "opencv-python==4.12.0.88"]
PYTHON_URL = "https://www.python.org/ftp/python/3.11.9/python-3.11.9-embed-amd64.zip"
DOWNLOAD = """
from huggingface_hub import snapshot_download
import sys
snapshot_download(sys.argv[1], local_dir=sys.argv[2], revision=sys.argv[3], allow_patterns=[
    '*.json', '*.jinja', '*.safetensors', '*.txt', '*.model', 'LICENSE*', 'README.md'
], max_workers=2)
"""


def stage(target):
    target.mkdir(parents=True, exist_ok=True)
    python = target / "python.exe"
    stamp = target / "dependencies.json"
    if not python.exists() or not stamp.exists() or stamp.read_text() != json.dumps(DEPENDENCIES):
        with tempfile.TemporaryDirectory() as tmp:
            archive = Path(tmp) / "python.zip"
            urllib.request.urlretrieve(PYTHON_URL, archive)
            with zipfile.ZipFile(archive) as bundle:
                bundle.extractall(target)
        (target / "python311._pth").write_text("python311.zip\n.\npackages\nimport site\n")
        subprocess.run([
            sys.executable, "-m", "pip", "install", "--target", str(target / "packages"),
            "--upgrade", "--only-binary=:all:", "--python-version", "3.11",
            "--no-cache-dir", "--no-compile", *DEPENDENCIES,
        ], check=True)
        stamp.write_text(json.dumps(DEPENDENCIES))
    shutil.copyfile(Path(__file__).resolve().parents[1] / "desktop/services/ai_worker.py",
                    target / "ai_worker.py")
    services = target / "desktop" / "services"
    services.mkdir(parents=True, exist_ok=True)
    for module in ("component_detector.py", "ai_device.py", "component_catalog.py",
                   "cable_defect_detector.py", "open_vocabulary_detector.py", "image_store.py"):
        shutil.copyfile(Path(__file__).resolve().parents[1] / "desktop/services" / module,
                        services / module)
    # Verify the embedded Python can resolve both the adapter and Ultralytics.
    subprocess.run([
        str(python), "-c",
        "from desktop.services.component_detector import detect_components; "
        "from desktop.services.cable_defect_detector import detect_cable_defects; "
        "from desktop.services.image_store import load_oriented_rgb; "
        "from ultralytics import YOLO",
    ], check=True)
    for name, repo in MODELS.items():
        folder = target / name
        done = folder / ".complete"
        if not done.exists() or done.read_text() != REVISIONS[name] or not any(folder.glob("*.safetensors")):
            subprocess.run([str(python), "-c", DOWNLOAD, repo, str(folder), REVISIONS[name]], check=True)
            if not any(folder.glob("*.safetensors")):
                raise RuntimeError(f"Missing weights for {repo}")
            done.write_text(REVISIONS[name])


if __name__ == "__main__":
    stage(Path(sys.argv[1]).resolve())
