# Installation

## 1. Install the Windows application

1. Open the [Windows installer workflow](https://github.com/shivamfr17/Panel-Guard-Ai/actions/workflows/windows-installer.yml).
2. Select a successful run for the exact commit you intend to demonstrate.
3. In **Artifacts**, download `PanelGuardAI-Windows-Installer`.
4. Extract the entire ZIP file. Keep every .bin part beside the .exe file.
5. Run `PanelGuardAI-Setup-0.1.1.exe` as your normal Windows user. Administrator access should not be required.
6. Follow the setup wizard and launch **Panel Guard AI** from the Start Menu.

The build includes Qt, Python, Tesseract with English language data and both local models. See [AI startup checks](AI_MODEL_SETUP.md).

Select **Start** as soon as the welcome window appears. Import photos or open saved inspections while the checks run. The status bar shows progress. OCR, Grounding DINO and Qwen become available individually as their checks pass. Check **Settings** for failures or use **Refresh system check** after the current check finishes. If a phone was paired early, reload its page or reconnect to see newly available scan modes.

### Update an installed copy

Install a build that includes **Settings → Check for updates** once. Older builds need that initial upgrade. In the Windows app:

1. Connect to the internet and select **Settings → Check for updates**. Check the branch and proposed build.
2. Select **Install update** to download compatible desktop changes from GitHub after the project's tests pass.
3. Save your work and stop any phone transfer. Choose **Restart now** or **Later**. The next launch applies the update offline.

The app follows the branch packaged into the installer. Changes on another branch do not appear here. Source checkouts and local builds without channel information retain their existing workflows. Inspection data is separate from the update folder.

For changes to packaged dependencies, models, resources, the updater itself or the installer, use the full Windows build above. If an update fails during its first launch, open the app again to recover the bundled version. To return manually, use **Settings → Check for updates → Restore bundled version** and restart. With the app closed, deleting only `%LOCALAPPDATA%\PanelGuardAI-Updates` also clears desktop patches for this Windows account.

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
