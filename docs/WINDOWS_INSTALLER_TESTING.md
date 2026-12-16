# Windows installer acceptance checklist

Use this checklist before publishing a public installer. The GitHub Actions build passing proves that the package was created; it does not prove that it works on every user's PC.

## 1. Test environment

- [ ] Use a clean Windows 10 or Windows 11 machine or virtual machine.
- [ ] Confirm that Python and Tesseract are not installed separately.
- [ ] Record Windows edition/build, CPU, RAM and free disk space.
- [ ] Download the latest `PanelGuardAI-Windows-Installer` artifact from the successful [Windows installer workflow](https://github.com/shivamfr17/Panel-Guard-Ai/actions/workflows/windows-installer.yml).
- [ ] Extract the downloaded ZIP and locate `PanelGuardAI-Setup-0.1.1.exe`.

## 2. Install and launch

- [ ] Run the installer as a standard user (do not use Run as administrator).
- [ ] Confirm installation completes without a missing-runtime or dependency prompt.
- [ ] Confirm the Start Menu shortcut is created; test the optional desktop shortcut if selected.
- [ ] Launch Panel Guard AI from the shortcut.
- [ ] Confirm the main window opens and Overview, New inspection, History, Settings and About can be opened.
- [ ] Check Settings diagnostics. Record any warning rather than assuming optional AI components are installed.

## 3. Core inspection workflow

- [ ] Create a new inspection and give it a name.
- [ ] Import at least two valid JPG or PNG photographs.
- [ ] Confirm the original photographs appear in the photo list and preview.
- [ ] Run OCR on one photograph.
- [ ] Run batch OCR or Process entire inspection on all photographs.
- [ ] Confirm the app remains responsive and shows completion/progress feedback.
- [ ] Switch between Original photo and Colour-coded result.
- [ ] If a CSV/XLSX reference list is available, import it and run reference comparison.
- [ ] Confirm green, red and orange markings have the documented meanings and are not presented as electrical-safety certification.

## 4. Phone photo transfer

- [ ] Connect the PC and phone to the same trusted private Wi-Fi network.
- [ ] Open a new inspection, choose **Send from phone**, and confirm the QR code appears.
- [ ] Scan the QR code with the phone camera and open the upload page.
- [ ] Send multiple JPG/PNG photographs and confirm they appear in the desktop photo list and current inspection.
- [ ] Try an unsupported file and confirm it is rejected without affecting existing photographs.
- [ ] Close the connection window and confirm the temporary phone link no longer works.
- [ ] If Windows Firewall prompts, allow access on private networks only.

## 5. Save, reopen and export

- [ ] Close and reopen the app.
- [ ] Open the saved inspection from History.
- [ ] Confirm photographs and saved results remain available without rerunning analysis.
- [ ] Export the simple PDF report and open it.
- [ ] Confirm the PDF includes the original and marked photographs, summary, legend and limitations.
- [ ] Export the JSON report and confirm it is created and readable.

## 6. Upgrade and uninstall

- [ ] Install a later version over the existing installation when one is available.
- [ ] Confirm the app launches after upgrade and existing inspection data is still present.
- [ ] Uninstall using Windows Settings or the app's uninstaller.
- [ ] Confirm the application is removed.
- [ ] Confirm user inspection data is handled as documented; do not assume uninstall preserves or deletes data without checking.

## 7. Record results

Record the date, Windows version, installer version, machine specs, each failed step, screenshots and relevant log files. Do not publish the installer as production-ready until critical failures are fixed and the checklist has been repeated successfully.

**Current status:** CI packaging and artifact upload passed on 15 December 2026. Clean-machine installation, functional testing, upgrade and uninstall are still pending. Optional YOLO/Qwen3-VL/Grounding DINO accuracy validation is a separate project milestone and is not covered by this installer checklist.
