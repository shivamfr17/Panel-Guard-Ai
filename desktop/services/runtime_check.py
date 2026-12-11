from __future__ import annotations

import importlib.util
import json
import shutil
import urllib.error
import urllib.request
from dataclasses import asdict, dataclass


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


def check_yolo_runtime() -> RuntimeCheck:
    """Inspect optional PyTorch/Ultralytics availability without downloading weights."""
    details: list[str] = []
    torch_present = importlib.util.find_spec("torch") is not None
    ultralytics_present = importlib.util.find_spec("ultralytics") is not None
    installed = torch_present and ultralytics_present

    if not torch_present:
        details.append("PyTorch is not installed.")
    if not ultralytics_present:
        details.append("Ultralytics is not installed.")
    if not installed:
        details.append("YOLO inference is not ready; no model files were downloaded.")
        return RuntimeCheck(
            name="YOLO / PyTorch",
            installed=False,
            available=False,
            status="NOT INSTALLED",
            details=details,
        )

    try:
        import torch

        version = getattr(torch, "__version__", "unknown")
        details.append(f"PyTorch version: {version}")
        cuda_available = bool(torch.cuda.is_available())
        if cuda_available:
            try:
                device_name = torch.cuda.get_device_name(0)
            except Exception:
                device_name = "CUDA device detected"
            details.append(f"CUDA available: yes ({device_name})")
            details.append("Suggested execution device: CUDA (subject to model/runtime compatibility).")
            return RuntimeCheck(
                name="YOLO / PyTorch",
                installed=True,
                available=True,
                status="GPU RUNTIME AVAILABLE",
                details=details,
            )
        details.append("CUDA available: no.")
        details.append("Suggested execution device: CPU. Inference may be slower.")
        return RuntimeCheck(
            name="YOLO / PyTorch",
            installed=True,
            available=True,
            status="CPU RUNTIME AVAILABLE",
            details=details,
        )
    except Exception as exc:
        details.append(f"PyTorch could not initialize: {type(exc).__name__}: {exc}")
        details.append("Use CPU fallback only after checking the installation.")
        return RuntimeCheck(
            name="YOLO / PyTorch",
            installed=True,
            available=False,
            status="INITIALIZATION FAILED",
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
    matching = [tag for tag in tags if tag.split(":")[0].lower() == "qwen3-vl"]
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
    return [check_yolo_runtime(), check_ollama_runtime()]
