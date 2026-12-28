"""Package a research checkpoint for one Windows preview session."""
import json
from hashlib import sha256
from pathlib import Path
import sys
from zipfile import ZipFile, ZIP_DEFLATED

ROOT = Path(__file__).resolve().parents[1]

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
    scores = report["desktop"]["counts"]
    if set(report.get("trained_classes", scores)) != set(scores):
        raise ValueError("Class list and desktop scores disagree")
    table = ["Component                      Matched    Extra    Missed"]
    totals = {k: sum(row[k] for row in scores.values()) for k in ("tp", "fp", "fn")}
    for label, counts in [*sorted(scores.items()), ("Total", totals)]:
        table.append(f"{label:30} {counts['tp']:6} {counts['fp']:8} {counts['fn']:9}")
    review_path = folder/"component_review.json"
    control_note = "No control results are included with this checkpoint."
    if review_path.is_file():
        review = json.loads(review_path.read_text())
        if (review["sha256"] != digest or review["counts"] != scores
                or review["matches_saved_counts"] is not True):
            raise ValueError("Control results do not match this checkpoint")
        controls = review["cable_controls"]
        control_note = (
            f"The model flagged {controls['photos_with_alerts']} of {controls['photos']} cable "
            "cross-sections that contained none\nof the target components. See component_review.json "
            "for the false labels."
        )
    guide = f"""Panel Guard AI | Component research preview

Requires a compatible installation of Panel Guard AI for Windows.
Extract the entire ZIP. Close any open Panel Guard instance.
Double-click Start component preview.cmd and choose a close-up photograph.
Open Component detection, choose Panel YOLO and scan. Older versions may
still display Fuse pilot in the menu. This session uses the {len(scores)} classes
listed below. Close it and use the normal shortcut to return to the bundled
model. The cable defect detector runs separately.

Only load a checkpoint from a trusted source. The preview launcher checks
both local files against recorded hashes and leaves the installation intact.

Desktop test on photographs with one marked target each
352 px, 35% confidence, same label, IoU at least 0.50

""" + "\n".join(table) + """

Each class has only two or three held-out photos. A match requires the
right class and sufficient box overlap. A wrong label can count as both
an extra prediction and a miss. Zero matches means this run provided no
successful detection for that class at the desktop settings.

""" + control_note + """

This preview has not been validated on full cabinets. Check every result.
Do not use this preview to determine electrical identity or safety.
The base YOLO11n model uses AGPL-3.0. See COMPONENT_PILOT.md for source
information. Research only. Check rights before redistribution.
"""
    manifests = [ROOT/"examples/component_pilot.json"]
    if set(scores) - {r["label"] for r in json.loads(manifests[0].read_text())}:
        manifests.append(ROOT/"examples/component_expansion.json")
    if report.get("training_supplement"):
        supplement = ROOT/"examples/breaker_training.json"
        expected = report["training_supplement"]["sha256"]
        if sha256(supplement.read_text(encoding="utf-8").encode()).hexdigest() != expected:
            raise ValueError("Training supplement does not match the model")
        manifests.append(supplement)
        guide += "\nIncludes training on MVTec AD cable backgrounds. Noncommercial research only.\n"
    if report.get("rcbo_supplement"):
        rcbo = ROOT/"examples/rcbo_training.json"
        if sha256(rcbo.read_text(encoding="utf-8").encode()).hexdigest() != report["rcbo_supplement"]["sha256"]:
            raise ValueError("RCBO training manifest does not match the model")
        manifests.append(rcbo)
    breaker_path = folder/"breaker_review.json"
    if breaker_path.is_file():
        cases = ROOT/"examples/breaker_check.json"
        extra = json.loads(breaker_path.read_text())
        if (extra["weights"] != digest
                or extra["manifest"] != sha256(cases.read_text(encoding="utf-8").encode()).hexdigest()
                or [r["sha256"] for r in extra["cases"]] != [r["sha256"] for r in json.loads(cases.read_text())]):
            raise ValueError("Breaker results do not match this checkpoint or test set")
        manifests.extend([cases, breaker_path])
        guide += (f"Separate breaker check matched {extra['totals']['tp']} of 16 targets "
                  f"with {extra['totals']['fp']} extra detections. RCBO matches were "
                  f"{extra['hits']['rcbo']} of 4. See breaker_review.json.\n")
    with ZipFile(archive, "w", ZIP_DEFLATED) as bundle:
        if review_path.is_file():
            bundle.write(review_path, review_path.name)
        for p in (weights, provenance, folder/"fit/results.csv", folder/"fit/args.yaml",
                  ROOT/"docs/COMPONENT_PILOT.md", *manifests):
            bundle.write(p, p.name)
        bundle.writestr("Start component preview.cmd", launcher.replace("\n", "\r\n").encode("ascii"))
        bundle.writestr("Read me first.txt", guide)
    with ZipFile(archive) as bundle:
        if bundle.testzip() or sha256(bundle.read(weights.name)).hexdigest() != digest:
            raise ValueError("Archive failed verification")


if __name__ == "__main__":
    build(Path(sys.argv[1]), Path(sys.argv[2]))
