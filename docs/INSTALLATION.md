# Installation

Panel Guard AI is currently maintained as a Windows desktop application. The recommended route for normal users is the signed-off Windows installer artifact produced by GitHub Actions. The source setup below is intended for developers and testers.

## 1. Install the Windows application

1. Open the [Windows installer workflow](https://github.com/shivamfr17/Panel-Guard-Ai/actions/workflows/windows-installer.yml).
2. Open the newest run whose status is **Success**.
3. In **Artifacts**, download `PanelGuardAI-Windows-Installer`.
4. Extract the ZIP file.
5. Run `PanelGuardAI-Setup-0.1.1.exe` as your normal Windows user. Administrator access should not be required.
6. Follow the setup wizard and launch **Panel Guard AI** from the Start Menu.

The installer contains the desktop Python runtime, required application packages, Qt runtime, PyTorch, TorchVision, Ultralytics YOLO and the Tesseract OCR engine used by this build. The trained electrical-panel checkpoint is a separate model file and is not currently included; component detection remains unavailable until a validated `models/panel_components.pt` checkpoint is supplied.

### Verify the installer checksum

The artifact ZIP also contains `PanelGuardAI-Setup-0.1.1.exe.sha256`. From the extracted folder, run:

```powershell
Get-FileHash .\PanelGuardAI-Setup-0.1.1.exe -Algorithm SHA256
Get-Content .\PanelGuardAI-Setup-0.1.1.exe.sha256
```

The hash values must match. A matching checksum confirms file integrity, not publisher identity.

## 2. Run from source (developer/tester path)

Requirements:
- 64-bit Windows
- Python 3.11 or newer
- Git
- Internet access for the initial repository and Python package setup

From PowerShell in the repository root:

```powershell
py -3.11 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install -r requirements.txt
python -m desktop.app
```

The repository also provides a Windows launcher:

```powershell
.\scripts\setup_and_run.ps1
```

or double-click `START_PANEL_GUARD.bat`.

## 3. OCR availability

The packaged Windows build includes Tesseract. For a source installation, install the separate Tesseract OCR application and English language data (`eng`). The Python `pytesseract` wrapper alone is not the OCR engine.

The application checks common install locations and displays the detected Tesseract path/version in **Settings**. See [Tesseract troubleshooting](TESSERACT_TROUBLESHOOTING.md).

## 4. Required component-detection runtime and optional AI layers

The source launcher and Windows installer now install/bundle PyTorch, TorchVision and Ultralytics YOLO as required dependencies for the Components detection feature. CPU inference is supported; a compatible CUDA build may use an NVIDIA GPU. The installer does not include the trained electrical-panel checkpoint, so component detections cannot run until `models/panel_components.pt` is supplied and validated.

Grounding DINO and Ollama/Qwen3-VL remain optional because they require separate model files and have additional hardware/storage requirements. Follow [AI model setup](AI_MODEL_SETUP.md) for the checkpoint and optional layers. Run the read-only preflight to inspect what is ready:

```powershell
.\scripts\check_ai_setup.ps1
```

Do not assume that an installed NVIDIA adapter means CUDA or a particular model is available. Check the application diagnostics.

## 5. Uninstall

Use **Windows Settings → Apps → Installed apps** or the Panel Guard AI uninstaller in the installation folder.

Inspection data is stored separately under the current user's local application-data profile. Before uninstalling or moving to another computer, create a backup from **Settings → Inspection data**. See [backup and privacy notes](SECURITY_PRIVACY.md).

## 6. Known boundaries

- The current supported installer targets 64-bit Windows.
- Linux and macOS packaging are not yet maintained release targets.
- A successful installation does not validate the accuracy of OCR, a detector or a vision-language model.
- Panel Guard AI is an inspection aid, not electrical-safety certification.
