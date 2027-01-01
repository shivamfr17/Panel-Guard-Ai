"""Run the private CPU models without a server or network connection."""
from __future__ import annotations

import json
import os
from pathlib import Path
import subprocess
import sys

ROOT = (Path(sys.executable).parent if getattr(sys, "frozen", False)
        else Path(__file__).resolve().parents[2]) / "ai-runtime"


def run_model(model, request, timeout=600):
    if model not in ("grounding", "qwen", "yolo", "defects"):
        raise ValueError("Unknown model")
    interpreter = ROOT / "python.exe"
    if not interpreter.is_file():
        raise RuntimeError("Private AI runtime missing. Repair the Panel Guard installation.")
    env = dict(os.environ, YOLO_OFFLINE="true", YOLO_AUTOINSTALL="false", HF_HUB_OFFLINE="1", TRANSFORMERS_OFFLINE="1",
               HF_HUB_DISABLE_TELEMETRY="1", TOKENIZERS_PARALLELISM="false")
    # Run the checked-out worker with the existing private interpreter and
    # model directory, even when a previous installation staged older scripts.
    worker = ROOT / "ai_worker.py" if getattr(sys, "frozen", False) else Path(__file__).with_name("ai_worker.py").resolve()
    try:
        result = subprocess.run(
            [str(interpreter), str(worker), model],
            input=json.dumps(request).encode(), capture_output=True, cwd=ROOT,
            timeout=timeout, env=env, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
    except subprocess.TimeoutExpired as exc:
        raise RuntimeError(f"{model} timed out. Close other applications and retry.") from exc
    except OSError as exc:
        raise RuntimeError(f"Could not start the local model: {exc}") from exc
    if result.returncode:
        reason = result.stderr.decode("utf-8", "replace").strip().splitlines()
        detail = reason[-1][:400] if reason else f"exit code {result.returncode}"
        raise RuntimeError(f"{model} failed: {detail}")
    try:
        return json.loads(result.stdout)
    except ValueError as exc:
        raise RuntimeError(f"{model} returned invalid output.") from exc
