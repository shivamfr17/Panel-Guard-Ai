# Panel Guard AI

Offline-first visual inspection software for electrical control panels.

## Project status

**Desktop inspection workflow implemented; focused single-feature navigation and automated Windows/Linux tests pass. A Windows installer CI build is available for testing; clean-machine installation and model accuracy validation remain in progress.**

This repository is the new implementation. The legacy EAGLE-EYE repository is kept separate and unchanged.

## Zero-cost commitment

The target software cost is **₹0**. The core app is designed around free/open-source software and local processing. No paid APIs, subscriptions, cloud compute, paid databases or paid backend services may be introduced without explicit approval. See [docs/ZERO_COST_POLICY.md](docs/ZERO_COST_POLICY.md).

## Product direction

- Windows desktop application built with Python and PySide6.
- Offline-first inspection: no cloud inference or mandatory account.
- Local computer-vision pipeline: OpenCV, YOLO and OCR engines.
- Second verification layer using a locally hosted vision-language model through Ollama.
- Local inspection records with PDF/JSON report export, including original photographs and saved findings.
- Optional online links for the project website, GitHub and community support.
- Companion mobile scanner planned for capturing photographs and transferring them over the local network.

## Planned architecture

```
desktop/
  app/                 # PySide6 desktop application
  services/            # Inspection orchestration and local services
  resources/            # Icons, styles and application resources
  tests/
mobile/                 # Planned Flutter companion application
models/                 # Model configuration; large weights are not committed
docs/                   # Architecture, setup and project decisions
```

## Desktop interface

The desktop app uses a focused, one-task-at-a-time workflow. Main navigation contains **Overview**, **New inspection**, **History**, **Settings** and **About**. Inside **New inspection**, seven clearly separated tabs guide the user through **Photos**, **OCR**, **Reference**, **Review**, **Components**, **Visual AI** and **Reports**. This keeps unrelated controls out of the way while preserving access to the full inspection workflow. See the [desktop user guide](docs/UI_GUIDE.md).

## Inspection reports

Run OCR on the selected photo, process all photos with batch OCR, or use **Process entire inspection** to run OCR, optional CSV/XLSX reference comparison and deterministic QC in one background workflow. Individual photo and stage failures do not stop the remaining work; a local batch summary records completion and issues. Export a simple, photo-first PDF with a plain-language summary, original and colour-coded photographs, expected-label results and clear next steps. Export JSON for the detailed technical/audit record. Reports collect only analyses saved locally for the selected inspection; they do not silently rerun models. Deterministic QC review rules can flag low OCR engine scores, repeated OCR lines, expected reference labels not found and unmatched OCR lines. These are prompts for human review, not confirmed defects or electrical-safety findings. Individual prompts can be marked reviewed or reopened with reviewer notes; decisions are stored in the local, versioned SQLite database and appear in future reports. Evidence fingerprints prevent old decisions from being applied to changed findings.

## Safety boundary

Panel Guard AI is an inspection aid. It reports visible observations and discrepancies for human review. A photograph cannot establish electrical continuity, prove that a conductor is disconnected, or certify electrical safety. Uncertain findings must remain reviewable.

## Minimum system requirements

**Hardware-independent design:** no fixed RAM size, NVIDIA GPU, CUDA installation or dedicated graphics card is required just to open the desktop app. CPU execution is the baseline; supported GPU acceleration is optional. Optional AI models have their own memory, storage, operating-system and runtime requirements, which are checked separately. The currently maintained one-click launcher is for Windows; cross-platform packaging and testing are planned. See [docs/SYSTEM_REQUIREMENTS.md](docs/SYSTEM_REQUIREMENTS.md).

## Easy Windows setup (recommended)

After cloning the repository, double-click `START_PANEL_GUARD.bat`. It first checks the Git checkout and safely fast-forwards `main` from GitHub when there are no uncommitted local changes; it never discards local edits. It then checks for Python 3.11 or newer, attempts to install missing prerequisites with winget when available, creates or reuses `.venv`, updates `requirements.txt`, and launches the latest source. If local files have uncommitted changes, the update stops and explains why. Tesseract is optional for launching the core application; OCR will show a diagnostic when the engine or English language data is unavailable. A separately installed Windows `.exe` does not update itself: install the newest versioned Windows installer from the GitHub Actions artifact. Large optional AI model weights (YOLO, Qwen3-VL and Grounding DINO) are deliberately not downloaded automatically because they require separate hardware, storage and license checks.

You can also run it from PowerShell:

```powershell
.\\scripts\\setup_and_run.ps1
```

## Development setup

Python 3.11 or newer is recommended.

```powershell
py -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install -r requirements.txt
python -m desktop.app
```

The desktop shell is designed to start without downloading AI models. The Python OCR wrapper is installed from `requirements.txt`. The separate **Tesseract OCR application** and English `eng` language data are required for OCR; the app searches common installation paths and checks the executable when OCR starts. See [Tesseract OCR troubleshooting](docs/TESSERACT_TROUBLESHOOTING.md).

OCR currently extracts visible English text, word boxes and engine confidence values. It does not identify damaged wires, verify connections or certify electrical safety. Model runtimes and weights will be installed as a separate, documented setup step.

## Tesseract OCR troubleshooting

The desktop app checks Tesseract when OCR starts. It searches the current PATH, the standard Windows installation folders and common Linux/macOS locations. It also verifies that the executable starts and that English language data (`eng`) is installed. The full executable path and version are shown in **Settings**. See [docs/TESSERACT_TROUBLESHOOTING.md](docs/TESSERACT_TROUBLESHOOTING.md) when OCR is not detected.

