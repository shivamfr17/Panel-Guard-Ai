# Tesseract OCR troubleshooting

Panel Guard AI uses the local Tesseract executable through the Python `pytesseract` package. Installing the Python package alone is not enough: the separate Tesseract OCR engine and English language data must also be installed.

## 1. Check whether Tesseract is installed

Open PowerShell and run:

```powershell
where.exe tesseract
Test-Path "C:\Program Files\Tesseract-OCR\tesseract.exe"
& "C:\Program Files\Tesseract-OCR\tesseract.exe" --version
& "C:\Program Files\Tesseract-OCR\tesseract.exe" --list-langs
```

The language list should include `eng`. If your installation is in a different folder, replace the example path with its actual location.

## 2. Tell Panel Guard AI the exact executable path

In the same PowerShell window used to launch the app:

```powershell
$env:TESSERACT_CMD = "C:\Program Files\Tesseract-OCR\tesseract.exe"
python -m desktop.app
```

The current launcher also searches common installation folders and sets `TESSERACT_CMD` for the launched app. The OCR service rechecks the executable when OCR starts, so restarting Windows is not normally required after setting the variable in the launch terminal.

To save the path for future terminals, set a user environment variable:

```powershell
[Environment]::SetEnvironmentVariable(
    "TESSERACT_CMD",
    "C:\Program Files\Tesseract-OCR\tesseract.exe",
    "User"
)
```

Close and reopen VS Code after changing a persistent environment variable.

## 3. Check the app diagnostics

Open **Settings → Hardware & AI diagnostics → Refresh hardware scan**. The Tesseract section should show:

- Status: `READY`
- Full executable path
- Tesseract version
- English language data: `eng`

If the status says `NOT READY`, read the displayed diagnostic. It distinguishes a missing executable, a binary that cannot start, and missing English language data.

## 4. Common problems

| Message or symptom | What to check |
| --- | --- |
| Tesseract not located | Check the install path; set `TESSERACT_CMD` to the full executable path. |
| Tesseract cannot initialize | Reinstall the desktop OCR engine or check Windows security/antivirus quarantine. |
| English language data missing | Run `tesseract --list-langs` and install the `eng` trained-data file from the same trusted Tesseract distribution. |
| Python says package missing | Activate the project's `.venv` and run `python -m pip install -r requirements.txt`. |
| No text found | Try a sharper, well-lit, upright image; zoom in on small labels. No text found is not proof that a label or wire is absent. |

## 5. What the app does not do

Panel Guard AI does not download Tesseract, language files, AI models or drivers during an inspection. It does not modify the imported original photograph. OCR output and confidence values are only reading suggestions and must be checked against the source image. OCR cannot establish electrical connectivity, continuity or safety.
