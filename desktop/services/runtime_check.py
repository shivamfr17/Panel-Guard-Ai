from __future__ import annotations

import importlib.util
import json
import shutil
import urllib.error
import urllib.request
from dataclasses import asdict, dataclass

from desktop.services.ai_device import select_execution_device
from desktop.services.open_vocabulary_detector import configured_paths as groundingdino_paths
from desktop.services.ocr_service import configure_tesseract


OLLAMA_TAGS_URL = "http://127.0.0.1:11434/api/tags"
EXPECTED_VLM_MODEL = "qwen3-vl:2b"


@dataclass
class RuntimeCheck:
    name: str
    installed: bool
    available: bool
    status: str
    details: list[str]

    def to_dict(self) -> dict:
        return asdict(self)


def check_tesseract_runtime() -> RuntimeCheck:
    """Verify the executable and English language data, not PATH presence alone."""
    try:
        engine = configure_tesseract()
        return RuntimeCheck(
            name="Tesseract OCR",
            installed=True,
            available=True,
            status="READY",
            details=[
                f"Executable: {engine['path']}",
                f"Version: {engine['version']}",
                "Language data: eng",
            ],
        )
    except RuntimeError as exc:
        return RuntimeCheck(
            name="Tesseract OCR",
            installed=False,
            available=False,
            status="NOT READY",
            details=[str(exc)],
        )


def check_yolo_runtime() -> RuntimeCheck:
    """Inspect optional PyTorch/Ultralytics availability without downloading weights."""
    details: list[str] = []
    torch_present = importlib.util.find_spec("torch") is not None
    ultralytics_present = importlib.util.find_spec("ultralytics") is not None
    installed = torch_present and ultralytics_present

    if not torch_present:
        details.append("PyTorch is not installed.")
    else:
        try:
            import torch

            version = getattr(torch, "__version__", "unknown")
            details.append(f"PyTorch version: {version}")
            execution = select_execution_device(
                "auto", torch_module=torch, minimum_free_memory_mb=768
            )
            details.extend(execution.details)
            details.append(f"Selected execution device: {execution.device}.")
        except Exception as exc:
            details.append(f"PyTorch could not initialize: {type(exc).__name__}: {exc}")
            details.append("Check the optional runtime installation; the desktop app remains usable.")
            return RuntimeCheck(
                name="YOLO / PyTorch",
                installed=installed,
                available=False,
                status="INITIALIZATION FAILED",
                details=details,
            )

    if not ultralytics_present:
        details.append("Ultralytics is not installed; YOLO inference is not ready.")
    if not installed:
        details.append("No model files were downloaded automatically.")
        status = "PYTORCH GPU READY; YOLO MISSING" if torch_present and execution.accelerated else "NOT INSTALLED"
        return RuntimeCheck(
            name="YOLO / PyTorch",
            installed=False,
            available=False,
            status=status,
            details=details,
        )

    if execution.accelerated:
        return RuntimeCheck(
            name="YOLO / PyTorch",
            installed=True,
            available=True,
            status="GPU RUNTIME AVAILABLE",
            details=details,
        )
    details.append("YOLO can use CPU mode; inference may be slower.")
    return RuntimeCheck(
        name="YOLO / PyTorch",
        installed=True,
        available=True,
        status="CPU RUNTIME AVAILABLE",
        details=details,
    )



def check_groundingdino_runtime() -> RuntimeCheck:
    """Check Grounding DINO package, local files and device readiness without loading weights."""
    details: list[str] = []
    try:
        package_present = importlib.util.find_spec("groundingdino") is not None
    except (ImportError, ModuleNotFoundError, ValueError):
        package_present = False

    config_path, weights_path = groundingdino_paths()
    config_present = config_path.is_file()
    weights_present = weights_path.is_file()

    if not package_present:
        details.append("Grounding DINO Python package is not installed.")
    else:
        details.append("Grounding DINO Python package is installed.")
    if not config_present:
        details.append(f"Config file is missing: {config_path}")
    if not weights_present:
        details.append(f"Checkpoint is missing: {weights_path}")
    if not (package_present and config_present and weights_present):
        details.append("No package or model files are downloaded automatically.")
        return RuntimeCheck(
            name="Grounding DINO",
            installed=package_present,
            available=False,
            status="SETUP INCOMPLETE",
            details=details,
        )

    try:
        import torch

        execution = select_execution_device(
            "auto", torch_module=torch, minimum_free_memory_mb=1536
        )
        details.extend(execution.details)
        details.append(f"Selected execution device: {execution.device}.")
    except Exception as exc:
        details.append(f"PyTorch runtime could not initialize: {type(exc).__name__}: {exc}")
        return RuntimeCheck(
            name="Grounding DINO",
            installed=True,
            available=False,
            status="INITIALIZATION FAILED",
            details=details,
        )

    if execution.accelerated:
        status = "GPU RUNTIME AVAILABLE"
    else:
        status = "CPU RUNTIME AVAILABLE"
        details.append("CPU fallback is selected; Grounding DINO may run slowly.")
    details.append("This is a readiness check only; it does not verify model accuracy or load the checkpoint.")
    return RuntimeCheck(
        name="Grounding DINO",
        installed=True,
        available=True,
        status=status,
        details=details,
    )