The `preview/index.html` page is a static browser interface preview only. OCR, local storage, model inference and reports run in the Python desktop app, not in that HTML preview.

## AI model setup

Follow the staged Windows guide in [docs/AI_MODEL_SETUP.md](docs/AI_MODEL_SETUP.md). Run the read-only preflight script with `.\\scripts\\check_ai_setup.ps1` from the repository root. It checks local prerequisites without installing or downloading anything.

## Optional offline visual AI review

Panel Guard AI can call a locally installed `qwen3-vl:2b` model through Ollama. In **New inspection**, choose **Review photo with Qwen3-VL** to inspect one photograph and create structured observations tied to visible evidence. When available, saved OCR and reference labels are supplied for exact-text cross-checking. Results are saved per photograph and included in PDF/JSON reports. This feature uses the local Ollama loopback API only; it does not use cloud inference, download model weights or modify the original photograph. It requires Ollama 0.12.7 or newer with the exact model tag installed. All observations require human confirmation and have not yet been accuracy-validated on a representative electrical-panel dataset. See [the AI model setup guide](docs/AI_MODEL_SETUP.md).

## Third AI layer: Grounding DINO

An optional open-vocabulary component-proposal model is connected to the New Inspection screen. It can prompt for electrical component names and return candidate boxes for human review. It requires a separately installed local Grounding DINO codebase, config and checkpoint; no model is downloaded automatically. It is not yet validated on electrical cabinet images. See [docs/THIRD_AI_LAYER.md](docs/THIRD_AI_LAYER.md).

## Electrical component detection

The project now defines an initial cabinet-component taxonomy and a local YOLO inference adapter for component bounding boxes. The adapter requires a separately trained local weights file at `models/panel_components.pt` (or `PANEL_GUARD_YOLO_MODEL`). No trained weights or annotated cabinet-photo dataset are included yet, so detection accuracy is not claimed. See [docs/COMPONENT_DETECTION.md](docs/COMPONENT_DETECTION.md).

## Reference comparison and document traceability

The conservative comparison service accepts CSV and XLSX reference lists. When a reference is selected, Panel Guard AI validates its structure and copies it into the inspection workspace under `references/`; it records the original filename, label count, file size, import time and SHA-256 digest. The report includes this provenance without exposing the original computer's absolute path. The saved copy is integrity-checked before it is reused by the reference-document service. Reference files are limited to 20 MB. See [docs/REFERENCE_COMPARISON.md](docs/REFERENCE_COMPARISON.md) and the [sample wire reference](examples/sample_wire_reference.csv).

## Current implementation status

See [docs/IMPLEMENTATION_STATUS.md](docs/IMPLEMENTATION_STATUS.md) and [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md).

## Windows installer build (new)

The repository now includes a Windows packaging pipeline:

- `packaging/build_windows.ps1` builds the PySide6 desktop app with PyInstaller.
- `packaging/PanelGuardAI.iss` creates a per-user Windows installer using Inno Setup 6.
- `.github/workflows/windows-installer.yml` builds the installer on a Windows GitHub Actions runner and uploads it as a 30-day workflow artifact.
- The CI build stages Tesseract and its English language data inside the application bundle, so the installer does not ask end users to install Python, pip packages or Tesseract separately.
- The installer creates Start Menu shortcuts, an optional desktop shortcut, and an uninstaller. It installs under the current user's Local AppData and does not require administrator privileges.

### Build locally on Windows

Install 64-bit Python 3.11 and Inno Setup 6, then run:

```powershell
.\packaging\build_windows.ps1
```

To bundle a compatible Tesseract distribution in a local build, set `PANEL_GUARD_TESSERACT_DIR` to a folder containing `tesseract.exe` and `tessdata\eng.traineddata` before running the build script.

### Download the CI build

A Windows 0.1.1 CI testing installer containing the focused inspection-page UI was built successfully on 15 December 2026. Download the `PanelGuardAI-Windows-Installer` artifact from [the successful installer workflow run](https://github.com/shivamfr17/Panel-Guard-Ai/actions/runs/49488054600). The artifact is approximately 203 MiB and is retained by GitHub for 30 days. Open the run, scroll to **Artifacts**, and download the ZIP. The build and artifact upload both passed. This is a CI testing artifact, not yet a permanent public GitHub Release or website download; install and test it on a clean Windows machine before public release. Follow the [Windows installer acceptance checklist](docs/WINDOWS_INSTALLER_TESTING.md) before treating it as ready for public release.

### Packaging boundary and validation status

The installer bundles the desktop runtime, Python dependencies, Qt runtime and Tesseract OCR. Large optional AI model runtimes and weights (Ollama/Qwen3-VL, PyTorch/YOLO and Grounding DINO) are deliberately not bundled; they remain optional because of their size, hardware needs and separate license terms.

The build also creates a SHA-256 checksum file beside the installer and uploads both files in the same artifact. After extracting the ZIP, verify the installer in PowerShell from that folder with:

```powershell
Get-FileHash .\\PanelGuardAI-Setup-0.1.1.exe -Algorithm SHA256
Get-Content .\\PanelGuardAI-Setup-0.1.1.exe.sha256
```

The two hash values must match. This detects accidental corruption; it does not by itself prove who produced the installer.

The CI build and artifact upload both passed. The installer has not yet been manually installed and exercised on a clean Windows 10/11 machine, so this is a successful packaging build—not a claim of production certification. Before publishing a public release, install it on a clean Windows 10/11 machine with no Python, run the core inspection workflow, OCR, SQLite persistence and PDF/JSON export, then verify upgrade and uninstall behavior.
