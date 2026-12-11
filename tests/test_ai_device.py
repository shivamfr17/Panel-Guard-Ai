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
