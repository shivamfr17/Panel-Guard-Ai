# Panel Guard AI

Offline-first desktop inspection workspace for electrical control panels.

[![Quality checks](https://github.com/shivamfr17/Panel-Guard-Ai/actions/workflows/quality-checks.yml/badge.svg)](https://github.com/shivamfr17/Panel-Guard-Ai/actions/workflows/quality-checks.yml)
[![Windows installer](https://github.com/shivamfr17/Panel-Guard-Ai/actions/workflows/windows-installer.yml/badge.svg)](https://github.com/shivamfr17/Panel-Guard-Ai/actions/workflows/windows-installer.yml)

**Documentation:** [Start here](docs/README.md) · [Install](docs/INSTALLATION.md) · [Use the app](docs/UI_GUIDE.md) · [Test](docs/TESTING.md) · [Troubleshoot](docs/TROUBLESHOOTING.md) · [Contribute](CONTRIBUTING.md)

> Community links are not live yet. Discord and Ko-fi links will be added here when the project owner is ready to publish them.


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
- Temporary QR-based phone photo transfer over the same local Wi-Fi network; no mobile app or cloud account is required.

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

The desktop interface uses the supplied photo-first PDF as a visual reference: a blue-to-charcoal Home background, white inspection screens, large black headings and rounded blue-grey work areas. Home contains real Panel Guard AI destinations rather than copied AtlasOS links. **New inspection** opens separate screens for upload, image preview with OCR, component suggestions, defect details, reference inspection, processing, results, all text values and PDF export. Component-model results are labelled as unverified candidates; wire-defect detection is not enabled without a validated local model. The screens are navigated individually; the workflow is not one long scrolling page. Green, red and orange result boxes indicate OCR-to-reference label status. Wire-defect boxes and coordinates are not shown as confirmed defects unless a validated local wire-defect model supplies them. See the [desktop user guide](docs/UI_GUIDE.md) and [UI design system](docs/UI_DESIGN_SYSTEM.md).

## Send photographs from a phone

From **New inspection → Photos**, choose **Send from phone**. Panel Guard AI displays a temporary QR code; scan it with a phone on the same trusted Wi-Fi network, select photos in the browser and send them directly to the active inspection. The receiver accepts validated JPG, JPEG, PNG, WEBP and BMP files up to 40 MB each. It runs only while the connection window is open. Transfers stay on the local network and do not use cloud storage. The temporary link is not encrypted, so use a trusted private Wi-Fi network and stop the receiver when finished. See the [phone transfer instructions](docs/UI_GUIDE.md#send-photographs-from-a-phone).

## Inspection reports

Run OCR on the selected photo, process all photos with batch OCR, or use **Process entire inspection** to run OCR, optional CSV/XLSX reference comparison and deterministic QC in one background workflow. Individual photo and stage failures do not stop the remaining work; a local batch summary records completion and issues. Export a simple, photo-first PDF with a plain-language summary, original and colour-coded photographs, expected-label results and clear next steps. Export JSON for the detailed technical/audit record. Reports collect only analyses saved locally for the selected inspection; they do not silently rerun models. Deterministic QC review rules can flag low OCR engine scores, repeated OCR lines, expected reference labels not found and unmatched OCR lines. These are prompts for human review, not confirmed defects or electrical-safety findings. Individual prompts can be marked reviewed or reopened with reviewer notes; decisions are stored in the local, versioned SQLite database and appear in future reports. Evidence fingerprints prevent old decisions from being applied to changed findings.

## Backup and restore

Open **Settings → Inspection data** to create a portable ZIP backup or restore one. A backup includes a consistent SQLite snapshot, original photographs, reference files and saved inspection results, with a SHA-256 checksum for each file. Restore validates the archive and database before writing anything and is allowed only into an empty Panel Guard AI profile; it will not merge with or overwrite existing inspections. Backup archives are not encrypted, so store them somewhere protected like the original inspection data. See [security and privacy notes](docs/SECURITY_PRIVACY.md).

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

## Security and privacy

Panel Guard AI is offline-first. Read [Security and privacy notes](docs/SECURITY_PRIVACY.md) for local data locations, the local Ollama data flow, internet-dependent setup/update behavior, deletion instructions and known limitations.

## Installed-app diagnostics

The packaged Windows application supports a non-GUI startup check:

```powershell
PanelGuardAI.exe --self-check
```

It checks Qt runtime loading, writable per-user application storage and SQLite initialization. Tesseract is optional and is reported separately; this check does not validate AI model accuracy. The Windows release build also exercises silent install, installed startup and uninstall before uploading the installer.

## OCR quality benchmark

An offline benchmark tool is included to evaluate Tesseract against manually transcribed cabinet photographs. Prepare a private JSONL ground-truth manifest and run:

```powershell
python scripts/ocr_benchmark.py --manifest "D:\\PanelGuardPrivateOCR\\ground_truth.jsonl" --output "D:\\PanelGuardPrivateOCR\\results"
```

It reports character error rate (CER), word error rate (WER), expected-label recall and per-photo results in JSON and CSV. The repository does not include fabricated ground truth or customer photographs. See [the OCR benchmark guide](docs/OCR_BENCHMARK.md).

## Optional offline visual AI review

Panel Guard AI can call a locally installed `qwen3-vl:2b` model through Ollama. In **New inspection → Visual AI**, choose **Review selected photo with Qwen3-VL** to create structured observations tied to visible evidence. When available, saved OCR and reference labels are supplied for exact-text cross-checking. Each observation can be marked **Confirmed**, **Dismissed** or **Open** with an optional reviewer name and note. Decisions are stored in SQLite with evidence fingerprints, restored when an inspection is reopened and included in PDF/JSON reports. A changed observation does not inherit an old decision. The feature uses the local Ollama loopback API only; it does not use cloud inference, download model weights or modify the original photograph. It requires Ollama 0.12.7 or newer with the exact model tag installed. Model accuracy and resource use still require evaluation on representative electrical-panel photographs. See [the AI model setup guide](docs/AI_MODEL_SETUP.md).

## Component detection: YOLO first, Grounding DINO fallback

The Components page now calls the cabinet-trained local YOLO detector first. If the trained checkpoint or YOLO runtime is unavailable, it tries the optional Grounding DINO open-vocabulary proposer. All returned boxes are saved separately from the original image and require human review. YOLO checkpoint class IDs are checked against the project's canonical class order before inference. No detector weights or Grounding DINO files are downloaded automatically. Generic Grounding DINO phrases are not validated electrical-panel detections. See [docs/THIRD_AI_LAYER.md](docs/THIRD_AI_LAYER.md).

## Electrical component detection and training

The project defines a canonical **51-class** taxonomy covering electrical devices and visible wire-condition categories such as cut wire, damaged insulation, exposed conductor and possible heat marks. The desktop uses YOLO first and Grounding DINO as an optional fallback. A cabinet-specific YOLO checkpoint is not included: no labelled panel dataset or trained weights exist yet, so the app does not claim reliable component or wire-condition detection.

A repeatable local training command is included for when a properly labelled dataset is ready. Copy and edit [the dataset YAML template](examples/panel_components_dataset.yaml), prepare matching YOLO-format image/label folders, and run:

```powershell
python scripts/train_component_detector.py --data examples/panel_components_dataset.yaml --model path\to\local_pretrained_yolo.pt
```

The script checks the complete class order before training, validates the held-out validation split, records numeric metrics and copies the verified `best.pt` to `models/panel_components.pt`. It does not download a pretrained model or dataset. Review the model and dataset licences before training or redistribution. Wire-condition classes need diverse, expert-labelled examples; visual boxes cannot prove physical disconnection, continuity or electrical safety. See [docs/COMPONENT_DETECTION.md](docs/COMPONENT_DETECTION.md).

## Reference comparison and document traceability

The conservative comparison service accepts CSV and XLSX reference lists. When a reference is selected, Panel Guard AI validates its structure and copies it into the inspection workspace under `references/`; it records the original filename, label count, file size, import time and SHA-256 digest. The report includes this provenance without exposing the original computer's absolute path. The saved copy is integrity-checked before it is reused by the reference-document service. Reference files are limited to 20 MB. See [docs/REFERENCE_COMPARISON.md](docs/REFERENCE_COMPARISON.md) and the [sample wire reference](examples/sample_wire_reference.csv).

## Documentation

Start with the [documentation index](docs/README.md). It links to installation, UI walkthrough, system requirements, OCR, reference comparison, optional AI model setup, security/privacy, testing and troubleshooting.

| Guide | Purpose |
| --- | --- |
| [Installation](docs/INSTALLATION.md) | Windows installer and source setup |
| [Desktop UI](docs/UI_GUIDE.md) | Navigation and inspection workflow |
| [Testing](docs/TESTING.md) | App-level checks and bug reports |
| [Troubleshooting](docs/TROUBLESHOOTING.md) | Startup, layout, OCR, GPU and model issues |
| [Contributing](CONTRIBUTING.md) | Local setup, tests and pull-request expectations |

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

### Download the latest CI build

Open the [Windows installer workflow](https://github.com/shivamfr17/Panel-Guard-Ai/actions/workflows/windows-installer.yml), select the newest completed run with a green **Success** status, then download `PanelGuardAI-Windows-Installer` from its **Artifacts** section. GitHub retains workflow artifacts for 30 days. Extract the ZIP before running the `.exe`.

The artifact is a CI testing build, not a permanent public GitHub Release. A successful workflow includes package creation, a packaged-app self-check, silent installation, installed-app self-check, data-preservation and uninstall checks on a GitHub-hosted Windows runner. It does not replace a clean-machine test on other Windows editions, drivers or antivirus products. Follow the [Windows installer acceptance checklist](docs/WINDOWS_INSTALLER_TESTING.md) before public release.

### Packaging boundary and validation status

The installer bundles the desktop runtime, Python dependencies, Qt runtime and Tesseract OCR. Large optional AI model runtimes and weights (Ollama/Qwen3-VL, PyTorch/YOLO and Grounding DINO) are deliberately not bundled; they remain optional because of their size, hardware needs and separate license terms.

The build also creates a SHA-256 checksum file beside the installer and uploads both files in the same artifact. After extracting the ZIP, verify the installer in PowerShell from that folder with:

```powershell
Get-FileHash .\\PanelGuardAI-Setup-0.1.1.exe -Algorithm SHA256
Get-Content .\\PanelGuardAI-Setup-0.1.1.exe.sha256
```

The two hash values must match. This detects accidental corruption; it does not by itself prove who produced the installer.

The CI build and artifact upload both passed. The installer has not yet been manually installed and exercised on a clean Windows 10/11 machine, so this is a successful packaging build—not a claim of production certification. Before publishing a public release, install it on a clean Windows 10/11 machine with no Python, run the core inspection workflow, OCR, SQLite persistence and PDF/JSON export, then verify upgrade and uninstall behavior.
