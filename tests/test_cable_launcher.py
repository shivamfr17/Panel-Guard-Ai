import hashlib

from scripts.build_cable_launcher import build


def test_launcher_is_bound_to_weights(tmp_path):
    weights = tmp_path / "cable_pilot.pt"
    weights.write_bytes(b"untrained test fixture")
    launcher = build(weights)
    content = launcher.read_text()
    assert hashlib.sha256(weights.read_bytes()).hexdigest() in content
    assert 'setlocal DisableDelayedExpansion' in content
    assert 'PANEL_GUARD_DEFECT_MODEL=%~dp0cable_pilot.pt' in content
    assert 'Start-Process' in content
    assert 'CHECKSUM' not in content
    assert weights.read_bytes() == b"untrained test fixture"


def test_windows_launcher_rejects_modified_checkpoint(tmp_path):
    import os
    import subprocess
    import pytest

    if os.name != "nt":
        pytest.skip("Requires Windows cmd and PowerShell")
    folder = tmp_path / "Pilot with spaces"
    folder.mkdir()
    weights = folder / "cable_pilot.pt"
    weights.write_bytes(b"initial")
    launcher = build(weights)
    weights.write_bytes(b"modified")
    process = subprocess.run(
        ["cmd.exe", "/d", "/c", "call", launcher.name],
        cwd=folder, input=b"\r\n", capture_output=True, timeout=30,
    )
    assert process.returncode != 0
    assert b"Unexpected model file" in process.stderr
