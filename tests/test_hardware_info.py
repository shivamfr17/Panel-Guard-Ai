from desktop.services import hardware_info


def test_classifies_integrated_graphics():
    assert hardware_info.classify_graphics(["Intel(R) UHD Graphics"]) == "Integrated"


def test_classifies_dedicated_graphics():
    assert hardware_info.classify_graphics(["NVIDIA GeForce RTX 4060"]) == "Dedicated"


def test_classifies_hybrid_graphics():
    assert hardware_info.classify_graphics(
        ["Intel Iris Xe", "NVIDIA GeForce RTX 3050"]
    ) == "Integrated + dedicated"


def test_handles_no_detected_adapter_with_cpu_fallback():
    assert hardware_info.classify_graphics([]) == "Not detected (CPU mode remains available)"


def test_unknown_graphics_vendor_is_still_detected():
    assert hardware_info.classify_graphics(["Generic Display Adapter"]) == "Detected (type unknown)"


def test_hardware_report_does_not_apply_a_fixed_ram_gate(monkeypatch):
    monkeypatch.setattr(hardware_info, "detect_ram_gb", lambda: 4.0)
    monkeypatch.setattr(hardware_info, "detect_graphics_adapters", lambda: [])
    report = hardware_info.get_hardware_report()

    assert report.ram_gb == 4.0
    assert report.meets_ram_minimum is None
    assert report.has_graphics_adapter is False
    assert "no fixed RAM or dedicated-GPU gate" in report.execution_guidance
    assert any("CPU mode remains" in note for note in report.notes)


def test_unknown_ram_does_not_block_hardware_report(monkeypatch):
    monkeypatch.setattr(hardware_info, "detect_ram_gb", lambda: None)
    monkeypatch.setattr(hardware_info, "detect_graphics_adapters", lambda: [])
    report = hardware_info.get_hardware_report()

    assert report.ram_gb is None
    assert report.meets_ram_minimum is None
    assert report.execution_guidance
