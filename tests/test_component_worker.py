"""Run the worker dispatch paths without network access or model downloads."""
import importlib.util
from pathlib import Path
import sys
from types import SimpleNamespace

import pytest


@pytest.mark.parametrize(("engine", "module", "function", "size"), [
    ("yolo", "desktop.services.component_detector", "detect_components", 352),
    ("defects", "desktop.services.cable_defect_detector", "detect_cable_defects", 640),
])
def test_yolo_worker_does_not_need_transformers(monkeypatch, engine, module, function, size):
    worker_path = Path(__file__).resolve().parents[1]/"desktop/services/ai_worker.py"
    fake_torch = SimpleNamespace(inference_mode=lambda: lambda f: f)
    monkeypatch.setitem(sys.modules, "torch", fake_torch)
    monkeypatch.setitem(sys.modules, "transformers", None)
    spec = importlib.util.spec_from_file_location("_panel_test_worker", worker_path)
    worker = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(worker)

    def detect(image, weights, confidence_threshold, image_size):
        assert image == "sample.jpg" and weights == "model.pt"
        assert confidence_threshold == 0.35 and image_size == size
        return [SimpleNamespace(class_name="test", confidence=0.9, x1=1, y1=2, x2=3, y2=4)]

    monkeypatch.setattr(f"{module}.{function}", detect)
    assert worker.infer(engine, {"path": "sample.jpg", "weights": "model.pt"}) == [
        ["test", 0.9, [1, 2, 3, 4]]
    ]
