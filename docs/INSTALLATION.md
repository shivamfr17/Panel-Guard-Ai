# Installation

## 1. Install the Windows application

1. Open the [Windows installer workflow](https://github.com/shivamfr17/Panel-Guard-Ai/actions/workflows/windows-installer.yml).
2. Select a successful run for the exact commit you intend to demonstrate.
3. In **Artifacts**, download `PanelGuardAI-Windows-Installer`.
4. Extract the entire ZIP file. Keep every .bin part beside the .exe file.
5. Run `PanelGuardAI-Setup-0.1.1.exe` as your normal Windows user. Administrator access should not be required.
6. Follow the setup wizard and launch **Panel Guard AI** from the Start Menu.

The build includes Qt, Python, Tesseract with English language data and both local models. See [AI startup checks](AI_MODEL_SETUP.md).

### Verify the installer checksum

The artifact ZIP also contains `PanelGuardAI-Setup-0.1.1.exe.sha256`. From the extracted folder, run:

```powershell
Get-FileHash .\PanelGuardAI-Setup-0.1.1.exe -Algorithm SHA256
Get-Content .\PanelGuardAI-Setup-0.1.1.exe.sha256
```

The hash values must match. A matching checksum confirms file integrity, not publisher identity.

## 2. Run from source (developer/tester path)

On Windows x64 double-click `START_PANEL_GUARD.bat` in the extracted source folder. Python 3.11 x64 is recommended. Initial setup uses the internet to prepare the local environment, Tesseract and several GB of AI models. The launcher can install missing Python and Tesseract through winget. It does not change branches or pull Git updates. If a download is interrupted, reconnect and run the launcher again.

For offline distribution use the complete Windows installer above. Confirm all three checks in Settings before demonstrating the application.