def check_ollama_runtime(timeout_seconds: float = 2.0) -> RuntimeCheck:
    """Check the local Ollama service and whether the selected VLM tag is present."""
    details: list[str] = []
    executable = shutil.which("ollama")
    if executable:
        details.append(f"Ollama executable: {executable}")
    else:
        details.append("Ollama command was not found on PATH.")

    request = urllib.request.Request(
        OLLAMA_TAGS_URL,
        headers={"Accept": "application/json"},
        method="GET",
    )
    try:
        with urllib.request.urlopen(request, timeout=timeout_seconds) as response:
            payload = json.loads(response.read().decode("utf-8"))
    except (urllib.error.URLError, TimeoutError, OSError, ValueError) as exc:
        details.append(f"Local Ollama API is not responding: {type(exc).__name__}.")
        details.append("Start Ollama locally; this check does not download or start a model.")
        return RuntimeCheck(
            name="Ollama / Qwen3-VL 2B",
            installed=bool(executable),
            available=False,
            status="OLLAMA NOT RUNNING",
            details=details,
        )

    models = payload.get("models", []) if isinstance(payload, dict) else []
    tags = [
        str(model.get("name") or model.get("model") or "")
        for model in models if isinstance(model, dict)
    ]
    matching = [tag for tag in tags if tag.lower() == EXPECTED_VLM_MODEL]
    if matching:
        details.append("Qwen3-VL model tags found: " + ", ".join(matching))
    else:
        details.append(f"Selected model not found locally: {EXPECTED_VLM_MODEL}.")
        details.append("No automatic model pull is performed; model downloads require user approval and disk-space review.")

    if matching:
        return RuntimeCheck(
            name="Ollama / Qwen3-VL 2B",
            installed=True,
            available=True,
            status="LOCAL VLM MODEL FOUND",
            details=details,
        )
    return RuntimeCheck(
        name="Ollama / Qwen3-VL 2B",
        installed=True,
        available=False,
        status="MODEL NOT DOWNLOADED",
        details=details,
    )


def check_opencv_runtime() -> RuntimeCheck:
    try:
        import cv2
        import numpy as np

        pixel = np.full((1, 1, 3), 127, dtype=np.uint8)
        if cv2.cvtColor(pixel, cv2.COLOR_BGR2GRAY).item() != 127:
            raise RuntimeError("Grayscale conversion failed.")
        return RuntimeCheck("OpenCV", True, True, "READY", [f"Version: {cv2.__version__}"])
    except Exception as exc:
        return RuntimeCheck("OpenCV", False, False, "NOT READY", [str(exc)])


def run_ai_runtime_checks(on_check=None) -> list[RuntimeCheck]:
    from desktop.services.local_ai import run_model

    checks = []
    for probe in (check_opencv_runtime, check_tesseract_runtime):
        checks.append(probe())
        if on_check:
            on_check(checks[-1])
    for key, name in (("grounding", "Grounding DINO"), ("qwen", "Qwen3-VL 2B")):
        try:
            if run_model(key, {"probe": True}, timeout=240) is not True:
                raise RuntimeError("Model did not complete its startup test.")
            checks.append(RuntimeCheck(name, True, True, "READY", ["Local image inference passed."]))
        except RuntimeError as exc:
            checks.append(RuntimeCheck(name, False, False, "CHECK FAILED", [str(exc)]))
        if on_check:
            on_check(checks[-1])
    return checks
