from __future__ import annotations

import importlib
from dataclasses import asdict, dataclass
from typing import Any, Callable, TypeVar


T = TypeVar("T")


@dataclass
class ExecutionDevice:
    """Resolved execution target and diagnostic details for an optional AI workload."""

    requested_backend: str
    backend: str
    device: str
    accelerated: bool
    available: bool
    reason: str
    details: list[str]
    gpu_name: str | None = None
    free_memory_mb: int | None = None
    total_memory_mb: int | None = None
    compute_capability: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def select_execution_device(
    preferred: str = "auto",
    torch_module: Any | None = None,
    minimum_free_memory_mb: int = 256,
) -> ExecutionDevice:
    """Select CUDA only after runtime initialization and optional VRAM checks.

    This function never installs packages, downloads drivers, or downloads models.
    CPU is the safe fallback. The memory threshold is a guardrail, not a promise
    that a particular model will fit; model-specific allocations can still fail.
    """
    requested = str(preferred).strip().lower()
    if requested not in {"auto", "cpu", "cuda"}:
        raise ValueError("preferred must be one of: 'auto', 'cpu', or 'cuda'.")
    if minimum_free_memory_mb < 0:
        raise ValueError("minimum_free_memory_mb cannot be negative.")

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

        empty = getattr(torch, "empty", None)
        if not callable(empty):
            raise RuntimeError("PyTorch tensor allocation probe is unavailable.")
        probe = empty((1,), device=device)
        del probe

        get_device_name = getattr(cuda, "get_device_name", None)
        gpu_name = str(get_device_name(index)) if callable(get_device_name) else device
        details.append(f"CUDA initialized successfully: {gpu_name}.")

        free_memory_mb = total_memory_mb = None
        mem_get_info = getattr(cuda, "mem_get_info", None)
        if callable(mem_get_info):
            try:
                free_bytes, total_bytes = mem_get_info(index)
                free_memory_mb = int(free_bytes / (1024 * 1024))
                total_memory_mb = int(total_bytes / (1024 * 1024))
                details.append(
                    f"CUDA memory: {free_memory_mb} MiB free of {total_memory_mb} MiB."
                )
                if free_memory_mb < minimum_free_memory_mb:
                    details.append(
                        f"Free VRAM is below this workload's {minimum_free_memory_mb} MiB "
                        "safety threshold; selecting CPU."
                    )
                    return _cpu_fallback(
                        requested, details, gpu_name=gpu_name,
                        free_memory_mb=free_memory_mb,
                        total_memory_mb=total_memory_mb,
                    )
            except Exception as exc:
                details.append(
                    f"Free VRAM could not be queried ({type(exc).__name__}); "
                    "continuing with the CUDA initialization result."
                )
        else:
            details.append("This PyTorch build does not expose a CUDA memory query.")

        capability = None
        get_capability = getattr(cuda, "get_device_capability", None)
        if callable(get_capability):
            try:
                major, minor = get_capability(index)
                capability = f"{major}.{minor}"
                details.append(f"CUDA compute capability: {capability}.")
            except Exception:
                details.append("CUDA compute capability could not be queried.")

        return ExecutionDevice(
            requested_backend=requested,
            backend="cuda",
            device=device,
            accelerated=True,
            available=True,
            reason="CUDA passed runtime initialization and the available-memory check.",
            details=details,
            gpu_name=gpu_name,
            free_memory_mb=free_memory_mb,
            total_memory_mb=total_memory_mb,
            compute_capability=capability,
        )
    except Exception as exc:
        details.append(
            f"CUDA was detected but could not initialize: {type(exc).__name__}: {exc}"
        )
        return _cpu_fallback(requested, details)


def is_cuda_memory_error(error: BaseException) -> bool:
    """Return True only for recognizable CUDA allocation/out-of-memory failures."""
    message = str(error).lower()
    return (
        ("cuda" in message and ("out of memory" in message or "memory allocation" in message))
        or "cudnn_status_alloc_failed" in message
        or "cublas_status_alloc_failed" in message
    )


def run_with_device_fallback(
    operation: Callable[[str], T],
    execution: ExecutionDevice,
    torch_module: Any | None = None,
) -> tuple[T, ExecutionDevice]:
    """Run on the selected device; retry once on CPU after a CUDA OOM only."""
    if execution.backend != "cuda":
        return operation(execution.device), execution

    try:
        return operation(execution.device), execution
    except RuntimeError as exc:
        if not is_cuda_memory_error(exc):
            raise

        details = list(execution.details)
        details.append(
            f"CUDA memory was insufficient during inference ({type(exc).__name__})."
        )
        details.append("Clearing the CUDA cache and retrying this operation on CPU.")
        cuda = getattr(torch_module, "cuda", None) if torch_module is not None else None
        empty_cache = getattr(cuda, "empty_cache", None)
        if callable(empty_cache):
            try:
                empty_cache()
            except Exception:
                details.append("CUDA cache cleanup was unavailable; continuing with CPU retry.")

        fallback = _cpu_fallback(
            execution.requested_backend,
            details,
            gpu_name=execution.gpu_name,
            free_memory_mb=execution.free_memory_mb,
            total_memory_mb=execution.total_memory_mb,
        )
        return operation("cpu"), fallback


def _cpu_fallback(
    requested: str,
    details: list[str],
    *,
    gpu_name: str | None = None,
    free_memory_mb: int | None = None,
    total_memory_mb: int | None = None,
) -> ExecutionDevice:
    details.append("Using CPU fallback; optional GPU acceleration is not active.")
    return ExecutionDevice(
        requested_backend=requested,
        backend="cpu",
        device="cpu",
        accelerated=False,
        available=True,
        reason="CPU fallback selected because CUDA is unavailable, too constrained, or failed initialization.",
        details=details,
        gpu_name=gpu_name,
        free_memory_mb=free_memory_mb,
        total_memory_mb=total_memory_mb,
    )
