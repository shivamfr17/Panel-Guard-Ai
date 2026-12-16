from __future__ import annotations

import importlib.util
import json
import shutil
import urllib.error
import urllib.request
from dataclasses import asdict, dataclass

from desktop.services.ai_device import select_execution_device
from desktop.services.component_detector import configured_model_path as yolo_model_path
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
    """Check required YOLO packages and the trained local checkpoint without downloading files."""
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
            details.append("Repair the required YOLO runtime with: python -m pip install -r requirements.txt")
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
        details.append("Install the required YOLO runtime with: python -m pip install -r requirements.txt")
        status = "PYTORCH GPU READY; YOLO MISSING" if torch_present and execution.accelerated else "NOT INSTALLED"
        return RuntimeCheck(
            name="YOLO / PyTorch",
            installed=False,
            available=False,
            status=status,
            details=details,
        )

    weights = yolo_model_path()
    if not weights.is_file():
        details.append(f"Trained electrical-panel checkpoint is missing: {weights}")
        details.append("Component detection needs the trained models/panel_components.pt file. Installing Python packages alone cannot create trained model weights.")
        details.append("Train and validate a checkpoint using docs/AI_MODEL_SETUP.md before enabling real component detections.")
        return RuntimeCheck(
            name="YOLO / PyTorch",
            installed=True,
            available=False,
            status="MODEL MISSING",
            details=details,
        )

    details.append(f"Trained component checkpoint: {weights}")
    if execution.accelerated:
        return RuntimeCheck(
            name="YOLO / PyTorch",
            installed=True,
            available=True,
            status="GPU RUNTIME READY",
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


def run_ai_runtime_checks() -> list[RuntimeCheck]:
    return [
        check_tesseract_runtime(),
        check_yolo_runtime(),
        check_groundingdino_runtime(),
        check_ollama_runtime(),
    ]
