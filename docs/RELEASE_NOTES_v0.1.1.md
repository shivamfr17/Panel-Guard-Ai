# Panel Guard AI v0.1.1

> **Testing build — not yet validated for production use.**

## What's included

- Windows desktop application built with PySide6 and packaged with PyInstaller.
- Per-user Windows installer built with Inno Setup; no administrator privileges should be required.
- Bundled Python runtime dependencies, Qt runtime and Tesseract OCR with English language data in the CI package.
- Local photograph import and inspection workspaces.
- OCR with word locations and confidence values.
- CSV/XLSX reference-label comparison with conservative exact-token matching.
- Colour-coded comparison images: green for matched lines, red for unmatched lines and orange for uncertain OCR.
- Local inspection history and SQLite persistence.
- Photo-first PDF reports and detailed JSON exports.
- SHA-256 checksum file distributed alongside the installer.

## Important limitations

- The installer has passed the automated Windows packaging workflow, but a clean-machine manual installation and end-to-end acceptance test is still required.
- YOLO component detection has no included trained cabinet-specific weights; do not interpret the app as a validated wire-damage detector.
- Qwen3-VL and Grounding DINO are optional local AI layers and require separate setup. Their accuracy has not been validated on a representative electrical-panel dataset.
- OCR/reference/QC results are prompts for human review, not proof of a defect or electrical-safety certification.
- The app is an inspection aid and must not replace qualified electrical inspection or safety procedures.

## Download and verify

Download the `PanelGuardAI-Windows-Installer` artifact from the [successful Windows installer workflow](https://github.com/shivamfr17/Panel-Guard-Ai/actions/runs/49485037420). Extract the ZIP. It should contain the installer and its `.sha256` checksum file.

In PowerShell, run:

```powershell
Get-FileHash .\PanelGuardAI-Setup-0.1.1.exe -Algorithm SHA256
Get-Content .\PanelGuardAI-Setup-0.1.1.exe.sha256
```

The two hash values must match.

The workflow artifact is temporary and expires according to GitHub Actions retention. A permanent GitHub Release has not yet been published.
