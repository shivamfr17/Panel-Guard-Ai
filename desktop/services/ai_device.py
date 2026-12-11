from __future__ import annotations

import importlib
from dataclasses import asdict, dataclass
from typing import Any


@dataclass
class ExecutionDevice:
    """Resolved execution target for an optional local AI workload."""

    requested_backend: str
    backend: str
    device: str
    accelerated: bool
    available: bool
    reason: str
    details: list[str]

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def select_execution_device(
    preferred: str = "auto",
    torch_module: Any | None = None,
) -> ExecutionDevice:
    """Select CUDA only after a real device initialization probe; otherwise use CPU.

    This function never installs packages, downloads drivers, or downloads models.
    CPU is always the safe selection fallback. Only the PyTorch CUDA backend is
    currently integrated; other GPU backends are deliberately not assumed.
    """
    requested = str(preferred).strip().lower()
    if requested not in {"auto", "cpu", "cuda"}:
        raise ValueError("preferred must be one of: 'auto', 'cpu', or 'cuda'.")

    if requested == "cpu":
        return ExecutionDevice(
            requested_backend=requested,
            backend="cpu",
            device="cpu",
            accelerated=False,
            available=True,
            reason="CPU execution was explicitly selected.",
            details=["CPU is the baseline execution mode."],
        )

    details: list[str] = []
    try:
        torch = torch_module if torch_module is not None else importlib.import_module("torch")
    except Exception as exc:
        details.append(f"PyTorch could not be imported: {type(exc).__name__}.")
        return _cpu_fallback(requested, details)

    cuda = getattr(torch, "cuda", None)
    is_available = getattr(cuda, "is_available", None)
    if not callable(is_available):
        details.append("This PyTorch installation does not expose a usable CUDA probe.")
        return _cpu_fallback(requested, details)

    try:
        if not bool(is_available()):
            details.append("PyTorch reports that CUDA is not available.")
            return _cpu_fallback(requested, details)

        current_device = getattr(cuda, "current_device", None)
        index = int(current_device()) if callable(current_device) else 0
        device = f"cuda:{index}"

        # A positive is_available() result alone is not enough. Allocate a tiny
        # tensor so driver/context initialization errors are caught before use.
        empty = getattr(torch, "empty", None)
        if not callable(empty):
            raise RuntimeError("PyTorch tensor allocation probe is unavailable.")
        probe = empty((1,), device=device)
        del probe

        get_device_name = getattr(cuda, "get_device_name", None)
        device_name = str(get_device_name(index)) if callable(get_device_name) else device
        details.append(f"CUDA initialized successfully: {device_name}.")
        return ExecutionDevice(
            requested_backend=requested,
            backend="cuda",
            device=device,
            accelerated=True,
            available=True,
            reason="CUDA passed the runtime initialization probe.",
            details=details,
        )
    except Exception as exc:
        details.append(
            f"CUDA was detected but could not initialize: {type(exc).__name__}: {exc}"
        )
        return _cpu_fallback(requested, details)


def _cpu_fallback(requested: str, details: list[str]) -> ExecutionDevice:
    details.append("Using CPU fallback; optional GPU acceleration is not active.")
    return ExecutionDevice(
        requested_backend=requested,
        backend="cpu",
        device="cpu",
        accelerated=False,
        available=True,
        reason="CPU fallback selected because CUDA is unavailable or failed initialization.",
        details=details,
    )
