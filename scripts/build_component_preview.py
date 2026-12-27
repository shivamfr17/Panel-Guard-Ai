"""Package a research checkpoint for one Windows preview session."""
import json
from hashlib import sha256
from pathlib import Path
import sys
from zipfile import ZipFile, ZIP_DEFLATED

LAUNCHER = r"""@echo off
setlocal DisableDelayedExpansion
title Panel Guard AI - Component preview
set "PANEL_GUARD_YOLO_MODEL=%~dp0panel_components.pt"
echo Panel Guard AI   /   Component research preview
echo Close the previous Panel Guard window before opening this preview.
echo Select Component detection and Panel YOLO. The old menu may say Fuse pilot.
echo This model is for close-up review only. Verify predictions on the original photo.
"%SystemRoot%\System32\WindowsPowerShell\v1.0\powershell.exe" -NoProfile -NoLogo -NonInteractive -Command "$ErrorActionPreference='Stop'; function CheckFile($file,$expected) { $sha=[System.Security.Cryptography.SHA256]::Create(); try { $digest=[BitConverter]::ToString($sha.ComputeHash([System.IO.File]::ReadAllBytes($file))).Replace('-','') } finally { $sha.Dispose() }; if ($digest -ne $expected) {throw 'Preview checksum mismatch. Extract the complete original ZIP again.'} }; $model=$env:PANEL_GUARD_YOLO_MODEL; CheckFile $model 'MODELHASH'; CheckFile ([IO.Path]::ChangeExtension($model,'provenance.json')) 'REPORT_HASH'; $key='HKCU:\Software\Microsoft\Windows\CurrentVersion\Uninstall\{E1C0A0D7-51AA-4F1E-AE0C-6D0D1E5A7C91}_is1'; $root=(Get-ItemProperty -LiteralPath $key -ErrorAction SilentlyContinue).InstallLocation; if (!$root) {$root=Join-Path $env:LOCALAPPDATA 'Programs\Panel Guard AI'}; $app=Join-Path $root 'PanelGuardAI.exe'; if (!(Test-Path -LiteralPath $app -PathType Leaf) -or !(Test-Path -LiteralPath (Join-Path $root 'ai-runtime\desktop\services\component_detector.py') -PathType Leaf)) {throw 'Install the Windows build of Panel Guard AI with its YOLO runtime first.'}; Start-Process -FilePath $app -WorkingDirectory $root"
if errorlevel 1 (
  pause
  exit /b 1
)
endlocal
"""


def build(folder, archive):
    weights = folder/"panel_components.pt"
    provenance = folder/"panel_components.provenance.json"
    report = json.loads(provenance.read_text())
    digest = sha256(weights.read_bytes()).hexdigest()
    if report["sha256"] != digest:
        raise ValueError("Weights do not match their report")
    launcher = LAUNCHER.replace("MODELHASH", digest).replace(
        "REPORT_HASH", sha256(provenance.read_bytes()).hexdigest())
    table = ["Component                 Matched    Extra    Missed"]
    for label, counts in sorted(report["desktop"]["counts"].items()):
        table.append(f"{label:25} {counts['tp']:6} {counts['fp']:8} {counts['fn']:9}")
    guide = """Panel Guard AI | Component research preview

Requires a compatible installation of Panel Guard AI for Windows.
Extract the entire ZIP. Close any open Panel Guard instance.
Double-click Start component preview.cmd and choose a close-up photograph.
Open Component detection, choose Panel YOLO and scan. Older versions may
still display Fuse pilot in the menu. This preview uses five classes
instead of the bundled fuse detector. Close it and start the normal
shortcut to return to the bundled model.

Only load a checkpoint from a trusted source. The preview launcher checks
both local files against recorded hashes and leaves the installation intact.

Desktop test on original single-component images
352 px, 35% confidence, same label, IoU at least 0.50

""" + "\n".join(table) + """

Each class has only two or three held-out photos. Extra detections include
wrong classes or poorly located boxes. No full cabinet, normal background
or independent site evaluation was performed. Inspect every prediction.
Do not use this preview to determine electrical identity or safety.
The base YOLO11n model uses AGPL-3.0. See COMPONENT_PILOT.md for source
information. Research only. Check rights before redistribution.
"""
    with ZipFile(archive, "w", ZIP_DEFLATED) as bundle:
        for p in (weights, provenance, folder/"fit/results.csv", folder/"fit/args.yaml",
                  Path("docs/COMPONENT_PILOT.md"), Path("examples/component_pilot.json")):
            bundle.write(p, p.name)
        bundle.writestr("Start component preview.cmd", launcher.replace("\n", "\r\n").encode("ascii"))
        bundle.writestr("Read me first.txt", guide)
    with ZipFile(archive) as bundle:
        if bundle.testzip() or sha256(bundle.read(weights.name)).hexdigest() != digest:
            raise ValueError("Archive failed verification")


if __name__ == "__main__":
    build(Path(sys.argv[1]), Path(sys.argv[2]))
