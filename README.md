# Panel Guard AI

Offline-first desktop inspection workspace for electrical control panels.

[![Quality checks](https://github.com/shivamfr17/Panel-Guard-Ai/actions/workflows/quality-checks.yml/badge.svg)](https://github.com/shivamfr17/Panel-Guard-Ai/actions/workflows/quality-checks.yml)
[![Windows installer](https://github.com/shivamfr17/Panel-Guard-Ai/actions/workflows/windows-installer.yml/badge.svg)](https://github.com/shivamfr17/Panel-Guard-Ai/actions/workflows/windows-installer.yml)

**Documentation:** [Start here](docs/README.md) · [Install](docs/INSTALLATION.md) · [Use the app](docs/UI_GUIDE.md) · [Test](docs/TESTING.md) · [Troubleshoot](docs/TROUBLESHOOTING.md) · [Contribute](CONTRIBUTING.md)

> Community links are not live yet. Discord and Ko-fi links will be added here when the project owner is ready to publish them.


## Run a label demonstration

[Demo instructions](showcase/README.md) | [Sample board](showcase/terminal-board.png) | [Reference CSV](showcase/reference.csv)

Scan the illustrated board and compare it against the CSV. Five labels should match. The bottom center reads W109 where the reference expects W105. The offline browser demo and the Windows application both support this exercise. The sample demonstrates OCR and reference comparison only.

## Project status

This development branch targets offline Windows use. Before a demonstration, confirm that the Windows build succeeded for your exact commit and check every engine under Settings. [Installation](docs/INSTALLATION.md) and [demonstration checklist](docs/AI_MODEL_SETUP.md).

### Experimental cable review

[Windows preview and test results](research/README.md) · [Training guide](docs/DEFECT_TRAINING.md)

The eight-class detector found 7 of 25 labelled regions and produced 7 false detections at the desktop defaults. Use the optional preview only for research on cable close-ups. It requires a compatible installation. The default installer keeps the experimental weights disabled.

## Zero-cost commitment

The target software cost is **₹0**. The core app is designed around free/open-source software and local processing. No paid APIs, subscriptions, cloud compute, paid databases or paid backend services may be introduced without explicit approval. See [docs/ZERO_COST_POLICY.md](docs/ZERO_COST_POLICY.md).

## Product direction

- Windows desktop application built with Python and PySide6.
- Offline-first inspection: no cloud inference or mandatory account.
- Tesseract OCR, Grounding DINO component suggestions and Qwen3-VL visual review run locally.

- Local inspection records with PDF/JSON report export, including original photographs and saved findings.
- Optional online links for the project website, GitHub and community support.
- Temporary QR-based phone photo transfer over the same local Wi-Fi network, with an Android companion under development; no cloud account is required.

## Planned architecture

```
desktop/
  app/                 # PySide6 desktop application
  services/            # Inspection orchestration and local services
  resources/            # Icons, styles and application resources
  tests/
mobile/                 # Flutter Android companion application
models/                 # Model configuration; large weights are not committed
docs/                   # Architecture, setup and project decisions
```

## Desktop interface

New inspection has direct feature buttons. Upload a photo and open any tool. Select the current photo in Photo preview / OCR. Settings shows startup checks and provides a manual retry.

## Send photographs from a phone

From **New inspection → Photos**, choose **Send from phone**. Panel Guard AI displays a temporary QR code; scan it with a phone on the same trusted Wi-Fi network, select photos in the browser and send them directly to the active inspection. The receiver accepts validated JPG, JPEG, PNG, WEBP and BMP files up to 40 MB each. It runs only while the connection window is open. Transfers stay on the local network and do not use cloud storage. The temporary link is not encrypted, so use a trusted private Wi-Fi network and stop the receiver when finished. See the [phone transfer instructions](docs/UI_GUIDE.md#send-photographs-from-a-phone).

## Inspection reports

Run OCR on a selected photograph or compare all imported photos against a CSV or Excel reference. Open PDF report to export PDF or JSON.

## Backup and restore

Open **Settings → Inspection data** to create a portable ZIP backup or restore one. A backup includes a consistent SQLite snapshot, original photographs, reference files and saved inspection results, with a SHA-256 checksum for each file. Restore validates the archive and database before writing anything and is allowed only into an empty Panel Guard AI profile; it will not merge with or overwrite existing inspections. Backup archives are not encrypted, so store them somewhere protected like the original inspection data. See [security and privacy notes](docs/SECURITY_PRIVACY.md).

## Safety boundary

Panel Guard AI is an inspection aid. It reports visible observations and discrepancies for human review. A photograph cannot establish electrical continuity, prove that a conductor is disconnected, or certify electrical safety. Uncertain findings must remain reviewable.

## Windows setup

Extract the full installer artifact and keep the .bin files with the installer. Run Setup once. The build includes OCR, both CPU models and a private interpreter. The weights alone are about 4.95 GB. Source users can run `START_PANEL_GUARD.bat` on Windows x64 with internet access for first setup. Subsequent launches reuse the staged files.

See [installation](docs/INSTALLATION.md) and [local AI checks](docs/AI_MODEL_SETUP.md).

## Security and privacy

Photographs, OCR and AI inference stay local. Initial source setup downloads dependencies and models. Phone imports use a temporary transfer on the local network.

## Installed-app diagnostics

The packaged Windows application supports a non-GUI startup check:

```powershell
PanelGuardAI.exe --self-check
```

The command checks Qt, storage, SQLite, Tesseract and both model workers. Failure returns a nonzero exit code. Use `--self-check --json-output report.json` with a new filename for a windowed executable.

## OCR quality benchmark

An offline benchmark tool is included to evaluate Tesseract against manually transcribed cabinet photographs. Prepare a private JSONL ground-truth manifest and run:

```powershell
python scripts/ocr_benchmark.py --manifest "D:\\PanelGuardPrivateOCR\\ground_truth.jsonl" --output "D:\\PanelGuardPrivateOCR\\results"
```

It reports character error rate (CER), word error rate (WER), expected-label recall and per-photo results in JSON and CSV. The repository does not include fabricated ground truth or customer photographs. See [the OCR benchmark guide](docs/OCR_BENCHMARK.md).

## Local visual review

Open Components for Grounding DINO proposals or Visual AI for Qwen3-VL observations. Both require human review. YOLO training remains separate from the desktop runtime; the supplied fuse-only pilot can be used for local inference.

## Electrical component detection and training

Open **Components** and select **Detect components**, or use **Wire findings** and select **Scan for visible damage**. Both save the same review, including component boxes and possible cut wires, damaged insulation, exposed conductors and burn marks. Grounding DINO is the default. It searches separately for damage. Empty results do not establish safety.

The private runtime includes Ultralytics. To select **Panel YOLO**, supply a trusted trained checkpoint at `models/panel_components.pt` under the app or project folder, or set `PANEL_GUARD_YOLO_MODEL` to its absolute path before launching. Only use trusted checkpoints because loading a .pt file can execute code. The detector checks the 51-class order before prediction. A fuse-only pilot checkpoint is included (see models/panel_components.provenance.json). Its 51-class taxonomy does not imply training on all 51 classes. Only fuse detection has pilot evaluation evidence; no validated defect dataset is included.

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

Use 64-bit Python 3.11, Inno Setup 6 and a Tesseract distribution with English data. Set `PANEL_GUARD_TESSERACT_DIR` to that distribution and run `.\packaging\build_windows.ps1`. The build downloads private dependencies and weights, then runs packaged and installed startup checks. See [installation](docs/INSTALLATION.md) for the complete artifact layout.
