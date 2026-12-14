from types import SimpleNamespace

import pytest

from desktop.services.ai_device import select_execution_device


def test_cpu_can_be_selected_without_importing_torch(monkeypatch):
    import desktop.services.ai_device as ai_device

    def unexpected_import(name):
        raise AssertionError(f"Unexpected import: {name}")

    monkeypatch.setattr(ai_device.importlib, "import_module", unexpected_import)
    result = select_execution_device("cpu")

    assert result.backend == "cpu"
    assert result.device == "cpu"
    assert result.available is True
    assert result.accelerated is False


def test_missing_torch_uses_cpu_fallback(monkeypatch):
    import desktop.services.ai_device as ai_device

    def missing_torch(name):
        raise ImportError("not installed")

    monkeypatch.setattr(ai_device.importlib, "import_module", missing_torch)
    result = select_execution_device("auto")

    assert result.backend == "cpu"
    assert result.available is True
    assert any("could not be imported" in item for item in result.details)


def test_cuda_is_selected_only_after_successful_initialization():
    fake_torch = SimpleNamespace(
        cuda=SimpleNamespace(
            is_available=lambda: True,
            current_device=lambda: 0,
            get_device_name=lambda index: "Test GPU",
        ),
        empty=lambda shape, device: object(),
    )

    result = select_execution_device("auto", torch_module=fake_torch)

    assert result.backend == "cuda"
    assert result.device == "cuda:0"
    assert result.accelerated is True
    assert "Test GPU" in result.details[0]


def test_cuda_initialization_failure_falls_back_to_cpu():
    def fail_allocation(shape, device):
        raise RuntimeError("driver initialization failed")

    fake_torch = SimpleNamespace(
        cuda=SimpleNamespace(
            is_available=lambda: True,
            current_device=lambda: 0,
            get_device_name=lambda index: "Test GPU",
        ),
        empty=fail_allocation,
    )

    result = select_execution_device("cuda", torch_module=fake_torch)

    assert result.backend == "cpu"
    assert result.device == "cpu"
    assert result.available is True
    assert result.accelerated is False
    assert any("driver initialization failed" in item for item in result.details)


def test_cuda_unavailable_uses_cpu():
    fake_torch = SimpleNamespace(
        cuda=SimpleNamespace(is_available=lambda: False),
        empty=lambda shape, device: object(),
    )

    result = select_execution_device("auto", torch_module=fake_torch)

    assert result.backend == "cpu"
    assert result.available is True
    assert result.accelerated is False


def test_invalid_backend_is_rejected():
    with pytest.raises(ValueError):
        select_execution_device("directml")


def test_low_free_vram_selects_cpu_with_reason():
    fake_torch = SimpleNamespace(
        cuda=SimpleNamespace(
            is_available=lambda: True,
            current_device=lambda: 0,
            get_device_name=lambda index: "Test GPU",
            mem_get_info=lambda index: (256 * 1024**2, 4096 * 1024**2),
        ),
        empty=lambda shape, device: object(),
    )

    result = select_execution_device(
        "auto", torch_module=fake_torch, minimum_free_memory_mb=512
    )

    assert result.backend == "cpu"
    assert result.gpu_name == "Test GPU"
    assert result.free_memory_mb == 256
    assert result.total_memory_mb == 4096
    assert any("below this workload's 512 MiB" in item for item in result.details)


def test_cuda_memory_and_compute_capability_are_reported():
    fake_torch = SimpleNamespace(
        cuda=SimpleNamespace(
            is_available=lambda: True,
            current_device=lambda: 0,
            get_device_name=lambda index: "Test GPU",
            mem_get_info=lambda index: (3072 * 1024**2, 4096 * 1024**2),
            get_device_capability=lambda index: (6, 1),
        ),
        empty=lambda shape, device: object(),
    )

    result = select_execution_device(
        "auto", torch_module=fake_torch, minimum_free_memory_mb=1024
    )

    assert result.backend == "cuda"
    assert result.free_memory_mb == 3072
    assert result.total_memory_mb == 4096
    assert result.compute_capability == "6.1"


def test_cuda_out_of_memory_retries_operation_on_cpu():
    from desktop.services.ai_device import run_with_device_fallback

    fake_cuda = SimpleNamespace(
        is_available=lambda: True,
        current_device=lambda: 0,
        get_device_name=lambda index: "Test GPU",
        mem_get_info=lambda index: (3072 * 1024**2, 4096 * 1024**2),
        empty_cache=lambda: None,
    )
    fake_torch = SimpleNamespace(
        cuda=fake_cuda,
        empty=lambda shape, device: object(),
    )
    execution = select_execution_device("auto", torch_module=fake_torch)
    calls = []

    def operation(device):
        calls.append(device)
        if device.startswith("cuda"):
            raise RuntimeError("CUDA out of memory. Tried to allocate 2 GiB.")
        return "cpu-result"

    result, actual_execution = run_with_device_fallback(
        operation, execution, torch_module=fake_torch
    )

    assert result == "cpu-result"
    assert calls == ["cuda:0", "cpu"]
    assert actual_execution.device == "cpu"
    assert any("retrying this operation on CPU" in item for item in actual_execution.details)


def test_non_memory_cuda_error_is_not_hidden_by_cpu_retry():
    from desktop.services.ai_device import run_with_device_fallback

    fake_torch = SimpleNamespace(
        cuda=SimpleNamespace(
            is_available=lambda: True,
            current_device=lambda: 0,
            get_device_name=lambda index: "Test GPU",
        ),
        empty=lambda shape, device: object(),
    )
    execution = select_execution_device("auto", torch_module=fake_torch)

    def operation(device):
        raise RuntimeError("invalid model tensor shape")

    with pytest.raises(RuntimeError, match="invalid model tensor shape"):
        run_with_device_fallback(operation, execution, torch_module=fake_torch)
