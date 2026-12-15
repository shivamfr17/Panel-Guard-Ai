# Troubleshooting

## The app does not open

1. Restart Windows and launch Panel Guard AI again.
2. If this is a source install, activate `.venv` and run `python -m desktop.app) from the repository root to capture the error.
3. For the packaged installer, check Windows Security/antivirus quarantine and Windows Event Viewer → Windows Logs → Application.
4. Reinstall only after preserving your inspection data with **Settings → Inspection data → Create backup**.

For a packaged diagnostic check, open PowerShell in the install folder and run:

```powershell
.\PanelGuardAI.exe --self-check
```

The self-check reports essential application startup dependencies and local data storage. Tesseract is an optional capability in this check.

## The page looks clipped or scrolls sideways

- Maximize the window first.
- Use the vertical scroll area inside the application.
- The workspace should fit the window width; horizontal page scrolling is intentionally disabled.
- If text or a table still extends outside the content area, capture the complete window and report the screen resolution, Windows display scaling percentage and the page/tab where it occurs.
- Avoid changing Windows display scaling solely to hide a layout bug; report the original setting.

Ctrl+mouse-wheel is ignored by the app to avoid accidental control zoom. Normal mouse-wheel scrolling remains enabled.

## OCR is unavailable

The packaged build includes Tesseract, but source installs need the separate Tesseract application and English language data (`eng`). Check **Settings** for the detected executable/version.

See [Tesseract OCR troubleshooting](TESSERACT_TROUBLESHOOTING.md) for path and language-data checks.

## The GPU is not detected

The core application can continue in CPU mode. Check:
- Windows Device Manager → Display adapters.
- Whether the appropriate vendor driver is installed.
- Whether the Python/PyTorch build supports the GPU backend used by the selected model.
- The output of **Settings → Refresh system check**.

A listed NVIDIA adapter does not prove that CUDA is available. Do not install a random CUDA or PyTorch build into the packaged application.

## YOLO or Grounding DINO is unavailable

These are optional AI layers. Check the status in Settings, confirm the expected Python package/runtime and local model files exist, and use [AI model setup](AI_MODEL_SETUP.md) plus [component detection](COMPONENT_DETECTION.md).

No model files are downloaded automatically. If a checkpoint is missing or incompatible, the application should report that the detector is unavailable rather than claiming an inspection was completed.

## Ollama / Qwen3-VL is unavailable

Confirm Ollama is installed and running locally, then confirm the exact required tag is available:

```powershell
ollama list
```

The currently documented model tag is `qwen3-vl:2b). The app uses the local Ollama service; it does not silently download the model.

## PDF report looks wrong

- Open the PDF in a current PDF reader.
- Confirm the original photograph has a normal aspect ratio and opens outside Panel Guard AI.
- Export the report again after the current build is installed.
- If spacing or text overlap persists, include the PDF and the associated report JSON only after removing confidential data.

The report renderer is tested in CI, but real printer drivers and every PDF reader are not covered by automated checks.

## Backups and data

Inspection data lives in the current user's local application-data profile. Create a backup before uninstalling, reinstalling or moving to another computer. Restore is intentionally restricted to an empty app profile and does not merge or overwrite existing inspections.
