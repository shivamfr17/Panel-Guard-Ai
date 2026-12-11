from desktop.services.hardware_info import classify_graphics


def test_classifies_integrated_graphics():
    assert classify_graphics(["Intel(R) UHD Graphics"]) == "Integrated"


def test_classifies_dedicated_graphics():
    assert classify_graphics(["NVIDIA GeForce RTX 4060"]) == "Dedicated"


def test_classifies_hybrid_graphics():
    assert classify_graphics(["Intel Iris Xe", "NVIDIA GeForce RTX 3050"]) == "Integrated + dedicated"


def test_handles_no_detected_adapter():
    assert classify_graphics([]) == "Not detected"
