"""Build a portable research launcher beside the cable pilot, without installing it."""
from hashlib import sha256
from pathlib import Path
import sys

TEMPLATE = r"""@echo off
setlocal DisableDelayedExpansion
title Panel Guard AI - Cable research preview
set "PANEL_GUARD_DEFECT_MODEL=%~dp0cable_pilot.pt"
echo Panel Guard AI   /   Experimental cable review
echo.
echo For close-up research photos only. Review every suggestion.
echo This pilot can overlook damage or flag normal cables.
echo It cannot verify a whole panel or establish safety.
echo.
powershell.exe -NoLogo -NoProfile -NonInteractive -Command "$ErrorActionPreference='Stop'; $model=$env:PANEL_GUARD_DEFECT_MODEL; $sha=[System.Security.Cryptography.SHA256]::Create(); try {$digest=[BitConverter]::ToString($sha.ComputeHash([System.IO.File]::ReadAllBytes($model))).Replace('-','')} finally {$sha.Dispose()}; if ($digest -ne 'CHECKSUM') {throw 'Unexpected model file. Extract the original ZIP again.'}; $key='HKCU:\Software\Microsoft\Windows\CurrentVersion\Uninstall\{E1C0A0D7-51AA-4F1E-AE0C-6D0D1E5A7C91}_is1'; $root=(Get-ItemProperty -LiteralPath $key -ErrorAction SilentlyContinue).InstallLocation; if (!$root) {$root=Join-Path $env:LOCALAPPDATA 'Programs\Panel Guard AI'}; $app=Join-Path $root 'PanelGuardAI.exe'; if (!(Test-Path -LiteralPath $app -PathType Leaf) -or !(Test-Path -LiteralPath (Join-Path $root 'ai-runtime\desktop\services\cable_defect_detector.py') -PathType Leaf)) {throw 'A compatible Windows installation of Panel Guard AI with its cable worker is required.'}; Start-Process -FilePath $app -WorkingDirectory $root"
if errorlevel 1 (
  echo Could not start the preview. No files were installed.
  pause
  exit /b 1
)
endlocal
"""


def build(weights):
    if weights.name != "cable_pilot.pt":
        raise ValueError("Expected cable_pilot.pt")
    digest = sha256(weights.read_bytes()).hexdigest()
    target = weights.with_name("Start cable preview.cmd")
    target.write_bytes(TEMPLATE.replace("CHECKSUM", digest).replace("\n", "\r\n").encode("ascii"))
    return target


if __name__ == "__main__":
    print(build(Path(sys.argv[1])))
